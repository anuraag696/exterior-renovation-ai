"""Dataclass models for structural segmentation, material catalog, estimation, and projects."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Literal, Optional


ComponentType = Literal[
    "main_walls",
    "windows",
    "balconies",
    "pillars",
    "parapet_walls",
    "gate_area",
    "roof_edges",
]

MaterialCategory = Literal[
    "paint",
    "texture_finish",
    "stone_cladding",
    "tiles",
    "panels",
    "glass_railing",
    "metal_railing",
]


@dataclass
class QualityCheckDetail:
    metric: str
    value: float
    threshold: str
    passed: bool
    message: str


@dataclass
class QualityValidationResult:
    usable: bool
    score: int
    width: int
    height: int
    checks: List[QualityCheckDetail] = field(default_factory=list)
    guidance: List[str] = field(default_factory=list)
    rejection_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QualityValidationResult":
        checks = [QualityCheckDetail(**c) for c in data.get("checks", [])]
        return cls(
            usable=bool(data["usable"]),
            score=int(data["score"]),
            width=int(data["width"]),
            height=int(data["height"]),
            checks=checks,
            guidance=list(data.get("guidance", [])),
            rejection_reason=data.get("rejection_reason"),
        )


@dataclass
class NormalizedPoint:
    x: float
    y: float


@dataclass
class StructuralRegion:
    id: str
    label: str
    component_type: ComponentType
    bbox: List[float]
    polygon: List[NormalizedPoint] = field(default_factory=list)
    confidence: float = 0.85
    area_fraction: float = 0.0
    depth_plane: Literal["foreground", "midground", "recessed"] = "midground"
    user_adjusted: bool = False
    included: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "StructuralRegion":
        pts = [NormalizedPoint(**p) for p in data.get("polygon", [])]
        bbox = [float(v) for v in data["bbox"]]
        if not pts and len(bbox) == 4:
            x1, y1, x2, y2 = bbox
            pts = [
                NormalizedPoint(x=x1, y=y1),
                NormalizedPoint(x=x2, y=y1),
                NormalizedPoint(x=x2, y=y2),
                NormalizedPoint(x=x1, y=y2),
            ]
        return cls(
            id=str(data["id"]),
            label=str(data["label"]),
            component_type=data["component_type"],
            bbox=bbox,
            polygon=pts,
            confidence=float(data.get("confidence", 0.85)),
            area_fraction=float(data.get("area_fraction", round((bbox[2] - bbox[0]) * (bbox[3] - bbox[1]), 4))),
            depth_plane=data.get("depth_plane", "midground"),
            user_adjusted=bool(data.get("user_adjusted", False)),
            included=bool(data.get("included", True)),
        )


@dataclass
class MaterialSpec:
    id: str
    name: str
    category: MaterialCategory
    description: str
    color_hex: str
    secondary_hex: str
    texture_pattern: str
    suitable_components: List[ComponentType]
    recommended_for: str
    durability_years: str
    maintenance_level: Literal["Low", "Medium", "High"]
    maintenance_notes: str
    weather_resistance: str
    unit: Literal["sq_ft", "rft", "pieces"]
    coverage_per_unit: float
    purchase_unit_name: str
    coats_or_layers: int
    default_wastage_pct: float
    material_rate_per_sqft: float
    labor_rate_per_sqft: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CalibrationSettings:
    reference_type: Literal["standard_door", "standard_window", "floor_height", "gate_standard", "custom"] = "standard_window"
    reference_pixel_height: Optional[float] = None
    reference_real_height_ft: float = 4.0
    building_width_ft: Optional[float] = None
    stories: int = 2
    perspective_factor: float = 1.08
    deduct_window_openings: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CalibrationSettings":
        return cls(
            reference_type=data.get("reference_type", "standard_window"),
            reference_pixel_height=data.get("reference_pixel_height"),
            reference_real_height_ft=float(data.get("reference_real_height_ft", 4.0)),
            building_width_ft=float(data["building_width_ft"]) if data.get("building_width_ft") else None,
            stories=int(data.get("stories", 2)),
            perspective_factor=float(data.get("perspective_factor", 1.08)),
            deduct_window_openings=bool(data.get("deduct_window_openings", True)),
        )


@dataclass
class MaterialAssignment:
    region_id: str
    material_id: str
    custom_color_hex: Optional[str] = None
    opacity_strength: float = 0.85

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MaterialAssignment":
        return cls(
            region_id=str(data["region_id"]),
            material_id=str(data["material_id"]),
            custom_color_hex=data.get("custom_color_hex"),
            opacity_strength=float(data.get("opacity_strength", 0.85)),
        )


@dataclass
class RateOverride:
    material_rate_per_sqft: Optional[float] = None
    labor_rate_per_sqft: Optional[float] = None
    wastage_pct: Optional[float] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RateOverride":
        return cls(
            material_rate_per_sqft=float(data["material_rate_per_sqft"]) if data.get("material_rate_per_sqft") is not None else None,
            labor_rate_per_sqft=float(data["labor_rate_per_sqft"]) if data.get("labor_rate_per_sqft") is not None else None,
            wastage_pct=float(data["wastage_pct"]) if data.get("wastage_pct") is not None else None,
        )


@dataclass
class AreaOverride:
    region_id: str
    manual_area_sqft: Optional[float] = None
    manual_length_rft: Optional[float] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AreaOverride":
        return cls(
            region_id=str(data["region_id"]),
            manual_area_sqft=float(data["manual_area_sqft"]) if data.get("manual_area_sqft") is not None else None,
            manual_length_rft=float(data["manual_length_rft"]) if data.get("manual_length_rft") is not None else None,
        )


@dataclass
class RegionAreaEstimate:
    region_id: str
    label: str
    component_type: ComponentType
    pixel_area_pct: float
    gross_area_sqft: float
    deduction_sqft: float
    net_area_sqft: float
    linear_rft: float
    estimation_method: str


@dataclass
class CostLineItem:
    region_id: str
    region_label: str
    component_type: ComponentType
    material_id: str
    material_name: str
    category: MaterialCategory
    net_area_sqft: float
    linear_rft: float
    wastage_pct: float
    billable_quantity: float
    quantity_unit: str
    purchase_units: float
    purchase_unit_name: str
    coverage_note: str
    material_rate: float
    labor_rate: float
    material_cost: float
    labor_cost: float
    total_cost: float


@dataclass
class CategoryCostSummary:
    category: str
    display_name: str
    total_area_sqft: float
    material_cost: float
    labor_cost: float
    total_cost: float
    share_pct: float


@dataclass
class CostEstimationResult:
    calibration_scale_px_per_ft: float
    calibration_method: str
    total_paintable_wall_sqft: float
    total_cladding_tile_sqft: float
    total_railing_rft: float
    area_breakdown: List[RegionAreaEstimate]
    line_items: List[CostLineItem]
    category_summary: List[CategoryCostSummary]
    subtotal_material_cost: float
    subtotal_labor_cost: float
    contingency_pct: float
    contingency_amount: float
    grand_total: float
    currency: str = "INR"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DesignVariant:
    id: str
    name: str
    created_at: str
    assignments: List[MaterialAssignment] = field(default_factory=list)
    rate_overrides: Dict[str, RateOverride] = field(default_factory=dict)
    area_overrides: Dict[str, AreaOverride] = field(default_factory=dict)
    rendered_image_url: Optional[str] = None
    render_mode: str = "procedural_lighting_preserving"
    cost_summary: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DesignVariant":
        assignments = [MaterialAssignment.from_dict(a) for a in data.get("assignments", [])]
        rate_overrides = {k: RateOverride.from_dict(v) for k, v in data.get("rate_overrides", {}).items()}
        area_overrides = {k: AreaOverride.from_dict(v) for k, v in data.get("area_overrides", {}).items()}
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            created_at=str(data["created_at"]),
            assignments=assignments,
            rate_overrides=rate_overrides,
            area_overrides=area_overrides,
            rendered_image_url=data.get("rendered_image_url"),
            render_mode=data.get("render_mode", "procedural_lighting_preserving"),
            cost_summary=data.get("cost_summary"),
        )


@dataclass
class ProjectRecord:
    id: str
    name: str
    created_at: str
    updated_at: str
    original_image_url: str
    image_width: int
    image_height: int
    quality: QualityValidationResult
    regions: List[StructuralRegion]
    calibration: CalibrationSettings = field(default_factory=CalibrationSettings)
    variants: List[DesignVariant] = field(default_factory=list)
    active_variant_id: Optional[str] = None
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectRecord":
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            created_at=str(data["created_at"]),
            updated_at=str(data["updated_at"]),
            original_image_url=str(data["original_image_url"]),
            image_width=int(data["image_width"]),
            image_height=int(data["image_height"]),
            quality=QualityValidationResult.from_dict(data["quality"]),
            regions=[StructuralRegion.from_dict(r) for r in data.get("regions", [])],
            calibration=CalibrationSettings.from_dict(data.get("calibration", {})),
            variants=[DesignVariant.from_dict(v) for v in data.get("variants", [])],
            active_variant_id=data.get("active_variant_id"),
            notes=str(data.get("notes", "")),
        )
