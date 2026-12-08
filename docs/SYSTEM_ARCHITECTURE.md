# System Architecture — AI-Based Exterior House Renovation & Cost Estimation System

## 1. Architectural Goals
The platform is designed as an accessible, responsive **pre-construction planning assistant** for non-technical homeowners, architects, and contractors. Key design principles:
- **Zero-hardware constraint**: Operates purely on standard single-view exterior photographs without LiDAR, CAD drawings, or specialized measuring tools.
- **Hybrid AI + Deterministic CV Resilience**: Runs locally out-of-the-box using deterministic Computer Vision (NumPy/SciPy/Pillow) for quality checks, structural mapping, and lighting-preserving rendering, while optionally upgrading semantic segmentation and photorealistic synthesis when `GEMINI_API_KEY` is configured.
- **Transparent & Editable Math**: Every area measurement, opening deduction, wastage allowance, and material/labor rate is inspectable and editable in real time.
- **Concurrent & Persistent**: Built on an asynchronous Tornado web server supporting simultaneous users and JSON-backed project persistence for saving, switching design variants, and re-editing.

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    User["User Browser (SPA: HTML5 / CSS3 / ES6 + SVG Editor)"]
    API["Tornado Async Web Server (backend/app/main.py)"]

    subgraph CV["Vision & Synthesis Pipeline (backend/app/cv/)"]
        Quality["quality.py: Resolution, Laplacian Sharpness, Exposure, Contrast Gate"]
        Seg["segmenter.py: Facade Silhouette, Edge/Glass Detection + Optional Gemini Vision"]
        Render["renderer.py: Luminance-Preserving Texture Synthesis & Railing Overlay + Optional Gemini Image"]
    end

    subgraph Est["Quantity & Cost Engine (backend/app/estimation/)"]
        Area["area.py: Reference Scale Calibration, Shoelace Area, Window Deductions, Perspective Correction"]
        Cost["cost.py: Coverage, Coats/Tile Counts, Wastage %, Material + Labor Rates"]
    end

    Catalog["Material Catalog (backend/app/catalog.py)"]
    Storage["Project Store (backend/app/storage/projects.py -> data/projects/*.json)"]
    PDF["Contractor Report Builder (backend/app/report/pdf_report.py via PyMuPDF)"]

    User <-->|"REST JSON & Multipart Upload"| API
    API --> Quality
    Quality -->|"Pass"| Seg
    Seg --> Area
    Catalog --> Cost
    Area --> Cost
    API --> Render
    API <--> Storage
    API --> PDF
```

---

## 3. Component Breakdown

| Layer | File(s) | Responsibility |
| :--- | :--- | :--- |
| **Presentation (SPA)** | `frontend/index.html`, `frontend/styles.css`, `frontend/app.js` | 5-stage guided workflow, drag-and-drop upload, interactive SVG bounding-box/handle editor, Before/After comparison slider, live rate/area editor, saved projects & docs modals. |
| **Async API Gateway** | `backend/app/main.py` | Tornado non-blocking HTTP handlers, CORS headers, static asset serving, multipart file ingestion, and PDF streaming. |
| **Quality Gate (Req 5.1)** | `backend/app/cv/quality.py` | EXIF normalization, resolution capping (`1600px` max side), Laplacian variance blur check, luminance & contrast scoring (`0–100`), actionable retake guidance (`HTTP 422` on rejection). |
| **Structure Identifier (Req 5.2)** | `backend/app/cv/segmenter.py` | Extracts building silhouette via sky/ground separation and Sobel edge energy; detects `windows`, `main_walls`, `pillars`, `balconies`, `parapet_walls`, `gate_area`, and `roof_edges`. Optionally queries `gemini-2.5-flash` when `GEMINI_API_KEY` is set. |
| **Material Catalog (Req 5.3)** | `backend/app/catalog.py` | Curated exterior materials across 7 categories (`paint`, `texture_finish`, `stone_cladding`, `tiles`, `panels`, `glass_railing`, `metal_railing`) with suitability, durability, maintenance notes, coverage, wastage, and INR rates. |
| **Renovation Renderer (Req 5.4)** | `backend/app/cv/renderer.py` | Separates base architectural shading from fine surface detail using Gaussian luminance decomposition, synthesizes procedural textures (stacked stone, brick, porcelain tiles, fluted WPC, stucco, glass/metal railings), and composites with soft-feathered masks while preserving unassigned windows. |
| **Area & Cost Engine (Req 5.5–5.7)** | `backend/app/estimation/area.py`, `backend/app/estimation/cost.py` | Computes `px/ft` scale, polygon area, window deductions, perspective compensation, purchasable units (paint liters for 2 coats, tile/panel counts, running feet), and itemized material + labor + contingency totals. |
| **Report Generator (Req 5.8)** | `backend/app/report/pdf_report.py` | Compiles a multi-page A4 contractor discussion PDF containing original vs. redesigned visuals, KPI summary, itemized quantities/costs, material maintenance specs, and advisory disclaimers. |
| **Persistence** | `backend/app/storage/projects.py` | Stores full `ProjectRecord` state (regions, calibration, multiple `DesignVariant` snapshots, rate/area overrides) in `backend/data/projects/`. |

---

## 4. API Endpoint Map

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Health status, catalog count, Gemini API availability |
| `GET` | `/api/catalog` | Full material catalog & reference object defaults |
| `GET` | `/api/samples` | Built-in sample exterior houses |
| `POST` | `/api/projects/upload` | Upload image or load sample -> quality check -> segment -> initial render |
| `GET` | `/api/projects` | List saved projects |
| `GET` / `DELETE` | `/api/projects/{id}` | Load or delete a saved project |
| `PUT` | `/api/projects/{id}/regions` | Save user-adjusted structural regions & recalculate costs |
| `PUT` | `/api/projects/{id}/calibration` | Update scale calibration & recalculate costs |
| `POST` | `/api/projects/{id}/variants/render` | Render material assignments (update or create new variant) |
| `POST` | `/api/projects/{id}/variants/estimate` | Fast live recalculation after rate, wastage, or manual area edits |
| `PUT` | `/api/projects/{id}/active-variant` | Switch active design variant |
| `GET` | `/api/projects/{id}/variants/{vid}/report.pdf` | Generate & download contractor PDF report |
