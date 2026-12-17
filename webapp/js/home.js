// VYROLA ULTIMATE — Ultra Premium Home (red & black interface).
// Every control is wired to real VYROLA/NEXORA/Mondo endpoints; statuses come
// from real local detections, never fake green indicators.

import { $, api, notice, upload } from "./core.js";
import { loadLanguage } from "./i18n.js";

const PROJECT_STORAGE_KEY = "vyrola-nx-project";

const state = {
  step: 1,
  type: "cuisine",
  scenarioId: "",
  scenario: null,
  projectId: "",
  song: "",
  songLabel: "",
  images: [],
  narrationFile: "",
  lastExport: "",
  busy: false,
  paused: false,
  cancelled: false,
  queuePoll: null,
  lastContentPack: null,
};

const TYPE_ALIASES = {
  ad: "pub",
  humoristic: "humour",
  short_film: "cinema",
  documentary: "doc",
};

const TYPE_PRESETS = {
  cuisine: { fr: "Recette de cuisine", en: "Cooking recipe", direction: "cooking recipe video, modern kitchen, appetizing close-ups, ingredients on screen", music: false },
  music: { fr: "Clip musical", en: "Music video", direction: "cinematic music video, stage lights, rhythmic editing", music: true },
  pub: { fr: "Publicité", en: "Advertisement", direction: "polished product advertisement, premium commercial look", music: false },
  humour: { fr: "Vidéo humoristique", en: "Humoristic video", direction: "comedy sketch, funny timing, expressive faces", music: false },
  cinema: { fr: "Court-métrage", en: "Short film", direction: "cinematic short film, narrative storytelling, film stills", music: false },
  doc: { fr: "Documentaire", en: "Documentary", direction: "nature documentary, majestic wildlife, cinematic narration", music: false },
  tiktok: { fr: "TikTok", en: "TikTok", direction: "punchy vertical social video, fast hook, bold framing", music: false },
  youtube: { fr: "YouTube", en: "YouTube", direction: "engaging YouTube video, clear narration, structured pacing", music: false },
  shorts: { fr: "YouTube Shorts", en: "YouTube Shorts", direction: "vertical short-form highlight, rapid storytelling", music: false },
  instagram: { fr: "Instagram Reels", en: "Instagram Reels", direction: "stylish aesthetic reel, smooth transitions", music: false },
  facebook: { fr: "Facebook", en: "Facebook", direction: "accessible shareable social video, clear captions", music: false },
  travel: { fr: "Voyage", en: "Travel", direction: "cinematic travelogue, sweeping landscapes, golden hour", music: false },
};

const DIMENSIONS = {
  "16:9": { "480p": [854, 480], "720p": [1280, 720], "1080p": [1920, 1080], "4k": [3840, 2160] },
  "9:16": { "480p": [480, 854], "720p": [720, 1280], "1080p": [1080, 1920], "4k": [2160, 3840] },
  "1:1":  { "480p": [480, 480], "720p": [720, 720],  "1080p": [1080, 1080], "4k": [2160, 2160] },
  "4:5":  { "480p": [480, 600], "720p": [720, 900],  "1080p": [1080, 1350], "4k": [2160, 2700] },
};

function normType(raw) {
  const key = String(raw || "cuisine").toLowerCase();
  return TYPE_ALIASES[key] || (TYPE_PRESETS[key] ? key : "cuisine");
}

function lang() { return (document.documentElement.lang || "fr") === "fr" ? "fr" : "en"; }
function fr() { return lang() === "fr"; }

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function basename(pathStr) {
  return String(pathStr || "").split(/[/\\]/).pop() || "";
}

function currentDimensions() {
  const fmt = $("#nx-format")?.value || "16:9";
  const res = $("#nx-resolution")?.value || "720p";
  const pair = (DIMENSIONS[fmt] || DIMENSIONS["16:9"])[res] || [1280, 720];
  return { width: pair[0], height: pair[1], format: fmt, resolution: res };
}

function status(message, step = 1) {
  const box = $(step === 3 ? "#nx-status-3" : "#nx-status");
  if (box) box.textContent = message;
}

function imageRecordFor(scene) {
  if (!scene?.image_id) return null;
  const target = String(scene.image_id);
  return state.images.find(img => img.id === target || img.file === target || img.file.replace(/\.[^.]+$/, "") === target) || null;
}

function setProjectId(id) {
  state.projectId = id;
  try { localStorage.setItem(PROJECT_STORAGE_KEY, id); } catch {}
}

function newProjectId() {
  return `nx-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

// ------------------------------------------------------------------ steppers
function showStep(step) {
  if (step > 1 && !state.scenario) {
    notice(fr() ? "Créez d'abord votre storyboard (étape 1)." : "Create your storyboard first (step 1).");
    return;
  }
  state.step = step;
  for (const index of [1, 2, 3]) {
    const pane = $(`#nx-pane-${index}`);
    if (pane) pane.hidden = index !== step;
  }
  document.querySelectorAll(".nx-step").forEach(button => {
    const num = Number(button.dataset.step);
    button.classList.toggle("active", num === step);
    button.classList.toggle("disabled", num > 1 && !state.scenario);
  });
  if (step === 2) renderScenes();
  if (step === 3) {
    renderRenders();
    refreshQueueStatus();
  }
}

// ------------------------------------------------------------------ media bar
async function refreshImageLibrary() {
  try {
    const data = await (await api("/api/vyrola/images")).json();
    state.images = data.images || [];
  } catch { /* keep cached */ }
  renderMediaBar();
}

function renderMediaBar() {
  const chips = $("#nx-media-chips");
  const summary = $("#nx-media-summary");
  if (!chips) return;
  const parts = [];
  if (state.song) {
    parts.push(`<span class="nx-media-chip">🎵 ${esc(state.songLabel || state.song)}</span>`);
  }
  for (const img of state.images.slice(0, 8)) {
    const thumb = img.thumbnail || img.file;
    parts.push(`<span class="nx-media-chip"><img src="/api/vyrola/images/file/${encodeURIComponent(thumb)}" alt="">${esc(img.file)}</span>`);
  }
  if (state.images.length > 8) {
    parts.push(`<span class="nx-media-chip">+${state.images.length - 8}</span>`);
  }
  chips.innerHTML = parts.join("");
  if (summary) {
    if (!state.images.length && !state.song) {
      summary.textContent = fr()
        ? "Originaux conservés — assignés automatiquement ou scène par scène."
        : "Originals kept untouched — assigned automatically or scene by scene.";
    } else {
      summary.textContent = fr()
        ? `${state.images.length} image(s) prête(s)${state.song ? ` · Audio : ${state.songLabel || state.song}` : ""}`
        : `${state.images.length} image(s) ready${state.song ? ` · Audio: ${state.songLabel || state.song}` : ""}`;
    }
  }
}

async function importImages(fileList) {
  const files = [...(fileList || [])];
  if (!files.length) return;
  const form = new FormData();
  for (const file of files) form.append("files", file);
  try {
    status(fr() ? "Importation des images…" : "Importing images…");
    const res = await (await api("/api/vyrola/images", { method: "POST", body: form })).json();
    await refreshImageLibrary();
    notice(fr()
      ? `✓ ${(res.added || []).length} image(s) importée(s) (originaux conservés).`
      : `✓ ${(res.added || []).length} image(s) imported (originals preserved).`);
    status("");
    if (state.step === 2) renderScenes();
  } catch (error) {
    notice(String(error?.message || error));
  }
}

async function importAudio(file) {
  if (!file) return;
  try {
    status(fr() ? "Importation de la musique…" : "Importing audio…");
    const filename = await upload(file, "song");
    state.song = filename;
    state.songLabel = file.name;
    const musicSel = $("#nx-music");
    if (musicSel) musicSel.value = "auto";
    renderMediaBar();
    saveProject();
    notice(`✓ ${file.name}`);
    status("");
  } catch (error) {
    notice(String(error?.message || error));
  }
}

// ------------------------------------------------------------------ engine panel
async function refreshEngines() {
  const box = $("#nx-engine-lines");
  if (!box) return;
  try {
    const [engRes, ollamaRes, voiceRes] = await Promise.all([
      api("/api/vyrola/engines").then(r => r.json()),
      api("/api/vyrola/ollama").then(r => r.json()).catch(() => ({})),
      api("/api/vyrola/voice").then(r => r.json()).catch(() => ({ available: false })),
    ]);
    const engines = engRes.engines || [];
    const byName = Object.fromEntries(engines.map(engine => [engine.name, engine]));
    const row = (label, ok, detail, warn = false) =>
      `<div class="nx-engine-line ${ok ? "ok" : warn ? "warn" : "off"}">` +
      `<span class="dot">${ok ? "✓" : warn ? "△" : "·"}</span>` +
      `<span>${esc(label)} <small>— ${esc(detail)}</small></span></div>`;

    const isReady = e => e && ["installed_tested", "installed_untested"].includes(e.status);
    const desc = e => !e ? (fr() ? "non détecté" : "not detected")
      : (fr() ? (e.detail_fr || e.status) : (e.detail_en || e.status));

    const lines = [
      row(fr() ? "Ollama — Scénarios & prompts" : "Ollama — Scripts & prompts",
        Boolean(ollamaRes.available),
        (ollamaRes.models || []).length
          ? `${ollamaRes.models.length} ${fr() ? "modèle(s)" : "model(s)"}`
          : (fr() ? "non détecté" : "not detected")),
    ];
    for (const [key, label] of [
      ["fastmetal", "FastMetal-QAD (Mac MLX)"],
      ["fastwan", "FastWan-QAD (CUDA/WSL)"],
      ["phosphene", "Phosphene / LTX (Mac)"],
      ["wangp", "WanGP (Windows)"],
    ]) {
      const e = byName[key];
      if (!e || e.status === "incompatible") continue;
      lines.push(row(label, isReady(e), desc(e), e.status === "theoretical"));
    }
    const comfy = byName.comfyui;
    if (comfy) {
      lines.push(row("ComfyUI", isReady(comfy), desc(comfy), comfy.status === "theoretical"));
    }
    lines.push(row(fr() ? "Voix locale — Narration" : "Local voice — Narration",
      Boolean(voiceRes.available),
      fr() ? (voiceRes.detail_fr || voiceRes.status || "non détecté")
        : (voiceRes.detail_en || voiceRes.status || "not detected")));
    const ffmpeg = byName.ffmpeg_motion || {};
    lines.push(row(fr() ? "FFmpeg — Montage & caméra" : "FFmpeg — Montage & camera",
      isReady(ffmpeg), desc(ffmpeg)));

    box.innerHTML = lines.join("");
    const pill = $("#nx-engine-state");
    const ready = engines.filter(isReady).length;
    if (pill) {
      pill.textContent = ready
        ? `✓ ${ready} ${fr() ? "prêt(s)" : "ready"}`
        : (fr() ? "— indisponible" : "— unavailable");
    }
    $("#nx-engine-pill")?.classList.toggle("missing", !ready);
  } catch {
    box.innerHTML = `<div class="nx-engine-line off"><span class="dot">·</span><span>${fr() ? "Statuts indisponibles" : "Statuses unavailable"}</span></div>`;
  }
}

// ------------------------------------------------------------------ projects
async function refreshProjects() {
  const box = $("#nx-projects");
  if (!box) return;
  try {
    const data = await (await api("/api/vyrola/projects")).json();
    const items = (data.projects || []).slice(0, 3);
    box.innerHTML = items.map((project, index) => `<div class="nx-project" data-project="${esc(project.id)}">
      <img src="${["/assets/vyrola/cat-cuisine.webp", "/assets/vyrola/cat-music.webp", "/assets/vyrola/cat-pub.webp"][index % 3]}" alt="">
      <div class="meta"><b>${esc(project.title || project.id)}</b><small>${esc(project.step || "")} · ${esc(project.mode || "")}</small></div>
      <div class="go">▶</div></div>`).join("") ||
      `<div style="padding:12px 15px;color:var(--muted);font-size:12px">${fr() ? "Aucun projet pour l'instant." : "No projects yet."}</div>`;
    box.querySelectorAll(".nx-project").forEach(row => {
      row.onclick = () => resumeProject(row.dataset.project);
    });
  } catch { /* keep last view */ }
}

async function resumeProject(projectId) {
  if (!projectId) return;
  try {
    const data = await (await api(`/api/vyrola/projects/${encodeURIComponent(projectId)}/resume`)).json();
    const project = data.project || {};
    setProjectId(project.id || projectId);
    state.scenarioId = project.scenario_id || "";
    state.scenario = project.scenario || null;
    state.song = project.song || "";
    state.songLabel = project.song || "";
    const s = project.settings || {};
    if (s.type) selectCategory(normType(s.type));
    if (s.duration && $("#nx-duration")) $("#nx-duration").value = s.duration;
    if (s.format && $("#nx-format")) $("#nx-format").value = s.format;
    if (s.engine && $("#nx-engine")) $("#nx-engine").value = s.engine;
    if (s.mode && $("#nx-mode")) $("#nx-mode").value = s.mode;
    if (s.quality && $("#nx-quality")) $("#nx-quality").value = s.quality;
    if (s.resolution && $("#nx-resolution")) $("#nx-resolution").value = s.resolution;
    if (s.narration && $("#nx-narration")) $("#nx-narration").value = s.narration;
    if (s.music && $("#nx-music")) $("#nx-music").value = s.music;
    if (s.subtitles && $("#nx-subtitles")) $("#nx-subtitles").value = s.subtitles;
    if (s.description && $("#nx-prompt-text")) {
      $("#nx-prompt-text").value = s.description;
      $("#nx-prompt-text").dispatchEvent(new Event("input"));
    }
    await refreshImageLibrary();
    renderMediaBar();
    const stepNum = data.step === "video" ? 3 : data.step === "storyboard" ? 2 : 1;
    showHome();
    showStep(state.scenario ? stepNum : 1);
    notice(fr() ? `✓ Projet repris : ${project.title || projectId}` : `✓ Resumed project: ${project.title || projectId}`);
  } catch (error) {
    notice(String(error?.message || error));
  }
}

async function deleteProject(projectId) {
  try {
    await api(`/api/vyrola/projects/${encodeURIComponent(projectId)}`, { method: "DELETE" });
    if (state.projectId === projectId) {
      setProjectId(newProjectId());
      state.scenario = null;
      state.scenarioId = "";
      showStep(1);
    }
    await refreshProjects();
    notice(fr() ? "Projet supprimé." : "Project deleted.");
  } catch (error) {
    notice(String(error?.message || error));
  }
}

function saveProject(pushHistory = true) {
  if (!state.projectId) setProjectId(newProjectId());
  const stepName = state.step === 1 ? "configuration" : state.step === 2 ? "storyboard" : "video";
  api("/api/vyrola/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      id: state.projectId,
      title: state.scenario?.title || "VYROLA",
      mode: "magic",
      step: stepName,
      scenario_id: state.scenarioId,
      scenario: state.scenario,
      song: state.song,
      push_history: pushHistory,
      settings: {
        type: state.type,
        description: ($("#nx-prompt-text")?.value || "").trim(),
        mode: $("#nx-mode")?.value,
        duration: $("#nx-duration")?.value,
        format: $("#nx-format")?.value,
        engine: $("#nx-engine")?.value,
        quality: $("#nx-quality")?.value,
        resolution: $("#nx-resolution")?.value,
        narration: $("#nx-narration")?.value,
        music: $("#nx-music")?.value,
        subtitles: $("#nx-subtitles")?.value,
        last_export: state.lastExport,
      },
    }),
  }).then(() => refreshProjects()).catch(() => {});
}

// ------------------------------------------------------------------ create flow
function collectDescription() {
  const typed = ($("#nx-prompt-text")?.value || "").trim();
  const preset = TYPE_PRESETS[state.type] || TYPE_PRESETS.cuisine;
  return typed || (fr()
    ? `Une belle vidéo : ${preset.fr.toLowerCase()}, ambiance cinématographique.`
    : `A beautiful video: ${preset.en.toLowerCase()}, cinematic mood.`);
}

async function createStoryboard() {
  if (state.busy) return;
  const button = $("#nx-create");
  try {
    state.busy = true;
    state.lastExport = "";
    button?.classList.add("busy");
    status(fr() ? "Analyse de votre demande et création du storyboard…" : "Reading your request and building the storyboard…");

    const preset = TYPE_PRESETS[state.type] || TYPE_PRESETS.cuisine;
    const duration = Number($("#nx-duration")?.value) || 30;
    const description = collectDescription();
    const useMusic = Boolean(state.song) && ($("#nx-music")?.value !== "none") && preset.music;

    let result;
    if (useMusic) {
      const analysis = await (await api("/api/vyrola/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ song: state.song, beats_per_bar: 4 }),
      })).json();
      result = await (await api("/api/vyrola/scenario", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          analysis_id: analysis.id,
          title: `${preset[lang()]} — ${new Date().toLocaleDateString()}`,
          style_direction: `${preset.direction}; ${description}`,
          decor: preset.direction,
          use_ollama: true,
          target_scene_seconds: Math.max(4, Math.min(10, Math.round(duration / 5))),
        }),
      })).json();
    } else {
      result = await (await api("/api/vyrola/scenario/simple", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: `${preset[lang()]} — ${new Date().toLocaleDateString()}`,
          description,
          project_type: state.type,
          style_direction: `${preset.direction}; cinematic look`,
          duration_seconds: duration,
          scene_seconds: Math.max(4, Math.min(10, Math.round(duration / Math.max(2, Math.round(duration / 6))))),
          decor: preset.direction,
          language: lang(),
          use_ollama: true,
        }),
      })).json();
    }

    state.scenarioId = result.id;
    state.scenario = result.scenario;
    state.lastContentPack = result.content_pack || null;

    // Auto-assign uploaded images in order if the user already imported some.
    if (state.images.length && state.scenario?.scenes?.length) {
      for (const scene of state.scenario.scenes) {
        if (!scene.image_id) {
          const img = state.images[scene.index % state.images.length];
          scene.image_id = img.id;
          scene.image_source = "personal";
        }
      }
    }

    if (!state.projectId) setProjectId(newProjectId());
    await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/sync`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenes: state.scenario?.scenes || [] }),
    }).catch(() => {});

    status(fr() ? "Storyboard prêt — examinez vos scènes." : "Storyboard ready — review your scenes.");
    saveProject(true);
    showStep(2);
    document.dispatchEvent(new CustomEvent("vyrola:scenario-updated", { detail: { scenario: state.scenario, scenarioId: state.scenarioId, projectId: state.projectId } }));
  } catch (error) {
    const msg = String(error?.message || error);
    notice(msg);
    status(msg);
  } finally {
    state.busy = false;
    button?.classList.remove("busy");
  }
}

// ------------------------------------------------------------------ storyboard cards
function renderScenes() {
  const box = $("#nx-scenes");
  if (!box) return;
  const scenes = state.scenario?.scenes || [];
  box.innerHTML = "";
  if (!scenes.length) {
    box.innerHTML = `<div style="color:var(--muted)">${fr() ? "Aucune scène pour l'instant." : "No scenes yet."}</div>`;
    return;
  }
  for (const scene of scenes) {
    const card = document.createElement("div");
    card.className = "nx-scene";
    const imgRec = imageRecordFor(scene);
    const imgSrc = imgRec ? `/api/vyrola/images/file/${encodeURIComponent(imgRec.thumbnail || imgRec.file)}` : "";
    const imageBox = imgSrc
      ? `<div class="imgbox"><img src="${imgSrc}" alt=""></div>`
      : `<div class="imgbox">${fr() ? "Aucune image assignée (importez ou générez via IA)" : "No image assigned (import or generate via AI)"}</div>`;

    card.innerHTML = `<div class="head"><b>${esc(scene.number ?? scene.index + 1)}</b>
        <span>${Math.round(scene.start_second || 0)}s → ${Math.round(scene.end_second || 0)}s</span>
        ${scene.locked ? "🔒" : ""}</div>
      ${imageBox}
      <p>${esc(scene.action || "")}</p>
      <p style="color:var(--muted)"><small>${esc(scene.shot_scale || "")} · ${esc(scene.camera || "")}</small></p>`;

    // Per-scene image picker
    const select = document.createElement("select");
    select.className = "nx-scene-select";
    select.innerHTML = `<option value="">${fr() ? "— Choisir une image —" : "— Pick an image —"}</option>` +
      state.images.map(img => `<option value="${esc(img.id)}" ${imgRec?.id === img.id ? "selected" : ""}>${esc(img.file)}</option>`).join("");
    select.onchange = () => {
      if (state.scenarioId) {
        sceneAction("/api/vyrola/scenario/scene/edit", {
          scenario_id: state.scenarioId, index: scene.index, image_id: select.value,
        });
      } else {
        scene.image_id = select.value;
        renderScenes();
        saveProject(true);
      }
    };
    card.append(select);

    const edit = document.createElement("button");
    edit.textContent = fr() ? "✏ Modifier" : "✏ Edit";
    edit.onclick = () => {
      const text = prompt(fr() ? "Description / action de la scène :" : "Scene description / action:", scene.action || "");
      if (text === null || !text.trim()) return;
      sceneAction("/api/vyrola/scenario/scene/edit", {
        scenario_id: state.scenarioId,
        index: scene.index,
        action: text.trim(),
        prompt: text.trim(),
      });
    };
    const lock = document.createElement("button");
    lock.textContent = scene.locked ? (fr() ? "🔓 Déverrouiller" : "🔓 Unlock") : (fr() ? "🔒 Verrouiller" : "🔒 Lock");
    lock.onclick = () => sceneAction("/api/vyrola/scenario/scene/lock", {
      scenario_id: state.scenarioId, index: scene.index, locked: !scene.locked,
    });
    const regen = document.createElement("button");
    regen.textContent = fr() ? "↻ Régénérer" : "↻ Regenerate";
    regen.onclick = () => sceneAction("/api/vyrola/scenario/scene", {
      scenario_id: state.scenarioId, index: scene.index,
    });
    card.append(edit, lock, regen);
    box.append(card);
  }
}

async function sceneAction(endpoint, payload) {
  try {
    const data = await (await api(endpoint, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    })).json();
    state.scenario = data.scenario;
    renderScenes();
    if (state.step === 3) renderRenders();
    saveProject(true);
    document.dispatchEvent(new CustomEvent("vyrola:scenario-updated", { detail: { scenario: state.scenario, scenarioId: state.scenarioId, projectId: state.projectId } }));
  } catch (error) {
    notice(String(error?.message || error));
  }
}

async function undoRedo(kind) {
  if (!state.projectId) return;
  try {
    const data = await (await api(`/api/vyrola/projects/${encodeURIComponent(state.projectId)}/${kind}`, { method: "POST" })).json();
    if (data.scenario) {
      state.scenario = data.scenario;
      renderScenes();
      if (state.step === 3) renderRenders();
    }
    notice(kind === "undo" ? (fr() ? "↩ Annulé." : "↩ Undone.") : (fr() ? "↪ Rétabli." : "↪ Redone."));
  } catch (error) {
    notice(String(error?.message || error));
  }
}

// ------------------------------------------------------------------ video step (real renders)
function renderRenders() {
  const box = $("#nx-renders");
  if (!box) return;
  const scenes = state.scenario?.scenes || [];
  box.innerHTML = "";
  for (const scene of scenes) {
    const card = document.createElement("div");
    card.className = "nx-scene";
    card.id = `nx-render-${scene.index}`;
    card.innerHTML = `<div class="head"><b>${esc(scene.number ?? scene.index + 1)}</b><span data-state>⏳ ${fr() ? "en attente" : "pending"}</span></div>
      <p>${esc((scene.action || "").slice(0, 120))}</p>`;
    box.append(card);
  }
}

async function refreshQueueStatus() {
  if (!state.projectId) return null;
  try {
    const q = await (await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}`)).json();
    const summary = $("#nx-queue-summary");
    if (summary) {
      summary.textContent = `${q.done_count ?? 0}/${q.total ?? 0} ${fr() ? "scènes" : "scenes"} · ` +
        `${Math.round((q.progress || 0) * 100)}%${q.paused ? " · ⏸" : ""}${q.worker_running ? " · ⚙" : ""}`;
    }
    for (const job of q.jobs || []) {
      const label = $(`#nx-render-${job.scene_index} [data-state]`);
      if (!label) continue;
      if (job.state === "done") label.textContent = `✅ ${fr() ? "terminée" : "done"}`;
      else if (job.state === "running") label.textContent = `⏳ ${fr() ? "en cours…" : "running…"}`;
      else if (job.state === "failed") label.textContent = `❌ ${job.error || "erreur"}`;
      else if (job.state === "cancelled") label.textContent = `⏹ ${fr() ? "annulée" : "cancelled"}`;
      else label.textContent = `• ${fr() ? "en attente" : "pending"}`;
    }
    return q;
  } catch { return null; }
}

async function renderAllScenes() {
  const scenes = state.scenario?.scenes || [];
  if (!scenes.length) { notice(fr() ? "Aucune scène à générer." : "No scenes to render."); return; }
  await refreshImageLibrary();
  const { width, height } = currentDimensions();
  const engine = $("#nx-engine")?.value || "auto";
  const quality = $("#nx-quality")?.value || "balanced";
  const mode = $("#nx-mode")?.value || "auto";

  state.paused = false;
  state.cancelled = false;
  status(fr() ? "Synchronisation de la file et lancement des rendus…" : "Syncing queue and starting renders…", 3);

  await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/sync`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenes }),
  }).catch(() => {});

  const q = await refreshQueueStatus();
  const doneSet = new Set((q?.jobs || []).filter(j => j.state === "done" && j.output).map(j => j.scene_index));
  let okCount = 0;

  for (const scene of scenes) {
    if (state.cancelled || state.paused) break;
    if (doneSet.has(scene.index)) { okCount++; continue; }
    const label = $(`#nx-render-${scene.index} [data-state]`);
    const imgRec = imageRecordFor(scene) || (state.images.length ? state.images[scene.index % state.images.length] : null);
    const imageFile = imgRec ? imgRec.file : "";
    try {
      if (label) label.textContent = `⏳ ${fr() ? "génération…" : "rendering…"}`;
      const result = await (await api("/api/vyrola/scene/render", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_id: state.projectId,
          scene_index: scene.index,
          image_file: imageFile,
          prompt: scene.prompt || scene.action || "",
          motion: scene.motion || scene.camera || "gentle drift",
          seconds: Math.max(2, Math.min(30, scene.duration || 5)),
          fps: 24,
          width,
          height,
          engine,
          quality,
          mode,
          title: scene.action || `Scene ${scene.number || scene.index + 1}`,
        }),
      })).json();
      okCount++;
      if (label) label.textContent = `✅ ${fr() ? "terminée" : "done"} — ${result.camera_label_fr || result.motion_kind || ""}`;
      status(fr() ? (result.camera_animation_warning_fr || result.message_fr || "") : (result.camera_animation_warning_en || result.message_en || ""), 3);
    } catch (error) {
      if (label) label.textContent = `❌ ${String(error?.message || error)}`;
    }
    await refreshQueueStatus();
  }
  if (okCount > 0 && !state.cancelled) {
    notice(fr() ? `${okCount} scène(s) prête(s) — lancez le montage automatique.` : `${okCount} scene(s) ready — run automatic montage.`);
  }
}

async function assembleMontage() {
  try {
    const queue = await (await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}`)).json();
    const clips = (queue.jobs || []).filter(job => job.state === "done" && job.output).map(job => job.output);
    if (!clips.length) { notice(fr() ? "Générez d'abord vos scènes." : "Render your scenes first."); return; }

    const tracks = [];
    if (state.song && $("#nx-music")?.value !== "none") {
      tracks.push({ path: `uploads/${state.song}`, kind: "music", volume: 0.7 });
    }
    // Optional local voice narration (only if requested AND a local voice engine is available)
    const narLang = $("#nx-narration")?.value || "none";
    if (narLang !== "none") {
      const voiceInfo = await api("/api/vyrola/voice").then(r => r.json()).catch(() => ({ available: false }));
      if (voiceInfo.available) {
        const script = (state.scenario?.scenes || []).map(s => s.narration || s.action || "").filter(Boolean).join(". ");
        if (script) {
          const spoken = await api("/api/vyrola/voice/speak", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: script.slice(0, 4500), lang: narLang }),
          }).then(r => r.json()).catch(() => null);
          if (spoken?.file) {
            state.narrationFile = spoken.file;
            tracks.push({ path: `vyrola/narration/${spoken.file}`, kind: "voice", volume: 1.0 });
          }
        }
      }
    }

    // Optional subtitles generated from scenes
    const subtitles = [];
    if ($("#nx-subtitles")?.value === "on") {
      for (const scene of state.scenario?.scenes || []) {
        const line = (scene.narration || scene.lyrics_excerpt || scene.action || "").trim();
        if (line) subtitles.push({ start: scene.start_second || 0, end: scene.end_second || 4, text: line.slice(0, 120) });
      }
    }

    const { width, height, format, resolution } = currentDimensions();
    status(fr() ? "Montage FFmpeg en cours…" : "Running FFmpeg montage…", 3);
    const result = await (await api("/api/vyrola/montage", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_id: state.projectId,
        clips,
        audio_tracks: tracks,
        subtitles,
        fade_in: 0.4,
        fade_out: 1.0,
        width,
        height,
        credits_text: state.scenario?.title || "",
      }),
    })).json();

    let finalFile = result.output;
    let finalUrl = `/api/vyrola/exports/${encodeURIComponent(finalFile)}`;
    state.lastExport = finalFile;

    const video = $("#nx-video"), poster = $("#nx-poster"), dl = $("#nx-download-mp4");
    if (video) {
      video.hidden = false;
      video.src = finalUrl;
      if (poster) poster.hidden = true;
      video.onloadedmetadata = () => {
        const badge = $("#nx-res-badge");
        if (badge) badge.textContent = `RÉEL ${video.videoWidth}×${video.videoHeight} (${format})`;
        const time = $("#nx-play-time");
        if (time) time.textContent = `0:00 / ${Math.round(video.duration || 0)}s`;
      };
      video.ontimeupdate = () => {
        const bar = $("#nx-play-bar");
        if (bar && video.duration) bar.style.width = `${(video.currentTime / video.duration) * 100}%`;
      };
    }
    if (dl) {
      dl.hidden = false;
      dl.href = `${finalUrl}?download=true`;
      dl.setAttribute("download", finalFile);
    }
    status(fr()
      ? `Montage terminé : ${finalFile} (${resolution}, ${format})`
      : `Montage done: ${finalFile} (${resolution}, ${format})`, 3);
    notice(fr() ? "✓ Vidéo MP4 prête au téléchargement !" : "✓ MP4 video ready to download!");
    saveProject(false);
  } catch (error) {
    notice(String(error?.message || error));
    status(String(error?.message || error), 3);
  }
}

// ------------------------------------------------------------------ modals
function openModal(kind) {
  const back = document.createElement("div");
  back.className = "nx-modal-back";
  const modal = document.createElement("div");
  modal.className = "nx-modal";
  const close = document.createElement("button");
  close.className = "close"; close.textContent = "✕";
  close.onclick = () => back.remove();
  back.onclick = event => { if (event.target === back) back.remove(); };
  modal.append(close);
  back.append(modal);
  document.body.append(back);

  const render = {
    engines: async () => {
      const data = await (await api("/api/vyrola/engines")).json();
      const hw = data.machine || {};
      modal.insertAdjacentHTML("beforeend", `<h3>⚛ NEXORA MAGIC ENGINE — ${fr() ? "moteurs détectés" : "detected engines"}</h3>
        <p style="color:var(--muted);font-size:12.5px">${esc(hw.family || "")} · ${esc(hw.system || "")} ${esc(hw.machine || "")}${hw.ram_gb ? ` · ${hw.ram_gb} Go RAM` : ""}</p>
        <table><tr><th>Moteur</th><th>Statut réel</th><th>Licence</th></tr>
        ${(data.engines || []).map(engine => `<tr><td>${esc(engine.label)}</td><td>${esc(engine.status)}</td>
          <td style="font-size:11px">${esc(engine.license_note_fr || "")}</td></tr>`).join("")}</table>`);
    },
    models: async () => {
      const data = await (await api("/api/vyrola/models")).json();
      modal.insertAdjacentHTML("beforeend", `<h3>🧩 ${fr() ? "Modèles IA & Installateur" : "AI Models & Installer"}</h3>
        <p style="color:var(--muted);font-size:12.5px">${esc(data.policy_fr || data.policy_en || "")}</p>
        <table><tr><th>Modèle</th><th>Taille</th><th>Licence</th><th>Statut</th></tr>
        ${(data.models || []).map(model => `<tr><td>${esc(model.name)}</td><td>${esc(model.size_gb)} Go</td>
          <td style="font-size:11px">${esc(model.license)}${model.warning_fr ? " ⚠" : ""}</td>
          <td>${esc(model.test_status)}</td></tr>`).join("")}</table>`);
    },
    library: async () => {
      await refreshImageLibrary();
      modal.insertAdjacentHTML("beforeend", `<h3>🖼 ${fr() ? "Bibliothèque d'images" : "Image library"}</h3>
        <p style="color:var(--muted);font-size:12.5px">${fr() ? "Vos originaux sont conservés tels quels (JPG, JPEG, PNG, WEBP)." : "Originals preserved untouched (JPG, JPEG, PNG, WEBP)."}</p>
        <p><button type="button" class="nx-media-btn" id="nx-modal-upload">+ ${fr() ? "Importer des images" : "Import images"}</button></p>
        <div class="nx-scene-grid">${state.images.map(image => `
          <div class="nx-scene"><div class="imgbox"><img src="/api/vyrola/images/file/${encodeURIComponent(image.thumbnail || image.file)}" alt=""></div>
          <p><small>${esc(image.file)}</small></p>
          <button type="button" data-del-img="${esc(image.file)}">🗑 ${fr() ? "Supprimer" : "Delete"}</button></div>`).join("") ||
          `<p style="color:var(--muted)">${fr() ? "Aucune image importée." : "No images imported."}</p>`}</div>`);
      modal.querySelector("#nx-modal-upload")?.addEventListener("click", () => {
        const inp = document.createElement("input");
        inp.type = "file"; inp.accept = ".jpg,.jpeg,.png,.webp,image/*"; inp.multiple = true;
        inp.onchange = async () => { await importImages(inp.files); back.remove(); openModal("library"); };
        inp.click();
      });
      modal.querySelectorAll("[data-del-img]").forEach(btn => {
        btn.onclick = async () => {
          await api(`/api/vyrola/images/${encodeURIComponent(btn.dataset.delImg)}`, { method: "DELETE" });
          await refreshImageLibrary();
          back.remove(); openModal("library");
        };
      });
    },
    projects: async () => {
      const data = await (await api("/api/vyrola/projects")).json();
      const rows = (data.projects || []).map(project => `<tr>
        <td>${esc(project.title || project.id)}</td>
        <td>${esc(project.step || "")}</td>
        <td>${esc(project.mode || "")}</td>
        <td class="nx-project-actions">
          <button type="button" class="nx-media-btn" data-open-proj="${esc(project.id)}">▶ ${fr() ? "Reprendre" : "Resume"}</button>
          <button type="button" class="nx-media-btn" data-del-proj="${esc(project.id)}">🗑</button>
        </td></tr>`).join("");
      modal.insertAdjacentHTML("beforeend", `<h3>📁 ${fr() ? "Projets" : "Projects"}</h3>
        <p><button type="button" class="nx-media-btn" id="nx-new-proj">+ ${fr() ? "Nouveau projet" : "New project"}</button></p>
        <table><tr><th>Titre</th><th>Étape</th><th>Mode</th><th>Actions</th></tr>
        ${rows || `<tr><td colspan="4">${fr() ? "Aucun projet." : "No projects."}</td></tr>`}</table>`);
      modal.querySelector("#nx-new-proj")?.addEventListener("click", () => {
        setProjectId(newProjectId());
        state.scenario = null; state.scenarioId = ""; state.song = ""; state.lastExport = "";
        renderMediaBar(); showStep(1); back.remove();
        notice(fr() ? "Nouveau projet initialisé." : "New project started.");
      });
      modal.querySelectorAll("[data-open-proj]").forEach(btn => {
        btn.onclick = async () => { await resumeProject(btn.dataset.openProj); back.remove(); };
      });
      modal.querySelectorAll("[data-del-proj]").forEach(btn => {
        btn.onclick = async () => {
          if (!confirm(fr() ? "Supprimer ce projet ?" : "Delete this project?")) return;
          await deleteProject(btn.dataset.delProj);
          back.remove(); openModal("projects");
        };
      });
    },
    voice: async () => {
      const info = await api("/api/vyrola/voice").then(r => r.json()).catch(() => ({ available: false }));
      modal.insertAdjacentHTML("beforeend", `<h3>🎙 Magic Voice (${fr() ? "local" : "local"})</h3>
        <p style="color:var(--muted);font-size:12.5px">${esc(fr() ? (info.detail_fr || "Aucun moteur vocal local détecté.") : (info.detail_en || "No local voice engine detected."))}</p>
        <textarea id="nx-voice-text" rows="4" style="width:100%;margin:8px 0" placeholder="${fr() ? "Texte de narration…" : "Narration text…"}"></textarea>
        <p><button type="button" class="nx-media-btn" id="nx-voice-run" ${info.available ? "" : "disabled"}>▶ ${fr() ? "Générer la voix" : "Synthesize"}</button></p>
        <audio id="nx-voice-audio" controls hidden style="width:100%;margin-top:8px"></audio>`);
      modal.querySelector("#nx-voice-run")?.addEventListener("click", async () => {
        const text = (modal.querySelector("#nx-voice-text")?.value || "").trim();
        if (!text) return;
        const res = await (await api("/api/vyrola/voice/speak", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, lang: lang() }),
        })).json();
        const audio = modal.querySelector("#nx-voice-audio");
        if (audio && res.file) {
          audio.hidden = false;
          audio.src = `/api/vyrola/narration/${encodeURIComponent(res.file)}`;
          audio.play().catch(() => {});
        }
      });
    },
  };
  (render[kind] || render.engines)().catch(error => {
    modal.insertAdjacentHTML("beforeend", `<p>${esc(error?.message || error)}</p>`);
  });
}

function selectCategory(typeKey) {
  const key = normType(typeKey);
  state.type = key;
  document.querySelectorAll(".nx-cat").forEach(card => {
    card.classList.toggle("selected", normType(card.dataset.type || card.dataset.cat) === key);
  });
}

// ------------------------------------------------------------------ navigation
function showHome() {
  const app = $("#nx-app"), studio = $("#nx-studio");
  if (app) app.hidden = false;
  if (studio) studio.hidden = true;
}

function showStudioPro(panelName = "") {
  const app = $("#nx-app"), studio = $("#nx-studio");
  if (app) app.hidden = true;
  if (studio) studio.hidden = false;
  const pro = $("#mode-pro");
  if (pro && !pro.classList.contains("active")) pro.click();
  if (panelName) {
    const nav = document.querySelector(`.nav[data-panel="${CSS.escape(panelName)}"]`);
    if (nav) nav.click();
  }
}

// ------------------------------------------------------------------ boot
function bind() {
  document.querySelectorAll(".nx-step").forEach(button => {
    button.addEventListener("click", () => showStep(Number(button.dataset.step)));
  });
  document.querySelectorAll(".nx-cat").forEach(card => {
    card.addEventListener("click", () => selectCategory(card.dataset.type || card.dataset.cat));
  });
  $("#nx-add-images-btn")?.addEventListener("click", () => $("#nx-image-input")?.click());
  $("#nx-image-input")?.addEventListener("change", e => importImages(e.target.files));
  $("#nx-add-audio-btn")?.addEventListener("click", () => $("#nx-audio-input")?.click());
  $("#nx-audio-input")?.addEventListener("change", e => importAudio(e.target.files?.[0]));
  $("#nx-music")?.addEventListener("change", e => {
    if (e.target.value === "import") $("#nx-audio-input")?.click();
  });

  document.querySelectorAll("[data-example]").forEach(button => {
    button.addEventListener("click", () => {
      const text = $("#nx-prompt-text");
      const examples = {
        "Recette de crêpes": fr()
          ? "Crée-moi une vidéo de 30 secondes présentant une recette de crêpes, avec une cuisine moderne, une voix féminine française, une musique douce et les ingrédients affichés à l'écran."
          : "Make a 30-second video presenting a crepe recipe, in a modern kitchen, with a French female voice, soft music and the ingredients on screen.",
        "Clip musical": fr()
          ? "Un clip musical cinématographique avec une chanteuse sur scène, des lumières rouges et un rythme percutant."
          : "A cinematic music video with a singer on stage, red stage lights and punchy rhythm.",
        "Bande-annonce": fr()
          ? "Une bande-annonce épique de 30 secondes pour un film d'aventure, musique puissante, plans rapides."
          : "An epic 30-second trailer for an adventure film, powerful music, fast cuts.",
        "Documentaire": fr()
          ? "Un court documentaire sur les lions de la savane, voix off posée, images majestueuses."
          : "A short documentary about savanna lions, calm voice-over, majestic shots.",
      };
      if (text && examples[button.dataset.example]) {
        text.value = examples[button.dataset.example];
        text.dispatchEvent(new Event("input"));
      }
    });
  });
  $("#nx-prompt-text")?.addEventListener("input", event => {
    const count = $("#nx-prompt-count");
    if (count) count.textContent = `${event.target.value.length} / 1000`;
  });
  $("#nx-dream")?.addEventListener("click", () => {
    const text = $("#nx-prompt-text");
    const ideas = fr()
      ? ["Un chat robot danse sous la pluie de néons rouges dans une rue de Tokyo la nuit.",
        "Une recette de pâtes fraîches filmée en gros plans cinématographiques dans une cuisine italienne.",
        "Une publicité luxueuse pour un parfum, flacon doré, reflets rouges et noirs."]
      : ["A robot cat dances under red neon rain in a Tokyo street at night.",
        "A fresh pasta recipe shot in cinematic close-ups in an Italian kitchen.",
        "A luxury perfume ad, golden bottle, red and black reflections."];
    if (text) {
      text.value = ideas[Math.floor(Math.random() * ideas.length)];
      text.dispatchEvent(new Event("input"));
    }
  });
  $("#nx-mic")?.addEventListener("click", () => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) {
      notice(fr() ? "Dictée vocale indisponible dans ce navigateur — utilisez le clavier." : "Speech dictation unavailable in this browser — use the keyboard.");
      return;
    }
    const recognition = new Recognition();
    recognition.lang = fr() ? "fr-FR" : "en-US";
    recognition.onresult = event => {
      const text = $("#nx-prompt-text");
      if (text) {
        text.value = (text.value + " " + event.results[0][0].transcript).trim();
        text.dispatchEvent(new Event("input"));
      }
    };
    recognition.start();
    notice(fr() ? "🎙 Parlez…" : "🎙 Speak…");
  });

  $("#nx-create")?.addEventListener("click", createStoryboard);
  $("#nx-validate")?.addEventListener("click", () => showStep(3));
  $("#nx-render-all")?.addEventListener("click", renderAllScenes);
  $("#nx-assemble")?.addEventListener("click", assembleMontage);
  $("#nx-undo-btn")?.addEventListener("click", () => undoRedo("undo"));
  $("#nx-redo-btn")?.addEventListener("click", () => undoRedo("redo"));
  $("#nx-undo-btn-2")?.addEventListener("click", () => undoRedo("undo"));
  $("#nx-redo-btn-2")?.addEventListener("click", () => undoRedo("redo"));
  $("#nx-pause-btn")?.addEventListener("click", async () => {
    state.paused = !state.paused;
    await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/pause`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ paused: state.paused }),
    }).catch(() => {});
    refreshQueueStatus();
    notice(state.paused ? (fr() ? "⏸ File en pause." : "⏸ Queue paused.") : (fr() ? "▶ File reprise." : "▶ Queue resumed."));
  });
  $("#nx-cancel-btn")?.addEventListener("click", () => {
    state.cancelled = true;
    notice(fr() ? "⏹ Arrêt demandé après la scène en cours." : "⏹ Stop requested after current scene.");
  });
  $("#nx-retry-btn")?.addEventListener("click", async () => {
    await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/retry-failed`, { method: "POST" }).catch(() => {});
    await refreshQueueStatus();
    renderAllScenes();
  });
  $("#nx-timeline-toggle")?.addEventListener("click", () => {
    document.dispatchEvent(new CustomEvent("vyrola:toggle-timeline", { detail: { scenario: state.scenario, scenarioId: state.scenarioId, projectId: state.projectId } }));
  });

  $("#nx-back-home")?.addEventListener("click", showHome);
  $("#nx-brand-home")?.addEventListener("click", e => { e.preventDefault(); showHome(); });
  $("#nx-lang-toggle")?.addEventListener("click", () => loadLanguage(fr() ? "en" : "fr"));
  $("#nx-fullscreen-btn")?.addEventListener("click", () => {
    if (!document.fullscreenElement) document.documentElement.requestFullscreen?.().catch(() => {});
    else document.exitFullscreen?.().catch(() => {});
  });

  document.querySelectorAll(".nx-topnav [data-nav], .nx-right [data-nav], .nx-side-brand").forEach(button => {
    button.addEventListener("click", () => {
      const kind = button.dataset.nav;
      if (kind === "home") { showHome(); return; }
      if (kind === "tools") { document.querySelector(".nx-bottom")?.scrollIntoView({ behavior: "smooth" }); return; }
      openModal(kind === "engines" ? "engines" : kind === "models" ? "models" : kind === "library" ? "library" : "projects");
    });
  });
  document.querySelectorAll(".nx-side-item").forEach(button => {
    button.addEventListener("click", () => {
      const side = button.dataset.side;
      document.querySelectorAll(".nx-side-item").forEach(other => other.classList.remove("active"));
      button.classList.add("active");
      if (side === "pro") { showStudioPro("video"); return; }
      if (side === "music") { showStudioPro("video"); return; }
      if (side === "models") { openModal("models"); return; }
      const map = { magic: "cuisine", cuisine: "cuisine", pub: "pub", short: "cinema", doc: "doc", humour: "humour" };
      selectCategory(map[side] || "cuisine");
      showHome();
    });
  });
  document.querySelectorAll(".nx-quick").forEach(button => {
    button.addEventListener("click", () => {
      const quick = button.dataset.quick;
      if (quick === "scenario") showStep(state.scenario ? 2 : 1);
      else if (quick === "images") openModal("library");
      else if (quick === "videos" || quick === "montage") showStep(state.scenario ? 3 : 1);
      else if (quick === "voice") openModal("voice");
      else if (quick === "music") showStudioPro("video");
      else if (quick === "subtitles") {
        const sel = $("#nx-subtitles");
        if (sel) { sel.value = sel.value === "on" ? "off" : "on"; notice(`💬 Sous-titres : ${sel.value}`); }
      }
    });
  });
  $("#nx-settings-btn")?.addEventListener("click", () => showStudioPro("settings"));
  $("#nx-engine-pill")?.addEventListener("click", () => openModal("engines"));

  document.addEventListener("vyrola:lang", () => {
    renderMediaBar();
    refreshEngines();
    refreshProjects();
  });
  document.addEventListener("vyrola:timeline-changed", e => {
    if (e.detail?.scenario) {
      state.scenario = e.detail.scenario;
      renderScenes();
      if (state.step === 3) renderRenders();
      saveProject(true);
    }
  });
}

export function initNxHome() {
  if (!$("#nx-app")) return;
  try {
    state.projectId = localStorage.getItem(PROJECT_STORAGE_KEY) || newProjectId();
    localStorage.setItem(PROJECT_STORAGE_KEY, state.projectId);
  } catch {
    state.projectId = newProjectId();
  }
  bind();
  refreshImageLibrary();
  refreshEngines();
  refreshProjects();
  showStep(1);
  setInterval(() => {
    if (!$("#nx-app")?.hidden) refreshEngines();
  }, 60_000);
}

document.addEventListener("DOMContentLoaded", initNxHome);
