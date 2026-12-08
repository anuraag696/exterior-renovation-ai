"""Lighting-preserving material & texture synthesis for exterior house renovation visualization (Requirement 5.4)."""

from __future__ import annotations

import base64
from io import BytesIO
from typing import Dict, List, Optional, Tuple
import httpx
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

from ..catalog import CATALOG_BY_ID
from ..config import GEMINI_API_KEY, GEMINI_IMAGE_MODEL
from ..models import MaterialAssignment, MaterialSpec, StructuralRegion


def _hex_to_rgb(hex_str: str) -> np.ndarray:
    h = hex_str.strip().lstrip("#")
    if len(h) != 6:
        return np.array([210.0, 205.0, 195.0], dtype=np.float32)
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32)


def _generate_material_texture(
    width: int,
    height: int,
    material: MaterialSpec,
    custom_color_hex: Optional[str] = None,
    seed: int = 42,
) -> np.ndarray:
    """Synthesize a seamless architectural texture canvas matching the image resolution."""
    rng = np.random.default_rng(seed)
    c1 = _hex_to_rgb(custom_color_hex or material.color_hex)
    c2 = _hex_to_rgb(material.secondary_hex)
    if custom_color_hex:
        c2 = np.clip(c1 * 0.78, 0, 255)

    yy, xx = np.mgrid[0:height, 0:width]
    pattern = material.texture_pattern

    if pattern == "smooth_matte":
        # Subtle roller micro-stipple so painted walls look real rather than flat digital fill
        noise = rng.normal(0.0, 2.2, (height, width, 1)).astype(np.float32)
        tex = np.clip(c1[None, None, :] + noise, 0, 255)
        return tex

    if pattern == "textured_stucco":
        fine = rng.normal(0.0, 14.0, (height, width)).astype(np.float32)
        coarse = gaussian_filter(rng.normal(0.0, 24.0, (height, width)).astype(np.float32), sigma=2.5)
        grain = np.clip(0.5 + (fine * 0.35 + coarse * 0.65) / 55.0, 0.0, 1.0)
        tex = c1[None, None, :] * grain[:, :, None] + c2[None, None, :] * (1.0 - grain[:, :, None])
        return np.clip(tex, 0, 255)

    if pattern in ("stacked_stone", "brick_cladding"):
        row_h = 10 if pattern == "stacked_stone" else 12
        col_w = 34 if pattern == "stacked_stone" else 28
        row_idx = yy // row_h
        x_shifted = xx + (row_idx % 2) * (col_w // 2)
        col_idx = x_shifted // col_w

        # Per-block deterministic tonal variation
        block_hash = ((row_idx * 73856093) ^ (col_idx * 19349663)) % 100
        block_t = (block_hash.astype(np.float32) / 99.0)[:, :, None]
        base = c1[None, None, :] * (0.65 + 0.35 * block_t) + c2[None, None, :] * (0.35 * (1.0 - block_t))

        # Grout / shadow joints
        in_row_mortar = (yy % row_h) < 2
        in_col_mortar = (x_shifted % col_w) < 2
        mortar = in_row_mortar | in_col_mortar
        mortar_col = np.clip(c2 * 0.55, 18, 220)
        base[mortar] = mortar_col

        # Stone surface roughness
        rough = rng.normal(0.0, 6.5, (height, width, 1)).astype(np.float32)
        return np.clip(base + rough, 0, 255)

    if pattern == "porcelain_tile":
        tile_h, tile_w = 24, 44
        row_idx = yy // tile_h
        col_idx = xx // tile_w
        tile_var = (((row_idx * 17 + col_idx * 31) % 11) / 10.0 - 0.5) * 10.0
        grain = gaussian_filter(rng.normal(0.0, 7.0, (height, width)).astype(np.float32), sigma=1.4)
        tex = c1[None, None, :] + tile_var[:, :, None] + grain[:, :, None] * 0.65

        # Crisp 1.5px grout lines
        grout = ((yy % tile_h) == 0) | ((xx % tile_w) == 0)
        tex[grout] = np.clip(c2 * 0.68, 25, 220)
        return np.clip(tex, 0, 255)

    if pattern == "fluted_wood_panel":
        # Vertical architectural WPC flutes with realistic ridge-to-groove shading
        period = 9
        phase = (xx % period) / float(period)
        ridge = np.sin(phase * 2.0 * np.pi) * 0.5 + 0.5  # [0..1]
        wood_grain = gaussian_filter(rng.normal(0.0, 6.0, (height, width)).astype(np.float32), sigma=(4.0, 0.7))
        tex = c1[None, None, :] * ridge[:, :, None] + c2[None, None, :] * (1.0 - ridge[:, :, None])
        tex = tex + wood_grain[:, :, None] * 0.8
        return np.clip(tex, 0, 255)

    # Fallback solid tinted finish
    return np.broadcast_to(c1[None, None, :], (height, width, 3)).copy()


def _region_mask(width: int, height: int, region: StructuralRegion, feather_sigma: float = 2.0) -> np.ndarray:
    """Rasterize a StructuralRegion polygon/bbox into a soft [0..1] alpha mask."""
    mask_img = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask_img)
    if region.polygon and len(region.polygon) >= 3:
        pts = [(int(round(p.x * width)), int(round(p.y * height))) for p in region.polygon]
        draw.polygon(pts, fill=255)
    else:
        x1, y1, x2, y2 = region.bbox
        draw.rectangle(
            [int(x1 * width), int(y1 * height), int(x2 * width), int(y2 * height)],
            fill=255,
        )
    mask_arr = np.asarray(mask_img, dtype=np.float32) / 255.0
    if feather_sigma > 0:
        mask_arr = gaussian_filter(mask_arr, sigma=feather_sigma)
    return np.clip(mask_arr, 0.0, 1.0)


def _render_railing_overlay(
    canvas: np.ndarray,
    region: StructuralRegion,
    material: MaterialSpec,
    custom_color_hex: Optional[str] = None,
) -> np.ndarray:
    """Render semi-transparent glass or architectural metal bar railing inside a balcony/parapet region."""
    h, w, _ = canvas.shape
    x1 = max(0, int(region.bbox[0] * w))
    y1 = max(0, int(region.bbox[1] * h))
    x2 = min(w - 1, int(region.bbox[2] * w))
    y2 = min(h - 1, int(region.bbox[3] * h))
    if x2 <= x1 + 4 or y2 <= y1 + 4:
        return canvas

    out_img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    if material.texture_pattern == "tempered_glass":
        tint = _hex_to_rgb(custom_color_hex or material.color_hex).astype(int)
        # Translucent tinted glass body
        draw.rectangle([x1, y1 + 3, x2, y2 - 2], fill=(tint[0], tint[1], tint[2], 115))
        # Subtle diagonal specular highlight streak across glass panes
        pane_w = max(24, (x2 - x1) // 4)
        for px in range(x1, x2, pane_w):
            px_end = min(x2, px + pane_w - 3)
            draw.polygon(
                [(px + 4, y1 + 4), (px + pane_w // 2, y1 + 4), (px + 8, y2 - 3), (px + 2, y2 - 3)],
                fill=(255, 255, 255, 42),
            )
            # SS vertical post/clamp line
            draw.line([(px_end, y1 + 2), (px_end, y2)], fill=(215, 222, 230, 210), width=2)
            # SS Spigot at base
            draw.rectangle([px + 6, y2 - 8, px + 12, y2], fill=(195, 202, 210, 235))
        # Brushed stainless steel top handrail
        draw.rectangle([x1, y1, x2, y1 + 4], fill=(220, 226, 232, 245))
        draw.line([(x1, y1 + 1), (x2, y1 + 1)], fill=(255, 255, 255, 220), width=1)
    else:
        # Powder-coated architectural metal bar railing
        bar_col = _hex_to_rgb(custom_color_hex or material.color_hex).astype(int)
        col_tuple = (int(bar_col[0]), int(bar_col[1]), int(bar_col[2]), 238)
        # Top & bottom frame rails
        draw.rectangle([x1, y1, x2, y1 + 4], fill=col_tuple)
        draw.rectangle([x1, y2 - 4, x2, y2], fill=col_tuple)
        # Vertical balusters
        spacing = max(8, (x2 - x1) // 22)
        for vx in range(x1, x2 + 1, spacing):
            draw.rectangle([vx, y1, min(x2, vx + 2), y2], fill=col_tuple)
        # Sturdier end posts
        draw.rectangle([x1, y1, x1 + 4, y2], fill=col_tuple)
        draw.rectangle([x2 - 4, y1, x2, y2], fill=col_tuple)

    composited = Image.alpha_composite(out_img, overlay).convert("RGB")
    return np.asarray(composited, dtype=np.float32)


def _compute_wall_affinity_matte(
    orig_arr: np.ndarray,
    raw_mask: np.ndarray,
    component_type: str,
) -> np.ndarray:
    """Refine a polygonal region mask using color-affinity & vegetation exclusion so trims, shutters, and shrubs stay crisp."""
    if component_type not in ("main_walls", "parapet_walls"):
        return raw_mask

    r, g, b = orig_arr[:, :, 0], orig_arr[:, :, 1], orig_arr[:, :, 2]
    # Exclude obvious green foliage or bright red/pink garden flowers inside bounding edges
    ex_g = 2.0 * g - r - b
    sat = np.max(orig_arr, axis=2) - np.min(orig_arr, axis=2)
    foliage = ((ex_g > 12.0) & (g > r + 2.0)) | ((r - g > 16.0) & (sat > 32.0))

    core = (raw_mask > 0.55) & (~foliage)
    if np.sum(core) < 50:
        return raw_mask * (~foliage).astype(np.float32)

    # Sample chroma (R-G, G-B) and luminance of the dominant wall surface inside the core
    rg = r - g
    gb = g - b
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    med_rg = float(np.median(rg[core]))
    med_gb = float(np.median(gb[core]))
    med_lum = float(np.median(lum[core]))

    # Chroma distance catches shutters, colored doors, and greenery; luminance tolerance allows shadows
    chroma_dist = np.sqrt((rg - med_rg) ** 2 + (gb - med_gb) ** 2)
    lum_diff = np.abs(lum - med_lum)

    # Smooth falloff: keep wall pixels (including shaded siding), attenuate distinct shutters/trims/dark openings
    chroma_weight = np.clip(1.0 - np.maximum(0.0, chroma_dist - 14.0) / 14.0, 0.0, 1.0)
    lum_weight = np.clip(1.0 - np.maximum(0.0, lum_diff - 58.0) / 30.0, 0.08, 1.0)
    # Preserve pure bright white gutters/trim/cornices when wall siding has a measurable tint/midtone
    if med_lum < 232.0:
        pure_white_trim = (lum > 240.0) & (chroma_dist > 7.5)
        lum_weight = np.where(pure_white_trim, 0.08, lum_weight)

    affinity = chroma_weight * lum_weight * (~foliage).astype(np.float32)
    affinity = gaussian_filter(affinity, sigma=0.6)
    return np.clip(raw_mask * affinity, 0.0, 1.0)


def render_renovation_local(
    original_img: Image.Image,
    regions: List[StructuralRegion],
    assignments: List[MaterialAssignment],
) -> Image.Image:
    """Apply lighting-preserving textures and architectural finishes to mapped building regions."""
    orig_arr = np.asarray(original_img.convert("RGB"), dtype=np.float32)
    h, w, _ = orig_arr.shape
    canvas = orig_arr.copy()

    # Extract original luminance & architectural shading envelope
    orig_lum = (0.299 * orig_arr[:, :, 0] + 0.587 * orig_arr[:, :, 1] + 0.114 * orig_arr[:, :, 2]) / 255.0
    # Smooth shading map captures shadows from eaves, overhangs, and sunlight angle
    shading_map = gaussian_filter(orig_lum, sigma=6.0)
    fine_detail = orig_lum - shading_map

    region_map: Dict[str, StructuralRegion] = {r.id: r for r in regions if r.included}
    assigned_ids = {a.region_id for a in assignments}

    # Build exclusion mask for unassigned openings/columns/porch trim so glass, shutters, and columns stay pristine
    exclusion = np.zeros((h, w), dtype=np.float32)
    for reg in regions:
        if reg.included and reg.id not in assigned_ids and reg.component_type in ("windows", "gate_area", "pillars", "parapet_walls"):
            exclusion = np.maximum(exclusion, _region_mask(w, h, reg, feather_sigma=0.6))

    # Render background/midground walls first, then foreground pillars/balconies/roof edges
    depth_order = {"recessed": 0, "midground": 1, "foreground": 2}
    ordered_assignments = sorted(
        assignments,
        key=lambda a: depth_order.get(region_map[a.region_id].depth_plane, 1)
        if a.region_id in region_map
        else 99,
    )

    for idx, assign in enumerate(ordered_assignments):
        reg = region_map.get(assign.region_id)
        mat = CATALOG_BY_ID.get(assign.material_id)
        if not reg or not mat:
            continue

        if mat.texture_pattern in ("tempered_glass", "wrought_metal"):
            canvas = _render_railing_overlay(canvas, reg, mat, assign.custom_color_hex)
            continue

        tex = _generate_material_texture(w, h, mat, assign.custom_color_hex, seed=42 + idx)

        # Normalize local shading around region mean so dark walls can become light paint and vice versa
        mask = _region_mask(w, h, reg, feather_sigma=0.85)
        mask = _compute_wall_affinity_matte(orig_arr, mask, reg.component_type)
        if reg.component_type in ("main_walls", "parapet_walls"):
            mask = np.clip(mask * (1.0 - exclusion), 0.0, 1.0)

        active = mask > 0.25
        if np.any(active):
            mean_region_lum = float(np.mean(shading_map[active]))
            mean_region_lum = max(0.22, min(0.85, mean_region_lum))
        else:
            mean_region_lum = 0.55

        # Relative lighting multiplier preserves shadows and sun gradients while respecting target material albedo
        rel_light = np.clip(shading_map / mean_region_lum, 0.58, 1.28)
        rel_light = rel_light + fine_detail * 0.55
        rel_light = np.clip(rel_light, 0.48, 1.32)

        shaded_tex = np.clip(tex * rel_light[:, :, None], 0, 255)
        alpha = np.clip(mask * assign.opacity_strength, 0.0, 0.94)[:, :, None]
        canvas = canvas * (1.0 - alpha) + shaded_tex * alpha

    return Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), mode="RGB")


async def _try_gemini_image_render(
    original_img: Image.Image,
    regions: List[StructuralRegion],
    assignments: List[MaterialAssignment],
) -> Optional[Image.Image]:
    """Optional photorealistic Gemini image-editing pass when GEMINI_API_KEY is available."""
    if not GEMINI_API_KEY or not assignments:
        return None

    region_map = {r.id: r for r in regions}
    instructions = []
    for a in assignments:
        reg = region_map.get(a.region_id)
        mat = CATALOG_BY_ID.get(a.material_id)
        if reg and mat:
            color_note = f" (color hex {a.custom_color_hex})" if a.custom_color_hex else ""
            instructions.append(f"- {reg.label} ({reg.component_type}): apply {mat.name}{color_note}")

    if not instructions:
        return None

    prompt = (
        "Photorealistically renovate the exterior of this exact residential house while strictly preserving "
        "its geometry, camera angle, windows, roof shape, surroundings, and lighting. Apply ONLY these material updates:\n"
        + "\n".join(instructions)
    )

    buf = BytesIO()
    original_img.save(buf, format="JPEG", quality=88)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_IMAGE_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
                ]
            }
        ],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }

    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            parts = data["candidates"][0]["content"]["parts"]
            for p in parts:
                inline = p.get("inlineData") or p.get("inline_data")
                if inline and inline.get("data"):
                    img_bytes = base64.b64decode(inline["data"])
                    out = Image.open(BytesIO(img_bytes)).convert("RGB")
                    if out.size != original_img.size:
                        out = out.resize(original_img.size, Image.Resampling.LANCZOS)
                    return out
            return None
    except Exception:
        return None


async def render_renovation(
    original_img: Image.Image,
    regions: List[StructuralRegion],
    assignments: List[MaterialAssignment],
    use_ai_render: bool = False,
) -> Tuple[Image.Image, str]:
    """Generate redesigned visual output; supports optional Gemini AI render with local fallback."""
    if use_ai_render and GEMINI_API_KEY:
        ai_img = await _try_gemini_image_render(original_img, regions, assignments)
        if ai_img is not None:
            return ai_img, f"gemini_image:{GEMINI_IMAGE_MODEL}"

    local_img = render_renovation_local(original_img, regions, assignments)
    return local_img, "procedural_lighting_preserving"
