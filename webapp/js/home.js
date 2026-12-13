// VYROLA Ultra Premium home (Phase 5) — official red & black interface.
// Every control is wired to the real VYROLA/NEXORA endpoints; statuses are
// real detections, never fake green indicators.

import { $, api, notice } from "./core.js";

const state = {
  step: 1,
  type: "cuisine",
  scenarioId: "",
  scenario: null,
  projectId: `nx-${Date.now().toString(36)}`,
  song: "",
  busy: false,
  engineChoice: "auto"
};

const TYPE_PRESETS = {
  cuisine: { fr: "Recette de cuisine", en: "Cooking recipe", direction: "cooking recipe video, modern kitchen, appetizing close-ups, ingredients on screen" },
  music: { fr: "Clip musical", en: "Music video", direction: "cinematic music video, stage lights, rhythmic editing" },
  pub: { fr: "Publicité", en: "Advertisement", direction: "polished product advertisement, premium commercial look" },
  humour: { fr: "Vidéo humoristique", en: "Humoristic video", direction: "comedy sketch, funny timing, expressive faces" },
  cinema: { fr: "Court-métrage", en: "Short film", direction: "cinematic short film, narrative storytelling, film stills" },
  doc: { fr: "Documentaire", en: "Documentary", direction: "nature documentary, majestic wildlife, cinematic narration" }
};

function lang() { return (document.documentElement.lang || "fr") === "fr" ? "fr" : "en"; }
function fr() { return lang() === "fr"; }

function status(message) {
  const box = $("#nx-status");
  if (box) box.textContent = message;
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
    button.classList.toggle("active", Number(button.dataset.step) === step);
    if (Number(button.dataset.step) > 1 && !state.scenario) button.classList.add("disabled");
    else button.classList.remove("disabled");
  });
  if (step === 2) renderScenes();
  if (step === 3) renderRenders();
}

// ------------------------------------------------------------------ engine panel
async function refreshEngines() {
  const box = $("#nx-engine-lines");
  try {
    const engines = (await (await api("/api/vyrola/engines")).json()).engines || [];
    const byName = Object.fromEntries(engines.map(engine => [engine.name, engine]));
    const ollama = await (await api("/api/vyrola/ollama")).json().catch(() => ({}));
    const row = (label, ok, detail, warn) => `<div class="nx-engine-line ${ok ? "ok" : warn ? "warn" : "off"}">
      <span class="dot">${ok ? "✓" : warn ? "△" : "·"}</span><span>${label} <small>— ${detail}</small></span></div>`;
    const ffmpeg = byName.ffmpeg_motion || {};
    const phos = byName.phosphene || {};
    const wangp = byName.wangp || {};
    const voiceOk = await (await api("/api/vyrola/voice")).json().catch(() => ({ available: false }));
    box.innerHTML =
      row("Ollama — Scénarios et textes", Boolean(ollama.available ?? ollama.installed),
        (ollama.models || []).length ? `${(ollama.models || []).length} modèle(s) local(aux)` : "non détecté") +
      row("ComfyUI — Images IA", false, "optionnel — Studio Pro", true) +
      row("Phosphene / LTX — Vidéos IA", phos.status === "installed_tested" || phos.status === "installed_untested",
        fr() ? (phos.detail_fr || phos.status) : (phos.detail_en || phos.status),
        phos.status === "theoretical") +
      row("Voix IA — Narration", Boolean(voiceOk.available),
        fr() ? (voiceOk.detail_fr || voiceOk.status) : (voiceOk.detail_en || voiceOk.status)) +
      row("FFmpeg — Montage et export", ffmpeg.status === "installed_tested",
        fr() ? (ffmpeg.detail_fr || ffmpeg.status) : (ffmpeg.detail_en || ffmpeg.status));
    const pill = $("#nx-engine-state");
    const ready = engines.filter(engine => ["installed_tested", "installed_untested"].includes(engine.status)).length;
    if (pill) pill.textContent = ready ? `✓ ${ready} connecté(s)` : "— indisponible";
    $("#nx-engine-pill")?.classList.toggle("missing", !ready);
  } catch {
    if (box) box.innerHTML = `<div class="nx-engine-line off"><span class="dot">·</span><span>Statuts indisponibles</span></div>`;
  }
}

// ------------------------------------------------------------------ projects
async function refreshProjects() {
  const box = $("#nx-projects");
  if (!box) return;
  try {
    const data = await (await api("/api/vyrola/projects")).json();
    const items = (data.projects || []).slice(0, 3);
    box.innerHTML = items.map((project, index) => `<div class="nx-project" data-project="${project.id}">
      <img src="${["/assets/vyrola/cat-cuisine.webp", "/assets/vyrola/cat-music.webp", "/assets/vyrola/cat-pub.webp"][index % 3]}" alt="">
      <div class="meta"><b>${project.title || project.id}</b><small>${project.step || ""} · ${project.mode || ""}</small></div>
      <div class="go">▶</div></div>`).join("") ||
      `<div style="padding:12px 15px;color:var(--muted);font-size:12px">Aucun projet pour l'instant.</div>`;
    box.querySelectorAll(".nx-project").forEach(row => {
      row.onclick = () => openModal("projects");
    });
  } catch { /* keep last view */ }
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
    button?.classList.add("busy");
    status(fr() ? "Analyse de votre demande et création du storyboard…" : "Reading your request and building the storyboard…");
    const preset = TYPE_PRESETS[state.type] || TYPE_PRESETS.cuisine;
    const duration = Number($("#nx-duration")?.value) || 30;
    const result = await (await api("/api/vyrola/scenario/simple", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: `${preset[lang()]} — ${new Date().toLocaleDateString()}`,
        description: collectDescription(),
        project_type: state.type,
        style_direction: `${preset.direction}; ultra premium cinematic look`,
        duration_seconds: duration,
        scene_seconds: Math.max(4, Math.round(duration / Math.max(2, Math.round(duration / 6)))),
        decor: preset.direction
      })
    })).json();
    state.scenarioId = result.id;
    state.scenario = result.scenario;
    status(fr() ? "Storyboard prêt — examinez vos scènes." : "Storyboard ready — review your scenes.");
    saveProject();
    showStep(2);
  } catch (error) {
    notice(String(error?.message || error));
    status(String(error?.message || error));
  } finally {
    state.busy = false;
    button?.classList.remove("busy");
  }
}

function saveProject() {
  api("/api/vyrola/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      id: state.projectId,
      title: (state.scenario?.title || "VYROLA"),
      mode: "magic", step: state.step === 1 ? "configuration" : state.step === 2 ? "storyboard" : "video",
      scenario_id: state.scenarioId, scenario: state.scenario, song: state.song,
      settings: {
        type: state.type, duration: $("#nx-duration")?.value,
        format: $("#nx-format")?.value, engine: $("#nx-engine")?.value,
        quality: $("#nx-quality")?.value, resolution: $("#nx-resolution")?.value,
        narration: $("#nx-narration")?.value, subtitles: $("#nx-subtitles")?.value
      }
    })
  }).catch(() => {});
  refreshProjects();
}

// ------------------------------------------------------------------ storyboard cards
function renderScenes() {
  const box = $("#nx-scenes");
  if (!box) return;
  const scenes = state.scenario?.scenes || [];
  box.innerHTML = "";
  if (!scenes.length) {
    box.innerHTML = `<div style="color:var(--muted)">Aucune scène pour l'instant.</div>`;
    return;
  }
  for (const scene of scenes) {
    const card = document.createElement("div");
    card.className = "nx-scene";
    const imageBox = scene.image_id
      ? `<div class="imgbox"><img src="/api/vyrola/images/file/${encodeURIComponent(scene.image_id)}" alt=""></div>`
      : `<div class="imgbox">${fr() ? "Illustration générée à l'export" : "Illustration rendered at export"}</div>`;
    card.innerHTML = `<div class="head"><b>${scene.number ?? scene.index + 1}</b>
        <span>${Math.round(scene.start_second)}s → ${Math.round(scene.end_second)}s</span>
        ${scene.locked ? "🔒" : ""}</div>
      ${imageBox}
      <p>${scene.action || ""}</p>
      <p style="color:var(--muted)"><small>${scene.shot_scale || ""} · ${scene.camera || ""}</small></p>`;
    const edit = document.createElement("button");
    edit.textContent = fr() ? "✏ Modifier" : "✏ Edit";
    edit.onclick = () => {
      const text = prompt(fr() ? "Description de la scène :" : "Scene description:", scene.action || "");
      if (text === null) return;
      sceneAction("/api/vyrola/scenario/scene/edit", { scenario_id: state.scenarioId, index: scene.index, prompt: text });
    };
    const lock = document.createElement("button");
    lock.textContent = scene.locked ? (fr() ? "🔓 Déverrouiller" : "🔓 Unlock") : (fr() ? "🔒 Verrouiller" : "🔒 Lock");
    lock.onclick = () => sceneAction("/api/vyrola/scenario/scene/lock", { scenario_id: state.scenarioId, index: scene.index, locked: !scene.locked });
    const regen = document.createElement("button");
    regen.textContent = fr() ? "↻ Régénérer" : "↻ Regenerate";
    regen.onclick = () => sceneAction("/api/vyrola/scenario/scene", { scenario_id: state.scenarioId, index: scene.index });
    card.append(edit, lock, regen);
    box.append(card);
  }
}

async function sceneAction(endpoint, payload) {
  try {
    const data = await (await api(endpoint, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
    })).json();
    state.scenario = data.scenario;
    renderScenes();
    saveProject();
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
    card.innerHTML = `<div class="head"><b>${scene.number ?? scene.index + 1}</b><span data-state>⏳ ${fr() ? "en attente" : "pending"}</span></div>
      <p>${(scene.action || "").slice(0, 120)}</p>`;
    box.append(card);
  }
}

async function renderAllScenes() {
  const scenes = state.scenario?.scenes || [];
  if (!scenes.length) { notice(fr() ? "Aucune scène à générer." : "No scenes to render."); return; }
  const out = $("#nx-status-3");
  for (const scene of scenes) {
    const card = $(`#nx-render-${scene.index}`);
    const label = card?.querySelector("[data-state]");
    try {
      if (label) label.textContent = "⏳ " + (fr() ? "génération…" : "rendering…");
      const result = await (await api("/api/vyrola/scene/render", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_id: state.projectId, scene_index: scene.index,
          image_file: scene.image_id ? `${scene.image_id}.png` : "",
          motion: scene.motion || scene.camera || "gentle drift",
          seconds: Math.max(3, Math.min(30, scene.duration || 5)),
          fps: 24,
          width: $("#nx-format")?.value === "9:16" ? 720 : 1280,
          height: $("#nx-format")?.value === "9:16" ? 1280 : 720
        })
      })).json();
      if (label) label.textContent = `✅ ${fr() ? "terminée" : "done"} — ${result.camera_label_fr || ""}`;
      if (out) out.textContent = fr() ? result.camera_animation_warning_fr : result.camera_animation_warning_en;
    } catch (error) {
      if (label) label.textContent = `❌ ${String(error?.message || error)}`;
    }
  }
  notice(fr() ? "Scènes générées — lancez le montage automatique." : "Scenes rendered — run the automatic montage.");
}

async function assembleMontage() {
  const out = $("#nx-status-3");
  try {
    const queue = await (await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}`)).json();
    const clips = (queue.jobs || []).filter(job => job.state === "done" && job.output).map(job => job.output);
    if (!clips.length) { notice(fr() ? "Générez d'abord vos scènes." : "Render your scenes first."); return; }
    const tracks = state.song ? [{ path: `uploads/${state.song}`, kind: "music", volume: 0.9 }] : [];
    const result = await (await api("/api/vyrola/montage", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project_id: state.projectId, clips, audio_tracks: tracks, fade_in: 0.5, fade_out: 1.5 })
    })).json();
    const video = $("#nx-video"), poster = $("#nx-poster");
    if (video) {
      video.hidden = false;
      video.src = `/api/vyrola/exports/${encodeURIComponent(result.output)}`;
      if (poster) poster.hidden = true;
      video.onloadedmetadata = () => {
        const badge = $("#nx-res-badge");
        if (badge) badge.textContent = `RÉEL ${video.videoWidth}×${video.videoHeight}${video.videoWidth >= 3840 ? " — 4K natif" : video.videoWidth >= 1920 ? " — Full HD" : ""}`;
        const time = $("#nx-play-time");
        if (time) time.textContent = `0:00 / ${Math.round(video.duration || 0)}s`;
      };
      video.ontimeupdate = () => {
        const bar = $("#nx-play-bar");
        if (bar && video.duration) bar.style.width = `${(video.currentTime / video.duration) * 100}%`;
      };
    }
    if (out) out.textContent = fr() ? `Montage terminé : ${result.output}` : `Montage done: ${result.output}`;
    saveProject();
  } catch (error) {
    notice(String(error?.message || error));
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
      modal.insertAdjacentHTML("beforeend", `<h3>⚛ NEXORA MAGIC ENGINE — moteurs détectés</h3>
        <p style="color:var(--muted);font-size:12.5px">Machine : ${data.machine?.family} · ${data.machine?.system} ${data.machine?.machine}</p>
        <table><tr><th>Moteur</th><th>Statut réel</th><th>Licence</th></tr>
        ${data.engines.map(engine => `<tr><td>${engine.label}</td><td>${engine.status}</td>
          <td style="font-size:11px">${engine.license_note_fr || ""}</td></tr>`).join("")}</table>`);
    },
    models: async () => {
      const data = await (await api("/api/vyrola/models")).json();
      modal.insertAdjacentHTML("beforeend", `<h3>🧩 Modèles IA</h3>
        <p style="color:var(--muted);font-size:12.5px">${data.policy_fr || data.policy_en}</p>
        <table><tr><th>Modèle</th><th>Taille</th><th>Licence</th><th>Statut</th></tr>
        ${data.models.map(model => `<tr><td>${model.name}</td><td>${model.size_gb} Go</td>
          <td style="font-size:11px">${model.license}${model.warning_fr ? " ⚠" : ""}</td>
          <td>${model.test_status}</td></tr>`).join("")}</table>`);
    },
    library: async () => {
      const data = await (await api("/api/vyrola/images")).json();
      modal.insertAdjacentHTML("beforeend", `<h3>🖼 Bibliothèque d'images</h3>
        <p style="color:var(--muted);font-size:12.5px">Vos originaux sont conservés tels quels (JPG, JPEG, PNG, WEBP).</p>
        <div class="nx-scene-grid">${(data.images || []).map(image => `
          <div class="nx-scene"><div class="imgbox"><img src="/api/vyrola/images/file/${encodeURIComponent(image.thumbnail || image.file)}" alt=""></div>
          <p><small>${image.file}</small></p></div>`).join("") || "<p>Aucune image importée.</p>"}</div>`);
    },
    projects: async () => {
      const data = await (await api("/api/vyrola/projects")).json();
      modal.insertAdjacentHTML("beforeend", `<h3>📁 Projets</h3>
        <table><tr><th>Titre</th><th>Étape</th><th>Mode</th></tr>
        ${(data.projects || []).map(project => `<tr><td>${project.title || project.id}</td>
          <td>${project.step || ""}</td><td>${project.mode || ""}</td></tr>`).join("") || "<tr><td colspan=3>Aucun projet.</td></tr>"}</table>`);
    }
  };
  (render[kind] || render.engines)().catch(error => {
    modal.insertAdjacentHTML("beforeend", `<p>${String(error?.message || error)}</p>`);
  });
}

// ------------------------------------------------------------------ boot
function bind() {
  document.querySelectorAll(".nx-step").forEach(button => {
    button.addEventListener("click", () => showStep(Number(button.dataset.step)));
  });
  document.querySelectorAll(".nx-cat").forEach(card => {
    card.addEventListener("click", () => {
      document.querySelectorAll(".nx-cat").forEach(other => other.classList.remove("selected"));
      card.classList.add("selected");
      state.type = card.dataset.type;
    });
  });
  document.querySelectorAll("[data-example]").forEach(button => {
    button.addEventListener("click", () => {
      const text = $("#nx-prompt-text");
      const examples = {
        "Recette de crêpes": fr() ? "Crée-moi une vidéo de 30 secondes présentant une recette de crêpes, avec une cuisine moderne, une voix féminine française, une musique douce et les ingrédients affichés à l'écran." : "Make a 30-second video presenting a crepe recipe, in a modern kitchen, with a French female voice, soft music and the ingredients on screen.",
        "Clip musical": fr() ? "Un clip musical cinématographique avec une chanteuse sur scène, des lumières rouges et un rythme percutant." : "A cinematic music video with a singer on stage, red stage lights and punchy rhythm.",
        "Bande-annonce": fr() ? "Une bande-annonce épique de 30 secondes pour un film d'aventure, musique puissante, plans rapides." : "An epic 30-second trailer for an adventure film, powerful music, fast cuts.",
        "Documentaire": fr() ? "Un court documentaire sur les lions de la savane, voix off posée, images majestueuses." : "A short documentary about savanna lions, calm voice-over, majestic shots."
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

  document.querySelectorAll(".nx-topnav [data-nav], .nx-right [data-nav], .nx-side-brand").forEach(button => {
    button.addEventListener("click", () => {
      const kind = button.dataset.nav;
      if (kind === "home") { showHome(); return; }
      if (kind === "tools") {
        document.querySelector(".nx-bottom")?.scrollIntoView({ behavior: "smooth" });
        return;
      }
      openModal(kind === "engines" ? "engines" : kind === "models" ? "models" : kind === "library" ? "library" : "projects");
    });
  });
  document.querySelectorAll(".nx-side-item").forEach(button => {
    button.addEventListener("click", () => {
      const side = button.dataset.side;
      document.querySelectorAll(".nx-side-item").forEach(other => other.classList.remove("active"));
      button.classList.add("active");
      if (side === "pro" || side === "music") { showStudioPro(); return; }
      if (side === "models") { openModal("models"); return; }
      const map = { magic: "cuisine", cuisine: "cuisine", pub: "pub", short: "cinema", doc: "doc", humour: "humour" };
      const type = map[side] || "cuisine";
      state.type = type === "humour" ? "humour" : type;
      const card = document.querySelector(`.nx-cat[data-type="${state.type}"]`) ||
        document.querySelector(`.nx-cat[data-cat="${state.type === "humour" ? "humour" : state.type}"]`);
      document.querySelectorAll(".nx-cat").forEach(other => other.classList.remove("selected"));
      card?.classList.add("selected");
      showHome();
    });
  });
  document.querySelectorAll(".nx-quick").forEach(button => {
    button.addEventListener("click", () => {
      const quick = button.dataset.quick;
      if (quick === "scenario") showStep(state.scenario ? 2 : 1);
      else if (quick === "images") openModal("library");
      else if (quick === "videos") showStep(3);
      else if (quick === "voice" || quick === "music" || quick === "subtitles" || quick === "montage") {
        showStudioPro();
        notice(fr()
          ? `« ${button.textContent.trim()} » est disponible dans Studio Pro (panneau correspondant).`
          : `"${button.textContent.trim()}" is available in Studio Pro (matching panel).`);
      }
    });
  });
  $("#nx-settings-btn")?.addEventListener("click", () => {
    showStudioPro();
    notice(fr() ? "Réglages avancés dans Studio Pro." : "Advanced settings in Studio Pro.");
  });
  $("#nx-engine-pill")?.addEventListener("click", () => openModal("engines"));
}

function showHome() {
  $("#nx-app").hidden = false;
  $("#nx-studio").hidden = true;
}
function showStudioPro() {
  $("#nx-app").hidden = true;
  $("#nx-studio").hidden = false;
  const pro = $("#mode-pro");
  if (pro && !pro.classList.contains("active")) pro.click();
}

export function initNxHome() {
  if (!$("#nx-app")) return;
  bind();
  refreshEngines();
  refreshProjects();
  showStep(1);
  setInterval(refreshEngines, 30_000);
}

document.addEventListener("DOMContentLoaded", initNxHome);
