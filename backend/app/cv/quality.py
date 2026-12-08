"""Image quality validation for uploaded building exterior photos (Requirement 5.1)."""

from __future__ import annotations

from io import BytesIO
from typing import List, Tuple
import numpy as np
from PIL import Image, ImageOps
from scipy.ndimage import laplace

from ..config import (
    MAX_BRIGHTNESS,
    MIN_BRIGHTNESS,
    MIN_CONTRAST_STD,
    MIN_IMAGE_HEIGHT,
    MIN_IMAGE_WIDTH,
    MIN_SHARPNESS_LAPLACIAN_VAR,
)
from ..models import QualityCheckDetail, QualityValidationResult


def load_and_normalize_image(raw_bytes: bytes) -> Tuple[Image.Image, int, int]:
    """Open image bytes, apply EXIF orientation, convert to RGB, and cap oversized dimensions."""
    img = Image.open(BytesIO(raw_bytes))
    img = ImageOps.exif_transpose(img).convert("RGB")
    orig_w, orig_h = img.size

    # Cap max working resolution for fast responsive rendering while preserving aspect ratio
    max_dim = 1600
    if max(orig_w, orig_h) > max_dim:
        scale = max_dim / float(max(orig_w, orig_h))
        new_size = (int(round(orig_w * scale)), int(round(orig_h * scale)))
        img = img.resize(new_size, Image.Resampling.LANCZOS)

    return img, img.width, img.height


def validate_image_quality(img: Image.Image) -> QualityValidationResult:
    """Evaluate resolution, sharpness, exposure, and contrast; reject unusable inputs with guidance."""
    width, height = img.size
    arr = np.asarray(img, dtype=np.float32)
    # Luminance (Rec. 601)
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    # Downsample slightly for standardized sharpness metric across differing resolutions
    if max(width, height) > 960:
        factor = 960.0 / max(width, height)
        small = img.resize((int(width * factor), int(height * factor)), Image.Resampling.BILINEAR)
        s_arr = np.asarray(small, dtype=np.float32)
        gray_sharp = 0.299 * s_arr[:, :, 0] + 0.587 * s_arr[:, :, 1] + 0.114 * s_arr[:, :, 2]
    else:
        gray_sharp = gray

    lap_var = float(np.var(laplace(gray_sharp)))
    mean_brightness = float(np.mean(gray))
    contrast_std = float(np.std(gray))

    checks: List[QualityCheckDetail] = []
    guidance: List[str] = []

    res_ok = width >= MIN_IMAGE_WIDTH and height >= MIN_IMAGE_HEIGHT
    checks.append(
        QualityCheckDetail(
            metric="Resolution",
            value=float(min(width, height)),
            threshold=f">= {MIN_IMAGE_WIDTH}x{MIN_IMAGE_HEIGHT} px",
            passed=res_ok,
            message=f"Image size is {width}x{height} px"
            if res_ok
            else f"Image resolution ({width}x{height}) is too small for facade mapping.",
        )
    )
    if not res_ok:
        guidance.append(
            f"Upload a clearer exterior photo at least {MIN_IMAGE_WIDTH}x{MIN_IMAGE_HEIGHT} pixels (avoid tiny thumbnails)."
        )

    sharp_ok = lap_var >= MIN_SHARPNESS_LAPLACIAN_VAR
    checks.append(
        QualityCheckDetail(
            metric="Sharpness (Laplacian Var)",
            value=round(lap_var, 1),
            threshold=f">= {MIN_SHARPNESS_LAPLACIAN_VAR:.0f}",
            passed=sharp_ok,
            message="Edges and architectural details are crisp."
            if sharp_ok
            else "Image appears overly blurry or out of focus.",
        )
    )
    if not sharp_ok:
        guidance.append("Retake the photo in daylight while holding the camera steady so wall edges and windows are sharp.")

    bright_ok = MIN_BRIGHTNESS <= mean_brightness <= MAX_BRIGHTNESS
    checks.append(
        QualityCheckDetail(
            metric="Exposure / Brightness",
            value=round(mean_brightness, 1),
            threshold=f"{MIN_BRIGHTNESS:.0f} - {MAX_BRIGHTNESS:.0f}",
            passed=bright_ok,
            message="Lighting and exposure are balanced."
            if bright_ok
            else ("Photo is too dark (night/underexposed)." if mean_brightness < MIN_BRIGHTNESS else "Photo is heavily overexposed/washed out."),
        )
    )
    if not bright_ok:
        if mean_brightness < MIN_BRIGHTNESS:
            guidance.append("Capture the house exterior during daytime with natural ambient light.")
        else:
            guidance.append("Avoid direct harsh lens flare; step back slightly so wall surfaces aren't washed out.")

    contrast_ok = contrast_std >= MIN_CONTRAST_STD
    checks.append(
        QualityCheckDetail(
            metric="Dynamic Contrast",
            value=round(contrast_std, 1),
            threshold=f">= {MIN_CONTRAST_STD:.0f}",
            passed=contrast_ok,
            message="Good tonal separation between facade components."
            if contrast_ok
            else "Very low contrast — facade regions cannot be reliably distinguished.",
        )
    )
    if not contrast_ok:
        guidance.append("Ensure the full front facade is clearly visible without fog, heavy shadow, or obstruction.")

    # Compute normalized quality score 0..100
    res_score = min(1.0, (width * height) / (1000.0 * 700.0)) * 25.0
    sharp_score = min(1.0, lap_var / 180.0) * 35.0
    bright_dist = abs(mean_brightness - 130.0) / 110.0
    bright_score = max(0.0, 1.0 - bright_dist) * 20.0
    contrast_score = min(1.0, contrast_std / 55.0) * 20.0
    score = int(round(max(5.0, min(100.0, res_score + sharp_score + bright_score + contrast_score))))

    usable = res_ok and sharp_ok and bright_ok and contrast_ok
    rejection_reason = None
    if not usable:
        failed_names = [c.metric for c in checks if not c.passed]
        rejection_reason = f"Image rejected due to insufficient {', '.join(failed_names)}."
        guidance.append("Stand 20-40 ft across from the house so the full facade, roof edge, and ground line fit in frame.")

    return QualityValidationResult(
        usable=usable,
        score=score,
        width=width,
        height=height,
        checks=checks,
        guidance=guidance,
        rejection_reason=rejection_reason,
    )
