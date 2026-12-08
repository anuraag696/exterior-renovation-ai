# Estimation Methodology & System Limitations

## 1. How Surface Area Estimation Works (`backend/app/estimation/area.py`)

Because a single exterior photograph lacks depth sensors or CAD blueprints, the system converts 2D pixel geometry into physical square feet (`sq ft`) and running feet (`rft`) through a 4-stage pipeline:

### Stage A: Pixel-to-Foot Scale Calibration (`px_per_ft`)
The function `compute_calibration_scale()` establishes a linear scale factor $S$ (pixels per foot) using the highest-priority reference available:
1. **User-Entered Building Width (Highest Accuracy)**:
   $$S = \frac{W_{\text{facade, px}}}{W_{\text{building, ft}}}$$
   where $W_{\text{facade, px}}$ spans from the leftmost to rightmost active building region.
2. **Custom Pixel Reference Line**: $S = H_{\text{ref, px}} / H_{\text{ref, ft}}$.
3. **Standard Architectural Window Assumption** (Default: $4.0\text{ ft}$ height):
   Uses the median pixel height across detected `windows` regions: $S = \text{median}(H_{\text{win, px}}) / H_{\text{ref, ft}}$.
4. **Standard Gate / Door Assumption**: Uses `gate_area` height divided by $6.0\text{ ft}$ (gate) or $7.0\text{ ft}$ (door).
5. **Story-Height Fallback**: Facade height in pixels divided by $(\text{stories} \times 10.0\text{ ft})$.

### Stage B: Polygon Area & Perspective Foreshortening
For each active region $r$:
1. Compute normalized area $A_{\text{norm}} \in [0, 1]$ via the **Shoelace polygon area formula** over `region.polygon`.
2. Convert to orthographic square feet:
   $$A_{\text{ortho}} = \frac{A_{\text{norm}} \cdot W_{\text{img}} \cdot H_{\text{img}}}{S^2}$$
3. Apply **Perspective & Surface-Return Factor** $k_p$ (default `1.08`, adjustable `0.90 - 1.40`) to account for off-axis camera tilt and trim returns:
   $$A_{\text{gross}} = A_{\text{ortho}} \cdot k_p$$
4. **3D Pillar Multiplier**: For `pillars` (which expose at least two vertical faces from street level), $A_{\text{gross}}$ is multiplied by `1.40`.

### Stage C: Opening Deductions
When `deduct_window_openings` is enabled, for every `main_walls` or `parapet_walls` region, the bounding-box overlap with all `windows` regions is converted to square feet and subtracted (capped at 65% of the wall region):
$$A_{\text{net}} = \max(1.0,\; A_{\text{gross}} - A_{\text{window\_overlap}})$$

### Stage D: Linear Railing Length (`rft`)
For balconies and parapet railings:
$$L_{\text{rft}} = \frac{(x_2 - x_1) \cdot W_{\text{img}}}{S} \cdot k_p$$

Any **Manual Area Override** (`manual_area_sqft` or `manual_length_rft`) typed by the user directly replaces the CV-estimated value.

---

## 2. How Material Quantities & Costs Are Calculated (`backend/app/estimation/cost.py`)

For each region-to-material assignment:

1. **Billable Quantity with Wastage**:
   $$Q_{\text{billable}} = Q_{\text{net}} \cdot \left(1 + \frac{\text{wastage\%}}{100}\right)$$
   Typical default wastage: `5%` for paint/railings, `8%` for textures, `10%` for tiles/WPC panels, `12%` for natural stone cladding.

2. **Purchasable Order Units**:
   - **Exterior Paint** (2 coats): $\text{Liters} = \lceil (Q_{\text{billable}} / (\text{coverage}_{\text{1 coat}} / 2)) \times 2 \rceil / 2$ (rounded up to nearest `0.5 L`).
   - **Tiles & Panels**: $\text{Units} = \lceil Q_{\text{billable}} / \text{coverage\_per\_unit} \rceil$ (e.g., $2\text{ sq ft}$ per `2x1 ft` tile; $4.5\text{ sq ft}$ per WPC louver plank).
   - **Texture Finish**: $\text{Buckets} = Q_{\text{billable}} / \text{coverage\_per\_bucket}$.
   - **Stone Cladding / Railings**: Measured directly in `sq ft` or `rft`.

3. **Material, Labor & Grand Total**:
   $$\text{Material Cost} = Q_{\text{billable}} \times R_{\text{material}}$$
   $$\text{Labor Cost} = Q_{\text{billable}} \times R_{\text{labor}}$$
   $$\text{Contingency} = 5\% \times \sum (\text{Material Cost} + \text{Labor Cost})$$
   $$\text{Grand Total} = \sum (\text{Material Cost} + \text{Labor Cost}) + \text{Contingency}$$

---

## 3. Known Limitations of the System

1. **Single-View 2D Perspective Approximation**:
   - Side walls, recessed balconies, deep eaves, and rear elevations not visible in the front photograph are not automatically included unless manually added or overridden.
   - Strong wide-angle lens distortion or steep upward camera tilt can skew upper-floor area ratios relative to ground-floor references.
2. **Heuristic Local Segmentation vs. Complex Occlusions**:
   - Without a cloud multimodal vision key (`GEMINI_API_KEY`), local CV segmentation relies on sky/ground separation, Sobel edge energy, and dark-glass heuristics. Heavy tree foliage, parked cars, overhead wires, or ornate irregular roofs can require quick manual box adjustment in Step 2.
3. **Procedural Visualization Fidelity**:
   - The offline lighting-preserving renderer maintains original shadows and structural edges cleanly, but does not synthesize brand-new 3D architectural geometry (e.g., physically protruding cornices) unless using the optional generative AI image mode.
4. **Regional Rate & Substrate Variability**:
   - Predefined catalog rates (INR) reflect indicative urban residential benchmarks. Actual contractor quotes vary by city, scaffolding height, old-paint scraping/primer condition, waterproof putty coats, and structural repairs.
5. **Advisory Scope Only**:
   - As stated in project constraints, all area and cost outputs are **advisory pre-construction planning estimates** and do not replace an on-site contractor laser/tape survey or structural engineering assessment.
