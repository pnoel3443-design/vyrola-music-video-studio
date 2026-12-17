// Magic Create — the simple mode (Phase 3). CONFIGURATION → STORYBOARD → VIDEO.
// Every action wires to the real VYROLA/Mondo endpoints; nothing is simulated.

import { $, api, notice, upload } from "./core.js";
import { t } from "./i18n.js";

const state = {
  mode: "magic",
  step: "configuration",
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
  previewHandler: null,
  quote: null
};

// Bilingual card data (fr/en) — simple language, no technical jargon.
// Phase 4 — universal studio: music optional, every genre welcome.
const TYPES = [
  { id: "cinematic", fr: "Clip musical cinématographique", en: "Cinematic music video", direction: "cinematic music video, film stills, anamorphic light", music: true },
  { id: "performance", fr: "Chanteur en performance", en: "Singer performance", direction: "live performance music video, stage energy, close-ups of the singer", music: true },
  { id: "concert", fr: "Concert avec orchestre", en: "Concert with orchestra", direction: "symphonic concert film, grand theatre, orchestra and soloist", music: true },
  { id: "narrative", fr: "Clip narratif", en: "Story-driven video", direction: "narrative music video, story arc, cinematic scenes", music: true },
  { id: "romantic", fr: "Clip romantique", en: "Romantic video", direction: "romantic music video, tenderness, golden-hour intimacy", music: true },
  { id: "fantasy", fr: "Clip fantastique", en: "Fantasy video", direction: "fantasy music video, mythical worlds, dramatic light", music: true },
  { id: "christmas", fr: "Clip de Noël", en: "Christmas video", direction: "christmas music video, warm lights, festive magic", music: true },
  { id: "artistic", fr: "Clip artistique", en: "Artistic video", direction: "artistic music video, bold composition, gallery aesthetics", music: true },
  { id: "humoristic", fr: "Vidéo humoristique", en: "Humoristic video", direction: "comedy sketch, funny timing, expressive faces, slapstick staging", music: false },
  { id: "short_film", fr: "Court-métrage", en: "Short film", direction: "short film, narrative drama, cinematic storytelling", music: false },
  { id: "ad", fr: "Publicité", en: "Advertisement", direction: "polished product advertisement, bright commercial look", music: false },
  { id: "social", fr: "Vidéo pour les réseaux sociaux", en: "Social media video", direction: "social media clip, bold captions-friendly framing, punchy rhythm", music: false },
  { id: "fairy", fr: "Conte féérique animé", en: "Fairy-tale animation", direction: "fairy-tale animation, enchanted forest, soft glowing magic", music: false },
  { id: "dialogue", fr: "Scène avec dialogues", en: "Dialogue scene", direction: "dialogue scene, natural acting, shot-reverse-shot staging", music: false },
  { id: "instrumental", fr: "Vidéo instrumentale", en: "Instrumental video", direction: "ambient instrumental visual, flowing imagery, no vocals", music: true },
  { id: "custom", fr: "Création personnalisée", en: "Custom creation", direction: "creative video", music: false }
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

// Phase 4 — Magic Duration: Short (5-30s), Clip (30-60s), Full (custom / song / film).
const DURATION_GROUPS = [
  {
    id: "short", fr: "Magic Short", en: "Magic Short",
    entries: [
      { id: "5", seconds: 5 }, { id: "10", seconds: 10 }, { id: "15", seconds: 15 },
      { id: "20", seconds: 20 }, { id: "30", seconds: 30 }
    ]
  },
  {
    id: "clip", fr: "Magic Clip", en: "Magic Clip",
    entries: [
      { id: "30", seconds: 30 }, { id: "45", seconds: 45 }, { id: "60", seconds: 60 }
    ]
  },
  {
    id: "full", fr: "Magic Full", en: "Magic Full",
    entries: [
      { id: "custom", seconds: 0 }, { id: "full", seconds: -1 }, { id: "film", seconds: -2 }
    ]
  }
];
const DURATIONS = DURATION_GROUPS.flatMap(group => group.entries);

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

function normalizeStep(step) {
  return step === "config" ? "configuration" : (step || "configuration");
}

function saveState(message, pushHistory = true) {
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
      title: state.scenario?.title || $("#scenario-title")?.value || "Magic Create",
      mode: state.mode,
      step: normalizeStep(state.step),
      song: state.song,
      singer_id: state.singerId,
      scenario_id: state.scenarioId,
      scenario: state.scenario,
      push_history: pushHistory,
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
    document.querySelector(".shell")?.classList.add("magic-solo");
    if (magicBtn) magicBtn.classList.add("active");
    if (pro) pro.classList.remove("active");
  } else {
    magic.hidden = true;
    document.querySelectorAll("main > .panel:not(#panel-magic), main > section:not(#panel-magic)")
      .forEach(node => { node.hidden = false; });
    document.querySelectorAll("main > .form-grid").forEach(node => { node.hidden = false; });
    if (sidebar) sidebar.style.display = "";
    document.querySelector(".shell")?.classList.remove("magic-solo");
    if (pro) pro.classList.add("active");
    if (magicBtn) magicBtn.classList.remove("active");
    // restore whatever panel the navigation had selected
    const active = document.querySelector(".nav.active");
    if (active) active.click();
    else document.querySelector(".nav")?.click();
  }
  saveState(undefined, false);
}

// ---------------------------------------------------------------- steps
function showStep(step) {
  const normalized = normalizeStep(step);
  const chipKey = normalized === "configuration" ? "config" : normalized;
  state.step = normalized;
  const map = { configuration: "#magic-step-config", storyboard: "#magic-step-storyboard", video: "#magic-step-video" };
  for (const [key, selector] of Object.entries(map)) {
    const node = $(selector);
    if (node) node.hidden = key !== normalized;
  }
  document.querySelectorAll(".magic-step-chip").forEach(chip => {
    chip.classList.toggle("active", chip.dataset.step === chipKey || chip.dataset.step === normalized);
  });
  if (normalized === "configuration") renderHighlight();
  if (normalized === "storyboard") renderScenes();
  if (normalized === "video") refreshVideoStep();
  saveState(undefined, false);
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
    state.waveformPeaks = peaks;
    for (let x = 0; x < width; x += 2) {
      const peak = peaks[Math.floor((x / width) * peaks.length)] || 0;
      ctx.fillRect(x, height / 2 - peak * height / 2, 1.5, Math.max(1, peak * height));
    }
    drawMiniTimelineWave(peaks);
  } catch {}
}

function drawMiniTimelineWave(peaks) {
  const host = $("#magic-tl-wave");
  if (!host) return;
  let canvas = host.querySelector("canvas");
  if (!canvas) {
    canvas = document.createElement("canvas");
    canvas.height = 44;
    canvas.style.width = "100%";
    canvas.style.display = "block";
    host.innerHTML = "";
    host.append(canvas);
  }
  const width = canvas.width = host.clientWidth || 600;
  const height = canvas.height;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, width, height);
  if (!peaks || !peaks.length) return;
  ctx.fillStyle = "#ff2d55";
  for (let x = 0; x < width; x += 2) {
    const peak = peaks[Math.floor((x / width) * peaks.length)] || 0;
    ctx.fillRect(x, height / 2 - peak * height / 2, 1.5, Math.max(1, peak * height));
  }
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
  for (const group of DURATION_GROUPS) {
    const title = document.createElement("div");
    title.className = "magic-duration-group";
    title.textContent = pick(group);
    box.append(title);
    for (const entry of group.entries) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "magic-chip" + (state.duration === entry.id ? " selected" : "");
      const label = entry.id === "full" ? (lang() === "fr" ? "Chanson complète" : "Full song")
        : entry.id === "film" ? (lang() === "fr" ? "Film / séquences" : "Film / sequences")
          : entry.id === "custom" ? (lang() === "fr" ? "Personnalisée" : "Custom")
            : `${entry.seconds}s`;
      chip.textContent = label;
      if (entry.seconds > 0 && total > 0 && entry.seconds > total && state.musicNeeded !== false) {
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
  }
  const note = $("#magic-duration-note");
  if (note) {
    note.textContent = total > 0
      ? (lang() === "fr"
        ? `Durées réellement disponibles sur votre sélection : jusqu'à ${fmt(total)}.`
        : `Durations actually available for your selection: up to ${fmt(total)}.`)
      : (lang() === "fr"
        ? "Sans musique : la durée totale est celle que vous choisissez (30 s par défaut)."
        : "Without music: the total duration is the one you choose (30 s by default).");
  }
}

function renderConfig() {
  renderSingerCards();
  renderCardRow("#magic-types", TYPES, "type");
  renderCardRow("#magic-styles", STYLES, "style");
  renderFormats();
  renderDurations();
  renderImageLibrary();
  renderEngineStrip();
  renderModels();
  renderHighlight();
}

// ---------------------------------------------------------------- create
async function createStoryboard() {
  if (state.busy) return;
  const button = $("#magic-create-storyboard");
  const status = $("#magic-config-status");
  try {
    if (!state.song && state.musicNeeded !== false) {
      // Music is optional (Phase 4): without a song we build a scripted storyboard.
      state.musicNeeded = false;
    }
    state.busy = true;
    setBusy(button, true);
    if (status) status.textContent = t("magic.creating", "Analysing the music and building your storyboard…");

    const description = $("#magic-description")?.value?.trim() || "";
    const typeEntry = TYPES.find(entry => entry.id === state.type) || TYPES[0];
    const styleEntry = STYLES.find(entry => entry.id === state.style) || STYLES[1];

    if (state.musicNeeded === false) {
      const seconds = state.duration === "custom"
        ? Math.max(5, Number($("#magic-custom-duration")?.value) || 30)
        : state.duration === "full" || state.duration === "film" ? 60
          : Math.max(5, Number(state.duration) || 30);
      const simple = await (await api("/api/vyrola/scenario/simple", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: `${pick(typeEntry)} — ${new Date().toLocaleDateString()}`,
          description, project_type: state.type,
          style_direction: `${styleEntry.direction}; ${typeEntry.direction}`,
          duration_seconds: seconds, scene_seconds: 6,
          singer_id: state.singerId, decor: typeEntry.direction
        })
      })).json();
      state.scenarioId = simple.id;
      state.scenario = simple.scenario;
      saveState();
      if (status) status.textContent = t("magic.created", "Storyboard ready — review your scenes below.");
      notice(`✓ ${t("magic.created", "Storyboard ready")} — ${simple.timing_note_en || ""}`);
      showStep("storyboard");
      return;
    }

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
  const assigned = scene.image_id
    ? (state.imageLibrary || []).find(item => item.id === scene.image_id || item.file === scene.image_id || item.file.replace(/\.[^.]+$/, "") === scene.image_id)
    : null;
  const imgSrc = scene.thumbnail || (assigned ? `/api/vyrola/images/file/${encodeURIComponent(assigned.thumbnail || assigned.file)}` : "");
  if (imgSrc) {
    const img = document.createElement("img");
    img.src = imgSrc;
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
  editBox.innerHTML = `<textarea rows="3"></textarea>
    <label class="muted">${lang() === "fr" ? "Mon mouvement (description simple)" : "My motion (simple description)"}
      <input class="magic-scene-motion" type="text" placeholder="${lang() === "fr" ? "ex : la caméra avance lentement, le personnage glisse et se relève" : "e.g. camera slowly moves in, the character slips and gets up"}"></label>
    <label class="muted">${lang() === "fr" ? "Image personnelle assignée" : "Assigned personal image"}
      <select class="magic-scene-image-select"></select></label>`;
  editBox.querySelector("textarea").value = scene.prompt || "";
  editBox.querySelector(".magic-scene-motion").value = scene.motion || "";
  const imageSelect = editBox.querySelector(".magic-scene-image-select");
  imageSelect.innerHTML = `<option value="">—</option>` +
    (state.imageLibrary || []).map(image => `<option value="${image.file}" ${scene.image_id === image.id ? "selected" : ""}>${image.file}</option>`).join("");
  const saveEdit = mk("magic.save_scene", "Save this scene", "primary", async () => {
    await sceneAction("/api/vyrola/scenario/scene/edit",
      { scenario_id: state.scenarioId, index: scene.index, prompt: editBox.querySelector("textarea").value,
        motion: editBox.querySelector(".magic-scene-motion").value,
        image_id: imageSelect.value ? imageSelect.value.replace(/\.[^.]+$/, "") : "" });
    editBox.hidden = true;
  });
  editBox.append(saveEdit);

  actions.append(
    mk("magic.modify_scene", "Modify", "secondary", () => { editBox.hidden = !editBox.hidden; }),
    mk("magic.animate_scene", "Animate this image (real render)", "primary", () => animateScene(scene)),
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
    // Do NOT call saveState with pushHistory: the server already saved the undo/redo cursor,
    // and pushing a new snapshot would wipe the redo stack.
    const box = $("#magic-save-state");
    if (box) box.textContent = `${t("magic.saved_at", "Enregistré à")} ${new Date().toLocaleTimeString()}`;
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
  if (audio && state.song) {
    const wanted = `/api/uploads/song/${encodeURIComponent(state.song)}`;
    if (audio.getAttribute("src") !== wanted) audio.setAttribute("src", wanted);
  }
  if (state.waveformPeaks?.length) drawMiniTimelineWave(state.waveformPeaks);
  else if (state.song) drawWaveform(state.song);
  // Engine honesty banner (unified registry)
  const banner = $("#magic-engine-banner");
  try {
    const response = await api("/api/vyrola/engines");
    const result = await response.json();
    const engines = result.engines || [];
    const aiReady = engines.filter(e =>
      e.name !== "ffmpeg_motion" && ["installed_tested", "installed_untested"].includes(e.status));
    const videoReady = engines.some(e =>
      ["installed_tested", "installed_untested"].includes(e.status));
    if (banner) {
      banner.className = "magic-engine-banner " + (aiReady.length ? "ready" : "missing");
      banner.textContent = aiReady.length
        ? `🎛 ${aiReady.map(e => e.label).join(", ")}`
        : (lang() === "fr"
          ? "Aucun moteur vidéo IA local détecté — seule l'animation caméra FFmpeg est prête."
          : "No local AI video engine detected — only FFmpeg camera animation is ready.");
    }
    state.videoReady = videoReady;
  } catch {
    if (banner) banner.textContent = t("magic.engine_missing", "No video engine…");
    state.videoReady = false;
  }
  // Pause support honesty
  const pause = $("#magic-pause");
  if (pause) pause.title = t("magic.pause_unsupported", "The current engine does not support pausing a run…");
  // Phase 4 — live queue state (finished scenes are kept across interruptions)
  refreshQueue();
  renderHighlight();
}

async function resolveMondoStyleId(preferred) {
  try {
    const data = await (await api("/api/styles")).json();
    const list = Array.isArray(data) ? data : (data.styles || []);
    const ids = list.map(s => s.id || s.style_id).filter(Boolean);
    if (ids.includes(preferred)) return preferred;
    if (ids.includes("daylight")) return "daylight";
    if (ids.length) return ids[0];
  } catch {}
  return "daylight";
}

function magicRequestFor(sceneIndex, trimmedSong, seconds, styleId = "daylight", backend = "local_h3") {
  const type = TYPES.find(entry => entry.id === state.type) || TYPES[0];
  const scenes = state.scenario?.scenes || [];
  const direction = sceneIndex >= 0 && scenes[sceneIndex]
    ? scenes[sceneIndex].prompt
    : (state.scenario?.synopsis || pick(type));
  const payload = {
    kind: "video",
    title: state.scenario?.title || "Magic Create",
    song: trimmedSong || state.song,
    backend: backend || "local_h3",
    resolution: backend === "local_h3" || backend === "comfy_sdk_h3" ? "768p" : "720p",
    aspect: state.format || "16:9",
    direction: String(direction).slice(0, 6000),
    style_id: styleId,
    beats_per_bar: 4
  };
  if (state.singerId) payload.actors = [state.singerId];
  return payload;
}

async function startRender(sceneIndex = -1, seconds = 0) {
  const status = $("#magic-video-status");
  try {
    if (!state.song) {
      throw new Error(lang() === "fr"
        ? "Importez d'abord une chanson pour lancer le pipeline Mondo Music Video (ou utilisez 'Animer les scènes' sans musique)."
        : "Upload a song first to run the Mondo Music Video pipeline (or use 'Render scenes' without music).");
    }
    if (status) status.textContent = t("status.working", "Action en cours…");
    let song = state.song;
    const scenes = state.scenario?.scenes || [];
    if (seconds > 0) {
      const trimmed = await (await api("/api/vyrola/magic/trim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ song: state.song, start: state.spanStart, seconds })
      })).json();
      song = trimmed.song;
      notice(`✓ ${t("magic.test_trimmed", "Test extract prepared from your song")} (${trimmed.duration}s)`);
    } else if (sceneIndex >= 0 && scenes[sceneIndex]) {
      const sc = scenes[sceneIndex];
      const trimmed = await (await api("/api/vyrola/magic/trim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ song: state.song, start: sc.start_second || 0, end: sc.end_second || ((sc.start_second || 0) + 5) })
      })).json();
      song = trimmed.song;
    }
    const styleId = await resolveMondoStyleId(state.style);
    const proBackend = document.querySelector("#video-form select[name='backend']")?.value || "local_h3";
    const quote = await (await api("/api/quote", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(magicRequestFor(sceneIndex, song, seconds, styleId, proBackend))
    })).json();
    state.quote = quote;
    const estimate = quote.estimate_usd ?? quote.estimate ?? 0;
    const timeText = quote.time_estimate_minutes != null
      ? `${quote.time_estimate_minutes} min`
      : (lang() === "fr" ? "non estimé (dépend du GPU)" : "unestimated (depends on GPU)");
    if (!confirm(`${t("magic.quote_ready", "Production estimate ready — confirm to start the real render.")}\nBackend: ${proBackend} · Style: ${styleId}\n${t("magic.estimate_label", "Estimated time")}: ${timeText}\n${lang() === "fr" ? "Coût externe estimé" : "Estimated external cost"}: $${estimate}\n\n${t("magic.confirm_render", "Start the render for real?")}`)) {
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
      const st = String(status.state || "").toLowerCase();
      const running = Boolean(status.running ?? (st === "running" || st === "starting" || st === "queued"));
      const step = status.message || status.step || status.phase || st;
      const percent = status.percent ?? status.progress;
      if (box) {
        box.innerHTML = `<div>${running ? "⏳" : st === "failed" ? "❌" : st === "cancelled" ? "⏹" : "✓"} ${step}</div>` +
          (typeof percent === "number" && percent > 0
            ? `<div class="magic-progress-bar"><div style="width:${Math.min(100, percent)}%"></div></div>`
            : "");
      }
      const terminal = ["idle", "done", "complete", "failed", "cancelled"].includes(st) || Boolean(status.finished);
      if (!running && terminal) {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
        const out = $("#magic-video-status");
        if (out) {
          out.textContent = st === "failed"
            ? (lang() === "fr" ? `Échec : ${status.error || step}` : `Failed: ${status.error || step}`)
            : st === "cancelled"
              ? (lang() === "fr" ? "Génération annulée." : "Generation cancelled.")
              : (lang() === "fr" ? "Génération terminée." : "Generation finished.");
        }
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
  if (state.previewHandler && audio) {
    audio.removeEventListener("timeupdate", state.previewHandler);
  }
  state.previewHandler = update;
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

// ------------------------------------------------ Phase 4 — Magic Image Direct
async function importImages(files) {
  if (!files?.length || state.busy) return;
  try {
    state.busy = true;
    const body = new FormData();
    for (const file of files) body.append("files", file);
    await api("/api/vyrola/images", { method: "POST", body });
    await renderImageLibrary();
    notice(`✓ ${lang() === "fr" ? "Images importées (originales conservées)" : "Images imported (originals kept)"}`);
  } catch (error) {
    notice(String(error?.message || error));
  } finally {
    state.busy = false;
  }
}

async function renderImageLibrary() {
  const box = $("#magic-image-library");
  if (!box) return;
  try {
    const data = await (await api("/api/vyrola/images")).json();
    state.imageLibrary = data.images || [];
    box.innerHTML = "";
    for (const image of state.imageLibrary) {
      const cell = document.createElement("div");
      cell.className = "magic-image-cell";
      const src = `/api/vyrola/images/file/${encodeURIComponent(image.thumbnail || image.file)}`;
      cell.innerHTML = `<img src="${src}" alt="${image.file}"><small>${image.file}</small>`;
      const assign = document.createElement("button");
      assign.type = "button";
      assign.className = "quiet";
      assign.textContent = lang() === "fr" ? "→ Scène sélectionnée" : "→ Selected scene";
      assign.onclick = async () => {
        if (state.selectedScene < 0 || !state.scenarioId) {
          notice(t("magic.select_first", "Choose a scene first (click a card)."));
          return;
        }
        await sceneAction("/api/vyrola/scenario/scene/edit", {
          scenario_id: state.scenarioId, index: state.selectedScene,
          image_id: image.file.replace(/\.[^.]+$/, "")
        });
        notice(`✓ ${image.file} → #${state.selectedScene + 1}`);
      };
      cell.append(assign);
      box.append(cell);
    }
  } catch { /* library stays empty on error */ }
}

// ------------------------------------------------ Phase 4 — Magic Highlight
function renderHighlight() {
  const box = $("#magic-highlight");
  if (!box) return;
  box.innerHTML = "";
  const scenes = state.scenario?.scenes || [];
  if (!scenes.length) {
    box.innerHTML = `<div class="muted">${lang() === "fr" ? "Créez d'abord un storyboard (avec musique) pour obtenir des candidats." : "Create a storyboard first (with music) to get candidates."}</div>`;
    return;
  }
  const windows = [];
  const byEnergy = [...scenes].sort((a, b) => (b.energy || 0) - (a.energy || 0));
  const byEmotion = [...scenes].sort((a, b) => ((b.emotion?.arousal || 0) + (b.emotion?.valence || 0)) - ((a.emotion?.arousal || 0) + (a.emotion?.valence || 0)));
  const mkCandidate = (id, scene) => ({
    id, start: scene.start_second,
    end: Math.min(scene.end_second + 8, state.spanEnd || state.songDuration || scene.end_second + 8),
    label: { fr: `${id.fr} — à ${fmt(scene.start_second)}`, en: `${id.en} — at ${fmt(scene.start_second)}` }
  });
  if (byEnergy[0]) windows.push(mkCandidate({ fr: "Refrain (énergie max)", en: "Chorus (max energy)" }, byEnergy[0]));
  if (byEnergy[1]) windows.push(mkCandidate({ fr: "Solo / passage intense", en: "Solo / intense passage" }, byEnergy[1]));
  if (byEmotion[0]) windows.push(mkCandidate({ fr: "Montée émotionnelle", en: "Emotional build" }, byEmotion[0]));
  const energetic = [...scenes].sort((a, b) => (b.emotion?.arousal || 0) - (a.emotion?.arousal || 0))[0];
  if (energetic) windows.push(mkCandidate({ fr: "Passage énergique", en: "Energetic passage" }, energetic));
  const calm = [...scenes].sort((a, b) => (a.energy || 0) - (b.energy || 0))[0];
  if (calm) windows.push(mkCandidate({ fr: "Instrumental / calme", en: "Instrumental / calm" }, calm));
  for (const candidate of windows) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "magic-chip";
    chip.textContent = pick(candidate.label);
    chip.onclick = () => {
      state.spanStart = Math.max(0, candidate.start);
      state.spanEnd = candidate.end;
      $("#magic-start").value = String(state.spanStart);
      $("#magic-end").value = String(state.spanEnd);
      renderDurations();
      const audio = $("#magic-audio");
      if (audio) {
        audio.currentTime = state.spanStart;
        audio.play();
        const stop = () => {
          if (audio.currentTime >= state.spanEnd) { audio.pause(); audio.removeEventListener("timeupdate", stop); }
        };
        audio.addEventListener("timeupdate", stop);
      }
      notice(`✓ ${pick(candidate.label)}`);
      saveState();
    };
    box.append(chip);
  }
}

// ------------------------------------------------ Phase 4 — Engine Auto / Benchmark / Models
async function renderEngineStrip() {
  const box = $("#magic-engine-strip");
  if (!box) return;
  try {
    const data = await (await api("/api/vyrola/engines")).json();
    const labels = data.status_labels || {};
    box.innerHTML = `<div class="muted">💻 ${data.machine?.family || "?"} · ${data.machine?.system || ""} ${data.machine?.machine || ""}</div>`;
    for (const engine of data.engines || []) {
      const line = document.createElement("div");
      line.className = "magic-engine-line " + engine.status;
      const label = labels[engine.status]?.[lang()] || engine.status;
      line.textContent = `${engine.status === "installed_tested" ? "✅" : engine.status === "installed_untested" ? "⚙️" : engine.status === "theoretical" ? "🖥️" : "—"} ${engine.label} — ${label}`;
      if (engine.disclosure_en) line.title = lang() === "fr" ? engine.disclosure_fr : engine.disclosure_en;
      box.append(line);
    }
    state.engineData = data;
    renderProdModes();
  } catch {
    box.textContent = t("magic.engine_missing", "No video engine detected.");
  }
}

function renderProdModes() {
  const box = $("#magic-prod-modes");
  if (!box) return;
  box.innerHTML = "";
  const modes = state.engineData?.production_modes || {};
  for (const [id, mode] of Object.entries(modes)) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "magic-chip" + (state.productionMode === id ? " selected" : "");
    chip.textContent = lang() === "fr" ? mode.label_fr : mode.label_en;
    chip.title = lang() === "fr" ? mode.note_fr : mode.note_en;
    chip.onclick = () => {
      state.productionMode = id;
      renderProdModes();
      saveState();
    };
    box.append(chip);
  }
}

async function runBenchmark() {
  const out = $("#magic-benchmark-out");
  const button = $("#magic-benchmark-btn");
  const image = (state.imageLibrary || [])[0];
  if (!image) {
    notice(lang() === "fr" ? "Importez d'abord au moins une image pour le test." : "Import at least one image for the test first.");
    return;
  }
  try {
    setBusy(button, true);
    const result = await (await api("/api/vyrola/benchmark", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image_file: image.file, seconds: 5 })
    })).json();
    const m = result.measured || {};
    if (out) out.innerHTML = lang() === "fr"
      ? `⏱ Mesuré (vrai rendu de 5 s) : rendu ${m.render_seconds}s · ${m.render_fps} img/s · ${m.output_resolution} · ${m.output_mb} Mo. Estimation suivante (fourchette ±40 %) : 30 s vidéo ≈ ${result.estimate_next?.ranges?.[0]?.estimated_render_minutes?.join("–")} min.`
      : `⏱ Measured (real 5 s render): render ${m.render_seconds}s · ${m.render_fps} fps · ${m.output_resolution} · ${m.output_mb} MB. Next estimate (range ±40%): 30 s video ≈ ${result.estimate_next?.ranges?.[0]?.estimated_render_minutes?.join("–")} min.`;
    notice(`✓ ${lang() === "fr" ? "Benchmark terminé (mesures réelles)" : "Benchmark finished (real measurements)"}`);
  } catch (error) {
    notice(String(error?.message || error));
  } finally {
    setBusy(button, false, null, t("magic.benchmark", "⏱ Magic Benchmark — test réel de 5 s"));
  }
}

async function renderModels() {
  const box = $("#magic-models-list");
  if (!box) return;
  try {
    const data = await (await api("/api/vyrola/models")).json();
    box.innerHTML = `<div class="muted">${lang() === "fr" ? data.policy_fr : data.policy_en}</div>`;
    for (const model of data.models || []) {
      const line = document.createElement("div");
      line.className = "magic-model-line" + (model.warning_en ? " warning" : "");
      line.innerHTML = `<strong>${model.name}</strong> — ${lang() === "fr" ? model.function_fr : model.function_en}
        · ${model.size_gb} Go · ${model.license}
        · ${lang() === "fr" ? model.compat_fr : model.compat_en}
        · ${lang() === "fr" ? "mémoire" : "memory"} ${model.memory_gb} Go
        · ${lang() === "fr" ? "non testé" : "not tested"}` +
        (model.warning_en ? `<br>⚠ ${lang() === "fr" ? model.warning_fr : model.warning_en}` : "");
      box.append(line);
    }
  } catch { box.textContent = "—"; }
}

// ------------------------------------------------ Phase 4 — Queue / real renders / montage
async function refreshQueue() {
  const box = $("#magic-queue");
  if (!box || !state.projectId) return;
  try {
    const data = await (await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}`)).json();
    box.innerHTML = `<div>${data.done_count ?? 0}/${data.total ?? 0} ${lang() === "fr" ? "scènes rendues" : "scenes rendered"}${data.paused ? " · ⏸" : ""}</div>
      <div class="magic-progress-bar"><div style="width:${Math.round((data.progress || 0) * 100)}%"></div></div>`;
    for (const job of data.jobs || []) {
      const line = document.createElement("div");
      line.className = "magic-queue-line " + job.state;
      line.textContent = `${job.state === "done" ? "✅" : job.state === "failed" ? "❌" : job.state === "running" ? "⏳" : "•"} #${job.scene_number ?? job.scene_index + 1} — ${job.state}${job.error ? ` : ${job.error}` : ""}`;
      box.append(line);
    }
    state.queueData = data;
  } catch { /* keep last view */ }
}

function magicDims() {
  const map = { "16:9": [1280, 720], "9:16": [720, 1280], "1:1": [720, 720], "4:5": [720, 900] };
  return map[state.format] || [1280, 720];
}

async function animateScene(scene) {
  if (state.busy) return;
  const imageFile = scene.image_id
    ? ((state.imageLibrary || []).find(img => img.id === scene.image_id || img.file === scene.image_id || img.file.replace(/\.[^.]+$/, "") === scene.image_id) || {}).file
    : (state.imageLibrary || [])[0]?.file;
  const seconds = Math.max(2, Math.min(30, scene.duration || 5));
  const [width, height] = magicDims();
  try {
    state.busy = true;
    const result = await (await api("/api/vyrola/scene/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_id: state.projectId, scene_index: scene.index,
        image_file: imageFile || "", prompt: scene.prompt || scene.action || "",
        motion: scene.motion || $("#magic-scene-motion")?.value || "",
        seconds, fps: 24, width, height, title: scene.action || ""
      })
    })).json();
    notice(`✓ ${lang() === "fr" ? (result.camera_animation_warning_fr || result.message_fr || "") : (result.camera_animation_warning_en || result.message_en || "")}`);
    await refreshQueue();
    const player = $("#magic-player");
    if (player && result.output) {
      const clipName = String(result.output).split(/[/\\]/).pop();
      player.hidden = false;
      player.src = `/api/vyrola/renders/${encodeURIComponent(clipName)}`;
    }
    const note = $("#magic-player-note");
    if (note) note.textContent = lang() === "fr" ? (result.message_fr || "") : (result.message_en || "");
  } catch (error) {
    notice(String(error?.message || error));
  } finally {
    state.busy = false;
    refreshQueue();
  }
}

async function renderAllScenes() {
  const scenes = state.scenario?.scenes || [];
  if (!scenes.length) {
    notice(t("scenario.no_scenario", "No scenario yet — analyse a song and press Generate."));
    return;
  }
  await refreshQueue();
  if (state.queueData?.paused) {
    notice(lang() === "fr" ? "La file est en pause — reprenez-la d'abord." : "Queue is paused — resume it first.");
    return;
  }
  const doneSet = new Set((state.queueData?.jobs || []).filter(j => j.state === "done" && j.output).map(j => j.scene_index));
  notice(lang() === "fr" ? "Rendu séquentiel des scènes — les scènes terminées sont conservées même en cas d'échec." : "Sequential scene rendering — finished scenes are kept even if one fails.");
  for (const scene of scenes) {
    await refreshQueue();
    if (state.queueData?.paused) {
      notice(lang() === "fr" ? "Rendu mis en pause." : "Rendering paused.");
      break;
    }
    if (doneSet.has(scene.index)) continue;
    await animateScene(scene);
  }
  refreshQueue();
}

async function assembleMontage() {
  const out = $("#magic-montage-out");
  try {
    await refreshQueue();
    const clips = (state.queueData?.jobs || []).filter(job => job.state === "done" && job.output).map(job => job.output);
    if (!clips.length) {
      notice(lang() === "fr" ? "Rendez d'abord quelques scènes (animation réelle)." : "Render some scenes first (real animation).");
      return;
    }
    const tracks = state.song ? [{ path: `uploads/${state.song}`, kind: "music", volume: 1.0 }] : [];
    const result = await (await api("/api/vyrola/montage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_id: state.projectId, clips, audio_tracks: tracks,
        master_volume: 1.0, fade_in: 0.5, fade_out: 1.5
      })
    })).json();
    if (out) {
      const url = `/api/vyrola/exports/${encodeURIComponent(result.output)}?download=true`;
      out.innerHTML = `🎬 ${result.output} (${result.clips} clips, ${result.audio_tracks} ${lang() === "fr" ? "piste(s) audio" : "audio track(s)"}) ` +
        `<a class="nx-download-btn" href="${url}" download="${result.output}">⬇ ${lang() === "fr" ? "Télécharger MP4" : "Download MP4"}</a>`;
    }
    const player = $("#magic-player");
    if (player) {
      player.hidden = false;
      player.src = `/api/vyrola/exports/${encodeURIComponent(result.output)}`;
    }
    notice(`✓ ${lang() === "fr" ? "Montage assemblé" : "Montage assembled"}`);
  } catch (error) {
    notice(String(error?.message || error));
  }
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
  state.duration = "30";              // Phase 4 — Magic default: 30 seconds
  state.musicNeeded = true;
  state.productionMode = "balanced";
  state.imageLibrary = [];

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

  // ---- Phase 4 wiring ----
  $("#magic-music-needed")?.addEventListener("change", event => {
    state.musicNeeded = event.target.checked;
    const drop = $("#magic-drop"), highlight = $("#magic-highlight-field");
    if (drop) drop.style.opacity = state.musicNeeded ? "1" : "0.45";
    if (highlight) highlight.hidden = !state.musicNeeded;
    renderDurations();
    saveState();
  });
  $("#magic-image-drop")?.addEventListener("click", () => $("#magic-image-input")?.click());
  $("#magic-image-input")?.addEventListener("change", event => importImages(event.target.files));
  const imageDrop = $("#magic-image-drop");
  if (imageDrop) {
    imageDrop.ondragover = event => { event.preventDefault(); imageDrop.classList.add("over"); };
    imageDrop.ondragleave = () => imageDrop.classList.remove("over");
    imageDrop.ondrop = event => {
      event.preventDefault();
      imageDrop.classList.remove("over");
      importImages(event.dataTransfer.files);
    };
  }
  $("#magic-benchmark-btn")?.addEventListener("click", runBenchmark);
  $("#magic-render-scenes")?.addEventListener("click", renderAllScenes);
  $("#magic-montage-btn")?.addEventListener("click", assembleMontage);
  $("#magic-queue-retry")?.addEventListener("click", async () => {
    try {
      await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/retry-failed`, { method: "POST" });
      await refreshQueue();
    } catch (error) { notice(String(error?.message || error)); }
  });
  $("#magic-queue-pause")?.addEventListener("click", async () => {
    try {
      const paused = !(state.queueData?.paused);
      await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/pause`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ paused })
      });
      await refreshQueue();
    } catch (error) { notice(String(error?.message || error)); }
  });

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
