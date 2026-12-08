# User Workflow — Pre-Construction Exterior Renovation Assistant

## 1. End-to-End User Journey

```mermaid
flowchart LR
    S1["1. Upload Photo\n(or Sample House)"] --> Q{"Quality Gate\nPass?"}
    Q -->|"No (Blurry / Dark / Low-Res)"| Fix["Show Metric Failures\n& Retake Guidance"]
    Fix --> S1
    Q -->|"Yes"| S2["2. Review & Adjust\nStructure Map"]
    S2 --> S3["3. Select Materials\n& Render Variants"]
    S3 -->|"Compare Concepts"| S3
    S3 --> S4["4. Calibrate Scale,\nEdit Rates & Areas"]
    S4 --> S5["5. Download Contractor\nPDF / JSON Report"]
```

---

## 2. Step-by-Step Walkthrough

### Step 1: Media Upload & Quality Gate
1. Homeowner enters an optional **Project Name** and drags/selects an exterior photo (JPG/PNG/WEBP) — or clicks one of the **Instant Demo Houses** (`Modern 2-Story Independent House`, `Classic Porch Bungalow`, `Compact Urban Residence`).
2. The backend normalizes EXIF orientation and evaluates four quality checks:
   - **Resolution** (`>= 480x360 px`)
   - **Sharpness** (`Laplacian variance >= 28.0`)
   - **Brightness / Exposure** (`mean luminance 35 - 235`)
   - **Dynamic Contrast** (`std dev >= 18.0`)
3. If the image fails any threshold, the system **rejects** it with `HTTP 422` and renders a diagnostic card showing which metrics failed plus clear photo-retake guidance.

### Step 2: Exterior Structure Identification & Manual Refinement
1. Upon acceptance, the system maps 7 structural categories onto the building:
   - `main_walls` (upper & lower facade zones)
   - `windows` (dark/reflective glass openings)
   - `balconies`
   - `pillars`
   - `parapet_walls`
   - `gate_area`
   - `roof_edges`
2. On the interactive SVG overlay, the homeowner can:
   - Click any region to inspect/relabel its name or component type.
   - **Drag** a region box or **drag its 4 corner handles** to align edges tightly.
   - Click **"+ Draw Region"** to add a missed section directly on the photo.
   - Uncheck regions they do not plan to renovate.

### Step 3: Material Selection & Renovation Visualization
1. The user selects a target building section (e.g., *Left Structural Pillar*) and filters the **Material Catalog** (`Paint`, `Texture`, `Stone`, `Tiles`, `Panels`, `Glass Rail`, `Metal Rail`).
2. Each material card highlights whether it is a **Recommended fit** for that component type, along with **Durability (years)**, **Maintenance Level**, **Maintenance Notes**, and **Material + Labor Rates**.
3. The user can optionally override the default shade with a custom color picker, then click **Apply Materials & Render**.
4. The viewport provides three comparison modes:
   - **Before / After Slider** (interactive split curtain over the real house)
   - **Side by Side**
   - **Redesigned Only**
5. Users can click **"+ Save as New Variant"** to save multiple design concepts (e.g., *Concept A — Contemporary Slate & Ivory* vs. *Concept B — Warm Sandstone & WPC Louvers*) and switch between them at any time.

### Step 4: Scale Calibration, Area Estimation & Live Costing
1. Users review auto-calibrated areas derived from standard architectural references (`Standard Window 4 ft`, `Standard Door 7 ft`, `Main Gate 6 ft`, or `10 ft/story`) — or enter their **Known Building Width (ft)** for exact facade scaling.
2. Users can type **Manual Area Overrides** (`sq ft` or `rft`) for any section if they already have tape measurements.
3. In the **Material Quantities & Itemized Cost** table, users see exact purchase quantities (e.g., *Liters for 2 coats*, *number of 2x1 ft tiles*, *stone cladding sq ft*, *railing running feet*) including wastage.
4. Editing any **Wastage %**, **Material Rate**, or **Labor Rate** recalculates category totals, contingency (5%), and **Grand Total** in real time.

### Step 5: Report Generation & Project Persistence
- Every edit automatically persists to the project record so users can close and reopen projects later via **Saved Projects**.
- Clicking **Download PDF Report** generates a contractor-ready PDF containing before/after photos, material specifications & care notes, quantities, itemized rates, and an advisory planning disclaimer.
