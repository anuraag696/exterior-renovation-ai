"""Material quantity calculation and transparent cost breakdown engine (Requirements 5.6 & 5.7)."""

from __future__ import annotations

import math
from typing import Dict, List

from ..catalog import CATALOG_BY_ID
from ..models import (
    AreaOverride,
    CalibrationSettings,
    CategoryCostSummary,
    CostEstimationResult,
    CostLineItem,
    MaterialAssignment,
    RateOverride,
    StructuralRegion,
)
from .area import estimate_region_areas

CATEGORY_LABELS = {
    "paint": "Exterior Paints",
    "texture_finish": "Texture Coatings",
    "stone_cladding": "Natural Stone & Brick Cladding",
    "tiles": "Elevation Tiles",
    "panels": "WPC / HPL Facade Panels",
    "glass_railing": "Toughened Glass Railings",
    "metal_railing": "Architectural Metal Railings",
}


def calculate_cost_estimate(
    regions: List[StructuralRegion],
    assignments: List[MaterialAssignment],
    image_width: int,
    image_height: int,
    calibration: CalibrationSettings,
    rate_overrides: Dict[str, RateOverride] | None = None,
    area_overrides: Dict[str, AreaOverride] | None = None,
    contingency_pct: float = 5.0,
) -> CostEstimationResult:
    """Compute material quantities (with wastage & coverage) and itemized material + labor costs."""
    rate_overrides = rate_overrides or {}
    area_estimates, px_per_ft, calib_method = estimate_region_areas(
        regions, image_width, image_height, calibration, area_overrides
    )

    area_by_id = {e.region_id: e for e in area_estimates}
    region_by_id = {r.id: r for r in regions}

    line_items: List[CostLineItem] = []
    cat_totals: Dict[str, Dict[str, float]] = {}

    total_paint_sqft = 0.0
    total_clad_sqft = 0.0
    total_railing_rft = 0.0

    for assign in assignments:
        reg = region_by_id.get(assign.region_id)
        area_est = area_by_id.get(assign.region_id)
        mat = CATALOG_BY_ID.get(assign.material_id)
        if not reg or not area_est or not mat or not reg.included:
            continue

        # Allow per-material or per-region rate overrides
        ov = rate_overrides.get(mat.id) or rate_overrides.get(reg.id)
        mat_rate = ov.material_rate_per_sqft if (ov and ov.material_rate_per_sqft is not None) else mat.material_rate_per_sqft
        lab_rate = ov.labor_rate_per_sqft if (ov and ov.labor_rate_per_sqft is not None) else mat.labor_rate_per_sqft
        wastage_pct = ov.wastage_pct if (ov and ov.wastage_pct is not None) else mat.default_wastage_pct

        is_linear = mat.unit == "rft"
        base_qty = area_est.linear_rft if is_linear else area_est.net_area_sqft
        qty_unit = "rft" if is_linear else "sq ft"
        billable_qty = base_qty * (1.0 + wastage_pct / 100.0)

        # Purchasable units (liters for paint with coat multiplier, integer tile/panel count, etc.)
        if mat.category == "paint":
            effective_coverage_per_liter = mat.coverage_per_unit / max(1, mat.coats_or_layers)
            purchase_units = math.ceil((billable_qty / effective_coverage_per_liter) * 2.0) / 2.0  # 0.5L precision
            coverage_note = (
                f"{mat.coats_or_layers} coats @ {mat.coverage_per_unit:.0f} sq ft/L/coat "
                f"(~{effective_coverage_per_liter:.0f} sq ft/L net)"
            )
            total_paint_sqft += area_est.net_area_sqft
        elif mat.category in ("tiles", "panels"):
            purchase_units = float(math.ceil(billable_qty / mat.coverage_per_unit))
            coverage_note = f"{mat.coverage_per_unit:.1f} sq ft per unit ({int(purchase_units)} units incl. {wastage_pct:.0f}% wastage)"
            total_clad_sqft += area_est.net_area_sqft
        elif mat.category == "texture_finish":
            purchase_units = round(billable_qty / mat.coverage_per_unit, 1)
            coverage_note = f"~{mat.coverage_per_unit:.0f} sq ft per pack + {wastage_pct:.0f}% wastage"
            total_paint_sqft += area_est.net_area_sqft
        elif is_linear:
            purchase_units = round(billable_qty, 1)
            coverage_note = f"Linear span {area_est.linear_rft:.1f} rft + {wastage_pct:.0f}% cutting allowance"
            total_railing_rft += area_est.linear_rft
        else:
            purchase_units = round(billable_qty, 1)
            coverage_note = f"{area_est.net_area_sqft:.1f} sq ft net + {wastage_pct:.0f}% cutting/breakage wastage"
            total_clad_sqft += area_est.net_area_sqft

        mat_cost = round(billable_qty * mat_rate, 2)
        lab_cost = round(billable_qty * lab_rate, 2)
        total_cost = round(mat_cost + lab_cost, 2)

        line_items.append(
            CostLineItem(
                region_id=reg.id,
                region_label=reg.label,
                component_type=reg.component_type,
                material_id=mat.id,
                material_name=mat.name,
                category=mat.category,
                net_area_sqft=area_est.net_area_sqft,
                linear_rft=area_est.linear_rft,
                wastage_pct=round(wastage_pct, 1),
                billable_quantity=round(billable_qty, 1),
                quantity_unit=qty_unit,
                purchase_units=purchase_units,
                purchase_unit_name=mat.purchase_unit_name,
                coverage_note=coverage_note,
                material_rate=round(mat_rate, 2),
                labor_rate=round(lab_rate, 2),
                material_cost=mat_cost,
                labor_cost=lab_cost,
                total_cost=total_cost,
            )
        )

        bucket = cat_totals.setdefault(
            mat.category,
            {"area": 0.0, "material": 0.0, "labor": 0.0, "total": 0.0},
        )
        bucket["area"] += area_est.net_area_sqft
        bucket["material"] += mat_cost
        bucket["labor"] += lab_cost
        bucket["total"] += total_cost

    subtotal_mat = round(sum(i.material_cost for i in line_items), 2)
    subtotal_lab = round(sum(i.labor_cost for i in line_items), 2)
    base_total = subtotal_mat + subtotal_lab
    contingency_amount = round(base_total * (contingency_pct / 100.0), 2)
    grand_total = round(base_total + contingency_amount, 2)

    cat_summary: List[CategoryCostSummary] = []
    for cat_key, vals in cat_totals.items():
        share = (vals["total"] / base_total * 100.0) if base_total > 0 else 0.0
        cat_summary.append(
            CategoryCostSummary(
                category=cat_key,
                display_name=CATEGORY_LABELS.get(cat_key, cat_key.replace("_", " ").title()),
                total_area_sqft=round(vals["area"], 1),
                material_cost=round(vals["material"], 2),
                labor_cost=round(vals["labor"], 2),
                total_cost=round(vals["total"], 2),
                share_pct=round(share, 1),
            )
        )
    cat_summary.sort(key=lambda c: c.total_cost, reverse=True)

    return CostEstimationResult(
        calibration_scale_px_per_ft=px_per_ft,
        calibration_method=calib_method,
        total_paintable_wall_sqft=round(total_paint_sqft, 1),
        total_cladding_tile_sqft=round(total_clad_sqft, 1),
        total_railing_rft=round(total_railing_rft, 1),
        area_breakdown=area_estimates,
        line_items=line_items,
        category_summary=cat_summary,
        subtotal_material_cost=subtotal_mat,
        subtotal_labor_cost=subtotal_lab,
        contingency_pct=contingency_pct,
        contingency_amount=contingency_amount,
        grand_total=grand_total,
        currency="INR",
    )
