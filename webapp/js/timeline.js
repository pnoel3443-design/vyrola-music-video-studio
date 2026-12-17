/* Magic Timeline — optional collapsible pro multi-track editor (Phase 16).
 * Hidden by default so beginners keep the effortless automatic flow.
 */
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const fr = () => (document.documentElement.lang || "fr").toLowerCase().startsWith("fr");

  const tlState = { projectId: "", data: null, selectedId: "", zoom: 24 /* px/s */ };

  async function apiJson(url, opts) {
    const res = await fetch(url, opts);
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || body.error || `HTTP ${res.status}`);
    return body;
  }

  function currentProjectId() {
    return tlState.projectId || window.vyrolaProjectId || "demo";
  }

  function mountDrawer() {
    if ($("#nx-timeline-drawer")) return;
    const drawer = document.createElement("section");
    drawer.id = "nx-timeline-drawer";
    drawer.className = "nx-tl-drawer";
    drawer.hidden = true;
    drawer.innerHTML = `
      <div class="nx-tl-head">
        <strong>🎞️ Magic Timeline (Pro)</strong>
        <div class="nx-tl-tools">
          <label>${fr() ? "Zoom" : "Zoom"} <input id="nx-tl-zoom" type="range" min="10" max="80" value="24"></label>
          <button type="button" id="nx-tl-undo" class="nx-btn-sm">↶</button>
          <button type="button" id="nx-tl-redo" class="nx-btn-sm">↷</button>
          <button type="button" id="nx-tl-cut" class="nx-btn-sm">✂️ ${fr() ? "Couper" : "Cut"}</button>
          <button type="button" id="nx-tl-fade" class="nx-btn-sm">✨ Fade</button>
          <button type="button" id="nx-tl-del" class="nx-btn-sm">🗑️</button>
          <button type="button" id="nx-tl-close" class="nx-btn-sm">✕</button>
        </div>
      </div>
      <div id="nx-tl-lanes" class="nx-tl-lanes"></div>
      <div class="nx-tl-foot">
        <span id="nx-tl-status"></span>
        <button type="button" id="nx-tl-sync-assemble" class="nx-btn-sm">${fr() ? "Assembler depuis la timeline" : "Assemble from timeline"}</button>
      </div>
    `;
    document.body.appendChild(drawer);

    $("#nx-tl-zoom").addEventListener("input", (e) => { tlState.zoom = Number(e.target.value); render(); });
    $("#nx-tl-close").addEventListener("click", () => { drawer.hidden = true; });
    $("#nx-tl-undo").addEventListener("click", async () => {
      tlState.data = await apiJson(`/api/vyrola/timeline/${encodeURIComponent(currentProjectId())}/undo`, { method: "POST" });
      render();
    });
    $("#nx-tl-redo").addEventListener("click", async () => {
      tlState.data = await apiJson(`/api/vyrola/timeline/${encodeURIComponent(currentProjectId())}/redo`, { method: "POST" });
      render();
    });
    $("#nx-tl-cut").addEventListener("click", async () => {
      if (!tlState.selectedId || !tlState.data) return;
      let item = null;
      for (const tr of tlState.data.tracks) for (const it of tr.items) if (it.id === tlState.selectedId) item = it;
      if (!item || item.duration < 0.4) return;
      tlState.data = await apiJson(`/api/vyrola/timeline/${encodeURIComponent(currentProjectId())}/cut`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item_id: item.id, split_at: item.start + item.duration / 2 }),
      });
      render();
    });
    $("#nx-tl-fade").addEventListener("click", async () => {
      if (!tlState.selectedId) return;
      tlState.data = await apiJson(`/api/vyrola/timeline/${encodeURIComponent(currentProjectId())}/transition`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item_id: tlState.selectedId, transition: "fade", seconds: 0.25 }),
      });
      render();
    });
    $("#nx-tl-del").addEventListener("click", async () => {
      if (!tlState.selectedId) return;
      tlState.data = await apiJson(`/api/vyrola/timeline/${encodeURIComponent(currentProjectId())}/item/${encodeURIComponent(tlState.selectedId)}`, { method: "DELETE" });
      tlState.selectedId = "";
      render();
    });
    $("#nx-tl-sync-assemble").addEventListener("click", async () => {
      const st = $("#nx-tl-status");
      try {
        if (st) st.textContent = fr() ? "Assemblage…" : "Assembling…";
        const payload = await apiJson(`/api/vyrola/timeline/${encodeURIComponent(currentProjectId())}/compile`);
        if (!payload.clips || !payload.clips.length) {
          if (st) st.textContent = fr() ? "Aucun clip vidéo dans la piste Vidéo." : "No video clip in Video track.";
          return;
        }
        const res = await apiJson("/api/vyrola/montage", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (st) st.innerHTML = `✓ <a href="${res.download_url}" download>${res.output}</a>`;
      } catch (err) {
        if (st) st.textContent = `⚠ ${err.message}`;
      }
    });
  }

  function render() {
    const host = $("#nx-tl-lanes");
    if (!host || !tlState.data) return;
    $("#nx-tl-undo").disabled = !tlState.data.can_undo;
    $("#nx-tl-redo").disabled = !tlState.data.can_redo;
    const totalPx = Math.max(600, Math.ceil((tlState.data.duration + 10) * tlState.zoom));
    host.innerHTML = (tlState.data.tracks || []).map((tr) => {
      const itemsHtml = (tr.items || []).map((it) => {
        const left = Math.round(it.start * tlState.zoom);
        const width = Math.max(24, Math.round(it.duration * tlState.zoom));
        const sel = it.id === tlState.selectedId ? " is-selected" : "";
        const lock = it.locked || tr.locked ? " is-locked" : "";
        const fade = it.transition === "fade" ? " ✦" : "";
        return `<div class="nx-tl-item nx-tl-${tr.id}${sel}${lock}" data-id="${it.id}" style="left:${left}px;width:${width}px" title="${it.label} (${it.start}s · ${it.duration}s)">${it.label}${fade}</div>`;
      }).join("");
      return `<div class="nx-tl-row">
        <div class="nx-tl-label">
          <span>${fr() ? tr.label_fr : tr.label_en}</span>
          <button type="button" class="nx-tl-lock" data-track="${tr.id}" data-locked="${tr.locked ? "1" : "0"}">${tr.locked ? "🔒" : "🔓"}</button>
        </div>
        <div class="nx-tl-track" style="width:${totalPx}px">${itemsHtml}</div>
      </div>`;
    }).join("");

    host.querySelectorAll(".nx-tl-item").forEach((el) => {
      el.addEventListener("click", () => { tlState.selectedId = el.dataset.id; render(); });
    });
    host.querySelectorAll(".nx-tl-lock").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const next = btn.dataset.locked !== "1";
        tlState.data = await apiJson(`/api/vyrola/timeline/${encodeURIComponent(currentProjectId())}/lock`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ track_id: btn.dataset.track, locked: next }),
        });
        render();
      });
    });
  }

  window.vyrolaTimeline = {
    async open(projectId) {
      if (projectId) tlState.projectId = projectId;
      mountDrawer();
      const drawer = $("#nx-timeline-drawer");
      drawer.hidden = false;
      tlState.data = await apiJson(`/api/vyrola/timeline/${encodeURIComponent(currentProjectId())}`);
      render();
    },
    close() {
      const drawer = $("#nx-timeline-drawer");
      if (drawer) drawer.hidden = true;
    },
  };
  document.addEventListener("vyrola:toggle-timeline", (ev) => {
    const drawer = $("#nx-timeline-drawer");
    if (drawer && !drawer.hidden) window.vyrolaTimeline.close();
    else window.vyrolaTimeline.open(ev?.detail?.projectId || "");
  });
})();
