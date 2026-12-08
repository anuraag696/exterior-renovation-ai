"""Unit tests for surface area calibration, quantity calculation, and cost overrides (Requirements 5.5-5.7)."""

import unittest

from backend.app.estimation.cost import calculate_cost_estimate
from backend.app.models import (
    AreaOverride,
    CalibrationSettings,
    MaterialAssignment,
    NormalizedPoint,
    RateOverride,
    StructuralRegion,
)


def _rect_region(rid: str, label: str, ctype: str, x1: float, y1: float, x2: float, y2: float) -> StructuralRegion:
    return StructuralRegion(
        id=rid,
        label=label,
        component_type=ctype,  # type: ignore[arg-type]
        bbox=[x1, y1, x2, y2],
        polygon=[
            NormalizedPoint(x1, y1),
            NormalizedPoint(x2, y1),
            NormalizedPoint(x2, y2),
            NormalizedPoint(x1, y2),
        ],
        area_fraction=(x2 - x1) * (y2 - y1),
    )


class TestAreaAndCostEstimation(unittest.TestCase):
    def setUp(self):
        self.regions = [
            _rect_region("wall_1", "Main Wall", "main_walls", 0.1, 0.2, 0.9, 0.8),
            _rect_region("win_1", "Window 1", "windows", 0.2, 0.3, 0.3, 0.45),
            _rect_region("bal_1", "Balcony", "balconies", 0.35, 0.45, 0.65, 0.55),
            _rect_region("pil_1", "Pillar", "pillars", 0.1, 0.2, 0.16, 0.8),
        ]
        self.assignments = [
            MaterialAssignment(region_id="wall_1", material_id="paint_warm_ivory"),
            MaterialAssignment(region_id="bal_1", material_id="railing_toughened_glass"),
            MaterialAssignment(region_id="pil_1", material_id="stone_natural_slate"),
        ]

    def test_window_deduction_and_calibration(self):
        cal = CalibrationSettings(
            building_width_ft=40.0,
            perspective_factor=1.0,
            deduct_window_openings=True,
        )
        res = calculate_cost_estimate(self.regions, self.assignments, 1000, 680, cal)
        wall_area = next(a for a in res.area_breakdown if a.region_id == "wall_1")
        self.assertGreater(wall_area.deduction_sqft, 0.0)
        self.assertAlmostEqual(wall_area.net_area_sqft, wall_area.gross_area_sqft - wall_area.deduction_sqft, delta=0.2)
        self.assertGreater(res.grand_total, res.subtotal_material_cost + res.subtotal_labor_cost)

    def test_manual_area_and_rate_overrides(self):
        cal = CalibrationSettings(building_width_ft=40.0, perspective_factor=1.0)
        rate_ov = {"paint_warm_ivory": RateOverride(material_rate_per_sqft=30.0, labor_rate_per_sqft=20.0, wastage_pct=10.0)}
        area_ov = {"wall_1": AreaOverride(region_id="wall_1", manual_area_sqft=200.0)}

        res = calculate_cost_estimate(
            self.regions,
            [MaterialAssignment(region_id="wall_1", material_id="paint_warm_ivory")],
            1000,
            680,
            cal,
            rate_overrides=rate_ov,
            area_overrides=area_ov,
            contingency_pct=5.0,
        )
        self.assertEqual(len(res.line_items), 1)
        item = res.line_items[0]
        self.assertEqual(item.net_area_sqft, 200.0)
        self.assertEqual(item.billable_quantity, 220.0)  # 200 + 10% wastage
        self.assertEqual(item.material_cost, 220.0 * 30.0)
        self.assertEqual(item.labor_cost, 220.0 * 20.0)
        self.assertEqual(res.grand_total, round((6600.0 + 4400.0) * 1.05, 2))


if __name__ == "__main__":
    unittest.main()
