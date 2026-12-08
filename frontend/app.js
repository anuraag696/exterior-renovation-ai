/* FacadeAI Architectural Atelier — Interactive Frontend Controller */

const COMP_COLORS = {
  main_walls: "#2f5d8a",
  windows: "#1c7c9c",
  balconies: "#2c6e58",
  pillars: "#b4691e",
  parapet_walls: "#6d4b7d",
  gate_area: "#a64b2a",
  roof_edges: "#56534d",
};

const COMP_LABELS = {
  main_walls: "Main Walls",
  windows: "Windows",
  balconies: "Balconies",
  pillars: "Pillars / Columns",
  parapet_walls: "Parapet / Trim",
  gate_area: "Gate / Porch",
  roof_edges: "Roof Edges",
};

const state = {
  catalog: [],
  referenceDefaults: {},
  geminiConfigured: false,
  project: null,
  currentStep: 1,
  selectedRegionId: null,
  drawMode: false,
  catFilter: "all",
  draftAssignments: [],
  viewMode: "slider",
  sliderPct: 52,
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function showAlert(msg, isInfo = false) {
  const el = $("#alertBanner");
  el.textContent = msg;
  el.classList.remove("hidden", "info");
  if (isInfo) el.classList.add("info");
  setTimeout(() => el.classList.add("hidden"), 6500);
}

function fmtINR(n) {
  const num = Number(n || 0);
  return "INR " + Math.round(num).toLocaleString("en-IN");
}

function getActiveVariant() {
  if (!state.project || !state.project.variants.length) return null;
  return (
    state.project.variants.find((v) => v.id === state.project.active_variant_id) ||
    state.project.variants[0]
  );
}

/* Purposeful GSAP choreography & custom tactile hover physics */
function animateStageReveal(stageEl) {
  if (typeof window.gsap === "undefined" || !stageEl) return;
  const targets = stageEl.querySelectorAll(".gsap-reveal");
  if (!targets.length) return;
  window.gsap.killTweensOf(targets);
  window.gsap.fromTo(
    targets,
    { y: 18, opacity: 0 },
    { y: 0, opacity: 1, duration: 0.52, stagger: 0.065, ease: "power3.out", clearProps: "transform,opacity" }
  );
}

function bindHoverPhysics(root = document) {
  if (typeof window.gsap === "undefined") return;
  root.querySelectorAll(".hover-lift").forEach((el) => {
    if (el.dataset.physicsBound) return;
    el.dataset.physicsBound = "1";
    el.addEventListener("mouseenter", () => {
      window.gsap.to(el, { y: -3, scale: 1.008, duration: 0.24, ease: "power2.out" });
    });
    el.addEventListener("mouseleave", () => {
      window.gsap.to(el, { y: 0, scale: 1, duration: 0.34, ease: "power3.out" });
    });
    el.addEventListener("mousedown", () => {
      window.gsap.to(el, { y: 0, scale: 0.986, duration: 0.1, ease: "power1.out" });
    });
    el.addEventListener("mouseup", () => {
      window.gsap.to(el, { y: -3, scale: 1.008, duration: 0.2, ease: "back.out(2)" });
    });
  });
}

function goToStep(stepNum) {
  if (stepNum > 1 && !state.project) return;
  state.currentStep = stepNum;
  $$(".stage").forEach((s) => s.classList.remove("active"));
  const activeStage = $(`#stage${stepNum}`);
  activeStage.classList.add("active");
  $$(".step-btn").forEach((b) => {
    const s = Number(b.dataset.step);
    b.disabled = s > 1 && !state.project;
    b.classList.toggle("active", s === stepNum);
  });

  if (stepNum === 2) renderRegionStage();
  if (stepNum === 3) renderStudioStage();
  if (stepNum === 4) renderEstimationStage();
  if (stepNum === 5) renderReportStage();

  animateStageReveal(activeStage);
  bindHoverPhysics(activeStage);
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok) {
    const err = new Error(data.error || "Request failed");
    err.payload = data;
    err.status = res.status;
    throw err;
  }
  return data;
}

/* ---------------- INIT & STAGE 1 ---------------- */
async function init() {
  bindEvents();
  bindHoverPhysics(document);
  animateStageReveal($("#stage1"));
  try {
    const [health, cat, samples] = await Promise.all([
      apiJson("/api/health"),
      apiJson("/api/catalog"),
      apiJson("/api/samples"),
    ]);
    state.geminiConfigured = Boolean(health.gemini_configured);
    state.catalog = cat.materials || [];
    state.referenceDefaults = cat.reference_defaults || {};
    $("#aiStatusTag").textContent = state.geminiConfigured
      ? "(Gemini API active)"
      : "(Local CV active)";

    renderSamples(samples.samples || []);
  } catch (e) {
    showAlert("Failed to connect to backend server: " + e.message);
  }
}

function renderSamples(samples) {
  const grid = $("#samplesGrid");
  grid.innerHTML = samples
    .map(
      (s, idx) => `
      <article class="sample-item hover-lift" data-sample="${s.id}">
        <img src="${s.url}" alt="${s.title}" />
        <div class="sample-meta">
          <span class="sample-index">STUDY 0${idx + 1}</span>
          <h4>${s.title}</h4>
          <p>${s.subtitle}</p>
        </div>
      </article>`
    )
    .join("");
  $$(".sample-item").forEach((el) => {
    el.addEventListener("click", () => loadSampleHouse(el.dataset.sample));
  });
  bindHoverPhysics(grid);
}

async function loadSampleHouse(sampleId) {
  const name = $("#projectNameInput").value.trim();
  try {
    showAlert("Analyzing building structure & creating initial renovation concept...", true);
    const res = await apiJson("/api/projects/upload", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sample_id: sampleId, name: name || undefined }),
    });
    onProjectLoaded(res.project);
  } catch (e) {
    handleUploadError(e);
  }
}

async function uploadImageFile(file) {
  const name = $("#projectNameInput").value.trim() || file.name.replace(/\.[^.]+$/, "");
  const form = new FormData();
  form.append("image", file);
  form.append("name", name);
  try {
    showAlert("Validating photo quality & mapping structural regions...", true);
    const res = await apiJson("/api/projects/upload", { method: "POST", body: form });
    onProjectLoaded(res.project);
  } catch (e) {
    handleUploadError(e);
  }
}

function handleUploadError(err) {
  const panel = $("#uploadQualityPanel");
  panel.classList.remove("hidden");
  const q = err.payload && err.payload.quality;
  if (!q) {
    panel.innerHTML = `<div class="fail-tag">${err.message}</div>`;
    return;
  }
  panel.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <strong class="fail-tag">UPLOAD REJECTED — QUALITY ${q.score}/100</strong>
      <span class="small muted">${q.width} x ${q.height} px</span>
    </div>
    ${q.checks
      .map(
        (c) => `
      <div class="quality-check-row">
        <span>${c.metric}: <strong>${c.value}</strong> (${c.threshold})</span>
        <span class="${c.passed ? "pass-tag" : "fail-tag"}">${c.passed ? "PASS" : "FAIL"}</span>
      </div>`
      )
      .join("")}
    <div style="margin-top:8px;font-size:0.82rem;color:#7c1f1f;">
      <strong>Correction Guidance:</strong>
      <ul style="margin:4px 0 0 18px;padding:0;">
        ${(q.guidance || []).map((g) => `<li>${g}</li>`).join("")}
      </ul>
    </div>`;
}

function onProjectLoaded(project) {
  state.project = project;
  const activeVar = getActiveVariant();
  state.draftAssignments = activeVar ? JSON.parse(JSON.stringify(activeVar.assignments)) : [];
  state.selectedRegionId = project.regions[0]?.id || null;

  $("#projectBadge").textContent = project.name;
  $("#projectBadge").classList.remove("hidden");

  const q = project.quality;
  const panel = $("#uploadQualityPanel");
  panel.classList.remove("hidden");
  panel.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <strong class="pass-tag">OPTICAL CHECK PASSED — ${q.score}/100</strong>
      <span class="small muted">${q.width} x ${q.height} px &bull; ${project.regions.length} planes mapped</span>
    </div>`;

  $$(".step-btn").forEach((b) => (b.disabled = false));
  goToStep(2);
}

/* ---------------- STAGE 2: STRUCTURE REGION EDITOR ---------------- */
function renderRegionStage() {
  if (!state.project) return;
  $("#regionBaseImg").src = state.project.original_image_url;
  $("#regionCount").textContent = state.project.regions.length;
  renderRegionSvg();
  renderRegionList();
  renderRegionInspector();
}

function renderRegionSvg() {
  const svg = $("#regionOverlaySvg");
  svg.classList.toggle("draw-mode", state.drawMode);
  svg.setAttribute("viewBox", "0 0 1000 1000");
  svg.setAttribute("preserveAspectRatio", "none");

  let html = "";
  for (const r of state.project.regions) {
    const [x1, y1, x2, y2] = r.bbox.map((v) => v * 1000);
    const col = COMP_COLORS[r.component_type] || "#2f5d8a";
    const isSel = r.id === state.selectedRegionId;
    const opacity = r.included ? (isSel ? 0.30 : 0.12) : 0.04;
    const strokeW = isSel ? 3.2 : 1.6;
    const dash = r.included ? "" : 'stroke-dasharray="6,4"';
    const hasPoly = Array.isArray(r.polygon) && r.polygon.length >= 3;
    const polyPts = hasPoly
      ? r.polygon.map((p) => `${(p.x * 1000).toFixed(1)},${(p.y * 1000).toFixed(1)}`).join(" ")
      : "";

    const shapeHtml = hasPoly
      ? `<polygon points="${polyPts}" fill="${col}" fill-opacity="${opacity}" stroke="${col}" stroke-width="${strokeW}" ${dash} style="cursor:move;" />`
      : `<rect x="${x1}" y="${y1}" width="${Math.max(8, x2 - x1)}" height="${Math.max(8, y2 - y1)}"
          fill="${col}" fill-opacity="${opacity}" stroke="${col}" stroke-width="${strokeW}" ${dash} style="cursor:move;" />`;

    const badgeW = Math.min(220, r.label.length * 6.2 + 12);
    const badgeOpacity = isSel ? 0.96 : 0.72;
    const labelY = Math.max(0, y1 - 18);

    html += `<g class="svg-region" data-id="${r.id}">
      ${shapeHtml}
      <rect x="${x1}" y="${labelY}" width="${badgeW}" height="17" rx="2" fill="${col}" fill-opacity="${badgeOpacity}" />
      <text x="${x1 + 5}" y="${labelY + 12}" fill="#fcfbf8" font-size="10.5" font-weight="600" font-family="JetBrains Mono, monospace">${r.label}</text>`;

    if (isSel) {
      const handles = [
        ["nw", x1, y1],
        ["ne", x2, y1],
        ["se", x2, y2],
        ["sw", x1, y2],
      ];
      for (const [hname, hx, hy] of handles) {
        html += `<rect class="resize-handle" data-handle="${hname}" data-id="${r.id}"
          x="${hx - 7}" y="${hy - 7}" width="14" height="14" rx="1" fill="#fcfbf8" stroke="${col}" stroke-width="2.5"
          style="cursor:${hname}-resize;" />`;
      }
    }
    html += `</g>`;
  }
  svg.innerHTML = html;
}

function renderRegionList() {
  const list = $("#regionList");
  list.innerHTML = state.project.regions
    .map((r, idx) => {
      const col = COMP_COLORS[r.component_type] || "#2f5d8a";
      const cls = `region-row ${r.id === state.selectedRegionId ? "selected" : ""} ${r.included ? "" : "excluded"}`;
      return `
      <div class="${cls}" data-id="${r.id}">
        <div style="display:flex;align-items:center;gap:9px;">
          <span class="swatch" style="background:${col}"></span>
          <div>
            <div style="font-weight:600;font-size:0.83rem;">${r.label}</div>
            <div class="small muted" style="font-family:var(--font-mono);font-size:0.68rem;">
              0${idx + 1} &bull; ${COMP_LABELS[r.component_type] || r.component_type} &bull; ${Math.round(r.confidence * 100)}%
            </div>
          </div>
        </div>
        <input type="checkbox" class="toggle-include" data-id="${r.id}" ${r.included ? "checked" : ""} title="Include in renovation" />
      </div>`;
    })
    .join("");

  $$(".region-row").forEach((row) => {
    row.addEventListener("click", (e) => {
      if (e.target.classList.contains("toggle-include")) return;
      state.selectedRegionId = row.dataset.id;
      renderRegionSvg();
      renderRegionList();
      renderRegionInspector();
    });
  });
  $$(".toggle-include").forEach((cb) => {
    cb.addEventListener("change", () => {
      const reg = state.project.regions.find((r) => r.id === cb.dataset.id);
      if (reg) {
        reg.included = cb.checked;
        reg.user_adjusted = true;
        renderRegionSvg();
        renderRegionList();
      }
    });
  });
}

function renderRegionInspector() {
  const box = $("#regionInspector");
  const reg = state.project.regions.find((r) => r.id === state.selectedRegionId);
  if (!reg) {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");
  box.innerHTML = `
    <div class="inspector-grid">
      <div class="form-row">
        <label>Region Label</label>
        <input type="text" id="inspLabel" value="${reg.label}" />
      </div>
      <div class="form-row">
        <label>Component Type</label>
        <select id="inspType">
          ${Object.entries(COMP_LABELS)
            .map(([k, v]) => `<option value="${k}" ${reg.component_type === k ? "selected" : ""}>${v}</option>`)
            .join("")}
        </select>
      </div>
    </div>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;">
      <span class="mono-label">COVERAGE ${(reg.area_fraction * 100).toFixed(1)}%</span>
      <button class="btn btn-danger btn-sm" id="btnDeleteRegion">Remove</button>
    </div>`;

  $("#inspLabel").addEventListener("input", (e) => {
    reg.label = e.target.value;
    reg.user_adjusted = true;
    renderRegionSvg();
    renderRegionList();
  });
  $("#inspType").addEventListener("change", (e) => {
    reg.component_type = e.target.value;
    reg.user_adjusted = true;
    renderRegionSvg();
    renderRegionList();
  });
  $("#btnDeleteRegion").addEventListener("click", () => {
    state.project.regions = state.project.regions.filter((r) => r.id !== reg.id);
    state.selectedRegionId = state.project.regions[0]?.id || null;
    renderRegionStage();
  });
}

function setupSvgInteractions() {
  const svg = $("#regionOverlaySvg");
  let dragState = null;

  const toNorm = (evt) => {
    const rect = svg.getBoundingClientRect();
    return {
      x: Math.max(0.01, Math.min(0.99, (evt.clientX - rect.left) / rect.width)),
      y: Math.max(0.01, Math.min(0.99, (evt.clientY - rect.top) / rect.height)),
    };
  };

  svg.addEventListener("mousedown", (e) => {
    if (!state.project) return;
    const pt = toNorm(e);

    if (state.drawMode) {
      const newId = "reg_custom_" + Math.random().toString(36).slice(2, 7);
      const newReg = {
        id: newId,
        label: "Custom Facade Section",
        component_type: "main_walls",
        bbox: [pt.x, pt.y, Math.min(0.99, pt.x + 0.03), Math.min(0.99, pt.y + 0.03)],
        polygon: [],
        confidence: 1.0,
        area_fraction: 0.01,
        depth_plane: "midground",
        user_adjusted: true,
        included: true,
      };
      state.project.regions.push(newReg);
      state.selectedRegionId = newId;
      dragState = { mode: "draw", reg: newReg, startPt: pt };
      renderRegionSvg();
      return;
    }

    const handleEl = e.target.closest(".resize-handle");
    if (handleEl) {
      const reg = state.project.regions.find((r) => r.id === handleEl.dataset.id);
      if (reg) {
        dragState = { mode: "resize", handle: handleEl.dataset.handle, reg, origBbox: [...reg.bbox] };
      }
      return;
    }

    const regEl = e.target.closest(".svg-region");
    if (regEl) {
      const reg = state.project.regions.find((r) => r.id === regEl.dataset.id);
      if (reg) {
        state.selectedRegionId = reg.id;
        dragState = { mode: "move", reg, startPt: pt, origBbox: [...reg.bbox] };
        renderRegionSvg();
        renderRegionList();
        renderRegionInspector();
      }
    }
  });

  window.addEventListener("mousemove", (e) => {
    if (!dragState) return;
    const pt = toNorm(e);
    const r = dragState.reg;

    if (dragState.mode === "draw") {
      const x1 = Math.min(dragState.startPt.x, pt.x);
      const y1 = Math.min(dragState.startPt.y, pt.y);
      const x2 = Math.max(dragState.startPt.x, pt.x);
      const y2 = Math.max(dragState.startPt.y, pt.y);
      r.bbox = [x1, y1, Math.max(x1 + 0.02, x2), Math.max(y1 + 0.02, y2)];
    } else if (dragState.mode === "move") {
      const [ox1, oy1, ox2, oy2] = dragState.origBbox;
      const dx = pt.x - dragState.startPt.x;
      const dy = pt.y - dragState.startPt.y;
      const w = ox2 - ox1;
      const h = oy2 - oy1;
      const nx1 = Math.max(0.01, Math.min(0.99 - w, ox1 + dx));
      const ny1 = Math.max(0.01, Math.min(0.99 - h, oy1 + dy));
      r.bbox = [nx1, ny1, nx1 + w, ny1 + h];
    } else if (dragState.mode === "resize") {
      let [x1, y1, x2, y2] = dragState.origBbox;
      if (dragState.handle.includes("w")) x1 = Math.min(x2 - 0.03, pt.x);
      if (dragState.handle.includes("e")) x2 = Math.max(x1 + 0.03, pt.x);
      if (dragState.handle.includes("n")) y1 = Math.min(y2 - 0.03, pt.y);
      if (dragState.handle.includes("s")) y2 = Math.max(y1 + 0.03, pt.y);
      r.bbox = [x1, y1, x2, y2];
    }

    r.bbox = r.bbox.map((v) => Number(v.toFixed(4)));
    r.polygon = [
      { x: r.bbox[0], y: r.bbox[1] },
      { x: r.bbox[2], y: r.bbox[1] },
      { x: r.bbox[2], y: r.bbox[3] },
      { x: r.bbox[0], y: r.bbox[3] },
    ];
    r.area_fraction = Number(((r.bbox[2] - r.bbox[0]) * (r.bbox[3] - r.bbox[1])).toFixed(4));
    r.user_adjusted = true;
    renderRegionSvg();
  });

  window.addEventListener("mouseup", () => {
    if (!dragState) return;
    if (dragState.mode === "draw") {
      state.drawMode = false;
      $("#btnToggleDrawMode").textContent = "+ Draw Region";
    }
    dragState = null;
    renderRegionStage();
  });
}

async function saveRegionsAndContinue() {
  try {
    const res = await apiJson(`/api/projects/${state.project.id}/regions`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ regions: state.project.regions }),
    });
    state.project = res.project;
    goToStep(3);
  } catch (e) {
    showAlert("Could not save regions: " + e.message);
  }
}

/* ---------------- STAGE 3: MATERIAL STUDIO & VISUALIZATION ---------------- */
function renderStudioStage() {
  if (!state.project) return;
  const activeVar = getActiveVariant();
  if (activeVar && !state.draftAssignments.length) {
    state.draftAssignments = JSON.parse(JSON.stringify(activeVar.assignments || []));
  }

  const varSel = $("#variantSelect");
  varSel.innerHTML = state.project.variants
    .map((v) => `<option value="${v.id}" ${v.id === activeVar?.id ? "selected" : ""}>${v.name}</option>`)
    .join("");

  const origUrl = state.project.original_image_url;
  const rendUrl = activeVar?.rendered_image_url || origUrl;
  $("#compareOrigImg").src = origUrl;
  $("#compareRenderImg").src = rendUrl;
  $("#sbsOrigImg").src = origUrl;
  $("#sbsRenderImg").src = rendUrl;
  $("#afterOnlyImg").src = rendUrl;

  const grand = activeVar?.cost_summary?.grand_total || 0;
  $("#liveTotalBadge").textContent = fmtINR(grand);

  const regSel = $("#targetRegionSelect");
  const activeRegs = state.project.regions.filter((r) => r.included);
  const prevVal = regSel.value;
  regSel.innerHTML = activeRegs
    .map((r) => `<option value="${r.id}">${r.label} (${COMP_LABELS[r.component_type] || r.component_type})</option>`)
    .join("");
  if (prevVal && activeRegs.some((r) => r.id === prevVal)) regSel.value = prevVal;

  renderAssignedSummary();
  renderMaterialCatalog();
  updateCompareViewport();
}

function renderAssignedSummary() {
  const wrap = $("#assignedSummary");
  const regById = Object.fromEntries(state.project.regions.map((r) => [r.id, r]));
  const matById = Object.fromEntries(state.catalog.map((m) => [m.id, m]));

  wrap.innerHTML = state.draftAssignments
    .map((a) => {
      const reg = regById[a.region_id];
      const mat = matById[a.material_id];
      if (!reg || !mat) return "";
      const col = a.custom_color_hex || mat.color_hex;
      return `
      <div class="assign-chip" data-reg="${reg.id}" title="Edit ${reg.label}">
        <span class="swatch" style="background:${col}"></span>
        <span><strong>${reg.label.split("(")[0].trim()}:</strong> ${mat.name.split("—")[0].trim()}</span>
      </div>`;
    })
    .join("");

  $$(".assign-chip").forEach((c) => {
    c.addEventListener("click", () => {
      $("#targetRegionSelect").value = c.dataset.reg;
      renderMaterialCatalog();
    });
  });
}

function renderMaterialCatalog() {
  const targetId = $("#targetRegionSelect").value;
  const targetReg = state.project.regions.find((r) => r.id === targetId);
  const currentAssign = state.draftAssignments.find((a) => a.region_id === targetId);

  const filtered = state.catalog.filter((m) => state.catFilter === "all" || m.category === state.catFilter);
  const grid = $("#materialCatalogGrid");

  grid.innerHTML = filtered
    .map((m) => {
      const isSelected = currentAssign && currentAssign.material_id === m.id;
      const isRecommended = targetReg && m.suitable_components.includes(targetReg.component_type);
      const unitLbl = m.unit === "rft" ? "rft" : "sq ft";
      return `
      <div class="mat-card hover-lift ${isSelected ? "selected" : ""}" data-mat="${m.id}">
        <div class="mat-head">
          <div>
            <div class="mat-title">${m.name}</div>
            <div class="small muted">${m.description}</div>
          </div>
          <div class="mat-swatch-lg" style="background:linear-gradient(135deg, ${m.color_hex}, ${m.secondary_hex});"></div>
        </div>
        <div class="mat-specs-line">
          <span class="${isRecommended ? "fit-flag" : ""}">${isRecommended ? "RECOMMENDED FIT" : "ALTERNATIVE"}</span>
          <span>LIFE ${m.durability_years}</span>
          <span>MAINT ${m.maintenance_level.toUpperCase()}</span>
          <span>INR ${m.material_rate_per_sqft}+${m.labor_rate_per_sqft}/${unitLbl}</span>
        </div>
      </div>`;
    })
    .join("");

  $$(".mat-card").forEach((card) => {
    card.addEventListener("click", () => {
      const matId = card.dataset.mat;
      const mat = state.catalog.find((x) => x.id === matId);
      const customHex = $("#useCustomColor").checked ? $("#customColorPicker").value : null;
      const existing = state.draftAssignments.find((a) => a.region_id === targetId);
      if (existing) {
        existing.material_id = matId;
        existing.custom_color_hex = customHex;
      } else {
        state.draftAssignments.push({
          region_id: targetId,
          material_id: matId,
          custom_color_hex: customHex,
          opacity_strength: 0.86,
        });
      }
      if (mat && !$("#useCustomColor").checked) {
        $("#customColorPicker").value = mat.color_hex;
      }
      renderAssignedSummary();
      renderMaterialCatalog();
    });
  });
  bindHoverPhysics(grid);
}

async function applyMaterialsAndRender(createNew = false) {
  const activeVar = getActiveVariant();
  let variantName = activeVar ? activeVar.name : "Concept A";
  if (createNew) {
    const input = prompt(
      "Enter a name for the new design variant:",
      `Concept ${String.fromCharCode(65 + state.project.variants.length)}`
    );
    if (!input) return;
    variantName = input;
  }

  try {
    $("#btnApplyRender").disabled = true;
    $("#btnApplyRender").textContent = "Rendering...";
    const res = await apiJson(`/api/projects/${state.project.id}/variants/render`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        variant_id: createNew ? null : activeVar?.id,
        name: variantName,
        assignments: state.draftAssignments,
        rate_overrides: activeVar?.rate_overrides || {},
        area_overrides: activeVar?.area_overrides || {},
        use_ai_render: $("#useAiRenderToggle").checked,
        create_new: createNew,
      }),
    });
    state.project = res.project;
    const updatedVar = getActiveVariant();
    state.draftAssignments = JSON.parse(JSON.stringify(updatedVar.assignments || []));
    renderStudioStage();
    showAlert(`Rendered "${updatedVar.name}" (${updatedVar.render_mode})`, true);
  } catch (e) {
    showAlert("Render failed: " + e.message);
  } finally {
    $("#btnApplyRender").disabled = false;
    $("#btnApplyRender").textContent = "Apply Materials & Render";
  }
}

function updateCompareViewport() {
  $("#sliderModeWrap").classList.toggle("hidden", state.viewMode !== "slider");
  $("#sideBySideWrap").classList.toggle("hidden", state.viewMode !== "sidebyside");
  $("#afterOnlyWrap").classList.toggle("hidden", state.viewMode !== "after");
  $("#compareAfterLayer").style.clipPath = `inset(0 0 0 ${state.sliderPct}%)`;
  $("#sliderDivider").style.left = `${state.sliderPct}%`;
}

function setupCompareSlider() {
  const wrap = $("#sliderModeWrap");
  let sliding = false;
  const updateFromEvent = (e) => {
    const rect = wrap.getBoundingClientRect();
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    state.sliderPct = Math.max(2, Math.min(98, ((clientX - rect.left) / rect.width) * 100));
    updateCompareViewport();
  };
  wrap.addEventListener("mousedown", (e) => { sliding = true; updateFromEvent(e); });
  window.addEventListener("mousemove", (e) => { if (sliding) updateFromEvent(e); });
  window.addEventListener("mouseup", () => { sliding = false; });
  wrap.addEventListener("touchstart", (e) => { sliding = true; updateFromEvent(e); }, { passive: true });
  window.addEventListener("touchmove", (e) => { if (sliding) updateFromEvent(e); }, { passive: true });
  window.addEventListener("touchend", () => { sliding = false; });
}

/* ---------------- STAGE 4: AREAS & COST ESTIMATION ---------------- */
function renderEstimationStage() {
  if (!state.project) return;
  const cal = state.project.calibration;
  $("#calibRefType").value = cal.reference_type;
  $("#calibRefHeightFt").value = cal.reference_real_height_ft;
  $("#calibBuildingWidth").value = cal.building_width_ft || "";
  $("#calibStories").value = cal.stories;
  $("#calibPerspective").value = cal.perspective_factor;
  $("#calibDeductWindows").checked = cal.deduct_window_openings;

  const activeVar = getActiveVariant();
  const cost = activeVar?.cost_summary;
  if (!cost) return;

  $("#estimateKpiRow").innerHTML = `
    <div>
      <div class="eyebrow">ESTIMATED GRAND TOTAL (INCL. 5% CONTINGENCY)</div>
      <div class="ledger-total-val">${fmtINR(cost.grand_total)}</div>
    </div>
    <div class="ledger-metrics-strip">
      <div>
        <div class="eyebrow">MATERIAL SUBTOTAL</div>
        <div class="ledger-metric-val">${fmtINR(cost.subtotal_material_cost)}</div>
      </div>
      <div>
        <div class="eyebrow">LABOR SUBTOTAL</div>
        <div class="ledger-metric-val">${fmtINR(cost.subtotal_labor_cost)}</div>
      </div>
      <div>
        <div class="eyebrow">SCALE (${cost.calibration_method})</div>
        <div class="ledger-metric-val">${cost.calibration_scale_px_per_ft} px/ft</div>
      </div>
    </div>`;

  const areaTbody = $("#areaTable tbody");
  const areaOv = activeVar.area_overrides || {};
  areaTbody.innerHTML = (cost.area_breakdown || [])
    .map((a) => {
      const ov = areaOv[a.region_id] || {};
      const isRail = a.component_type === "balconies" || a.component_type === "parapet_walls";
      return `
      <tr>
        <td><strong>${a.label}</strong></td>
        <td class="small muted">${COMP_LABELS[a.component_type] || a.component_type}</td>
        <td class="num">${a.gross_area_sqft}</td>
        <td class="num">${a.deduction_sqft}</td>
        <td class="num"><strong>${a.net_area_sqft}</strong></td>
        <td class="num">${a.linear_rft}</td>
        <td class="num">
          <input type="number" class="inline-num area-ov-input" data-reg="${a.region_id}" data-kind="${isRail ? "rft" : "sqft"}"
            placeholder="${isRail ? a.linear_rft : a.net_area_sqft}"
            value="${isRail ? (ov.manual_length_rft ?? "") : (ov.manual_area_sqft ?? "")}" />
        </td>
      </tr>`;
    })
    .join("");

  $$(".area-ov-input").forEach((inp) => {
    inp.addEventListener("change", async () => {
      const rid = inp.dataset.reg;
      const val = inp.value.trim() === "" ? null : Number(inp.value);
      activeVar.area_overrides = activeVar.area_overrides || {};
      activeVar.area_overrides[rid] = activeVar.area_overrides[rid] || { region_id: rid };
      if (inp.dataset.kind === "rft") activeVar.area_overrides[rid].manual_length_rft = val;
      else activeVar.area_overrides[rid].manual_area_sqft = val;
      await recalculateEstimateOnly();
    });
  });

  // Proportional Category Cost Bars (track fill width reflects share_pct!)
  $("#categoryBars").innerHTML = (cost.category_summary || [])
    .map((c) => {
      const matShare = c.total_cost > 0 ? (c.material_cost / c.total_cost) * 100 : 50;
      const trackPct = Math.max(8, Math.min(100, c.share_pct));
      return `
      <div class="cat-bar-item">
        <div class="cat-bar-head">
          <span>${c.display_name} (${c.share_pct}%)</span>
          <span class="num">${fmtINR(c.total_cost)}</span>
        </div>
        <div class="bar-track" title="Material: ${fmtINR(c.material_cost)} | Labor: ${fmtINR(c.labor_cost)}">
          <div class="bar-fill-wrap" style="width:${trackPct}%">
            <div class="bar-mat" style="width:${matShare}%"></div>
            <div class="bar-lab" style="width:${100 - matShare}%"></div>
          </div>
        </div>
        <div class="small muted" style="font-family:var(--font-mono);font-size:0.7rem;">
          MAT ${fmtINR(c.material_cost)} &bull; LAB ${fmtINR(c.labor_cost)}
        </div>
      </div>`;
    })
    .join("");

  const costTbody = $("#costTable tbody");
  costTbody.innerHTML = (cost.line_items || [])
    .map(
      (item) => `
      <tr>
        <td><strong>${item.region_label}</strong></td>
        <td>
          <div>${item.material_name}</div>
          <div class="small muted">${item.coverage_note}</div>
        </td>
        <td class="num">${item.quantity_unit === "rft" ? item.linear_rft : item.net_area_sqft} ${item.quantity_unit}</td>
        <td class="num"><input type="number" class="inline-num rate-edit" data-key="${item.material_id}" data-field="wastage_pct" value="${item.wastage_pct}" step="1" min="0" max="40" /></td>
        <td class="num"><strong>${item.purchase_units}</strong> <span class="small muted">${item.purchase_unit_name.split("(")[0].trim()}</span></td>
        <td class="num"><input type="number" class="inline-num rate-edit" data-key="${item.material_id}" data-field="material_rate_per_sqft" value="${item.material_rate}" step="5" min="0" /></td>
        <td class="num"><input type="number" class="inline-num rate-edit" data-key="${item.material_id}" data-field="labor_rate_per_sqft" value="${item.labor_rate}" step="5" min="0" /></td>
        <td class="num">${fmtINR(item.material_cost)}</td>
        <td class="num">${fmtINR(item.labor_cost)}</td>
        <td class="num"><strong>${fmtINR(item.total_cost)}</strong></td>
      </tr>`
    )
    .join("");

  $$(".rate-edit").forEach((inp) => {
    inp.addEventListener("change", async () => {
      const key = inp.dataset.key;
      const field = inp.dataset.field;
      activeVar.rate_overrides = activeVar.rate_overrides || {};
      activeVar.rate_overrides[key] = activeVar.rate_overrides[key] || {};
      activeVar.rate_overrides[key][field] = Number(inp.value);
      await recalculateEstimateOnly();
    });
  });
}

async function saveCalibrationAndRecalc() {
  const refType = $("#calibRefType").value;
  const payload = {
    reference_type: refType,
    reference_real_height_ft: Number($("#calibRefHeightFt").value) || 4.0,
    building_width_ft: $("#calibBuildingWidth").value ? Number($("#calibBuildingWidth").value) : null,
    stories: Number($("#calibStories").value) || 2,
    perspective_factor: Number($("#calibPerspective").value) || 1.08,
    deduct_window_openings: $("#calibDeductWindows").checked,
  };
  try {
    const res = await apiJson(`/api/projects/${state.project.id}/calibration`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ calibration: payload }),
    });
    state.project = res.project;
    renderEstimationStage();
    showAlert("Calibration & surface areas updated.", true);
  } catch (e) {
    showAlert("Calibration update failed: " + e.message);
  }
}

async function recalculateEstimateOnly() {
  const activeVar = getActiveVariant();
  if (!activeVar) return;
  try {
    const res = await apiJson(`/api/projects/${state.project.id}/variants/estimate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        variant_id: activeVar.id,
        rate_overrides: activeVar.rate_overrides || {},
        area_overrides: activeVar.area_overrides || {},
      }),
    });
    state.project = res.project;
    renderEstimationStage();
  } catch (e) {
    showAlert("Recalculation failed: " + e.message);
  }
}

/* ---------------- STAGE 5: REPORT & MODALS ---------------- */
function renderReportStage() {
  if (!state.project) return;
  const activeVar = getActiveVariant();
  const cost = activeVar?.cost_summary || {};
  $("#reportPreviewArea").innerHTML = `
    <div class="side-by-side" style="border-radius:4px;margin-bottom:16px;">
      <div class="sbs-pane">
        <span class="sbs-label">BEFORE</span>
        <img src="${state.project.original_image_url}" alt="Original" />
      </div>
      <div class="sbs-pane">
        <span class="sbs-label">AFTER (${activeVar?.name || ""})</span>
        <img src="${activeVar?.rendered_image_url || state.project.original_image_url}" alt="Redesigned" />
      </div>
    </div>
    <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:14px;margin-bottom:14px;padding-bottom:12px;border-bottom:1px solid var(--border);">
      <div><span class="eyebrow">PROJECT</span><br /><strong>${state.project.name}</strong></div>
      <div><span class="eyebrow">CALIBRATION</span><br />${cost.calibration_method || "Standard"} (${cost.calibration_scale_px_per_ft || "-"} px/ft)</div>
      <div><span class="eyebrow">GRAND TOTAL</span><br /><strong class="serif-figure" style="color:var(--accent);">${fmtINR(cost.grand_total)}</strong></div>
    </div>
    <table class="data-table ledger-table">
      <thead>
        <tr><th>Section</th><th>Material</th><th class="num">Order Quantity</th><th class="num">Total Cost</th></tr>
      </thead>
      <tbody>
        ${(cost.line_items || [])
          .map(
            (i) => `<tr>
              <td>${i.region_label}</td>
              <td>${i.material_name}</td>
              <td class="num">${i.purchase_units} ${i.purchase_unit_name}</td>
              <td class="num"><strong>${fmtINR(i.total_cost)}</strong></td>
            </tr>`
          )
          .join("")}
      </tbody>
    </table>
    <p class="small muted" style="margin-top:14px;">
      Advisory Notice: Estimates are generated for pre-construction planning using single-view perspective calibration.
      Verify final on-site tape measurements and surface preparation scope with your contractor.
    </p>`;
}

async function openSavedProjectsModal() {
  $("#projectsModal").classList.remove("hidden");
  const listEl = $("#savedProjectsList");
  listEl.innerHTML = "<p class='muted'>Loading saved projects...</p>";
  try {
    const res = await apiJson("/api/projects");
    const projects = res.projects || [];
    if (!projects.length) {
      listEl.innerHTML = "<p class='muted'>No saved projects yet. Upload a photo or choose a study to start.</p>";
      return;
    }
    listEl.innerHTML = projects
      .map(
        (p) => `
      <div class="saved-proj-row">
        <div class="saved-proj-left">
          <img src="${p.active_rendered_url || p.original_image_url}" alt="${p.name}" />
          <div>
            <div style="font-weight:600;">${p.name}</div>
            <div class="small muted" style="font-family:var(--font-mono);font-size:0.7rem;">
              ${p.regions_count} planes &bull; ${p.variants_count} variants &bull; ${fmtINR(p.grand_total)}
            </div>
          </div>
        </div>
        <div style="display:flex;gap:6px;">
          <button class="btn btn-ink btn-sm load-proj-btn" data-id="${p.id}">Open</button>
          <button class="btn btn-danger btn-sm del-proj-btn" data-id="${p.id}">Delete</button>
        </div>
      </div>`
      )
      .join("");

    $$(".load-proj-btn").forEach((b) => {
      b.addEventListener("click", async () => {
        const data = await apiJson(`/api/projects/${b.dataset.id}`);
        $("#projectsModal").classList.add("hidden");
        onProjectLoaded(data.project);
      });
    });
    $$(".del-proj-btn").forEach((b) => {
      b.addEventListener("click", async () => {
        await apiJson(`/api/projects/${b.dataset.id}`, { method: "DELETE" });
        openSavedProjectsModal();
      });
    });
  } catch (e) {
    listEl.innerHTML = `<p class="fail-tag">${e.message}</p>`;
  }
}

async function loadDocTab(docKey) {
  $$(".docs-tabs .chip").forEach((c) => c.classList.toggle("active", c.dataset.doc === docKey));
  $("#docsContent").textContent = "Loading...";
  try {
    const res = await apiJson(`/api/docs/${docKey}`);
    $("#docsContent").textContent = res.markdown;
  } catch (e) {
    $("#docsContent").textContent = "Error loading documentation: " + e.message;
  }
}

/* ---------------- EVENT WIRING ---------------- */
function bindEvents() {
  $$(".step-btn").forEach((b) => b.addEventListener("click", () => goToStep(Number(b.dataset.step))));

  $("#btnBrowseFile").addEventListener("click", () => $("#fileInput").click());
  $("#fileInput").addEventListener("change", (e) => {
    if (e.target.files[0]) uploadImageFile(e.target.files[0]);
  });

  const dz = $("#dropZone");
  dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    if (e.dataTransfer.files[0]) uploadImageFile(e.dataTransfer.files[0]);
  });

  $("#btnToggleDrawMode").addEventListener("click", () => {
    state.drawMode = !state.drawMode;
    $("#btnToggleDrawMode").textContent = state.drawMode ? "Drag on photo to draw..." : "+ Draw Region";
    renderRegionSvg();
  });
  $("#btnSaveRegions").addEventListener("click", saveRegionsAndContinue);
  setupSvgInteractions();

  $("#variantSelect").addEventListener("change", async (e) => {
    const res = await apiJson(`/api/projects/${state.project.id}/active-variant`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ variant_id: e.target.value }),
    });
    state.project = res.project;
    const v = getActiveVariant();
    state.draftAssignments = JSON.parse(JSON.stringify(v?.assignments || []));
    renderStudioStage();
  });

  $("#btnApplyRender").addEventListener("click", () => applyMaterialsAndRender(false));
  $("#btnNewVariant").addEventListener("click", () => applyMaterialsAndRender(true));
  $("#btnGoToEstimate").addEventListener("click", () => goToStep(4));
  $("#targetRegionSelect").addEventListener("change", renderMaterialCatalog);

  $$("#categoryChips .chip").forEach((c) => {
    c.addEventListener("click", () => {
      state.catFilter = c.dataset.cat;
      $$("#categoryChips .chip").forEach((x) => x.classList.toggle("active", x === c));
      renderMaterialCatalog();
    });
  });

  $$(".mode-btn").forEach((b) => {
    b.addEventListener("click", () => {
      state.viewMode = b.dataset.mode;
      $$(".mode-btn").forEach((x) => x.classList.toggle("active", x === b));
      updateCompareViewport();
    });
  });
  setupCompareSlider();

  $("#calibRefType").addEventListener("change", () => {
    const def = state.referenceDefaults[$("#calibRefType").value];
    if (def) $("#calibRefHeightFt").value = def.height_ft;
  });
  $("#btnRecalcCalib").addEventListener("click", saveCalibrationAndRecalc);
  $("#btnProceedReport").addEventListener("click", () => goToStep(5));

  $("#btnDownloadPdf").addEventListener("click", () => {
    const v = getActiveVariant();
    if (!state.project || !v) return;
    window.location.href = `/api/projects/${state.project.id}/variants/${v.id}/report.pdf`;
  });
  $("#btnDownloadJson").addEventListener("click", () => {
    if (!state.project) return;
    const blob = new Blob([JSON.stringify(state.project, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${state.project.name.replace(/\s+/g, "_")}.json`;
    a.click();
  });

  $("#btnSavedProjects").addEventListener("click", openSavedProjectsModal);
  $("#closeProjectsModal").addEventListener("click", () => $("#projectsModal").classList.add("hidden"));
  $("#btnDocs").addEventListener("click", () => {
    $("#docsModal").classList.remove("hidden");
    loadDocTab("architecture");
  });
  $("#closeDocsModal").addEventListener("click", () => $("#docsModal").classList.add("hidden"));
  $$(".docs-tabs .chip").forEach((c) => c.addEventListener("click", () => loadDocTab(c.dataset.doc)));
}

window.addEventListener("DOMContentLoaded", init);
