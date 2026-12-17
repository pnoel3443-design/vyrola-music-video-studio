// VYROLA ULTIMATE — Ultra Premium Home (red & black interface).
// Every control is wired to real VYROLA/NEXORA/Mondo endpoints; statuses come
// from real local detections, never fake green indicators.

import { $, api, notice, upload } from "./core.js";
import { loadLanguage } from "./i18n.js";

const PROJECT_STORAGE_KEY = "vyrola-nx-project";

const state = {
  step: 1,
  type: "pub",
  scenarioId: "",
  scenario: null,
  projectId: "",
  song: "",
  songLabel: "",
  images: [],
  narrationFile: "",
  lastExport: "",
  sceneOutputs: {},
  hybridPlan: null,
  renderStartedAt: 0,
  elapsedTimer: null,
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
  for (const index of [1, 2, 3, 4]) {
    const pane = $(`#nx-pane-${index}`);
    if (pane) pane.hidden = index !== step;
  }
  document.querySelectorAll(".nx-step").forEach(button => {
    const num = Number(button.dataset.step);
    button.classList.toggle("active", num === step);
    button.classList.toggle("disabled", num > 1 && !state.scenario);
  });
  if (step === 2) { renderScenes(); refreshHybridBanner(); }
  if (step === 3) {
    renderRenders();
    refreshQueueStatus();
  }
  if (step === 4) {
    const fmt = $("#nx-format")?.value || "9:16";
    document.querySelectorAll('input[name="nx-exp-fmt"]').forEach(cb => {
      if (cb.value === fmt) cb.checked = true;
    });
  }
}

function setPreviewAspect(aspect, { syncSelect = false } = {}) {
  const valid = ["9:16", "16:9", "4:5", "1:1"].includes(aspect) ? aspect : "9:16";
  const stage = $("#nx-device-stage");
  if (stage) stage.dataset.aspect = valid;
  document.querySelectorAll("[data-preview-aspect]").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.previewAspect === valid);
  });
  if (syncSelect && $("#nx-format")) $("#nx-format").value = valid;
}

function fmtClock(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function loadPreviewVideo(url, badgeText = "", noteText = "") {
  const video = $("#nx-video"), poster = $("#nx-poster");
  if (!video || !url) return;
  video.hidden = false;
  video.src = url;
  if (poster) poster.hidden = true;
  if (badgeText && $("#nx-res-badge")) $("#nx-res-badge").textContent = badgeText;
  if (noteText && $("#nx-play-note")) $("#nx-play-note").textContent = noteText;
  video.onloadedmetadata = () => {
    if ($("#nx-res-badge") && video.videoWidth) {
      $("#nx-res-badge").textContent = `${video.videoWidth}×${video.videoHeight}${badgeText ? ` · ${badgeText}` : ""}`;
    }
    if ($("#nx-play-time")) $("#nx-play-time").textContent = `00:00 / ${fmtClock(video.duration)}`;
  };
  video.ontimeupdate = () => {
    const bar = $("#nx-play-bar");
    if (bar && video.duration) bar.style.width = `${(video.currentTime / video.duration) * 100}%`;
    if ($("#nx-play-time")) $("#nx-play-time").textContent = `${fmtClock(video.currentTime)} / ${fmtClock(video.duration)}`;
  };
}

function refreshSceneSwitcher(activeKey = "") {
  const box = $("#nx-scene-switcher");
  if (!box) return;
  const entries = Object.entries(state.sceneOutputs || {}).sort((a, b) => Number(a[0]) - Number(b[0]));
  const buttons = entries.map(([idx, info]) =>
    `<button type="button" class="${activeKey === idx ? "active" : ""}" data-sw-scene="${esc(idx)}">S${Number(idx) + 1}${info.isAi ? " ✨" : ""}</button>`
  );
  if (state.lastExport) {
    buttons.push(`<button type="button" class="${activeKey === "final" ? "active" : ""}" data-sw-scene="final">🎬 Final</button>`);
  }
  box.innerHTML = buttons.join("");
  box.querySelectorAll("[data-sw-scene]").forEach(btn => {
    btn.onclick = () => {
      const k = btn.dataset.swScene;
      if (k === "final" && state.lastExport) {
        loadPreviewVideo(`/api/vyrola/exports/${encodeURIComponent(state.lastExport)}`, "FINAL", state.lastExport);
        refreshSceneSwitcher("final");
      } else if (state.sceneOutputs[k]) {
        const it = state.sceneOutputs[k];
        loadPreviewVideo(it.url, it.isAi ? "VIDÉO IA" : "CAMÉRA (PAS IA)", `Scène ${Number(k) + 1}`);
        refreshSceneSwitcher(k);
      }
    };
  });
}

async function refreshHybridBanner() {
  const banner = $("#nx-hybrid-banner");
  const scenes = state.scenario?.scenes || [];
  if (!banner || !scenes.length) return;
  try {
    const plan = await (await api("/api/vyrola/hybrid/plan", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenes, mode: $("#nx-mode")?.value || "auto" }),
    })).json();
    state.hybridPlan = plan;
    banner.hidden = false;
    banner.innerHTML = `🔀 <b>Chaîne hybride (${esc(plan.project_strategy)})</b> : ` +
      `${plan.ai_video_scenes} scène(s) vidéo IA · ${plan.non_ai_scenes} scène(s) animation caméra / montage (pas IA).`;
  } catch { banner.hidden = true; }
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
    const up = document.createElement("button");
    up.textContent = "↑"; up.title = fr() ? "Monter la scène" : "Move up";
    up.disabled = scene.index === 0;
    up.onclick = () => moveScene(scene.index, scene.index - 1);
    const down = document.createElement("button");
    down.textContent = "↓"; down.title = fr() ? "Descendre la scène" : "Move down";
    down.disabled = scene.index >= scenes.length - 1;
    down.onclick = () => moveScene(scene.index, scene.index + 1);
    const durBtn = document.createElement("button");
    durBtn.textContent = `⏱ ${Math.round(scene.duration || 4)}s`;
    durBtn.title = fr() ? "Modifier la durée" : "Edit duration";
    durBtn.onclick = () => {
      const val = prompt(fr() ? "Durée de la scène (secondes, 1–30) :" : "Scene duration (seconds, 1–30):", String(scene.duration || 4));
      const num = Number(val);
      if (!Number.isFinite(num) || num <= 0 || num > 30) return;
      scene.duration = num;
      if (state.scenarioId) {
        sceneAction("/api/vyrola/scenario/scene/edit", { scenario_id: state.scenarioId, index: scene.index, duration: num });
      } else {
        recomputeSceneTimes(); renderScenes(); saveProject(true);
      }
    };
    const del = document.createElement("button");
    del.textContent = "🗑"; del.title = fr() ? "Supprimer la scène" : "Delete scene";
    del.onclick = () => {
      if (!confirm(fr() ? `Supprimer la scène ${scene.number ?? scene.index + 1} ?` : `Delete scene ${scene.number ?? scene.index + 1}?`)) return;
      if (state.scenarioId) {
        sceneAction("/api/vyrola/scenario/scene/delete", { scenario_id: state.scenarioId, index: scene.index });
      } else if (state.scenario?.scenes) {
        state.scenario.scenes.splice(scene.index, 1);
        recomputeSceneTimes(); renderScenes(); saveProject(true);
      }
    };
    const genImg = document.createElement("button");
    genImg.textContent = "🎨"; genImg.title = fr() ? "Générer une image IA locale" : "Generate local AI image";
    genImg.onclick = () => openModal("imagegen", { prompt: scene.prompt || scene.action || "", sceneIndex: scene.index });
    card.append(edit, durBtn, up, down, lock, regen, genImg, del);
    box.append(card);
  }
  const meta = $("#nx-storyboard-meta");
  if (meta) {
    const tot = scenes.reduce((a, s) => a + Number(s.duration || 0), 0);
    meta.textContent = `${scenes.length} scène(s) · ${Math.round(tot)} s au total · descriptions complètes`;
  }
}

function recomputeSceneTimes() {
  const scenes = state.scenario?.scenes || [];
  let t = 0;
  scenes.forEach((s, i) => {
    s.index = i; s.number = i + 1;
    const d = Number(s.duration || 4);
    s.start_second = t; s.end_second = t + d;
    t += d;
  });
}

function moveScene(fromIdx, toIdx) {
  const scenes = state.scenario?.scenes || [];
  if (toIdx < 0 || toIdx >= scenes.length) return;
  if (state.scenarioId) {
    sceneAction("/api/vyrola/scenario/scene/move", { scenario_id: state.scenarioId, from_index: fromIdx, to_index: toIdx });
  } else {
    const [item] = scenes.splice(fromIdx, 1);
    scenes.splice(toIdx, 0, item);
    recomputeSceneTimes(); renderScenes(); saveProject(true);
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
  const planMap = Object.fromEntries((state.hybridPlan?.scenes || []).map(p => [p.scene_index, p]));
  box.innerHTML = "";
  for (const scene of scenes) {
    const card = document.createElement("div");
    card.className = "nx-scene";
    card.id = `nx-render-${scene.index}`;
    const pinfo = planMap[scene.index];
    const stratTag = pinfo ? `<div style="font-size:10px;color:#ff9db0;margin-bottom:4px">${esc(fr() ? pinfo.label_fr : pinfo.label_en)}</div>` : "";
    const existing = state.sceneOutputs[String(scene.index)];
    const stateTxt = existing
      ? `✅ ${fr() ? "terminée" : "done"}${existing.isAi ? " (IA)" : " (caméra)"}`
      : `⏳ ${fr() ? "en attente" : "pending"}`;
    // Full non-truncated scene description (fixes prior .slice(0, 120) truncation bug).
    card.innerHTML = `<div class="head"><b>${esc(scene.number ?? scene.index + 1)}</b><span data-state>${stateTxt}</span></div>
      ${stratTag}
      <p>${esc(scene.action || scene.title || "")}</p>`;
    if (existing) {
      const playBtn = document.createElement("button");
      playBtn.textContent = fr() ? "▶ Aperçu live" : "▶ Live preview";
      playBtn.onclick = () => {
        loadPreviewVideo(existing.url, existing.isAi ? "VIDÉO IA" : "CAMÉRA (PAS IA)", `Scène ${scene.index + 1}`);
        refreshSceneSwitcher(String(scene.index));
      };
      card.append(playBtn);
    }
    const oneBtn = document.createElement("button");
    oneBtn.textContent = fr() ? "↻ Rendre cette scène" : "↻ Render scene";
    oneBtn.onclick = () => renderSingleScene(scene);
    card.append(oneBtn);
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

async function renderSingleScene(scene) {
  await refreshImageLibrary();
  const { width, height, format } = currentDimensions();
  const engine = $("#nx-engine")?.value || "auto";
  const quality = $("#nx-quality")?.value || "balanced";
  const mode = $("#nx-mode")?.value || "auto";
  const imgRec = imageRecordFor(scene) || (state.images.length ? state.images[scene.index % state.images.length] : null);
  const label = $(`#nx-render-${scene.index} [data-state]`);
  if (label) label.textContent = `⏳ ${fr() ? "génération…" : "rendering…"}`;
  try {
    const result = await (await api("/api/vyrola/scene/render", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_id: state.projectId,
        scene_index: scene.index,
        image_file: imgRec ? imgRec.file : "",
        prompt: scene.prompt || scene.action || "",
        motion: scene.motion || scene.camera || "gentle drift",
        seconds: Math.max(1, Math.min(30, Number(scene.duration || 4))),
        fps: 24, width, height, aspect: format, engine, quality, mode,
        title: scene.title || scene.action || `Scène ${scene.number || scene.index + 1}`,
      }),
    })).json();
    const url = result.preview_url || (result.relative_output ? `/api/vyrola/renders/${encodeURIComponent(basename(result.relative_output))}` : "");
    const isAi = Boolean(result.is_ai_video);
    if (url) {
      state.sceneOutputs[String(scene.index)] = { url, isAi, resolution: result.resolution || `${width}x${height}` };
      loadPreviewVideo(url, isAi ? "VIDÉO IA" : "CAMÉRA (PAS IA)", `Scène ${scene.index + 1} (${result.resolution || `${width}x${height}`})`);
      refreshSceneSwitcher(String(scene.index));
    }
    renderRenders();
    await refreshQueueStatus();
    return result;
  } catch (error) {
    if (label) label.textContent = `❌ ${String(error?.message || error)}`;
    throw error;
  }
}

async function renderAllScenes() {
  const scenes = state.scenario?.scenes || [];
  if (!scenes.length) { notice(fr() ? "Aucune scène à générer." : "No scenes to render."); return; }
  await refreshImageLibrary();
  await refreshHybridBanner();
  const engine = $("#nx-engine")?.value || "auto";
  const mode = $("#nx-mode")?.value || "auto";

  state.paused = false;
  state.cancelled = false;
  state.renderStartedAt = Date.now();
  const liveMeta = $("#nx-live-meta");
  let stageLabel = fr() ? "Préparation…" : "Preparing…";
  let etaLabel = fr() ? "non mesuré" : "not measured";

  // Pull real measured ETA if available (never fabricate!)
  try {
    const prof = await api("/api/vyrola/performance/profile").then(r => r.json());
    const buckets = Object.values(prof.buckets || {});
    const match = buckets.find(b => b.engine === engine || (engine === "auto" && b.summary?.wall_clock_seconds));
    if (match?.summary?.wall_clock_seconds?.median) {
      const perScene = Number(match.summary.wall_clock_seconds.median);
      etaLabel = `~${fmtClock(perScene * scenes.length)} (basé sur ${match.summary.count} mesure(s) réelle(s))`;
    }
  } catch {}

  clearInterval(state.elapsedTimer);
  const updateMeta = () => {
    if (!liveMeta) return;
    const elapsed = (Date.now() - state.renderStartedAt) / 1000;
    liveMeta.textContent = `${stageLabel} · Temps écoulé : ${fmtClock(elapsed)} · ETA : ${etaLabel}`;
  };
  updateMeta();
  state.elapsedTimer = setInterval(updateMeta, 1000);

  status(fr() ? "Synchronisation de la file…" : "Syncing queue…", 3);
  await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/sync`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenes }),
  }).catch(() => {});

  // Optional batch UMT5-XXL pre-encode when >= 2 scenes target FastMetal
  const fmCount = (state.hybridPlan?.scenes || []).filter(p => p.engine === "fastmetal").length;
  if ((engine === "fastmetal" || (engine === "auto" && fmCount >= 2)) && scenes.length >= 2) {
    stageLabel = fr() ? "Pré-encodage batch UMT5-XXL (1 seul chargement)…" : "Batch pre-encoding UMT5-XXL…";
    updateMeta();
    await api("/api/vyrola/engines/fastmetal/preencode", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompts: scenes.map(s => s.prompt || s.action || "").filter(Boolean), model_key: mode === "turbo" ? "fastmetal_1_3b" : "" }),
    }).catch(() => {});
  }

  const q = await refreshQueueStatus();
  const doneSet = new Set((q?.jobs || []).filter(j => j.state === "done" && j.output).map(j => j.scene_index));
  let okCount = 0;

  try {
    for (const scene of scenes) {
      if (state.cancelled || state.paused) break;
      if (doneSet.has(scene.index)) { okCount++; continue; }
      stageLabel = fr() ? `Génération scène ${scene.index + 1}/${scenes.length}…` : `Rendering scene ${scene.index + 1}/${scenes.length}…`;
      updateMeta();
      try {
        const result = await renderSingleScene(scene);
        okCount++;
        status(fr() ? (result.camera_animation_warning_fr || result.message_fr || `Scène ${scene.index + 1} prête.`) : (result.message_en || `Scene ${scene.index + 1} ready.`), 3);
      } catch (error) {
        status(String(error?.message || error), 3);
      }
      await refreshQueueStatus();
    }
  } finally {
    clearInterval(state.elapsedTimer);
    stageLabel = state.cancelled ? (fr() ? "Annulé" : "Cancelled") : (fr() ? `Terminé (${okCount}/${scenes.length})` : `Done (${okCount}/${scenes.length})`);
    updateMeta();
  }
  if (okCount > 0 && !state.cancelled) {
    notice(fr() ? `${okCount} scène(s) prête(s) — lancez le montage automatique ou exportez.` : `${okCount} scene(s) ready — run automatic montage or export.`);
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
    loadPreviewVideo(finalUrl, `FINAL ${format}`, finalFile);
    refreshSceneSwitcher("final");
    const dl = $("#nx-download-mp4");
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

async function loadSitevoryxDemo() {
  try {
    const aspect = $("#nx-format")?.value || "9:16";
    status(fr() ? "Chargement du projet démo SITEVORYX…" : "Loading SITEVORYX demo project…");
    const demo = await (await api("/api/vyrola/demo/sitevoryx", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ aspect, render_clips: false }),
    })).json();
    setProjectId(demo.project_id || "demo-sitevoryx");
    state.scenarioId = "";
    state.scenario = { id: "demo-sitevoryx", title: demo.brand, scenes: demo.scenes || [] };
    state.sceneOutputs = {};
    selectCategory("pub");
    if ($("#nx-brand-terms")) $("#nx-brand-terms").value = "SITEVORYX";
    if ($("#nx-prompt-text")) {
      $("#nx-prompt-text").value = `${demo.description_fr}\n\n${(demo.hashtags || []).join(" ")}`;
      $("#nx-prompt-text").dispatchEvent(new Event("input"));
    }
    setPreviewAspect(aspect, { syncSelect: true });
    await refreshProjects();
    status("");
    notice(`✓ ${demo.slogan}`);
    showStep(2);
  } catch (error) {
    notice(String(error?.message || error));
  }
}

async function runBatchExport() {
  const resBox = $("#nx-export-results");
  const stBox = $("#nx-status-4");
  const attested = Boolean($("#nx-export-attest")?.checked);
  if (!attested) { notice(fr() ? "Cochez la confirmation des droits avant d'exporter." : "Confirm rights before exporting."); return; }
  const ratios = [...document.querySelectorAll('input[name="nx-exp-fmt"]:checked')].map(cb => cb.value);
  if (!ratios.length) { notice(fr() ? "Sélectionnez au moins un format." : "Select at least one format."); return; }
  if (!state.lastExport) {
    await assembleMontage();
    if (!state.lastExport) return;
  }
  if (stBox) stBox.textContent = fr() ? `Export de ${ratios.length} format(s) en cours…` : `Exporting ${ratios.length} format(s)…`;
  if (resBox) resBox.innerHTML = "";
  const resolution = $("#nx-resolution")?.value || "1080p";
  for (const ratio of ratios) {
    try {
      const out = await (await api("/api/vyrola/export", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source: `vyrola/exports/${state.lastExport}`,
          aspect: ratio, resolution: resolution === "480p" ? "720p" : resolution,
          fps: 24, attested: true, fast_preset: true,
        }),
      })).json();
      if (resBox && out.download_url) {
        resBox.insertAdjacentHTML("beforeend", `<div class="nx-queue-bar"><span>✅ <b>${esc(ratio)}</b> · ${esc(out.resolution || resolution)} (${esc(out.output || "")})</span><a class="nx-download-btn" href="${esc(out.download_url)}" download>⬇ Télécharger</a></div>`);
      }
    } catch (error) {
      if (resBox) resBox.insertAdjacentHTML("beforeend", `<div class="nx-queue-bar"><span>❌ ${esc(ratio)} — ${esc(error?.message || error)}</span></div>`);
    }
  }
  if (stBox) stBox.textContent = fr() ? "Export terminé." : "Export finished.";
}

// ------------------------------------------------------------------ modals
function openModal(kind, opts = {}) {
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
    wizard: async () => {
      modal.insertAdjacentHTML("beforeend", `<h3>🪄 Assistant d'installation &amp; diagnostic VYROLA</h3><p class="nx-muted">Détection matérielle réelle en cours…</p>`);
      const [plan, diag, fmCache] = await Promise.all([
        api("/api/vyrola/install/plan").then(r => r.json()),
        api("/api/vyrola/diagnostics").then(r => r.json()).catch(() => ({})),
        api("/api/vyrola/engines/fastmetal/cache").then(r => r.json()).catch(() => ({ entries: 0, mb: 0 })),
      ]);
      const hw = plan.machine || {};
      const fm = diag.fastmetal || {};
      const av = plan.av_conflict || fm.av_conflict;
      const modelsHtml = (plan.recommended_models || []).map(m => `<tr>
        <td><b>${esc(m.name)}</b><br><small class="nx-muted">${esc(m.license)}</small></td>
        <td>${esc(m.size_gb)} Go<br><small class="nx-muted">disque ≥ ${esc(m.disk_gb)} Go</small></td>
        <td>${m.already_present ? "✅ Réutilisé" : (m.fits_disk ? "⏳ À confirmer" : "⚠ Disque faible")}</td>
        <td>${m.already_present ? "—" : `<button type="button" class="nx-media-btn" data-confirm-model="${esc(m.id)}">Confirmer &amp; voir commande</button>`}</td>
      </tr>`).join("");
      const engHtml = (plan.engine_install || []).map(e => `<tr>
        <td><b>${esc(e.engine)}</b></td>
        <td>${esc(e.status)}</td>
        <td>${(e.models || []).length ? esc(e.models.join(", ")) : "—"}</td>
      </tr>`).join("");
      modal.innerHTML = "";
      modal.append(close);
      modal.insertAdjacentHTML("beforeend", `
        <h3>🪄 Assistant d'installation VYROLA ULTIMATE</h3>
        <p class="nx-muted">${esc(plan.note_fr || "")}</p>
        <div class="nx-wizard-step">
          <h4>1. Matériel &amp; dépendances détectés</h4>
          <p style="font-size:12.5px"><b>Famille :</b> ${esc(hw.family || "")} · <b>OS :</b> ${esc(hw.system || "")} ${esc(hw.machine || "")} · <b>RAM :</b> ${esc(plan.ram_gb || 0)} Go · <b>VRAM :</b> ${esc(plan.vram_gb || plan.amd_vram_gb || 0)} Go · <b>Disque libre :</b> ${esc(plan.disk_free_gb || 0)} Go ${plan.disk_ok ? "✅" : "⚠"}</p>
          <p style="font-size:12px" class="nx-muted">Ollama : ${(plan.ollama_models || []).length ? esc(plan.ollama_models.join(", ")) : "aucun modèle détecté"} · FastVideo : ${esc(fm.repo || "non trouvé")} · Cache embeddings : ${esc(fmCache.entries || 0)} entrée(s) (${esc(fmCache.mb || 0)} Mo)</p>
          ${av?.both_installed ? `<p style="font-size:11.5px;color:#ffc46b">⚠ ${esc(av.note_fr)}</p>` : ""}
        </div>
        <div class="nx-wizard-step">
          <h4>2. Moteurs locaux (réutilisation automatique)</h4>
          <table><tr><th>Moteur</th><th>Statut réel</th><th>Poids vérifiés</th></tr>${engHtml}</table>
        </div>
        <div class="nx-wizard-step">
          <h4>3. Modèles compatibles (aucun téléchargement silencieux · total restant : ${esc(plan.total_download_gb)} Go)</h4>
          <table><tr><th>Modèle &amp; licence</th><th>Taille complète</th><th>État</th><th>Action</th></tr>${modelsHtml || `<tr><td colspan="4">Aucun modèle lourd recommandé sur cette machine.</td></tr>`}</table>
          <div id="nx-wizard-cmd"></div>
        </div>
        <div class="nx-wizard-step">
          <h4>4. Vérification, test rapide &amp; réparation</h4>
          <div class="nx-queue-actions">
            <button type="button" class="nx-media-btn" id="nx-wiz-repair">🔧 Réparer / rafraîchir</button>
            <button type="button" class="nx-media-btn" id="nx-wiz-purge-cache">🧹 Vider cache temporaire</button>
          </div>
          <p id="nx-wiz-out" class="nx-muted" style="margin-top:8px"></p>
        </div>
      `);
      modal.querySelectorAll("[data-confirm-model]").forEach(btn => {
        btn.onclick = async () => {
          const id = btn.dataset.confirmModel;
          if (!confirm("Confirmez-vous vouloir afficher la commande de téléchargement pour ce modèle (plusieurs Go) ?")) return;
          const r = await (await api("/api/vyrola/models/confirm", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ model_id: id, confirmed: true }),
          })).json();
          const box = modal.querySelector("#nx-wizard-cmd");
          if (box) box.innerHTML = `<p style="font-size:12px;margin-top:8px">✅ Confirmé. Commande avec reprise automatique :</p><code class="nx-cmd-box">${esc(r.install_cmd || r.next_fr || "")}</code>`;
        };
      });
      modal.querySelector("#nx-wiz-repair")?.addEventListener("click", async () => {
        const r = await (await api("/api/vyrola/install/repair", { method: "POST" })).json();
        const out = modal.querySelector("#nx-wiz-out");
        if (out) out.textContent = r.message_fr || "OK";
        refreshEngines();
      });
      modal.querySelector("#nx-wiz-purge-cache")?.addEventListener("click", async () => {
        const r = await (await api("/api/vyrola/cache/purge", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind: "temp" }) })).json();
        const out = modal.querySelector("#nx-wiz-out");
        if (out) out.textContent = `Cache temp purgé : ${r.removed || 0} entrée(s) (${Math.round((r.freed_bytes || 0) / 1024)} Ko).`;
      });
    },
    imagegen: async () => {
      const st = await api("/api/vyrola/image-gen/status").then(r => r.json());
      modal.insertAdjacentHTML("beforeend", `
        <h3>🎨 Générateur d'images IA local</h3>
        <p class="nx-muted">${st.available ? "Moteur local prêt (modèles Apache-2.0 uniquement)." : "Aucun moteur d'image IA local (mflux / ComfyUI) détecté — VYROLA ne génère jamais de fausse image Pillow à la place."} ${esc(st.excluded_note_fr || "")}</p>
        <textarea id="nx-ig-prompt" rows="3" style="width:100%;margin:8px 0" placeholder="Décrivez l'image clé à générer…">${esc(opts.prompt || "")}</textarea>
        <div class="nx-queue-actions" style="margin-bottom:8px">
          <select id="nx-ig-model" class="nx-text-input" style="width:auto">
            <option value="flux2_klein_4b">FLUX.2 [klein] 4B (Apache-2.0 · ~4,3 Go 4-bit)</option>
            <option value="z_image_turbo">Z-Image-Turbo (Apache-2.0 · ~5,5 Go 4-bit)</option>
          </select>
          <button type="button" class="nx-media-btn" id="nx-ig-run" ${st.available ? "" : "disabled"}>✨ Générer (offline)</button>
        </div>
        <p id="nx-ig-status" class="nx-muted"></p>
      `);
      modal.querySelector("#nx-ig-run")?.addEventListener("click", async () => {
        const out = modal.querySelector("#nx-ig-status");
        const promptTxt = (modal.querySelector("#nx-ig-prompt")?.value || "").trim();
        if (!promptTxt) return;
        if (out) out.textContent = "Génération en cours…";
        const { width, height } = currentDimensions();
        const r = await (await api("/api/vyrola/image-gen/generate", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompt: promptTxt, model_id: modal.querySelector("#nx-ig-model")?.value, width: Math.min(width, 1024), height: Math.min(height, 1024), allow_download: false }),
        })).json();
        if (r.ok) {
          if (out) out.textContent = `✅ Image créée : ${r.file} (${r.render_seconds} s)`;
          await refreshImageLibrary();
        } else if (out) {
          out.textContent = `⚠ ${r.message_fr || r.message_en || "Échec"}`;
        }
      });
    },
    perf: async () => {
      const prof = await api("/api/vyrola/performance/profile").then(r => r.json());
      const rows = Object.values(prof.buckets || {}).map(b => {
        const s = b.summary || {};
        return `<tr>
          <td>${esc(b.engine)} ${esc(b.model_key || "")}</td>
          <td>${esc(b.resolution)} · ${esc(b.mode)}</td>
          <td>${esc(b.run_kind)}</td>
          <td>${esc(s.count || 0)}</td>
          <td>${s.wall_clock_seconds?.median != null ? `${s.wall_clock_seconds.median} s` : "—"}</td>
          <td>${s.text_encode_seconds?.median != null ? `${s.text_encode_seconds.median} s` : "—"}</td>
          <td>${s.peak_mlx_gib?.max != null ? `${s.peak_mlx_gib.max} GiB` : "—"}</td>
        </tr>`;
      }).join("");
      modal.insertAdjacentHTML("beforeend", `
        <h3>📊 Profil de performance mesuré</h3>
        <p class="nx-muted">${esc(prof.policy_fr || "")}</p>
        <table><tr><th>Moteur</th><th>Config</th><th>Cache</th><th>N</th><th>Total méd.</th><th>Enc. texte</th><th>Pic MLX</th></tr>
        ${rows || `<tr><td colspan="7">Aucune mesure réelle enregistrée sur cette machine pour l'instant.</td></tr>`}</table>
      `);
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
        "SITEVORYX": "Crée une publicité percutante de 20 secondes en 9:16 pour SITEVORYX (création de sites web professionnels à achat unique, sans abonnement obligatoire). Slogan exact : « SITEVORYX — Votre site professionnel, votre liberté. ».",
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
    if (count) count.textContent = `${event.target.value.length} / 2000`;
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

  document.querySelectorAll(".nx-topnav [data-nav], .nx-right [data-nav], .nx-side-brand, .nx-logo[data-nav]").forEach(button => {
    button.addEventListener("click", () => {
      const kind = button.dataset.nav;
      if (kind === "home" || kind === "create") { showHome(); if (kind === "create") showStep(1); return; }
      if (kind === "tools") { document.querySelector(".nx-bottom")?.scrollIntoView({ behavior: "smooth" }); return; }
      if (kind === "settings") { openModal("wizard"); return; }
      if (kind === "wizard") { openModal("wizard"); return; }
      openModal(kind === "engines" ? "engines" : kind === "models" ? "models" : kind === "library" ? "library" : "projects");
    });
  });
  document.querySelectorAll(".nx-side-item").forEach(button => {
    button.addEventListener("click", () => {
      const side = button.dataset.side;
      document.querySelectorAll(".nx-side-item").forEach(other => other.classList.remove("active"));
      button.classList.add("active");
      if (side === "pro") { showStudioPro("video"); return; }
      if (side === "music") { $("#nx-audio-input")?.click(); return; }
      if (side === "voice") { openModal("voice"); return; }
      if (side === "images") { openModal("library"); return; }
      if (side === "models") { openModal("wizard"); return; }
      if (side === "timeline") {
        document.dispatchEvent(new CustomEvent("vyrola:toggle-timeline", { detail: { scenario: state.scenario, scenarioId: state.scenarioId, projectId: state.projectId } }));
        return;
      }
      if (side === "script") { showHome(); showStep(state.scenario ? 2 : 1); return; }
      if (side === "effects") { showHome(); showStep(state.scenario ? 3 : 1); return; }
      if (side === "export") { showHome(); showStep(state.scenario ? 4 : 1); return; }
      showHome(); showStep(1);
    });
  });
  document.querySelectorAll(".nx-quick").forEach(button => {
    button.addEventListener("click", () => {
      const quick = button.dataset.quick;
      if (quick === "scenario") showStep(state.scenario ? 2 : 1);
      else if (quick === "images") openModal("imagegen");
      else if (quick === "videos" || quick === "montage") showStep(state.scenario ? 3 : 1);
      else if (quick === "export") showStep(state.scenario ? 4 : 1);
      else if (quick === "voice") openModal("voice");
      else if (quick === "music") $("#nx-audio-input")?.click();
      else if (quick === "subtitles") {
        const sel = $("#nx-subtitles");
        if (sel) { sel.value = sel.value === "on" ? "off" : "on"; notice(`💬 Sous-titres : ${sel.value}`); }
      }
    });
  });

  // 4 mode cards + AUTO synced with #nx-mode select
  const syncModeCards = modeVal => {
    document.querySelectorAll(".nx-mode-card").forEach(c => c.classList.toggle("active", c.dataset.mode === modeVal));
    if ($("#nx-mode") && $("#nx-mode").value !== modeVal) $("#nx-mode").value = modeVal;
    if (modeVal === "turbo" && $("#nx-quality")) $("#nx-quality").value = "fast";
    else if (modeVal === "premium" && $("#nx-quality")) $("#nx-quality").value = "balanced";
    else if (modeVal === "cinema" && $("#nx-quality")) $("#nx-quality").value = "ultra";
  };
  document.querySelectorAll(".nx-mode-card").forEach(card => {
    card.addEventListener("click", () => syncModeCards(card.dataset.mode));
  });
  $("#nx-mode")?.addEventListener("change", e => syncModeCards(e.target.value));

  // Adaptive preview aspect pills synced with #nx-format
  document.querySelectorAll("[data-preview-aspect]").forEach(btn => {
    btn.addEventListener("click", () => setPreviewAspect(btn.dataset.previewAspect, { syncSelect: true }));
  });
  $("#nx-format")?.addEventListener("change", e => setPreviewAspect(e.target.value));
  setPreviewAspect($("#nx-format")?.value || "9:16");

  // New Phase 7-9 controls
  $("#nx-load-sitevoryx-btn")?.addEventListener("click", loadSitevoryxDemo);
  $("#nx-gen-image-btn")?.addEventListener("click", () => openModal("imagegen", { prompt: $("#nx-prompt-text")?.value || "" }));
  $("#nx-wizard-btn")?.addEventListener("click", () => openModal("wizard"));
  $("#nx-open-wizard-expert")?.addEventListener("click", () => openModal("wizard"));
  $("#nx-perf-profile-btn")?.addEventListener("click", () => openModal("perf"));
  $("#nx-plan-hybrid-btn")?.addEventListener("click", async () => { await refreshHybridBanner(); notice("🔀 Chaîne hybride mise à jour."); });
  $("#nx-preencode-btn")?.addEventListener("click", async () => {
    const prompts = (state.scenario?.scenes || []).map(s => s.prompt || s.action || "").filter(Boolean);
    if (!prompts.length) { notice("Créez d'abord un storyboard."); return; }
    notice("⚡ Pré-encodage batch UMT5-XXL lancé…");
    const r = await api("/api/vyrola/engines/fastmetal/preencode", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompts }),
    }).then(x => x.json()).catch(e => ({ ok: false, message_fr: String(e) }));
    notice(r.ok ? `✅ Pré-encodage : ${r.encoded} encodé(s), ${r.already_cached} déjà en cache (${r.wall_clock_seconds} s).` : `⚠ ${r.message_fr || r.message_en}`);
  });
  $("#nx-check-brand-btn")?.addEventListener("click", async () => {
    const rawTerms = ($("#nx-brand-terms")?.value || "").split(",").map(s => s.trim()).filter(Boolean);
    const allText = (state.scenario?.scenes || []).map(s => `${s.action || ""} ${s.narration || ""}`).join("\n");
    const r = await api("/api/vyrola/brand-text/check", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: allText, terms: rawTerms }),
    }).then(x => x.json());
    notice(r.ok ? "✅ Toutes les marques sont orthographiées exactement." : `⚠ Termes manquants/altérés : ${(r.missing || []).join(", ")}`);
  });
  $("#nx-add-scene-btn")?.addEventListener("click", () => {
    if (!state.scenario?.scenes) return;
    if (state.scenarioId) {
      sceneAction("/api/vyrola/scenario/scene/add", { scenario_id: state.scenarioId, action: "Nouvelle scène" });
    } else {
      state.scenario.scenes.push({ index: state.scenario.scenes.length, number: state.scenario.scenes.length + 1, duration: 4, title: "Nouvelle scène", action: "Décrivez cette nouvelle scène.", narration: "" });
      recomputeSceneTimes(); renderScenes(); saveProject(true);
    }
  });
  $("#nx-export-run")?.addEventListener("click", runBatchExport);
  $("#nx-settings-btn")?.addEventListener("click", () => openModal("wizard"));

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
