# FacadeAI — AI-Based Exterior House Renovation & Cost Estimation System

An end-to-end pre-construction planning platform that enables homeowners, architects, and contractors to upload an exterior photo of a residential building, map structural components, visualize renovation materials on the actual house, estimate surface areas and material quantities, edit material/labor rates in real time, and export a contractor-ready PDF report.

---

## Deliverables Included

1. **System Architecture**: [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md)
2. **User Workflow**: [docs/USER_WORKFLOW.md](docs/USER_WORKFLOW.md)
3. **Functioning Prototype**: Full-stack Python (Tornado async server) + HTML5/CSS3/ES6 SVG Interactive Studio (`backend/` & `frontend/`)
4. **Estimation Methodology & Limitations**: [docs/ESTIMATION_AND_LIMITATIONS.md](docs/ESTIMATION_AND_LIMITATIONS.md)

---

## Quick Start

### Prerequisites
- Python 3.10+ with `tornado`, `numpy`, `scipy`, `pillow`, `httpx`, `pymupdf` (all standard in this environment; listed in `requirements.txt`).
- *(Optional)* Set `GEMINI_API_KEY` environment variable to enable cloud Gemini Vision structural detection (`gemini-2.5-flash`) and Gemini photorealistic image editing (`gemini-2.5-flash-image`). Without a key, the system runs 100% locally using its deterministic Computer Vision & lighting-preserving texture synthesis engine.

### Run the Application
```bash
cd exterior-renovation-ai
python -m backend.app.main
```
Then open **http://localhost:8085** in your browser.

### Run Automated Tests
```bash
cd exterior-renovation-ai
python -m unittest discover -s backend/tests -v
```

---

## Implemented Capabilities Checklist
- **5.1 Media Upload & Quality Gate**: EXIF orientation handling, resolution check, Laplacian blur detection, brightness/contrast validation, and actionable retake guidance on rejection (`HTTP 422`).
- **5.2 Exterior Structure Identification**: Maps `main_walls`, `windows`, `balconies`, `pillars`, `parapet_walls`, `gate_area`, and `roof_edges` with an interactive SVG drag/resize/draw/relabel editor.
- **5.3 Design & Material Catalog**: 14 curated materials across Paint, Texture Finish, Stone Cladding, Elevation Tiles, WPC/HPL Panels, Glass Railings, and Metal Railings with durability, maintenance, suitability, coverage, and rate metadata.
- **5.4 Renovation Visualization**: Lighting-preserving texture & railing synthesis with interactive Before/After split slider, side-by-side comparison, custom color shade overrides, and multi-variant saving/switching.
- **5.5 Surface Area Estimation**: Standard reference calibration (window/door/gate/floor height or known building width), Shoelace polygon area, 3D pillar multiplier, window opening deductions, perspective factor, and manual overrides.
- **5.6 & 5.7 Material Quantity & Cost Estimation**: Wastage-adjusted quantities, purchasable units (paint liters for 2 coats, tile/panel counts, running feet), inline editable material/labor/wastage rates, category breakdown, and 5% contingency.
- **5.8 Contractor PDF Report**: Downloadable multi-page PDF via PyMuPDF comparing original vs. redesigned visuals alongside itemized schedules and advisory notes.
