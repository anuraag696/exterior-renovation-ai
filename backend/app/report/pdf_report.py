"""Contractor-ready downloadable PDF report generator using PyMuPDF (Requirement 5.8)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
import pymupdf

from ..catalog import CATALOG_BY_ID
from ..models import ProjectRecord


def _fmt_inr(amount: float) -> str:
    return f"INR {amount:,.0f}"


def generate_contractor_pdf(
    project: ProjectRecord,
    variant_id: str,
    original_img_path: Path,
    rendered_img_path: Path,
    output_pdf_path: Path,
) -> Path:
    """Create a structured 2-page PDF contractor discussion report."""
    variant = next((v for v in project.variants if v.id == variant_id), None)
    if variant is None and project.variants:
        variant = project.variants[0]

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)  # A4 portrait

    # Header banner
    page.draw_rect(pymupdf.Rect(0, 0, 595, 76), color=None, fill=(0.07, 0.13, 0.22))
    page.insert_text((32, 32), "EXTERIOR RENOVATION & COST ESTIMATION REPORT", fontsize=15, color=(1, 1, 1), fontname="helv")
    page.insert_text(
        (32, 52),
        f"Project: {project.name}   |   Design Variant: {variant.name if variant else 'Default'}   |   Generated: {datetime.now().strftime('%d %b %Y, %H:%M')}",
        fontsize=8.5,
        color=(0.78, 0.86, 0.96),
        fontname="helv",
    )

    # Side-by-side Before / After Visual Comparison
    y_cursor = 96
    page.insert_text((32, y_cursor), "1. Visual Renovation Comparison (Before vs. Redesigned)", fontsize=11.5, color=(0.08, 0.14, 0.24), fontname="helv")
    y_cursor += 10

    box_w = 258
    box_h = 175
    orig_rect = pymupdf.Rect(32, y_cursor + 14, 32 + box_w, y_cursor + 14 + box_h)
    new_rect = pymupdf.Rect(305, y_cursor + 14, 305 + box_w, y_cursor + 14 + box_h)

    page.insert_text((32, y_cursor + 10), "Original Exterior Photo", fontsize=8.5, color=(0.35, 0.4, 0.48))
    page.insert_text((305, y_cursor + 10), "Redesigned Exterior Visualization", fontsize=8.5, color=(0.08, 0.42, 0.35))

    if original_img_path.exists():
        page.insert_image(orig_rect, filename=str(original_img_path), keep_proportion=True)
    page.draw_rect(orig_rect, color=(0.82, 0.85, 0.9), width=0.8)

    if rendered_img_path.exists():
        page.insert_image(new_rect, filename=str(rendered_img_path), keep_proportion=True)
    elif original_img_path.exists():
        page.insert_image(new_rect, filename=str(original_img_path), keep_proportion=True)
    page.draw_rect(new_rect, color=(0.12, 0.55, 0.45), width=1.1)

    y_cursor += box_h + 32

    cost: Dict[str, Any] = (variant.cost_summary if variant and variant.cost_summary else {}) or {}
    line_items: List[Dict[str, Any]] = cost.get("line_items", [])
    cat_summary: List[Dict[str, Any]] = cost.get("category_summary", [])

    # KPI Summary Strip
    page.draw_rect(pymupdf.Rect(32, y_cursor, 563, y_cursor + 52), color=(0.85, 0.89, 0.94), fill=(0.96, 0.97, 0.99), width=0.8)
    kpis = [
        ("Estimated Grand Total", _fmt_inr(float(cost.get("grand_total", 0)))),
        ("Material Subtotal", _fmt_inr(float(cost.get("subtotal_material_cost", 0)))),
        ("Labor Subtotal", _fmt_inr(float(cost.get("subtotal_labor_cost", 0)))),
        ("Calibration Scale", f"{cost.get('calibration_scale_px_per_ft', 0)} px/ft"),
    ]
    for i, (k_label, k_val) in enumerate(kpis):
        kx = 44 + i * 132
        page.insert_text((kx, y_cursor + 19), k_label, fontsize=7.8, color=(0.38, 0.44, 0.52))
        page.insert_text((kx, y_cursor + 38), k_val, fontsize=11.0, color=(0.07, 0.13, 0.22))

    y_cursor += 70

    # Section 2: Selected Materials & Quantity Schedule
    page.insert_text((32, y_cursor), "2. Selected Materials, Surface Quantities & Itemized Cost", fontsize=11.5, color=(0.08, 0.14, 0.24))
    y_cursor += 12

    # Table header
    cols = [32, 145, 290, 355, 425, 495]
    headers = ["Building Section", "Selected Material", "Net Qty", "Order Qty", "Mat. Cost", "Total (INR)"]
    page.draw_rect(pymupdf.Rect(32, y_cursor, 563, y_cursor + 20), color=None, fill=(0.12, 0.19, 0.30))
    for cx, htxt in zip(cols, headers):
        page.insert_text((cx + 3, y_cursor + 13), htxt, fontsize=8, color=(1, 1, 1))
    y_cursor += 20

    for idx, item in enumerate(line_items):
        if y_cursor > 745:
            page = doc.new_page(width=595, height=842)
            y_cursor = 42

        bg = (0.98, 0.985, 0.995) if idx % 2 == 0 else (1, 1, 1)
        page.draw_rect(pymupdf.Rect(32, y_cursor, 563, y_cursor + 24), color=(0.9, 0.92, 0.95), fill=bg, width=0.4)

        sec_name = str(item.get("region_label", ""))[:22]
        mat_name = str(item.get("material_name", ""))[:28]
        unit = item.get("quantity_unit", "sq ft")
        net_val = item.get("linear_rft") if unit == "rft" else item.get("net_area_sqft")
        net_str = f"{net_val:.1f} {unit}"
        ord_str = f"{item.get('purchase_units', 0)} {str(item.get('purchase_unit_name', '')).split('(')[0].strip()[:10]}"
        mat_c = _fmt_inr(float(item.get("material_cost", 0)))
        tot_c = _fmt_inr(float(item.get("total_cost", 0)))

        row_vals = [sec_name, mat_name, net_str, ord_str, mat_c, tot_c]
        for cx, rtxt in zip(cols, row_vals):
            page.insert_text((cx + 3, y_cursor + 15), rtxt, fontsize=7.6, color=(0.15, 0.18, 0.24))
        y_cursor += 24

    y_cursor += 12
    if y_cursor > 650:
        page = doc.new_page(width=595, height=842)
        y_cursor = 42

    # Section 3: Category Summary & Cost Totals
    page.insert_text((32, y_cursor), "3. Cost Breakdown by Category", fontsize=11.5, color=(0.08, 0.14, 0.24))
    y_cursor += 12
    for cat in cat_summary:
        page.insert_text(
            (36, y_cursor + 10),
            f"- {cat.get('display_name')}: Material {_fmt_inr(float(cat.get('material_cost', 0)))} + Labor {_fmt_inr(float(cat.get('labor_cost', 0)))} = {_fmt_inr(float(cat.get('total_cost', 0)))} ({cat.get('share_pct', 0)}%)",
            fontsize=8.5,
            color=(0.18, 0.22, 0.28),
        )
        y_cursor += 15

    y_cursor += 6
    page.insert_text(
        (36, y_cursor + 10),
        f"Contingency ({cost.get('contingency_pct', 5)}%): {_fmt_inr(float(cost.get('contingency_amount', 0)))}   |   GRAND TOTAL: {_fmt_inr(float(cost.get('grand_total', 0)))}",
        fontsize=9.5,
        color=(0.07, 0.13, 0.22),
    )
    y_cursor += 26

    # Section 4: Material Care & Advisory Disclaimer
    if y_cursor > 710:
        page = doc.new_page(width=595, height=842)
        y_cursor = 42

    page.insert_text((32, y_cursor), "4. Material Suitability & Advisory Notes for Contractor Review", fontsize=11.0, color=(0.08, 0.14, 0.24))
    y_cursor += 14
    seen_mats = set()
    for item in line_items:
        mid = item.get("material_id")
        if mid in seen_mats or mid not in CATALOG_BY_ID:
            continue
        seen_mats.add(mid)
        mat = CATALOG_BY_ID[mid]
        if y_cursor > 765:
            page = doc.new_page(width=595, height=842)
            y_cursor = 42
        page.insert_text(
            (36, y_cursor),
            f"* {mat.name}: Durability {mat.durability_years} | Maintenance: {mat.maintenance_level} ({mat.maintenance_notes})",
            fontsize=7.6,
            color=(0.25, 0.28, 0.35),
        )
        y_cursor += 12

    y_cursor += 10
    page.draw_rect(pymupdf.Rect(32, y_cursor, 563, y_cursor + 44), color=(0.88, 0.80, 0.68), fill=(1.0, 0.98, 0.94), width=0.8)
    page.insert_text(
        (40, y_cursor + 15),
        f"Calibration Basis: {cost.get('calibration_method', 'Standard Architectural Reference')}",
        fontsize=7.6,
        color=(0.35, 0.25, 0.12),
    )
    page.insert_text(
        (40, y_cursor + 29),
        "Advisory Disclaimer: Quantities and costs are pre-construction planning estimates derived from single-view visual",
        fontsize=7.5,
        color=(0.42, 0.30, 0.16),
    )
    page.insert_text(
        (40, y_cursor + 39),
        "perspective estimation. Verify exact site measurements, scaffolding needs, and primer coats with your contractor.",
        fontsize=7.5,
        color=(0.42, 0.30, 0.16),
    )

    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_pdf_path))
    doc.close()
    return output_pdf_path
