// Magic Create — the simple mode (Phase 3). CONFIGURATION → STORYBOARD → VIDEO.
// Every action wires to the real VYROLA/Mondo endpoints; nothing is simulated.

import { $, api, notice, upload } from "./core.js";
import { t } from "./i18n.js";

const state = {
  mode: "magic",
  step: "config",
  projectId: "",
  song: "",
  songDuration: 0,
  spanStart: 0,
  spanEnd: 0,
  analysisId: "",
  scenarioId: "",
  scenario: null,
  singerId: "",
  selectedScene: -1,
  busy: false,
  pollTimer: null,
  quote: null
};

// Bilingual card data (fr/en) — simple language, no technical jargon.
const TYPES = [
  { id: "cinematic", fr: "Clip musical cinématographique", en: "Cinematic music video", direction: "cinematic music video, film stills, anamorphic light" },
  { id: "performance", fr: "Chanteur en performance", en: "Singer performance", direction: "live performance music video, stage energy, close-ups of the singer" },
  { id: "concert", fr: "Concert avec orchestre", en: "Concert with orchestra", direction: "symphonic concert film, grand theatre, orchestra and soloist" },
  { id: "narrative", fr: "Clip narratif", en: "Story-driven video", direction: "narrative music video, story arc, cinematic scenes" },
  { id: "romantic", fr: "Clip romantique", en: "Romantic video", direction: "romantic music video, tenderness, golden-hour intimacy" },
  { id: "fantasy", fr: "Clip fantastique", en: "Fantasy video", direction: "fantasy music video, mythical worlds, dramatic light" },
  { id: "christmas", fr: "Clip de Noël", en: "Christmas video", direction: "christmas music video, warm lights, festive magic" },
  { id: "artistic", fr: "Clip artistique", en: "Artistic video", direction: "artistic music video, bold composition, gallery aesthetics" },
  { id: "custom", fr: "Création personnalisée", en: "Custom creation", direction: "creative music video" }
];

const STYLES = [
  { id: "photorealistic", fr: "Photoréaliste", en: "Photorealistic", direction: "photorealistic photography, natural texture" },
  { id: "cinematic", fr: "Cinématographique", en: "Cinematic", direction: "cinematic film look, anamorphic, rich grade" },
  { id: "3d", fr: "Animation 3D", en: "3D animation", direction: "high-end 3D animation, stylised rendering" },
  { id: "cartoon", fr: "Dessin animé", en: "Cartoon", direction: "colourful cartoon animation, clean line art" },
  { id: "fantasy", fr: "Fantastique", en: "Fantasy", direction: "fantasy art direction, magical atmosphere" },
  { id: "fairy", fr: "Féérique", en: "Fairy-tale", direction: "fairy-tale aesthetics, soft glowing light" },
  { id: "vintage", fr: "Vintage", en: "Vintage", direction: "vintage film stock, grain, nostalgic colour" },
  { id: "custom", fr: "Personnalisé", en: "Custom", direction: "art-directed photography" }
];

const FORMATS = [
  { id: "9:16", label: "9:16", fr: "TikTok, Reels et Shorts", en: "TikTok, Reels & Shorts", w: 9, h: 16 },
  { id: "16:9", label: "16:9", fr: "YouTube et cinéma", en: "YouTube & cinema", w: 16, h: 9 },
  { id: "1:1", label: "1:1", fr: "Réseaux sociaux", en: "Social feeds", w: 1, h: 1 },
  { id: "4:5", label: "4:5", fr: "Publications sociales", en: "Social posts", w: 4, h: 5 }
];

const DURATIONS = [
  { id: "10", seconds: 10 }, { id: "15", seconds: 15 },
  { id: "30", seconds: 30 }, { id: "60", seconds: 60 },
  { id: "custom", seconds: 0 }, { id: "full", seconds: -1 }
];

function lang() {
  return (document.documentElement.lang || "en") === "fr" ? "fr" : "en";
}

function pick(entry) {
  return entry[lang()] || entry.en;
}

function fmt(seconds) {
  const s = Math.max(0, Math.round(seconds || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function setBusy(button, busy, labelKey, defaultLabel) {
  if (!button) return;
  button.disabled = busy;
  if (busy) button.textContent = t("status.working", "Action en cours…");
  else if (defaultLabel) button.textContent = defaultLabel;
}

function saveState(message) {
  const stamp = new Date().toLocaleTimeString();
  const box = $("#magic-save-state");
  if (box) box.textContent = `${t("magic.saved_at", "Enregistré à")} ${stamp}`;
  if (message) notice(message);
  if (!state.projectId) return;
  api("/api/vyrola/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      id: state.projectId,
      title: $("#scenario-title")?.value || "Magic Create",
      mode: state.mode,
      step: state.step,
      song: state.song,
      singer_id: state.singerId,
      scenario_id: state.scenarioId,
      scenario: state.scenario,
      settings: {
        type: state.type, style: state.style, format: state.format,
        duration: state.duration, spanStart: state.spanStart, spanEnd: state.spanEnd,
        lyrics: $("#magic-lyrics")?.value || ""
      }
    })
  }).catch(() => {});
}

// ---------------------------------------------------------------- mode
function applyMode(mode) {
  state.mode = mode;
  try { localStorage.setItem("vyrola-mode", mode); } catch {}
  const magic = $("#panel-magic");
  const sidebar = document.querySelector(".shell > aside");
  const pro = $("#mode-pro"), magicBtn = $("#mode-magic");
  if (!magic) return;
  if (mode === "magic") {
    magic.hidden = false;
    document.querySelectorAll("main > .panel:not(#panel-magic), main > .form-grid, main > section:not(#panel-magic)")
      .forEach(node => { node.hidden = true; });
    if (sidebar) sidebar.style.display = "none";
    if (magicBtn) magicBtn.classList.add("active");
    if (pro) pro.classList.remove("active");
  } else {
    magic.hidden = true;
    document.querySelectorAll("main > .panel:not(#panel-magic), main > section:not(#panel-magic)")
      .forEach(node => { node.hidden = false; });
    document.querySelectorAll("main > .form-grid").forEach(node => { node.hidden = false; });
    if (sidebar) sidebar.style.display = "";
    if (pro) pro.classList.add("active");
    if (magicBtn) magicBtn.classList.remove("active");
    // restore whatever panel the navigation had selected
    const active = document.querySelector(".nav.active");
    if (active) active.click();
    else document.querySelector(".nav")?.click();
  }
  saveState();
}

// ---------------------------------------------------------------- steps
function showStep(step) {
  state.step = step;
  const map = { config: "#magic-step-config", storyboard: "#magic-step-storyboard", video: "#magic-step-video" };
  for (const [key, selector] of Object.entries(map)) {
    const node = $(selector);
    if (node) node.hidden = key !== step;
  }
  document.querySelectorAll(".magic-step-chip").forEach(chip => {
    chip.classList.toggle("active", chip.dataset.step === step);
  });
  if (step === "storyboard") renderScenes();
  if (step === "video") refreshVideoStep();
  saveState();
}

// ---------------------------------------------------------------- config
async function initDrop() {
  const drop = $("#magic-drop");
  const input = $("#magic-song-input");
  if (!drop || !input) return;
  drop.onclick = () => input.click();
  input.onchange = () => { if (input.files.length) importSong(input.files[0]); };
  drop.ondragover = event => { event.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = event => {
    event.preventDefault();
    drop.classList.remove("over");
    if (event.dataTransfer.files.length) importSong(event.dataTransfer.files[0]);
  };
}

async function importSong(file) {
  if (state.busy) return;
  try {
    state.busy = true;
    $("#magic-drop").textContent = t("scenario.uploading", "Importation en cours…");
    const filename = await upload(file, "song");
    state.song = filename;
    const audio = $("#magic-audio");
    audio.src = `/api/uploads/song/${encodeURIComponent(filename)}`;
    audio.hidden = false;
    audio.onloadedmetadata = () => {
      state.songDuration = audio.duration || 0;
      state.spanStart = 0;
      state.spanEnd = state.songDuration;
      $("#magic-song-meta").hidden = false;
      $("#magic-span-row").hidden = false;
      $("#magic-song-name").textContent = file.name;
      $("#magic-song-duration").textContent = fmt(state.songDuration);
      $("#magic-start").value = "0";
      $("#magic-end").value = String(Math.round(state.songDuration * 10) / 10);
      renderDurations();
      drawWaveform(filename);
    };
    $("#magic-drop").textContent = `${file.name} ✓`;
    saveState(`✓ ${file.name}`);
  } catch (error) {
    notice(String(error?.message || error));
    $("#magic-drop").textContent = pick({ fr: "Glissez votre fichier ici (MP3, WAV, FLAC, M4A) — ou cliquez pour choisir", en: "Drop your file here (MP3, WAV, FLAC, M4A) — or click to choose" });
  } finally {
    state.busy = false;
  }
}

async function drawWaveform(filename) {
  const canvas = $("#magic-waveform");
  if (!canvas) return;
  canvas.hidden = false;
  try {
    const response = await api(`/api/waveform?song=${encodeURIComponent(filename)}`);
    const data = await response.json();
    const ctx = canvas.getContext("2d");
    const width = canvas.width = canvas.clientWidth || 600;
    const height = canvas.height;
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--v-electric") || "#2f6bff";
    const peaks = data.peaks || [];
    for (let x = 0; x < width; x += 2) {
      const peak = peaks[Math.floor((x / width) * peaks.length)] || 0;
      ctx.fillRect(x, height / 2 - peak * height / 2, 1.5, Math.max(1, peak * height));
    }
  } catch {}
}

function renderSingerCards() {
  const box = $("#magic-singer-cards");
  if (!box) return;
  box.innerHTML = "";
  api("/api/vyrola/singers").then(r => r.json()).then(data => {
    for (const singer of data.singers || []) {
      const card = document.createElement("button");
      card.type = "button";
      card.className = "magic-singer-card" + (singer.id === state.singerId ? " selected" : "");
      const ref = (singer.references || [])[0];
      const src = typeof ref === "string"
        ? `/api/vyrola/singers/${encodeURIComponent(singer.id)}/references/${encodeURIComponent(ref)}`
        : "";
      card.innerHTML = (src ? `<img src="${src}" alt="">` : `<div class="magic-singer-avatar">${singer.name.slice(0, 1)}</div>`) +
        `<span>${singer.name}</span>`;
      card.onclick = () => {
        state.singerId = singer.id;
        renderSingerCards();
        saveState();
      };
      box.append(card);
    }
    if (!(data.singers || []).length) {
      box.innerHTML = `<div class="muted">${t("singers.empty", "No singers yet — create your first one.")}</div>`;
    }
  }).catch(() => {});
}

function renderCardRow(targetId, entries, stateKey) {
  const box = $(targetId);
  if (!box) return;
  box.innerHTML = "";
  for (const entry of entries) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "magic-choice-card" + (state[stateKey] === entry.id ? " selected" : "");
    card.textContent = pick(entry);
    card.onclick = () => {
      state[stateKey] = entry.id;
      renderCardRow(targetId, entries, stateKey);
      saveState();
    };
    box.append(card);
  }
}

function renderFormats() {
  const box = $("#magic-formats");
  if (!box) return;
  box.innerHTML = "";
  for (const entry of FORMATS) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "magic-format-card" + (state.format === entry.id ? " selected" : "");
    card.innerHTML = `<div class="format-preview" style="aspect-ratio:${entry.w}/${entry.h}"></div>
      <strong>${entry.label}</strong><small>${pick(entry)}</small>`;
    card.onclick = () => {
      state.format = entry.id;
      renderFormats();
      saveState();
    };
    box.append(card);
  }
}

function renderDurations() {
  const box = $("#magic-durations");
  if (!box) return;
  box.innerHTML = "";
  const total = state.spanEnd - state.spanStart || state.songDuration || 0;
  for (const entry of DURATIONS) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "magic-chip" + (state.duration === entry.id ? " selected" : "");
    const label = entry.id === "full" ? (lang() === "fr" ? "Chanson complète" : "Full song")
      : entry.id === "custom" ? (lang() === "fr" ? "Personnalisée" : "Custom")
        : `${entry.seconds}s`;
    chip.textContent = label;
    if (entry.seconds > 0 && total > 0 && entry.seconds > total) {
      chip.disabled = true;
      chip.title = lang() === "fr"
        ? `Indisponible — la sélection dure ${fmt(total)}`
        : `Unavailable — the selection is ${fmt(total)} long`;
    }
    chip.onclick = () => {
      state.duration = entry.id;
      $("#magic-custom-duration-row").hidden = entry.id !== "custom";
      renderDurations();
      saveState();
    };
    box.append(chip);
  }
  const note = $("#magic-duration-note");
  if (note && total > 0) {
    note.textContent = lang() === "fr"
      ? `Durées réellement disponibles sur votre sélection : jusqu'à ${fmt(total)}.`
      : `Durations actually available for your selection: up to ${fmt(total)}.`;
  }
}

function renderConfig() {
  renderSingerCards();
  renderCardRow("#magic-types", TYPES, "type");
  renderCardRow("#magic-styles", STYLES, "style");
  renderFormats();
  renderDurations();
}

// ---------------------------------------------------------------- create
async function createStoryboard() {
  if (state.busy) return;
  const button = $("#magic-create-storyboard");
  const status = $("#magic-config-status");
  try {
    if (!state.song) {
      notice(t("magic.no_song", "Import your song first."));
      return;
    }
    state.busy = true;
    setBusy(button, true);
    if (status) status.textContent = t("magic.creating", "Analysing the music and building your storyboard…");

    const lyrics = $("#magic-instrumental")?.checked ? "" : ($("#magic-lyrics")?.value || "");
    const type = TYPES.find(entry => entry.id === state.type) || TYPES[0];
    const style = STYLES.find(entry => entry.id === state.style) || STYLES[1];
    const decor = type.direction;
    const styleDirection = `${style.direction}; ${type.direction}`;

    const analysisResponse = await api("/api/vyrola/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ song: state.song, lyrics, beats_per_bar: 4 })
    });
    const analysis = await analysisResponse.json();
    state.analysisId = analysis.id;

    const scenarioResponse = await api("/api/vyrola/scenario", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        analysis_id: state.analysisId,
        title: `${pick(type)} — ${new Date().toLocaleDateString()}`,
        singer_id: state.singerId,
        style_direction: styleDirection,
        decor,
        use_ollama: true,
        target_scene_seconds: state.duration === "full" ? 8 : 6
      })
    });
    const scenario = await scenarioResponse.json();
    state.scenarioId = scenario.id;
    state.scenario = scenario.scenario;
    saveState();
    if (status) status.textContent = t("magic.created", "Storyboard ready — review your scenes below.");
    notice(`✓ ${t("magic.created", "Storyboard ready")}`);
    showStep("storyboard");
  } catch (error) {
    notice(String(error?.message || error));
    if (status) status.textContent = String(error?.message || error);
  } finally {
    state.busy = false;
    setBusy(button, false, null, t("magic.create_storyboard", "CREATE MY STORYBOARD"));
  }
}

// ---------------------------------------------------------------- storyboard
function sceneCard(scene, index) {
  const card = document.createElement("article");
  card.className = "magic-scene-card" + (scene.locked ? " locked" : "");
  card.id = `magic-scene-${index}`;

  const head = document.createElement("div");
  head.className = "magic-scene-head";
  head.innerHTML = `<span class="magic-scene-number">${scene.number ?? index + 1}</span>
    <div class="magic-scene-times">⏱ ${fmt(scene.start_second)} → ${fmt(scene.end_second)}
      <small>(${scene.duration ?? "?"}s)</small></div>
    <div class="magic-scene-chips">
      <span class="vyrola-chip">🎭 ${scene.characters || "—"}</span>
      <span class="vyrola-chip">🖼 ${scene.decor || "—"}</span>
      <span class="vyrola-chip">🎬 ${scene.shot_scale || ""}</span>
      <span class="vyrola-chip">🎥 ${scene.camera || ""}</span>
      <span class="vyrola-chip">💡 ${scene.emotion?.fr || scene.mood_fr || ""} / ${scene.emotion?.en || scene.mood_en || ""}</span>
      <span class="vyrola-chip">⚙ ${scene.state || "planned"} · ${scene.generation_state === "generated"
        ? (lang() === "fr" ? "générée" : "generated")
        : t("magic.not_generated", "Not generated yet")}</span>
      ${scene.locked ? `<span class="vyrola-chip vyrola-lock-chip">🔒</span>` : ""}
    </div>`;

  const imageBox = document.createElement("div");
  imageBox.className = "magic-scene-image";
  if (scene.thumbnail) {
    const img = document.createElement("img");
    img.src = scene.thumbnail;
    img.alt = "";
    imageBox.append(img);
  } else {
    imageBox.classList.add("empty");
    imageBox.textContent = t("magic.descriptive_card", "Descriptive storyboard card — no image rendered yet");
  }

  const body = document.createElement("div");
  body.className = "magic-scene-body";
  body.innerHTML = `<p class="magic-scene-action">${scene.action || ""}</p>
    <pre>${scene.prompt || ""}</pre>`;

  const actions = document.createElement("div");
  actions.className = "magic-scene-actions";
  const mk = (labelKey, labelDefault, cls, handler) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = cls;
    button.textContent = t(labelKey, labelDefault);
    button.onclick = handler;
    return button;
  };
  const editBox = document.createElement("div");
  editBox.className = "magic-scene-edit";
  editBox.hidden = true;
  editBox.innerHTML = `<textarea rows="3"></textarea>`;
  editBox.querySelector("textarea").value = scene.prompt || "";
  const saveEdit = mk("magic.save_scene", "Save this scene", "primary", async () => {
    await sceneAction("/api/vyrola/scenario/scene/edit",
      { scenario_id: state.scenarioId, index: scene.index, prompt: editBox.querySelector("textarea").value });
    editBox.hidden = true;
  });
  editBox.append(saveEdit);

  actions.append(
    mk("magic.modify_scene", "Modify", "secondary", () => { editBox.hidden = !editBox.hidden; }),
    mk("magic.regen_scene", "Regenerate", "quiet", () => sceneAction("/api/vyrola/scenario/scene",
      { scenario_id: state.scenarioId, index: scene.index, singer_id: state.singerId })),
    mk("magic.duplicate_scene", "Duplicate", "quiet", () => sceneAction("/api/vyrola/scenario/scene/duplicate",
      { scenario_id: state.scenarioId, index: scene.index, offset: 0 })),
    mk("magic.add_scene", "Add a scene", "quiet", () => sceneAction("/api/vyrola/scenario/scene/add",
      { scenario_id: state.scenarioId, index: scene.index, singer_id: state.singerId })),
    mk("magic.delete_scene", "Delete", "quiet", async () => {
      if (!confirm(lang() === "fr" ? "Supprimer cette scène ?" : "Delete this scene?")) return;
      await sceneAction("/api/vyrola/scenario/scene/delete",
        { scenario_id: state.scenarioId, index: scene.index, offset: 0 });
    }),
    mk(scene.locked ? "magic.unlock_scene" : "magic.lock_scene", scene.locked ? "Unlock" : "Lock", "quiet",
      () => sceneAction("/api/vyrola/scenario/scene/lock",
        { scenario_id: state.scenarioId, index: scene.index, locked: !scene.locked })),
    mk("magic.move_up", "Move earlier", "quiet", () => sceneAction("/api/vyrola/scenario/scene/move",
      { scenario_id: state.scenarioId, index: scene.index, offset: -1 })),
    mk("magic.move_down", "Move later", "quiet", () => sceneAction("/api/vyrola/scenario/scene/move",
      { scenario_id: state.scenarioId, index: scene.index, offset: 1 }))
  );

  card.append(head, imageBox, body, editBox, actions);
  card.addEventListener("click", () => { state.selectedScene = scene.index; renderThumbs(); });
  return card;
}

function renderScenes() {
  const box = $("#magic-scenes");
  if (!box) return;
  box.innerHTML = "";
  const scenes = state.scenario?.scenes || [];
  if (!scenes.length) {
    box.innerHTML = `<div class="muted">${t("scenario.no_scenario", "No scenario yet — analyse a song and press Generate.")}</div>`;
    return;
  }
  scenes.forEach((scene, index) => box.append(sceneCard(scene, index)));
  renderThumbs();
}

async function sceneAction(endpoint, payload) {
  if (state.busy) return;
  try {
    state.busy = true;
    const response = await api(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    state.scenario = data.scenario;
    state.scenarioId = data.id || state.scenarioId;
    renderScenes();
    saveState();
  } catch (error) {
    const message = String(error?.message || error);
    notice(message.includes("locked") ? t("magic.locked_scene", "This scene is locked — unlock it first.") : message);
  } finally {
    state.busy = false;
  }
}

async function runContinuity() {
  const out = $("#magic-continuity-out");
  try {
    const response = await api("/api/vyrola/scenario/continuity", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenario_id: state.scenarioId })
    });
    const report = await response.json();
    out.hidden = false;
    out.innerHTML = `<div class="magic-continuity-disclaimer">⚠ ${report.disclaimer_fr}<br>${report.disclaimer_en}</div>`;
    for (const check of report.checks || []) {
      const line = document.createElement("div");
      line.className = "magic-continuity-line " + check.status;
      line.textContent = `${check.status === "ok" ? "✓" : "△"} ${check.label_fr} / ${check.label_en} — ${check.detail_fr}`;
      out.append(line);
    }
    notice(t("magic.continuity_done", "Continuity report ready"));
  } catch (error) {
    notice(String(error?.message || error));
  }
}

async function undoRedo(kind) {
  try {
    const response = await api(`/api/vyrola/projects/${encodeURIComponent(state.projectId)}/${kind}`, { method: "POST" });
    const data = await response.json();
    if (data.scenario) {
      state.scenario = data.scenario;
      renderScenes();
    }
    notice(t(kind === "undo" ? "magic.undone" : "magic.redone", "OK"));
    saveState();
  } catch (error) {
    notice(String(error?.message || error));
  }
}

// ---------------------------------------------------------------- video
function renderThumbs() {
  const box = $("#magic-thumbs");
  if (!box) return;
  box.innerHTML = "";
  for (const scene of state.scenario?.scenes || []) {
    const thumb = document.createElement("button");
    thumb.type = "button";
    thumb.className = "magic-thumb" + (scene.index === state.selectedScene ? " selected" : "");
    thumb.innerHTML = `<span>${scene.number ?? scene.index + 1}</span>
      <small>${fmt(scene.start_second)}</small>
      <small>${scene.generation_state === "generated" ? "✓" : "…"}</small>`;
    thumb.onclick = () => {
      state.selectedScene = scene.index;
      renderThumbs();
      const playerNote = $("#magic-player-note");
      if (playerNote && scene.generation_state !== "generated") {
        playerNote.textContent = `#${scene.number ?? scene.index + 1} — ${t("magic.not_generated", "Not generated yet")}`;
      }
    };
    box.append(thumb);
  }
  const strip = $("#magic-tl-scenes");
  if (strip) {
    strip.innerHTML = "";
    for (const scene of state.scenario?.scenes || []) {
      const block = document.createElement("div");
      block.className = "tl-block";
      block.style.flexGrow = String(Math.max(1, scene.end_second - scene.start_second));
      block.innerHTML = `<span class="tl-role">${scene.role_en || ""}</span><span class="tl-time">${fmt(scene.start_second)}</span>`;
      strip.append(block);
    }
  }
}

async function refreshVideoStep() {
  renderThumbs();
  const audio = $("#magic-video-audio");
  if (audio && state.song && !audio.src) {
    audio.src = `/api/uploads/song/${encodeURIComponent(state.song)}`;
  }
  // Engine honesty banner
  const banner = $("#magic-engine-banner");
  try {
    const response = await api("/api/vyrola/engine-select");
    const result = await response.json();
    const videoReady = (result.engines || []).some(engine =>
      engine.purpose === "video" && ["installed_tested", "installed_untested"].includes(engine.status));
    if (banner) {
      banner.className = "magic-engine-banner " + (videoReady ? "ready" : "missing");
      banner.textContent = videoReady
        ? `🎛 ${result.mode_note}`
        : t("magic.engine_missing", "No video engine is available on this machine yet…");
    }
    state.videoReady = videoReady;
  } catch {
    if (banner) banner.textContent = t("magic.engine_missing", "No video engine…");
    state.videoReady = false;
  }
  // Pause support honesty
  const pause = $("#magic-pause");
  if (pause) pause.title = t("magic.pause_unsupported", "The current engine does not support pausing a run…");
}

function magicRequestFor(sceneIndex, trimmedSong, seconds) {
  const type = TYPES.find(entry => entry.id === state.type) || TYPES[0];
  const style = STYLES.find(entry => entry.id === state.style) || STYLES[1];
  const scenes = state.scenario?.scenes || [];
  const direction = sceneIndex >= 0 && scenes[sceneIndex]
    ? scenes[sceneIndex].prompt
    : (state.scenario?.synopsis || pick(type));
  return {
    kind: "video",
    title: state.scenario?.title || "Magic Create",
    song: trimmedSong || state.song,
    backend: "local_h3",
    resolution: "768p",
    aspect: state.format || "16:9",
    direction: String(direction).slice(0, 6000),
    style_id: style.id,
    beats_per_bar: 4
  };
}

async function startRender(sceneIndex = -1, seconds = 0) {
  const status = $("#magic-video-status");
  try {
    if (status) status.textContent = t("status.working", "Action en cours…");
    let song = state.song;
    if (seconds > 0) {
      const trimmed = await (await api("/api/vyrola/magic/trim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ song: state.song, start: state.spanStart, seconds })
      })).json();
      song = trimmed.song;
      notice(`✓ ${t("magic.test_trimmed", "Test extract prepared from your song")} (${trimmed.duration}s)`);
    }
    const quote = await (await api("/api/quote", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(magicRequestFor(sceneIndex, song, seconds))
    })).json();
    state.quote = quote;
    const estimate = quote.estimate_usd ?? quote.estimate ?? 0;
    if (!confirm(`${t("magic.quote_ready", "Production estimate ready — confirm to start the real render.")}\n${t("magic.estimate_label", "Estimated time")}: ${quote.time_estimate_minutes ?? "?"} min\n${lang() === "fr" ? "Coût externe estimé" : "Estimated external cost"}: ${estimate}\n\n${t("magic.confirm_render", "Start the render for real?")}`)) {
      if (status) status.textContent = t("magic.quote_ready", "Production estimate ready");
      return;
    }
    await api("/api/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ quote_id: quote.id, consent: true })
    });
    if (status) status.textContent = t("status.working", "Action en cours…");
    pollProgress();
  } catch (error) {
    notice(String(error?.message || error));
    if (status) status.textContent = String(error?.message || error);
  }
}

function pollProgress() {
  if (state.pollTimer) return;
  state.pollTimer = setInterval(async () => {
    try {
      const status = await (await api("/api/status")).json();
      const box = $("#magic-progress");
      const running = status.running ?? status.state === "running";
      const step = status.step || status.phase || "";
      const percent = status.percent ?? status.progress;
      if (box) {
        box.innerHTML = `<div>${running ? "⏳" : "✓"} ${step}</div>` +
          (typeof percent === "number" && percent > 0
            ? `<div class="magic-progress-bar"><div style="width:${Math.min(100, percent)}%"></div></div>`
            : "");
      }
      if (!running && (status.state === "idle" || status.state === "done" || status.finished)) {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
        $("#magic-video-status").textContent = lang() === "fr" ? "Génération terminée." : "Generation finished.";
      }
    } catch {}
  }, 2000);
}

function previewStoryboard() {
  const scenes = state.scenario?.scenes || [];
  const audio = $("#magic-video-audio");
  const note = $("#magic-player-note");
  if (!scenes.length) return;
  const placeholder = $("#magic-player-placeholder");
  if (placeholder) placeholder.hidden = false;
  let banner = document.getElementById("magic-preview-banner");
  if (!banner) {
    banner = document.createElement("div");
    banner.id = "magic-preview-banner";
    banner.className = "magic-preview-banner";
    $("#magic-player-placeholder")?.append(banner);
  }
  const update = () => {
    const time = audio?.currentTime || 0;
    const scene = scenes.find(s => time >= s.start_second && time < s.end_second) || scenes[0];
    banner.innerHTML = `<strong>#${scene.number ?? scene.index + 1} · ${scene.role_fr || scene.role_en || ""}</strong>
      <div>${scene.action || ""}</div><div class="muted">${scene.shot_scale || ""} · ${scene.camera || ""}</div>`;
    if (note) note.textContent = lang() === "fr"
      ? "Aperçu du storyboard synchronisé avec la musique — ce n'est pas une vidéo générée."
      : "Storyboard preview synced to the music — this is not a generated video.";
  };
  audio?.addEventListener("timeupdate", update);
  audio?.play();
  update();
}

async function exportMagic() {
  notice(lang() === "fr"
    ? "Exportez depuis l'onglet Finished Videos (Studio Pro) une fois une vidéo générée. Aucun filigrane, aucun paiement."
    : "Export from the Finished Videos tab (Studio Pro) once a video is generated. No watermark, no payment.");
  applyMode("pro");
  const outputsNav = document.querySelector('.nav[data-panel="outputs"]');
  outputsNav?.click();
}

// ---------------------------------------------------------------- boot
export async function initMagic() {
  try {
    const stored = localStorage.getItem("vyrola-mode");
    state.mode = stored === "pro" ? "pro" : "magic";
    state.projectId = localStorage.getItem("vyrola-magic-project") || `magic-${Date.now().toString(36)}`;
    localStorage.setItem("vyrola-magic-project", state.projectId);
  } catch {}
  state.type = "cinematic";
  state.style = "cinematic";
  state.format = "16:9";
  state.duration = "full";

  $("#mode-magic")?.addEventListener("click", () => applyMode("magic"));
  $("#mode-pro")?.addEventListener("click", () => applyMode("pro"));

  document.querySelectorAll(".magic-step-chip").forEach(chip => {
    chip.addEventListener("click", () => {
      if (chip.dataset.step === "video" && !state.scenario) {
        notice(t("scenario.analyze_first", "Analyse the song first"));
        return;
      }
      showStep(chip.dataset.step);
    });
  });

  await initDrop();
  renderConfig();

  $("#magic-full-song")?.addEventListener("click", () => {
    state.spanStart = 0;
    state.spanEnd = state.songDuration;
    $("#magic-start").value = "0";
    $("#magic-end").value = String(Math.round(state.songDuration * 10) / 10);
    renderDurations();
    saveState();
  });
  $("#magic-start")?.addEventListener("change", event => {
    state.spanStart = Math.max(0, Number(event.target.value) || 0);
    renderDurations();
    saveState();
  });
  $("#magic-end")?.addEventListener("change", event => {
    state.spanEnd = Math.min(state.songDuration, Number(event.target.value) || state.songDuration);
    renderDurations();
    saveState();
  });

  $("#magic-new-singer")?.addEventListener("click", () => {
    const form = $("#magic-singer-form");
    if (form) form.hidden = !form.hidden;
  });
  $("#magic-singer-save")?.addEventListener("click", async () => {
    const name = $("#magic-singer-name")?.value?.trim();
    if (!name) {
      notice(t("magic.need_singer_name", "Give your singer a stage name first."));
      return;
    }
    try {
      const id = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48) || `singer-${Date.now().toString(36)}`;
      await api("/api/vyrola/singers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id, name, gender: "feminine", appearance: name, identity_notes: "", voice: {} })
      });
      const photo = $("#magic-singer-photo")?.files?.[0];
      if (photo) {
        const body = new FormData();
        body.append("file", photo);
        await api(`/api/vyrola/singers/${encodeURIComponent(id)}/references`, { method: "POST", body });
      }
      state.singerId = id;
      renderSingerCards();
      notice(`✓ ${t("magic.singer_created", "Singer created")}`);
      saveState();
    } catch (error) {
      notice(String(error?.message || error));
    }
  });

  $("#magic-lyrics-import")?.addEventListener("click", () => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".txt,.lrc,text/plain";
    input.onchange = async () => {
      const file = input.files?.[0];
      if (!file) return;
      $("#magic-lyrics").value = await file.text();
      saveState();
    };
    input.click();
  });

  $("#magic-create-storyboard")?.addEventListener("click", createStoryboard);
  $("#magic-back-config")?.addEventListener("click", () => showStep("config"));
  $("#magic-validate-video")?.addEventListener("click", () => showStep("video"));
  $("#magic-continuity-btn")?.addEventListener("click", runContinuity);
  $("#magic-undo")?.addEventListener("click", () => undoRedo("undo"));
  $("#magic-redo")?.addEventListener("click", () => undoRedo("redo"));

  $("#magic-gen-scene")?.addEventListener("click", () => {
    if (state.selectedScene < 0) {
      notice(t("magic.select_first", "Choose a scene first (click a card)."));
      return;
    }
    startRender(state.selectedScene, 0);
  });
  $("#magic-gen-all")?.addEventListener("click", () => startRender(-1, 0));
  $("#magic-test-10")?.addEventListener("click", () => startRender(-1, 10));
  $("#magic-test-15")?.addEventListener("click", () => startRender(-1, 15));
  $("#magic-pause")?.addEventListener("click", () => {
    notice(t("magic.pause_unsupported", "The current engine does not support pausing a run; you can cancel and resume later."));
  });
  $("#magic-resume")?.addEventListener("click", async () => {
    try {
      await api("/api/queue/start", { method: "POST" });
      pollProgress();
    } catch (error) {
      notice(String(error?.message || error));
    }
  });
  $("#magic-cancel")?.addEventListener("click", async () => {
    try {
      await api("/api/cancel", { method: "POST" });
      if (state.pollTimer) { clearInterval(state.pollTimer); state.pollTimer = null; }
      $("#magic-video-status").textContent = lang() === "fr" ? "Génération annulée." : "Generation cancelled.";
    } catch (error) {
      notice(String(error?.message || error));
    }
  });
  $("#magic-preview")?.addEventListener("click", previewStoryboard);
  $("#magic-export")?.addEventListener("click", exportMagic);

  // Resume an interrupted session if one exists
  try {
    const resume = await (await api(`/api/vyrola/projects/${encodeURIComponent(state.projectId)}/resume`)).json();
    if (resume?.project?.scenario) {
      state.scenario = resume.project.scenario;
      state.scenarioId = resume.project.scenario_id || state.scenarioId;
      state.song = resume.project.song || "";
      state.singerId = resume.project.singer_id || "";
      if (resume.step && resume.step !== "configuration") showStep(resume.step);
    }
  } catch {}

  applyMode(state.mode);
}

export { state as magicState };
