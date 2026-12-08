"""Tornado async web server & REST API for the AI-Based Exterior House Renovation & Cost Estimation System."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional
import uuid

from PIL import Image
import tornado.ioloop
import tornado.web

from .catalog import CATALOG_BY_ID, MATERIAL_CATALOG
from .config import (
    BASE_DIR,
    GEMINI_API_KEY,
    REFERENCE_OBJECT_DEFAULTS_FT,
    RENDERS_DIR,
    SAMPLES_DIR,
    UPLOADS_DIR,
)
from .cv.quality import load_and_normalize_image, validate_image_quality
from .cv.renderer import render_renovation
from .cv.samples import SAMPLE_HOUSES, ensure_sample_houses
from .cv.segmenter import identify_exterior_structures
from .estimation.cost import calculate_cost_estimate
from .models import (
    AreaOverride,
    CalibrationSettings,
    DesignVariant,
    MaterialAssignment,
    ProjectRecord,
    RateOverride,
    StructuralRegion,
)
from .report.pdf_report import generate_contractor_pdf
from .storage.projects import delete_project, list_projects, load_project, save_project

ROOT_DIR = BASE_DIR.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
DOCS_DIR = ROOT_DIR / "docs"


class BaseAPIHandler(tornado.web.RequestHandler):
    def set_default_headers(self) -> None:
        self.set_header("Access-Control-Allow-Origin", "*")
        self.set_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.set_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def options(self, *args: Any, **kwargs: Any) -> None:
        self.set_status(204)
        self.finish()

    def write_json(self, data: Any, status: int = 200) -> None:
        self.set_status(status)
        self.set_header("Content-Type", "application/json; charset=utf-8")
        self.finish(json.dumps(data))

    def read_json_body(self) -> Dict[str, Any]:
        if not self.request.body:
            return {}
        return json.loads(self.request.body.decode("utf-8"))


class HealthHandler(BaseAPIHandler):
    def get(self) -> None:
        self.write_json(
            {
                "status": "ok",
                "gemini_configured": bool(GEMINI_API_KEY),
                "catalog_count": len(MATERIAL_CATALOG),
                "samples_count": len(SAMPLE_HOUSES),
            }
        )


class CatalogHandler(BaseAPIHandler):
    def get(self) -> None:
        self.write_json(
            {
                "materials": [m.to_dict() for m in MATERIAL_CATALOG],
                "reference_defaults": REFERENCE_OBJECT_DEFAULTS_FT,
            }
        )


class SamplesHandler(BaseAPIHandler):
    def get(self) -> None:
        samples = ensure_sample_houses()
        payload = [
            {
                "id": s["id"],
                "title": s["title"],
                "subtitle": s["subtitle"],
                "url": f"/media/samples/{s['filename']}",
            }
            for s in samples
        ]
        self.write_json({"samples": payload})


def _build_default_assignments(regions: List[StructuralRegion]) -> List[MaterialAssignment]:
    """Create a tasteful architectural starter palette across main facade walls (never sticks random gates/bars)."""
    assignments: List[MaterialAssignment] = []
    for r in regions:
        if r.component_type == "main_walls":
            if "ground" in r.label.lower() or "lower" in r.label.lower():
                assignments.append(MaterialAssignment(region_id=r.id, material_id="tile_travertine_porcelain"))
            else:
                assignments.append(MaterialAssignment(region_id=r.id, material_id="paint_sage_olive"))
        elif r.component_type == "balconies":
            assignments.append(MaterialAssignment(region_id=r.id, material_id="railing_toughened_glass"))
    return assignments


class ProjectsListHandler(BaseAPIHandler):
    def get(self) -> None:
        projects = list_projects()
        summaries = []
        for p in projects:
            active_var = next((v for v in p.variants if v.id == p.active_variant_id), p.variants[0] if p.variants else None)
            summaries.append(
                {
                    "id": p.id,
                    "name": p.name,
                    "created_at": p.created_at,
                    "updated_at": p.updated_at,
                    "original_image_url": p.original_image_url,
                    "active_rendered_url": active_var.rendered_image_url if active_var else None,
                    "grand_total": active_var.cost_summary.get("grand_total") if (active_var and active_var.cost_summary) else 0,
                    "variants_count": len(p.variants),
                    "regions_count": len(p.regions),
                }
            )
        self.write_json({"projects": summaries})


class ProjectUploadHandler(BaseAPIHandler):
    async def post(self) -> None:
        content_type = self.request.headers.get("Content-Type", "")
        project_name = "My Exterior Renovation"
        raw_bytes: Optional[bytes] = None
        prefer_ai = True

        if "multipart/form-data" in content_type:
            files = self.request.files.get("image")
            if not files:
                self.write_json({"error": "No image file provided."}, status=400)
                return
            raw_bytes = files[0]["body"]
            project_name = self.get_argument("name", default=Path(files[0]["filename"]).stem or "Exterior Project")
            prefer_ai = self.get_argument("prefer_ai", default="true").lower() == "true"
        else:
            body = self.read_json_body()
            sample_id = body.get("sample_id")
            if sample_id:
                ensure_sample_houses()
                sample = next((s for s in SAMPLE_HOUSES if s["id"] == sample_id), None)
                if not sample:
                    self.write_json({"error": "Unknown sample_id."}, status=404)
                    return
                raw_bytes = (SAMPLES_DIR / sample["filename"]).read_bytes()
                project_name = body.get("name") or sample["title"]
                prefer_ai = bool(body.get("prefer_ai", False))
            else:
                self.write_json({"error": "Upload an image file or provide sample_id."}, status=400)
                return

        try:
            img, width, height = load_and_normalize_image(raw_bytes)
        except Exception as exc:
            self.write_json(
                {
                    "error": "Unsupported or corrupted image file.",
                    "detail": str(exc),
                    "guidance": ["Please upload a valid JPG, PNG, or WEBP photograph of your house exterior."],
                },
                status=400,
            )
            return

        quality = validate_image_quality(img)
        if not quality.usable:
            self.write_json(
                {
                    "error": quality.rejection_reason or "Image quality is too low.",
                    "quality": quality.to_dict(),
                },
                status=422,
            )
            return

        project_id = f"proj_{uuid.uuid4().hex[:10]}"
        orig_filename = f"{project_id}_original.jpg"
        orig_path = UPLOADS_DIR / orig_filename
        img.save(orig_path, format="JPEG", quality=92)

        regions, seg_engine = await identify_exterior_structures(img, prefer_ai=prefer_ai)
        calibration = CalibrationSettings()

        # Build initial suggested design variant so user sees immediate capability
        starter_assignments = _build_default_assignments(regions)
        variant_id = f"var_{uuid.uuid4().hex[:8]}"
        rendered_img, render_mode = await render_renovation(img, regions, starter_assignments, use_ai_render=False)
        render_filename = f"{project_id}_{variant_id}.jpg"
        rendered_img.save(RENDERS_DIR / render_filename, format="JPEG", quality=92)

        cost_res = calculate_cost_estimate(regions, starter_assignments, width, height, calibration)
        now = datetime.now(timezone.utc).isoformat()

        starter_variant = DesignVariant(
            id=variant_id,
            name="Concept A — Contemporary Slate & Ivory",
            created_at=now,
            assignments=starter_assignments,
            rendered_image_url=f"/media/renders/{render_filename}",
            render_mode=render_mode,
            cost_summary=cost_res.to_dict(),
        )

        project = ProjectRecord(
            id=project_id,
            name=project_name,
            created_at=now,
            updated_at=now,
            original_image_url=f"/media/uploads/{orig_filename}",
            image_width=width,
            image_height=height,
            quality=quality,
            regions=regions,
            calibration=calibration,
            variants=[starter_variant],
            active_variant_id=variant_id,
            notes=f"Segmentation engine: {seg_engine}",
        )
        save_project(project)
        self.write_json({"project": project.to_dict(), "segmentation_engine": seg_engine}, status=201)


class ProjectDetailHandler(BaseAPIHandler):
    def get(self, project_id: str) -> None:
        proj = load_project(project_id)
        if not proj:
            self.write_json({"error": "Project not found."}, status=404)
            return
        self.write_json({"project": proj.to_dict()})

    def delete(self, project_id: str) -> None:
        ok = delete_project(project_id)
        if not ok:
            self.write_json({"error": "Project not found."}, status=404)
            return
        self.write_json({"deleted": True, "id": project_id})


class ProjectRegionsHandler(BaseAPIHandler):
    def put(self, project_id: str) -> None:
        proj = load_project(project_id)
        if not proj:
            self.write_json({"error": "Project not found."}, status=404)
            return

        body = self.read_json_body()
        raw_regions = body.get("regions", [])
        if not raw_regions:
            self.write_json({"error": "Regions list cannot be empty."}, status=400)
            return

        proj.regions = [StructuralRegion.from_dict(r) for r in raw_regions]

        # Recalculate cost summary on all variants so area changes stay synced
        for var in proj.variants:
            cost_res = calculate_cost_estimate(
                proj.regions,
                var.assignments,
                proj.image_width,
                proj.image_height,
                proj.calibration,
                var.rate_overrides,
                var.area_overrides,
            )
            var.cost_summary = cost_res.to_dict()

        save_project(proj)
        self.write_json({"project": proj.to_dict()})


class ProjectCalibrationHandler(BaseAPIHandler):
    def put(self, project_id: str) -> None:
        proj = load_project(project_id)
        if not proj:
            self.write_json({"error": "Project not found."}, status=404)
            return

        body = self.read_json_body()
        proj.calibration = CalibrationSettings.from_dict(body.get("calibration", body))

        for var in proj.variants:
            cost_res = calculate_cost_estimate(
                proj.regions,
                var.assignments,
                proj.image_width,
                proj.image_height,
                proj.calibration,
                var.rate_overrides,
                var.area_overrides,
            )
            var.cost_summary = cost_res.to_dict()

        save_project(proj)
        self.write_json({"project": proj.to_dict()})


class VariantRenderHandler(BaseAPIHandler):
    async def post(self, project_id: str) -> None:
        proj = load_project(project_id)
        if not proj:
            self.write_json({"error": "Project not found."}, status=404)
            return

        body = self.read_json_body()
        variant_id = body.get("variant_id")
        variant_name = body.get("name", "Custom Concept")
        assignments = [MaterialAssignment.from_dict(a) for a in body.get("assignments", [])]
        rate_overrides = {k: RateOverride.from_dict(v) for k, v in body.get("rate_overrides", {}).items()}
        area_overrides = {k: AreaOverride.from_dict(v) for k, v in body.get("area_overrides", {}).items()}
        use_ai_render = bool(body.get("use_ai_render", False))
        create_new = bool(body.get("create_new", False))

        orig_filename = Path(proj.original_image_url).name
        orig_path = UPLOADS_DIR / orig_filename
        if not orig_path.exists():
            self.write_json({"error": "Original image asset missing."}, status=500)
            return

        orig_img = Image.open(orig_path).convert("RGB")
        rendered_img, render_mode = await render_renovation(
            orig_img, proj.regions, assignments, use_ai_render=use_ai_render
        )

        if create_new or not variant_id:
            variant_id = f"var_{uuid.uuid4().hex[:8]}"

        stamp = int(time.time() * 1000) % 1000000
        render_filename = f"{proj.id}_{variant_id}_{stamp}.jpg"
        rendered_img.save(RENDERS_DIR / render_filename, format="JPEG", quality=92)
        render_url = f"/media/renders/{render_filename}"

        cost_res = calculate_cost_estimate(
            proj.regions,
            assignments,
            proj.image_width,
            proj.image_height,
            proj.calibration,
            rate_overrides,
            area_overrides,
        )

        existing = next((v for v in proj.variants if v.id == variant_id), None)
        if existing and not create_new:
            existing.name = variant_name
            existing.assignments = assignments
            existing.rate_overrides = rate_overrides
            existing.area_overrides = area_overrides
            existing.rendered_image_url = render_url
            existing.render_mode = render_mode
            existing.cost_summary = cost_res.to_dict()
        else:
            new_var = DesignVariant(
                id=variant_id,
                name=variant_name,
                created_at=datetime.now(timezone.utc).isoformat(),
                assignments=assignments,
                rate_overrides=rate_overrides,
                area_overrides=area_overrides,
                rendered_image_url=render_url,
                render_mode=render_mode,
                cost_summary=cost_res.to_dict(),
            )
            proj.variants.append(new_var)

        proj.active_variant_id = variant_id
        save_project(proj)
        self.write_json({"project": proj.to_dict(), "active_variant_id": variant_id})


class VariantEstimateHandler(BaseAPIHandler):
    def post(self, project_id: str) -> None:
        proj = load_project(project_id)
        if not proj:
            self.write_json({"error": "Project not found."}, status=404)
            return

        body = self.read_json_body()
        variant_id = body.get("variant_id") or proj.active_variant_id
        variant = next((v for v in proj.variants if v.id == variant_id), None)
        if not variant:
            self.write_json({"error": "Design variant not found."}, status=404)
            return

        if "assignments" in body:
            variant.assignments = [MaterialAssignment.from_dict(a) for a in body["assignments"]]
        if "rate_overrides" in body:
            variant.rate_overrides = {k: RateOverride.from_dict(v) for k, v in body["rate_overrides"].items()}
        if "area_overrides" in body:
            variant.area_overrides = {k: AreaOverride.from_dict(v) for k, v in body["area_overrides"].items()}
        if "calibration" in body:
            proj.calibration = CalibrationSettings.from_dict(body["calibration"])
        if "contingency_pct" in body:
            contingency_pct = float(body["contingency_pct"])
        else:
            contingency_pct = 5.0

        cost_res = calculate_cost_estimate(
            proj.regions,
            variant.assignments,
            proj.image_width,
            proj.image_height,
            proj.calibration,
            variant.rate_overrides,
            variant.area_overrides,
            contingency_pct=contingency_pct,
        )
        variant.cost_summary = cost_res.to_dict()
        save_project(proj)
        self.write_json({"project": proj.to_dict(), "cost_summary": variant.cost_summary})


class ActiveVariantHandler(BaseAPIHandler):
    def put(self, project_id: str) -> None:
        proj = load_project(project_id)
        if not proj:
            self.write_json({"error": "Project not found."}, status=404)
            return
        body = self.read_json_body()
        vid = body.get("variant_id")
        if not any(v.id == vid for v in proj.variants):
            self.write_json({"error": "Variant not found."}, status=404)
            return
        proj.active_variant_id = vid
        save_project(proj)
        self.write_json({"project": proj.to_dict()})


class ProjectReportPDFHandler(BaseAPIHandler):
    def get(self, project_id: str, variant_id: str) -> None:
        proj = load_project(project_id)
        if not proj:
            self.write_json({"error": "Project not found."}, status=404)
            return
        variant = next((v for v in proj.variants if v.id == variant_id), None)
        if not variant:
            self.write_json({"error": "Variant not found."}, status=404)
            return

        orig_path = UPLOADS_DIR / Path(proj.original_image_url).name
        rend_path = RENDERS_DIR / Path(variant.rendered_image_url).name if variant.rendered_image_url else orig_path
        pdf_path = RENDERS_DIR / f"{proj.id}_{variant.id}_report.pdf"

        generate_contractor_pdf(proj, variant.id, orig_path, rend_path, pdf_path)
        pdf_bytes = pdf_path.read_bytes()

        safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in proj.name)
        self.set_header("Content-Type", "application/pdf")
        self.set_header("Content-Disposition", f'attachment; filename="{safe_name}_Renovation_Report.pdf"')
        self.finish(pdf_bytes)


class DocsHandler(BaseAPIHandler):
    def get(self, doc_name: str) -> None:
        allowed = {
            "architecture": "SYSTEM_ARCHITECTURE.md",
            "workflow": "USER_WORKFLOW.md",
            "estimation": "ESTIMATION_AND_LIMITATIONS.md",
        }
        fname = allowed.get(doc_name)
        if not fname:
            self.write_json({"error": "Unknown document."}, status=404)
            return
        fpath = DOCS_DIR / fname
        if not fpath.exists():
            self.write_json({"error": "Document not generated yet."}, status=404)
            return
        self.write_json({"name": fname, "markdown": fpath.read_text(encoding="utf-8")})


class SPAIndexHandler(tornado.web.RequestHandler):
    def get(self) -> None:
        index_path = FRONTEND_DIR / "index.html"
        if not index_path.exists():
            self.set_status(404)
            self.finish("Frontend not found.")
            return
        self.set_header("Content-Type", "text/html; charset=utf-8")
        self.finish(index_path.read_text(encoding="utf-8"))


def make_app() -> tornado.web.Application:
    ensure_sample_houses()
    return tornado.web.Application(
        [
            (r"/api/health", HealthHandler),
            (r"/api/catalog", CatalogHandler),
            (r"/api/samples", SamplesHandler),
            (r"/api/projects", ProjectsListHandler),
            (r"/api/projects/upload", ProjectUploadHandler),
            (r"/api/projects/([^/]+)", ProjectDetailHandler),
            (r"/api/projects/([^/]+)/regions", ProjectRegionsHandler),
            (r"/api/projects/([^/]+)/calibration", ProjectCalibrationHandler),
            (r"/api/projects/([^/]+)/variants/render", VariantRenderHandler),
            (r"/api/projects/([^/]+)/variants/estimate", VariantEstimateHandler),
            (r"/api/projects/([^/]+)/active-variant", ActiveVariantHandler),
            (r"/api/projects/([^/]+)/variants/([^/]+)/report\.pdf", ProjectReportPDFHandler),
            (r"/api/docs/([^/]+)", DocsHandler),
            (r"/media/uploads/(.*)", tornado.web.StaticFileHandler, {"path": str(UPLOADS_DIR)}),
            (r"/media/renders/(.*)", tornado.web.StaticFileHandler, {"path": str(RENDERS_DIR)}),
            (r"/media/samples/(.*)", tornado.web.StaticFileHandler, {"path": str(SAMPLES_DIR)}),
            (r"/assets/(.*)", tornado.web.StaticFileHandler, {"path": str(FRONTEND_DIR)}),
            (r"/", SPAIndexHandler),
        ],
        debug=False,
    )


def main() -> None:
    port = int(os.getenv("PORT", "8085"))
    app = make_app()
    app.listen(port)
    print(f"Exterior Renovation AI Server running at http://localhost:{port}")
    tornado.ioloop.IOLoop.current().start()


if __name__ == "__main__":
    main()
