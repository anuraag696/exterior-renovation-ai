"""End-to-end API integration tests using Tornado AsyncHTTPTestCase."""

from io import BytesIO
import json
from PIL import Image
from tornado.testing import AsyncHTTPTestCase

from backend.app.main import make_app


class TestExteriorRenovationAPI(AsyncHTTPTestCase):
    def get_app(self):
        return make_app()

    def test_health_catalog_samples_and_docs(self):
        r1 = self.fetch("/api/health")
        self.assertEqual(r1.code, 200)
        self.assertEqual(json.loads(r1.body)["status"], "ok")

        r2 = self.fetch("/api/catalog")
        self.assertEqual(r2.code, 200)
        self.assertGreaterEqual(len(json.loads(r2.body)["materials"]), 10)

        r3 = self.fetch("/api/samples")
        self.assertEqual(r3.code, 200)
        self.assertEqual(len(json.loads(r3.body)["samples"]), 3)

        r4 = self.fetch("/api/docs/architecture")
        self.assertEqual(r4.code, 200)
        self.assertIn("System Architecture", json.loads(r4.body)["markdown"])

    def test_full_project_lifecycle_and_pdf_report(self):
        # 1. Create project from sample house
        up_resp = self.fetch(
            "/api/projects/upload",
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps({"sample_id": "sample_modern_duplex", "name": "Test Integration House"}),
        )
        self.assertEqual(up_resp.code, 201)
        payload = json.loads(up_resp.body)
        project = payload["project"]
        pid = project["id"]
        self.assertGreaterEqual(len(project["regions"]), 7)
        self.assertEqual(len(project["variants"]), 1)

        try:
            # 2. Update calibration
            cal_resp = self.fetch(
                f"/api/projects/{pid}/calibration",
                method="PUT",
                headers={"Content-Type": "application/json"},
                body=json.dumps({"calibration": {"building_width_ft": 38.0, "stories": 2, "perspective_factor": 1.1}}),
            )
            self.assertEqual(cal_resp.code, 200)
            cal_proj = json.loads(cal_resp.body)["project"]
            self.assertGreater(cal_proj["variants"][0]["cost_summary"]["grand_total"], 0)

            # 3. Render a new variant with custom stone & fluted wood panels
            render_resp = self.fetch(
                f"/api/projects/{pid}/variants/render",
                method="POST",
                headers={"Content-Type": "application/json"},
                body=json.dumps(
                    {
                        "name": "Concept B — Teak & Sandstone",
                        "create_new": True,
                        "assignments": [
                            {"region_id": project["regions"][2]["id"], "material_id": "panel_fluted_wpc_teak"},
                            {"region_id": project["regions"][4]["id"], "material_id": "stone_warm_sandstone"},
                        ],
                    }
                ),
            )
            self.assertEqual(render_resp.code, 200)
            rend_data = json.loads(render_resp.body)
            vid = rend_data["active_variant_id"]
            self.assertEqual(len(rend_data["project"]["variants"]), 2)

            # 4. Download generated PDF report
            pdf_resp = self.fetch(f"/api/projects/{pid}/variants/{vid}/report.pdf")
            self.assertEqual(pdf_resp.code, 200)
            self.assertEqual(pdf_resp.headers["Content-Type"], "application/pdf")
            self.assertTrue(pdf_resp.body.startswith(b"%PDF-"))
            self.assertGreater(len(pdf_resp.body), 5000)

            # 5. Verify rendered image URL serves cleanly
            img_url = rend_data["project"]["variants"][1]["rendered_image_url"]
            img_resp = self.fetch(img_url)
            self.assertEqual(img_resp.code, 200)
            loaded = Image.open(BytesIO(img_resp.body))
            self.assertEqual(loaded.size, (project["image_width"], project["image_height"]))
        finally:
            # Cleanup test project
            del_resp = self.fetch(f"/api/projects/{pid}", method="DELETE")
            self.assertEqual(del_resp.code, 200)


if __name__ == "__main__":
    import unittest
    unittest.main()
