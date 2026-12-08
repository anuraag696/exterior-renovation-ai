"""Surface area estimation from mapped building regions using reference calibration & perspective correction (Requirement 5.5)."""

from __future__ import annotations

import statistics
from typing import Dict, List, Tuple

from ..models import AreaOverride, CalibrationSettings, RegionAreaEstimate, StructuralRegion


def _polygon_area_norm(region: StructuralRegion) -> float:
    """Shoelace formula on normalized polygon [0..1]^2; falls back to bbox area."""
    pts = region.polygon
    if not pts or len(pts) < 3:
        x1, y1, x2, y2 = region.bbox
        return max(0.0, (x2 - x1) * (y2 - y1))
    s = 0.0
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        s += pts[i].x * pts[j].y - pts[j].x * pts[i].y
    return abs(s) * 0.5


def _bbox_intersection_area(b1: List[float], b2: List[float]) -> float:
    ix1 = max(b1[0], b2[0])
    iy1 = max(b1[1], b2[1])
    ix2 = min(b1[2], b2[2])
    iy2 = min(b1[3], b2[3])
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    return (ix2 - ix1) * (iy2 - iy1)


def compute_calibration_scale(
    regions: List[StructuralRegion],
    image_width: int,
    image_height: int,
    calibration: CalibrationSettings,
) -> Tuple[float, str]:
    """Determine pixels-per-foot scale using optional user measurements or standard architectural references."""
    active_regions = [r for r in regions if r.included]
    if not active_regions:
        return max(10.0, image_height / 24.0), "Default heuristic (24 ft facade height)"

    # Priority 1: Explicit building facade width provided by user
    if calibration.building_width_ft and calibration.building_width_ft > 0:
        min_x = min(r.bbox[0] for r in active_regions)
        max_x = max(r.bbox[2] for r in active_regions)
        facade_px_w = max(40.0, (max_x - min_x) * image_width)
        px_per_ft = facade_px_w / calibration.building_width_ft
        return round(px_per_ft, 2), f"User building width ({calibration.building_width_ft:.1f} ft)"

    # Priority 2: Explicit pixel calibration line from UI
    if calibration.reference_pixel_height and calibration.reference_pixel_height > 8.0:
        px_per_ft = calibration.reference_pixel_height / calibration.reference_real_height_ft
        return round(px_per_ft, 2), f"Custom reference ({calibration.reference_real_height_ft:.1f} ft)"

    # Priority 3: Standard window height calibration
    if calibration.reference_type == "standard_window":
        win_heights = [(r.bbox[3] - r.bbox[1]) * image_height for r in active_regions if r.component_type == "windows"]
        if win_heights:
            med_h = statistics.median(win_heights)
            px_per_ft = max(6.0, med_h / calibration.reference_real_height_ft)
            return round(px_per_ft, 2), f"Standard window reference ({calibration.reference_real_height_ft:.1f} ft)"

    # Priority 4: Standard gate/door height calibration
    if calibration.reference_type in ("standard_door", "gate_standard"):
        gates = [(r.bbox[3] - r.bbox[1]) * image_height for r in active_regions if r.component_type == "gate_area"]
        if gates:
            px_per_ft = max(6.0, gates[0] / calibration.reference_real_height_ft)
            return round(px_per_ft, 2), f"Standard gate/door reference ({calibration.reference_real_height_ft:.1f} ft)"

    # Priority 5: Story-count floor height assumption (~10 ft per story)
    min_y = min(r.bbox[1] for r in active_regions)
    max_y = max(r.bbox[3] for r in active_regions)
    facade_px_h = max(60.0, (max_y - min_y) * image_height)
    assumed_height_ft = max(10.0, calibration.stories * 10.0)
    px_per_ft = facade_px_h / assumed_height_ft
    return round(px_per_ft, 2), f"Story-height assumption ({calibration.stories} stories = {assumed_height_ft:.0f} ft)"


def estimate_region_areas(
    regions: List[StructuralRegion],
    image_width: int,
    image_height: int,
    calibration: CalibrationSettings,
    area_overrides: Dict[str, AreaOverride] | None = None,
) -> Tuple[List[RegionAreaEstimate], float, str]:
    """Estimate gross/net surface areas (sq ft) and railing lengths (rft) for each structural component."""
    overrides = area_overrides or {}
    px_per_ft, calib_method = compute_calibration_scale(regions, image_width, image_height, calibration)
    sq_px_per_sqft = px_per_ft * px_per_ft
    total_img_px = float(image_width * image_height)

    windows = [r for r in regions if r.included and r.component_type == "windows"]
    estimates: List[RegionAreaEstimate] = []

    for reg in regions:
        if not reg.included:
            continue

        norm_area = _polygon_area_norm(reg)
        px_area = norm_area * total_img_px
        raw_sqft = (px_area / sq_px_per_sqft) * calibration.perspective_factor

        # Pillars expose adjacent return faces in 3D (~1.4x projected frontal face)
        if reg.component_type == "pillars":
            raw_sqft *= 1.40

        deduction_sqft = 0.0
        if calibration.deduct_window_openings and reg.component_type in ("main_walls", "parapet_walls"):
            overlap_norm = sum(_bbox_intersection_area(reg.bbox, w.bbox) for w in windows)
            deduction_sqft = ((overlap_norm * total_img_px) / sq_px_per_sqft) * calibration.perspective_factor
            # Avoid deducting more than 65% of a wall region
            deduction_sqft = min(deduction_sqft, raw_sqft * 0.65)

        net_sqft = max(1.0, raw_sqft - deduction_sqft)
        width_px = (reg.bbox[2] - reg.bbox[0]) * image_width
        linear_rft = max(1.0, (width_px / px_per_ft) * calibration.perspective_factor)
        method = f"CV geometry + {calib_method}"

        ov = overrides.get(reg.id)
        if ov:
            if ov.manual_area_sqft is not None:
                net_sqft = max(0.0, ov.manual_area_sqft)
                raw_sqft = net_sqft
                deduction_sqft = 0.0
                method = "User manual area input"
            if ov.manual_length_rft is not None:
                linear_rft = max(0.0, ov.manual_length_rft)
                method = "User manual length input"

        estimates.append(
            RegionAreaEstimate(
                region_id=reg.id,
                label=reg.label,
                component_type=reg.component_type,
                pixel_area_pct=round(norm_area * 100.0, 2),
                gross_area_sqft=round(raw_sqft, 1),
                deduction_sqft=round(deduction_sqft, 1),
                net_area_sqft=round(net_sqft, 1),
                linear_rft=round(linear_rft, 1),
                estimation_method=method,
            )
        )

    return estimates, px_per_ft, calib_method
