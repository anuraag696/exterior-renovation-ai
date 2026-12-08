"""Exterior building structural segmentation using edge-snapped CV clustering + optional Gemini Vision."""

from __future__ import annotations

import base64
from io import BytesIO
import json
from typing import Dict, List, Optional, Tuple
import httpx
import numpy as np
from PIL import Image
from scipy.ndimage import (
    binary_closing,
    binary_dilation,
    binary_erosion,
    binary_fill_holes,
    binary_opening,
    gaussian_filter,
    label,
    sobel,
    uniform_filter,
)
from sklearn.cluster import MiniBatchKMeans

from ..config import GEMINI_API_KEY, GEMINI_VISION_MODEL
from ..models import ComponentType, NormalizedPoint, StructuralRegion


def _bbox_to_polygon(x1: float, y1: float, x2: float, y2: float) -> List[NormalizedPoint]:
    return [
        NormalizedPoint(x=round(x1, 4), y=round(y1, 4)),
        NormalizedPoint(x=round(x2, 4), y=round(y1, 4)),
        NormalizedPoint(x=round(x2, 4), y=round(y2, 4)),
        NormalizedPoint(x=round(x1, 4), y=round(y2, 4)),
    ]


def _clamp_bbox(x1: float, y1: float, x2: float, y2: float) -> Tuple[float, float, float, float]:
    x1 = max(0.01, min(0.97, x1))
    y1 = max(0.01, min(0.97, y1))
    x2 = max(x1 + 0.02, min(0.99, x2))
    y2 = max(y1 + 0.02, min(0.99, y2))
    return round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)


def _keep_largest_components(mask: np.ndarray, min_ratio: float = 0.25) -> np.ndarray:
    lbl, n = label(mask)
    if n == 0:
        return mask
    counts = np.bincount(lbl.ravel())
    counts[0] = 0
    max_c = counts.max()
    if max_c == 0:
        return mask
    keep = [i for i in range(1, len(counts)) if counts[i] >= max_c * min_ratio]
    return np.isin(lbl, keep)


def _rdp_simplify(points: List[Tuple[float, float]], epsilon: float = 0.008) -> List[Tuple[float, float]]:
    """Ramer-Douglas-Peucker polyline simplification for crisp architectural polygon edges."""
    if len(points) < 3:
        return points
    start = np.array(points[0])
    end = np.array(points[-1])
    line_vec = end - start
    line_len = float(np.linalg.norm(line_vec))
    max_dist = -1.0
    max_idx = 0
    for i in range(1, len(points) - 1):
        p = np.array(points[i])
        d = p - start
        if line_len < 1e-8:
            dist = float(np.linalg.norm(d))
        else:
            dist = float(abs(line_vec[0] * d[1] - line_vec[1] * d[0]) / line_len)
        if dist > max_dist:
            max_dist = dist
            max_idx = i
    if max_dist > epsilon:
        left = _rdp_simplify(points[: max_idx + 1], epsilon)
        right = _rdp_simplify(points[max_idx:], epsilon)
        return left[:-1] + right
    return [points[0], points[-1]]


def _mask_to_polygon(mask: np.ndarray, num_slices: int = 32, rdp_eps: float = 0.007) -> List[NormalizedPoint]:
    """Extract a clean, simplified architectural polygon silhouette from a 2D boolean mask."""
    h, w = mask.shape
    ys, xs = np.where(mask)
    if len(ys) < 16:
        return []
    y_min, y_max = int(ys.min()), int(ys.max())
    if y_max - y_min < 6:
        return _bbox_to_polygon(xs.min() / w, y_min / h, xs.max() / w, y_max / h)

    left_raw: List[Tuple[float, float]] = []
    right_raw: List[Tuple[float, float]] = []
    step_ys = np.linspace(y_min, y_max, num_slices, dtype=int)
    for y in step_ys:
        band_y1 = max(0, y - 1)
        band_y2 = min(h, y + 2)
        band_xs = np.where(mask[band_y1:band_y2, :])[1]
        if len(band_xs) == 0:
            continue
        lx = max(0.01, float(band_xs.min()) / w)
        rx = min(0.99, float(band_xs.max() + 1) / w)
        ny = float(y) / h
        left_raw.append((lx, ny))
        right_raw.append((rx, ny))

    if len(left_raw) < 2:
        return _bbox_to_polygon(xs.min() / w, y_min / h, xs.max() / w, y_max / h)

    left_simp = _rdp_simplify(left_raw, epsilon=rdp_eps)
    right_simp = _rdp_simplify(list(reversed(right_raw)), epsilon=rdp_eps)
    merged = left_simp + right_simp
    return [NormalizedPoint(x=round(px, 4), y=round(py, 4)) for px, py in merged]


def _mask_bbox(mask: np.ndarray) -> Optional[Tuple[float, float, float, float]]:
    h, w = mask.shape
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return None
    return _clamp_bbox(float(xs.min()) / w, float(ys.min()) / h, float(xs.max() + 1) / w, float(ys.max() + 1) / h)


def _compute_sky_and_vegetation_masks(arr: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Separate sky and outdoor foliage/trees/lawn/flowerbeds from architectural surfaces."""
    h, w, _ = arr.shape
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    gray = 0.299 * r + 0.587 * g + 0.114 * b
    sat = np.max(arr, axis=2) - np.min(arr, axis=2)

    smooth = gaussian_filter(gray, sigma=1.2)
    edge_mag = np.hypot(sobel(smooth, axis=1), sobel(smooth, axis=0))

    local_mean = uniform_filter(gray, size=9)
    local_sq_mean = uniform_filter(gray * gray, size=9)
    local_std = np.sqrt(np.maximum(0.0, local_sq_mean - local_mean * local_mean))

    yy_norm = np.linspace(0.0, 1.0, h)[:, None]
    xx_norm = np.linspace(0.0, 1.0, w)[None, :]

    # 1. Sky: top-connected bright/blue/overcast down to horizon, plus upper bright pockets
    sky_cand = (
        ((b >= r - 12) & (gray > 142) & (edge_mag < 32) & (local_std < 6.0))
        | ((gray > 215) & (local_std < 10.0))
    )
    sky_cand[int(h * 0.82) :, :] = False
    labeled_sky, _ = label(sky_cand)
    top_labels = set(np.unique(labeled_sky[0:4, :])) - {0}
    sky_mask = np.isin(labeled_sky, list(top_labels)) | ((yy_norm < 0.25) & (gray > 205) & (sat < 26) & (local_std < 14))
    sky_mask = binary_closing(sky_mask, iterations=2)

    # 2. Vegetation: green excess, mottled tree canopy near sky/sides, and lower garden beds
    ex_g = 2.0 * g - r - b
    is_green_foliage = (ex_g > 11.0) & (g > r + 2.0) & (g > b + 3.0)
    sky_or_green = binary_dilation(sky_mask | is_green_foliage, iterations=8)
    tree_canopy = sky_or_green & (local_std > 13.5) & ((xx_norm < 0.17) | (xx_norm > 0.83) | (yy_norm < 0.22))
    lower_garden = (
        ((yy_norm > 0.74) & ((ex_g > 6.0) | (local_std > 12.5) | ((r - b > 18.0) & (sat > 28.0))))
        | ((yy_norm > 0.62) & ((ex_g > 9.0) | ((r - g > 14.0) & (sat > 28.0))))
    )

    veg_mask = is_green_foliage | tree_canopy | lower_garden
    veg_mask = binary_closing(veg_mask, iterations=2)
    veg_mask = binary_opening(veg_mask, iterations=1)
    return sky_mask, veg_mask


def _detect_windows_and_door(
    arr: np.ndarray,
    building_mask: np.ndarray,
    roof_mask: np.ndarray,
    wall_mask: np.ndarray,
) -> Tuple[List[Tuple[float, float, float, float]], Optional[Tuple[float, float, float, float]]]:
    """Detect rectangular dark glass windows & entrance door strictly within wall plane (excluding shutters)."""
    h, w, _ = arr.shape
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    gray = 0.299 * r + 0.587 * g + 0.114 * b

    # Bridge across window/door openings (even bottom-touching ones) while staying outside roof & sky
    search_zone = binary_fill_holes(binary_closing(wall_mask, structure=np.ones((35, 35)))) & (~roof_mask) & building_mask
    if np.sum(search_zone) < 200:
        search_zone = building_mask & (~roof_mask)

    wall_vals = gray[search_zone]
    if len(wall_vals) < 100:
        return [], None

    wall_median = float(np.median(wall_vals))
    # Strict glass darkness threshold: excludes medium-bright painted shutters (e.g. light blue gray~150)
    dark_cut = min(98.0, max(54.0, wall_median * 0.46))

    glass_cand = (
        (gray < dark_cut)
        | ((b - r > 14.0) & (gray < min(122.0, wall_median * 0.56)))
    ) & search_zone

    # Bridge horizontal white meeting rails & muntins vertically so upper/lower sashes form one window
    glass_cand = binary_closing(glass_cand, structure=np.ones((11, 5)))
    glass_cand = binary_opening(glass_cand, structure=np.ones((4, 4)))

    labeled, num_feat = label(glass_cand)
    img_area = float(w * h)
    candidates: List[Tuple[float, float, float, float, float]] = []

    ys_wall = np.where(wall_mask)[0]
    wall_bottom_y = float(ys_wall.max()) / h if len(ys_wall) > 0 else 0.72
    wall_top_y = float(ys_wall.min()) / h if len(ys_wall) > 0 else 0.20

    for idx in range(1, num_feat + 1):
        ys, xs = np.where(labeled == idx)
        pix_count = len(ys)
        if pix_count < img_area * 0.0022 or pix_count > img_area * 0.085:
            continue

        bx1, bx2 = int(xs.min()), int(xs.max())
        by1, by2 = int(ys.min()), int(ys.max())
        bw, bh = bx2 - bx1 + 1, by2 - by1 + 1
        aspect = bw / max(1.0, float(bh))
        fill = pix_count / max(1.0, float(bw * bh))
        if fill < 0.42 or bw < 10 or bh < 12:
            continue

        # Require dark glass core so bright colored shutters alone never pass
        roi_gray = gray[by1 : by2 + 1, bx1 : bx2 + 1]
        if float(np.percentile(roi_gray, 35)) > 88.0:
            continue

        nx1, ny1, nx2, ny2 = _clamp_bbox(bx1 / w, by1 / h, (bx2 + 1) / w, (by2 + 1) / h)
        if ny1 < wall_top_y - 0.06:
            continue
        if 0.30 <= aspect <= 2.2:
            candidates.append(((nx2 - nx1) * (ny2 - ny1), nx1, ny1, nx2, ny2))

    if not candidates:
        return [], None

    areas = [c[0] for c in candidates]
    med_area = float(np.median(areas))
    door_bbox: Optional[Tuple[float, float, float, float]] = None
    door_idx: Optional[int] = None
    best_door_score = -1.0

    for i, (area, nx1, ny1, nx2, ny2) in enumerate(candidates):
        cx = (nx1 + nx2) * 0.5
        cy = (ny1 + ny2) * 0.5
        bh = ny2 - ny1
        bw = nx2 - nx1
        aspect = bw / max(1e-4, bh)
        is_lower = cy >= (wall_top_y + wall_bottom_y) * 0.46
        is_near_bottom = ny2 >= wall_bottom_y - 0.16
        is_big_portal = area >= med_area * 1.60 and bh >= 0.095
        if is_lower and (0.28 <= cx <= 0.72) and (is_big_portal or (is_near_bottom and aspect <= 0.85)):
            score = area * 4.0 + (1.0 - abs(cx - 0.5)) + (0.5 if is_near_bottom else 0.0)
            if score > best_door_score:
                best_door_score = score
                door_bbox = (nx1, ny1, nx2, ny2)
                door_idx = i

    windows: List[Tuple[float, float, float, float]] = []
    for i, (_, nx1, ny1, nx2, ny2) in enumerate(candidates):
        if i == door_idx:
            continue
        windows.append((nx1, ny1, nx2, ny2))

    if door_bbox is not None:
        dx1, dy1, dx2, dy2 = door_bbox
        if dy2 < wall_bottom_y <= dy2 + 0.09:
            door_bbox = _clamp_bbox(dx1, dy1, dx2, wall_bottom_y)

    windows.sort(key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    windows = windows[:8]
    windows.sort(key=lambda b: (round(b[1], 1), b[0]))
    return windows, door_bbox


def _detect_pillars(
    arr: np.ndarray,
    wall_mask: np.ndarray,
    door_bbox: Optional[Tuple[float, float, float, float]],
    facade_bbox: Tuple[float, float, float, float],
) -> List[Tuple[str, Tuple[float, float, float, float]]]:
    """Detect vertical porch columns flanking the entrance or corner pilasters inside wall bounds."""
    h, w, _ = arr.shape
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    gx = np.abs(sobel(gaussian_filter(gray, sigma=1.0), axis=1))

    fx1, fy1, fx2, fy2 = facade_bbox
    pillars: List[Tuple[str, Tuple[float, float, float, float]]] = []

    if door_bbox is not None:
        dx1, dy1, dx2, dy2 = door_bbox
        y_top = max(fy1, dy1 - 0.02)
        y_bot = min(fy2, dy2 + 0.02)
        y1_px, y2_px = int(y_top * h), int(y_bot * h)
        if y2_px > y1_px + 12:
            lx_start = max(int(fx1 * w), int((dx1 - 0.06) * w))
            lx_end = max(lx_start + 3, int((dx1 + 0.01) * w))
            if lx_end > lx_start + 2:
                col_bright = np.mean(gray[y1_px:y2_px, lx_start:lx_end], axis=0)
                col_edge = np.mean(gx[y1_px:y2_px, lx_start:lx_end], axis=0)
                peak = int(np.argmax(col_bright + col_edge * 0.35))
                px_c = (lx_start + peak) / w
                pillars.append(("Left Porch Column", _clamp_bbox(px_c - 0.015, y_top, px_c + 0.015, y_bot)))

            rx_start = min(int(fx2 * w) - 3, int((dx2 - 0.01) * w))
            rx_end = min(int(fx2 * w), int((dx2 + 0.06) * w))
            if rx_end > rx_start + 2:
                col_bright = np.mean(gray[y1_px:y2_px, rx_start:rx_end], axis=0)
                col_edge = np.mean(gx[y1_px:y2_px, rx_start:rx_end], axis=0)
                peak = int(np.argmax(col_bright + col_edge * 0.35))
                px_c = (rx_start + peak) / w
                pillars.append(("Right Porch Column", _clamp_bbox(px_c - 0.015, y_top, px_c + 0.015, y_bot)))

    if not pillars:
        wb = _mask_bbox(wall_mask) or facade_bbox
        wx1, wy1, wx2, wy2 = wb
        ww = wx2 - wx1
        wh = wy2 - wy1
        pillars.append(("Left Corner Pilaster", _clamp_bbox(wx1, wy1 + wh * 0.04, wx1 + ww * 0.055, wy2)))
        pillars.append(("Right Corner Pilaster", _clamp_bbox(wx2 - ww * 0.055, wy1 + wh * 0.04, wx2, wy2)))

    return pillars


def _split_upper_lower_walls(wall_mask: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Split walls along a detected horizontal roof/porch overhang gap if present, else near midpoint."""
    h, _ = wall_mask.shape
    w_ys = np.where(wall_mask)[0]
    if len(w_ys) < 20:
        return wall_mask, np.zeros_like(wall_mask)

    y_top, y_bot = int(w_ys.min()), int(w_ys.max())
    row_counts = np.sum(wall_mask, axis=1).astype(np.float32)
    mid_lo = y_top + int((y_bot - y_top) * 0.28)
    mid_hi = y_top + int((y_bot - y_top) * 0.68)

    if mid_hi > mid_lo + 8:
        max_row = max(1.0, float(np.percentile(row_counts[y_top:y_bot], 90)))
        gap_rows = np.where(row_counts[mid_lo:mid_hi] < max_row * 0.35)[0]
        if len(gap_rows) >= 3:
            split_top = mid_lo + int(gap_rows[0])
            split_bot = mid_lo + int(gap_rows[-1]) + 1
            upper = wall_mask.copy()
            upper[split_top:, :] = False
            lower = wall_mask.copy()
            lower[:split_bot, :] = False
            return upper, lower

    split_y = int(np.percentile(w_ys, 48))
    upper = wall_mask.copy()
    upper[split_y:, :] = False
    lower = wall_mask.copy()
    lower[:split_y, :] = False
    return upper, lower


def _segment_with_cv(img: Image.Image) -> List[StructuralRegion]:
    """Real color-spatial CV segmentation producing edge-snapped building polygons and openings."""
    orig_w, orig_h = img.size
    work_w = 540
    work_h = max(240, int(round(orig_h * (work_w / float(orig_w)))))
    small = img.resize((work_w, work_h), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32)

    sky_mask, veg_mask = _compute_sky_and_vegetation_masks(arr)
    arch_cand = ~(sky_mask | veg_mask)
    arch_cand = binary_opening(arch_cand, structure=np.ones((6, 6)))
    arch_cand = binary_fill_holes(arch_cand)
    building_mask = _keep_largest_components(arch_cand, min_ratio=0.35)

    b_ys, b_xs = np.where(building_mask)
    if len(b_ys) < 120:
        building_mask = np.zeros((work_h, work_w), dtype=bool)
        building_mask[int(work_h * 0.12) : int(work_h * 0.78), int(work_w * 0.10) : int(work_w * 0.90)] = True
        b_ys, b_xs = np.where(building_mask)

    facade_bbox = _clamp_bbox(
        float(b_xs.min()) / work_w,
        float(b_ys.min()) / work_h,
        float(b_xs.max() + 1) / work_w,
        float(b_ys.max() + 1) / work_h,
    )

    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    gray = 0.299 * r + 0.587 * g + 0.114 * b
    yy = np.broadcast_to(np.linspace(0.0, 1.0, work_h, dtype=np.float32)[:, None], (work_h, work_w))

    # Color-dominant clustering (light vertical weight prevents lower sloped roof shingles from mixing with bright walls)
    feats = np.stack(
        [
            r[building_mask] / 255.0,
            g[building_mask] / 255.0,
            b[building_mask] / 255.0,
            yy[building_mask] * 0.32,
        ],
        axis=1,
    )

    n_clusters = 5
    km = MiniBatchKMeans(n_clusters=n_clusters, random_state=42, n_init=3, batch_size=1536)
    labels_1d = km.fit_predict(feats)
    cluster_map = np.full((work_h, work_w), -1, dtype=np.int32)
    cluster_map[building_mask] = labels_1d

    roof_mask = np.zeros((work_h, work_w), dtype=bool)
    wall_mask = np.zeros((work_h, work_w), dtype=bool)
    facade_h = max(0.1, facade_bbox[3] - facade_bbox[1])

    cluster_stats = []
    for cid in range(n_clusters):
        cm = cluster_map == cid
        area = int(np.sum(cm))
        if area < 60:
            continue
        ys_c = yy[cm]
        mean_y = float(np.mean(ys_c))
        y10 = float(np.percentile(ys_c, 10))
        y85 = float(np.percentile(ys_c, 85))
        mean_lum = float(np.mean(gray[cm]))
        mean_r = float(np.mean(r[cm]))
        mean_b = float(np.mean(b[cm]))
        cluster_stats.append((cid, area, mean_y, y10, y85, mean_lum, mean_r, mean_b, cm))

    # Classify roof clusters (top roof + contiguous sloped side shingles/dormer eaves)
    for cid, area, mean_y, y10, y85, mean_lum, mean_r, mean_b, cm in cluster_stats:
        at_top = (y10 <= facade_bbox[1] + facade_h * 0.25) and (y85 <= facade_bbox[1] + facade_h * 0.62)
        is_terracotta = (mean_r - mean_b > 22.0) and at_top
        is_dark_roof = at_top and (mean_lum < 152.0)
        if is_terracotta or is_dark_roof:
            roof_mask |= cm

    # Also expand roof_mask into dark shingle pixels in the upper 55% of the facade (catches sloped gambrel/gable eaves & mid-roof bands)
    wall_lum_est = float(np.percentile(gray[building_mask], 65))
    shingle_cand = (
        building_mask
        & (yy <= facade_bbox[1] + facade_h * 0.58)
        & (gray < min(145.0, wall_lum_est - 45.0))
    )
    # Keep shingle regions connected to roof_mask or forming horizontal eave bands (>18% of facade width)
    lbl_sh, n_sh = label(binary_closing(shingle_cand | roof_mask, structure=np.ones((5, 5))))
    if n_sh > 0:
        roof_labels = set(np.unique(lbl_sh[roof_mask])) - {0}
        roof_mask = np.isin(lbl_sh, list(roof_labels))

    roof_mask = binary_opening(roof_mask, structure=np.ones((5, 5)))
    roof_mask = binary_closing(roof_mask, structure=np.ones((5, 5)))
    roof_mask = _keep_largest_components(roof_mask, min_ratio=0.25)

    # Wall clusters: bright/mid-tone clusters NOT belonging to roof or dark glass/shingles
    for cid, area, mean_y, y10, y85, mean_lum, mean_r, mean_b, cm in cluster_stats:
        if np.sum(cm & (~roof_mask)) > area * 0.45 and mean_lum >= 120.0:
            wall_mask |= (cm & (~roof_mask))

    if np.sum(wall_mask) < np.sum(building_mask) * 0.16:
        wall_mask = building_mask & (~roof_mask) & (gray >= 95.0)

    # Edge-preserving cleanup: keep wall_mask strictly outside roof_mask and smooth out jagged shingle edges
    wall_mask = wall_mask & (~binary_dilation(roof_mask, iterations=2))
    wall_mask = binary_opening(wall_mask, structure=np.ones((5, 5)))
    wall_mask = binary_closing(wall_mask, structure=np.ones((6, 6)))
    wall_mask = binary_fill_holes(wall_mask) & (~roof_mask)
    wall_mask = _keep_largest_components(wall_mask, min_ratio=0.25)

    clean_body = roof_mask | wall_mask
    cb = _mask_bbox(clean_body)
    if cb:
        facade_bbox = cb

    upper_wall, lower_wall = _split_upper_lower_walls(wall_mask)
    windows, door_bbox = _detect_windows_and_door(arr, building_mask, roof_mask, wall_mask)
    pillar_wall = lower_wall if np.sum(lower_wall) > 60 else wall_mask
    pillars = _detect_pillars(arr, pillar_wall, door_bbox, facade_bbox)

    regions: List[StructuralRegion] = []

    def add_mask_region(
        rid: str,
        label_txt: str,
        ctype: ComponentType,
        mask: np.ndarray,
        conf: float,
        depth: str,
    ) -> None:
        bbox = _mask_bbox(mask)
        if not bbox:
            return
        poly = _mask_to_polygon(mask, num_slices=32, rdp_eps=0.006)
        area_frac = round(float(np.sum(mask)) / float(work_w * work_h), 4)
        regions.append(
            StructuralRegion(
                id=rid,
                label=label_txt,
                component_type=ctype,
                bbox=list(bbox),
                polygon=poly if len(poly) >= 3 else _bbox_to_polygon(*bbox),
                confidence=conf,
                area_fraction=area_frac,
                depth_plane=depth,  # type: ignore[arg-type]
            )
        )

    def add_bbox_region(
        rid: str,
        label_txt: str,
        ctype: ComponentType,
        bbox: Tuple[float, float, float, float],
        conf: float,
        depth: str,
    ) -> None:
        cx1, cy1, cx2, cy2 = _clamp_bbox(*bbox)
        regions.append(
            StructuralRegion(
                id=rid,
                label=label_txt,
                component_type=ctype,
                bbox=[cx1, cy1, cx2, cy2],
                polygon=_bbox_to_polygon(cx1, cy1, cx2, cy2),
                confidence=conf,
                area_fraction=round((cx2 - cx1) * (cy2 - cy1), 4),
                depth_plane=depth,  # type: ignore[arg-type]
            )
        )

    if np.sum(roof_mask) > (work_w * work_h) * 0.02:
        # Keep top roof body above upper wall so U-shaped side dormers don't cross across upper wall polygons
        uw_bbox = _mask_bbox(upper_wall)
        top_roof_mask = roof_mask.copy()
        if uw_bbox:
            cut_row = min(work_h, int((uw_bbox[1] + 0.01) * work_h))
            if np.sum(top_roof_mask[:cut_row, :]) > (work_w * work_h) * 0.015:
                top_roof_mask[cut_row:, :] = False
        add_mask_region("reg_roof_edge", "Roof Shingles & Fascia", "roof_edges", top_roof_mask, 0.89, "foreground")

    if np.sum(upper_wall) > (work_w * work_h) * 0.025:
        add_mask_region("reg_main_wall_upper", "Main Exterior Wall (Upper)", "main_walls", upper_wall, 0.91, "midground")
    if np.sum(lower_wall) > (work_w * work_h) * 0.025:
        add_mask_region("reg_main_wall_lower", "Main Exterior Wall (Ground)", "main_walls", lower_wall, 0.92, "midground")

    for idx, (plabel, pbox) in enumerate(pillars, start=1):
        add_bbox_region(f"reg_pillar_{idx}", plabel, "pillars", pbox, 0.83, "foreground")

    if door_bbox:
        add_bbox_region("reg_gate_area", "Main Entrance Door / Porch", "gate_area", door_bbox, 0.87, "recessed")
        dx1, dy1, dx2, _ = door_bbox
        porch_x1 = max(facade_bbox[0], dx1 - 0.04)
        porch_x2 = min(facade_bbox[2], dx2 + 0.04)
        porch_y1 = max(facade_bbox[1], dy1 - 0.08)
        porch_y2 = max(porch_y1 + 0.03, dy1)
        add_bbox_region("reg_porch_band", "Porch Pediment & Fascia", "parapet_walls", (porch_x1, porch_y1, porch_x2, porch_y2), 0.79, "foreground")

    for idx, wbox in enumerate(windows, start=1):
        add_bbox_region(f"reg_window_{idx}", f"Window #{idx}", "windows", wbox, 0.90, "recessed")

    return regions


async def _try_gemini_segmentation(img: Image.Image) -> Optional[List[StructuralRegion]]:
    """Optional Gemini Vision semantic bounding-box detection when GEMINI_API_KEY is configured."""
    if not GEMINI_API_KEY:
        return None

    buf = BytesIO()
    img.save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    prompt = (
        "Identify exterior architectural components in this residential house photo. "
        "Return ONLY valid JSON array of objects with keys: "
        "label (string), component_type (one of: main_walls, windows, balconies, pillars, parapet_walls, gate_area, roof_edges), "
        "bbox ([x1, y1, x2, y2] normalized 0.0 to 1.0), confidence (0.5 to 0.99). "
        "Be tightly aligned to the actual walls, windows, roof, columns, and entrance door — do not include grass, trees, or sky."
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_VISION_MODEL}:generateContent?key={GEMINI_API_KEY}"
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
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }

    try:
        async with httpx.AsyncClient(timeout=18.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            items = json.loads(text)
            valid_types = {
                "main_walls",
                "windows",
                "balconies",
                "pillars",
                "parapet_walls",
                "gate_area",
                "roof_edges",
            }
            regions: List[StructuralRegion] = []
            for idx, item in enumerate(items, start=1):
                ctype = item.get("component_type")
                bbox = item.get("bbox", [])
                if ctype not in valid_types or len(bbox) != 4:
                    continue
                x1, y1, x2, y2 = _clamp_bbox(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
                regions.append(
                    StructuralRegion(
                        id=f"reg_ai_{idx}",
                        label=str(item.get("label", ctype.replace("_", " ").title())),
                        component_type=ctype,
                        bbox=[x1, y1, x2, y2],
                        polygon=_bbox_to_polygon(x1, y1, x2, y2),
                        confidence=float(min(0.99, max(0.5, item.get("confidence", 0.88)))),
                        area_fraction=round((x2 - x1) * (y2 - y1), 4),
                        depth_plane="foreground" if ctype in {"pillars", "balconies", "roof_edges"} else "midground",
                    )
                )
            return regions if len(regions) >= 3 else None
    except Exception:
        return None


async def identify_exterior_structures(img: Image.Image, prefer_ai: bool = True) -> Tuple[List[StructuralRegion], str]:
    """Identify exterior structural components; uses Gemini Vision if configured, else local CV."""
    if prefer_ai and GEMINI_API_KEY:
        ai_regions = await _try_gemini_segmentation(img)
        if ai_regions:
            return ai_regions, f"gemini_vision:{GEMINI_VISION_MODEL}"

    return _segment_with_cv(img), "local_cv_structural_analyzer_v3"
