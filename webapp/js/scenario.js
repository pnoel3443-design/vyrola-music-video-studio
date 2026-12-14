// Scenario & Timeline (Vyrola) — analysis, cinematic scenario, professional
// timeline (waveform + scene track + transport + zoom), per-scene editing and
// regeneration, Magic Concert mode and smart engine selection.

import { $, $$, api, notice, upload } from "./core.js";
import { t } from "./i18n.js";
import WaveSurfer from "../vendor/wavesurfer/wavesurfer.esm.js";
import RegionsPlugin from "../vendor/wavesurfer/plugins/regions.esm.js";

const state = {
  songFile: "",
  analysisId: "",
  analysis: null,
  scenarioId: "",
  scenario: null,
  busy: false,
  ws: null,
  regions: null,
  selectedScene: -1
};

const ROLE_COLORS = {
  opening: "#2f6bff", development: "#1d4ed8", highlight: "#35e0ff",
  contrast: "#7c5cff", climax: "#ff5fa2", outro: "#0ea5e9"
};

function fmt(seconds) {
  const s = Math.max(0, seconds || 0);
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
}

// Friendly, beginner-readable error messages (FR/EN) — the technical detail
// stays in the operation log.
function friendlyError(error) {
  const message = String(error?.message || error || "");
  if (message.includes("404") || message.toLowerCase().includes("not found")) {
    return t("error.upload_missing",
      "Impossible d'importer la chanson. Le serveur ne trouve pas le service d'importation audio.");
  }
  if (message.toLowerCase().includes("unsupported audio")) {
    return t("error.audio_format",
      "Format audio non reconnu. Utilisez un MP3, WAV, FLAC, M4A ou AAC valide.");
  }
  return message;
}

async function uploadSong(file) {
  // Reuses the Mondo upload system (POST /api/upload/{kind}) — the only valid route.
  return upload(file, "song");
}

// ---------------------------------------------------------------- timeline
function fmtClock(seconds) {
  return fmt(seconds);
}

function destroyTimeline() {
  try { state.ws?.destroy(); } catch {}
  state.ws = null;
  state.regions = null;
}

function initTimelinePlayer() {
  const play = $("#tl-play"), pause = $("#tl-pause"), stop = $("#tl-stop"), zoom = $("#tl-zoom");
  if (!play) return;
  play.onclick = () => state.ws?.play();
  pause.onclick = () => state.ws?.pause();
  stop.onclick = () => { state.ws?.pause(); state.ws?.setTime(0); };
  if (zoom) zoom.oninput = () => state.ws?.zoom(Number(zoom.value));
}

async function refreshTimeline() {
  const stage = $("#tl-waveform");
  if (!stage || !state.songFile) return;
  destroyTimeline();
  stage.innerHTML = "";
  try {
    const peaksResponse = await api(`/api/waveform?song=${encodeURIComponent(state.songFile)}`);
    const peaks = await peaksResponse.json();
    const style = getComputedStyle(document.documentElement);
    state.ws = WaveSurfer.create({
      container: stage, height: 96,
      url: "/api/uploads/song/" + encodeURIComponent(state.songFile),
      peaks: [peaks.peaks], duration: peaks.duration, normalize: true,
      waveColor: style.getPropertyValue("--v-electric").trim() || "#2f6bff",
      progressColor: style.getPropertyValue("--v-neon").trim() || "#35e0ff",
      cursorColor: "#ff5fa2", barWidth: 0, interact: true
    });
    state.regions = state.ws.registerPlugin(RegionsPlugin.create());
    state.ws.on("timeupdate", time => {
      const clock = $("#tl-clock");
      if (clock) clock.textContent = `${fmtClock(time)} / ${fmtClock(peaks.duration)}`;
    });
    state.regions.on("region-clicked", (region, event) => {
      event.stopPropagation();
      selectScene(Number(String(region.id).split("-")[1]));
    });
    state.ws.on("ready", rebuildRegions);
    state.ws.on("decode", rebuildRegions);
    rebuildRegions();
  } catch (error) {
    const hint = document.createElement("p");
    hint.className = "muted";
    hint.textContent = friendlyError(error) + " — " + t("timeline.no_waveform", "the timeline still works below.");
    stage.append(hint);
  }
}

function rebuildRegions() {
  if (!state.regions) return;
  state.regions.clearRegions();
  for (const scene of state.scenario?.scenes || []) {
    state.regions.addRegion({
      id: `scene-${scene.index}`,
      start: scene.start_second,
      end: Math.max(scene.end_second, scene.start_second + 0.1),
      color: (ROLE_COLORS[scene.role_en] || "#2f6bff") + "55",
      drag: false, resize: false
    });
  }
}

function renderSceneTrack() {
  const track = $("#tl-scene-track");
  if (!track) return;
  track.innerHTML = "";
  const scenes = state.scenario?.scenes || [];
  if (!scenes.length) {
    track.innerHTML = `<div class="muted">${t("scenario.no_scenario", "No scenario yet — analyse a song and press Generate.")}</div>`;
    return;
  }
  scenes.forEach(scene => {
    const block = document.createElement("button");
    block.type = "button";
    block.className = "tl-block" + (scene.index === state.selectedScene ? " active" : "");
    block.style.background = `linear-gradient(160deg, ${ROLE_COLORS[scene.role_en] || "#2f6bff"}, rgba(5,11,24,0.75))`;
    block.style.flexGrow = String(Math.max(1, scene.end_second - scene.start_second));
    block.innerHTML =
      `<span class="tl-thumb">${scene.index + 1}</span>` +
      `<span class="tl-role">${scene.role_en}</span>` +
      `<span class="tl-time">${fmt(scene.start_second)}→${fmt(scene.end_second)}</span>`;
    block.title = `${scene.shot_scale} · ${scene.camera}`;
    block.onclick = () => selectScene(scene.index);
    track.append(block);
  });
}

function renderSelection() {
  const box = $("#tl-selection");
  if (!box) return;
  const scene = (state.scenario?.scenes || [])[state.selectedScene];
  if (!scene) { box.hidden = true; return; }
  box.hidden = false;
  box.innerHTML =
    `<strong>#${scene.index + 1} · ${scene.role_en} / ${scene.role_fr}</strong> — ` +
    `${fmt(scene.start_second)}→${fmt(scene.end_second)} (${scene.duration ?? "?"}s) · ` +
    `<span class="vyrola-chip">${scene.characters || "—"}</span> ` +
    `<span class="vyrola-chip">${scene.shot_scale}</span> ` +
    `<span class="vyrola-chip">${scene.camera}</span> ` +
    `<span class="vyrola-chip">${scene.mood_en} / ${scene.mood_fr}</span> ` +
    `<span class="vyrola-chip">${t("scenario.state", "État")} : ${scene.state || "planned"}</span>`;
}

function selectScene(index) {
  state.selectedScene = index;
  $$(".tl-block").forEach((node, i) => node.classList.toggle("active", i === index));
  renderSelection();
  const card = document.getElementById(`vyrola-scene-${index}`);
  if (card) card.scrollIntoView({ behavior: "smooth", block: "center" });
}

// ---------------------------------------------------------------- analysis
function renderAnalysis() {
  const box = $("#scenario-analysis-summary");
  const analysis = state.analysis;
  if (!box || !analysis) return;
  const emotion = analysis.emotion || {};
  const features = analysis.features || {};
  box.hidden = false;
  box.innerHTML = "";
  const line = document.createElement("div");
  line.innerHTML =
    `⏱ <strong>${fmt(analysis.duration_seconds)}</strong> (${analysis.duration_seconds}s) · ` +
    `🥁 <strong>${analysis.tempo_bpm} BPM</strong> · ${analysis.beats} ${t("scenario.beats", "beats")} · ` +
    `${analysis.downbeats} ${t("scenario.downbeats", "downbeats")}<br>` +
    `⚡ ${t("scenario.energy", "Energy")}: <strong>${emotion.energy ?? "?"}</strong> · ` +
    `🎹 ${t("scenario.key", "Key (estimated)")}: <strong>${features.key || "?"} ${features.mode || ""}</strong> · ` +
    `🎯 ${t("scenario.mood", "Mood")}: <strong>${emotion.mood_en || "?"} / ${emotion.mood_fr || "?"}</strong>` +
    ` (valence ${emotion.valence ?? "?"}, arousal ${emotion.arousal ?? "?"})<br>` +
    `🎬 ${t("scenario.sections", "Sections")}: ` +
    (analysis.sections || []).map(s =>
      `<span class="vyrola-chip">${s.start_second}s→${s.end_second}s · ${s.energy_label} · ${s.mood_fr}</span>`).join(" ");
  if (analysis.lyrics_sentiment) {
    line.innerHTML += `<br>🎤 ${t("scenario.lyrics", "Lyrics sentiment")}: <strong>${analysis.lyrics_sentiment.label_fr || analysis.lyrics_sentiment.label}</strong>`;
  }
  line.innerHTML += `<br><span class="muted">${t("common.estimate_note", "Estimates only — nothing is charged without your explicit approval.")}</span>`;
  box.append(line);
}

// ---------------------------------------------------------------- scenario
function renderScenario() {
  const scenario = state.scenario;
  const synopsis = $("#scenario-synopsis");
  const scenes = $("#scenario-scenes");
  if (!scenario || !synopsis || !scenes) return;

  synopsis.hidden = false;
  synopsis.innerHTML = `<strong>${t("scenario.synopsis", "Synopsis")}</strong> (${scenario.generator === "deterministic"
    ? t("scenario.generator_deterministic", "mode déterministe (sans IA)") : scenario.generator}) — ${scenario.synopsis}`;
  scenes.innerHTML = "";

  renderSceneTrack();
  renderSelection();
  rebuildRegions();

  scenario.scenes.forEach((scene, index) => {
    const card = document.createElement("article");
    card.className = "vyrola-scene";
    card.id = `vyrola-scene-${index}`;

    const head = document.createElement("div");
    head.className = "vyrola-scene-head";
    head.innerHTML =
      `<strong>#${scene.index + 1} · ${scene.role_en} / ${scene.role_fr}</strong>` +
      `<span class="vyrola-chip">⏱ ${scene.start_second}s → ${scene.end_second}s (${scene.duration ?? "?"}s)</span>` +
      `<span class="vyrola-chip">🎭 ${scene.characters || "—"}</span>` +
      `<span class="vyrola-chip">🖼 ${scene.decor || "—"}</span>` +
      `<span class="vyrola-chip">🎬 ${scene.shot_scale}</span>` +
      `<span class="vyrola-chip">🎥 ${scene.camera}</span>` +
      `<span class="vyrola-chip">💡 ${scene.mood_en} / ${scene.mood_fr}</span>` +
      `<span class="vyrola-chip">⚙ ${scene.state || "planned"} · ${scene.generation_state || "not_generated"}</span>`;

    const actions = document.createElement("div");
    actions.className = "singer-actions";

    const regen = document.createElement("button");
    regen.className = "quiet";
    regen.textContent = t("scenario.regenerate", "Regenerate this scene");
    regen.onclick = () => sceneAction(regen, "/api/vyrola/scenario/scene",
      { scenario_id: state.scenarioId, index: scene.index }, `Scene ${scene.index + 1}`);

    const up = document.createElement("button");
    up.className = "quiet";
    up.textContent = "↑";
    up.title = t("scenario.move_up", "Move earlier");
    up.disabled = index === 0;
    up.onclick = () => sceneAction(up, "/api/vyrola/scenario/scene/move",
      { scenario_id: state.scenarioId, index: scene.index, offset: -1 });

    const down = document.createElement("button");
    down.className = "quiet";
    down.textContent = "↓";
    down.title = t("scenario.move_down", "Move later");
    down.disabled = index === scenario.scenes.length - 1;
    down.onclick = () => sceneAction(down, "/api/vyrola/scenario/scene/move",
      { scenario_id: state.scenarioId, index: scene.index, offset: 1 });

    const edit = document.createElement("button");
    edit.className = "secondary";
    edit.textContent = t("scenario.edit_scene", "Modify this scene");
    actions.append(regen, up, down, edit);
    head.append(actions);

    const prompt = document.createElement("pre");
    prompt.textContent = scene.prompt;

    const editForm = document.createElement("div");
    editForm.className = "scene-edit-form";
    editForm.hidden = true;
    editForm.innerHTML =
      `<label>${t("scenario.prompt", "Video prompt")}<textarea rows="4"></textarea></label>` +
      `<div class="vyrola-voice-grid">` +
      `<label>${t("scenario.action", "Action")}<input data-field="action"></label>` +
      `<label>${t("scenario.camera", "Camera")}<input data-field="camera"></label>` +
      `<label>${t("scenario.shot_scale", "Shot scale")}<input data-field="shot_scale"></label>` +
      `<label>${t("scenario.decor", "Decor / setting")}<input data-field="decor"></label>` +
      `</div>`;
    editForm.querySelector("textarea").value = scene.prompt;
    for (const input of editForm.querySelectorAll("[data-field]")) {
      input.value = scene[input.dataset.field] || "";
    }
    const save = document.createElement("button");
    save.className = "primary";
    save.textContent = t("scenario.save_scene", "Save this scene");
    editForm.append(save);
    edit.onclick = () => { editForm.hidden = !editForm.hidden; };
    save.onclick = async () => {
      const payload = {
        scenario_id: state.scenarioId, index: scene.index,
        prompt: editForm.querySelector("textarea").value,
        action: editForm.querySelector('[data-field="action"]').value,
        camera: editForm.querySelector('[data-field="camera"]').value,
        shot_scale: editForm.querySelector('[data-field="shot_scale"]').value,
        decor: editForm.querySelector('[data-field="decor"]').value
      };
      await sceneAction(save, "/api/vyrola/scenario/scene/edit", payload, `Scene ${scene.index + 1}`);
    };

    card.append(head, prompt, editForm);
    scenes.append(card);
  });
}

async function sceneAction(button, endpoint, payload, label = "") {
  if (!state.scenarioId) return;
  const original = button.textContent;
  try {
    button.disabled = true;
    button.textContent = t("status.working", "Action en cours…");
    const response = await api(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    state.scenario = data.scenario;
    renderScenario();
    notice(`✓ ${label} — ${t("scenario.updated", "mise à jour")}`);
  } catch (error) {
    notice(friendlyError(error));
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

function renderEstimate(container, estimate) {
  if (!container) return;
  container.hidden = false;
  container.innerHTML =
    `<div>⏱ ${t("estimate.time", "Estimated time")}: <strong>${estimate.time_estimate_minutes} min</strong></div>` +
    `<div>🧠 ${t("estimate.memory", "Estimated memory")}: <strong>${estimate.memory_estimate_gb} GB</strong>` +
    (estimate.memory_detected_gb ? ` (${estimate.memory_detected_gb} GB detected)` : "") + `</div>` +
    `<div>🎬 ${t("estimate.jobs", "Render jobs")}: <strong>${estimate.render_jobs}</strong> · ${estimate.shots_estimate} shots · ${estimate.total_frames} frames</div>` +
    `<div class="${estimate.cost_estimate.total > 0 ? "warn" : "free"}">💰 ${t("estimate.cost", "Possible external cost")}: ` +
    `<strong>${estimate.cost_estimate.total > 0 ? estimate.cost_estimate.total : t("estimate.free", "Local run — estimated external cost 0.")}</strong></div>` +
    (estimate.memory_warning ? `<div class="warn">⚠ ${estimate.memory_warning}</div>` : "") +
    `<div class="muted">${t("common.estimate_note", "Estimates only — nothing is charged without your explicit approval.")}</div>`;
}

async function runEstimateForSong(target) {
  const duration = state.analysis?.duration_seconds || 0;
  if (!duration) {
    notice(t("scenario.analyze_first", "Analyse the song first"));
    return;
  }
  try {
    const response = await api("/api/vyrola/estimate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        duration_seconds: duration,
        backend: document.querySelector("select[name=backend]")?.value || "local_h3",
        lipsync: !!document.querySelector("input[name=lipsync]")?.checked
      })
    });
    renderEstimate(target, await response.json());
  } catch (error) {
    notice(friendlyError(error));
  }
}

function initAnalyze() {
  const button = $("#scenario-analyze-btn");
  if (!button) return;
  button.onclick = async () => {
    if (state.busy) return;                 // no duplicate requests on repeated clicks
    try {
      const input = $("#scenario-song");
      let song = state.songFile;
      if (input?.files?.length) {
        state.busy = true;
        button.disabled = true;
        button.textContent = t("scenario.uploading", "Importation en cours…");
        song = await uploadSong(input.files[0]);
        state.songFile = song;
      }
      if (!song) {
        notice(t("scenario.choose_song", "Choose an MP3 or WAV file first"));
        return;
      }
      state.busy = true;
      button.disabled = true;
      button.textContent = t("scenario.analyzing", "Analyse en cours…");
      const response = await api("/api/vyrola/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          song,
          lyrics: $("#scenario-lyrics")?.value || "",
          beats_per_bar: 4
        })
      });
      const data = await response.json();
      state.analysisId = data.id;
      state.analysis = data.analysis;
      renderAnalysis();
      await refreshTimeline();
      notice(data.cached ? t("scenario.cached", "Analysis loaded (cached)") : t("scenario.analyzed", "Song analysed — beats, energy and emotion mapped"));
    } catch (error) {
      notice(friendlyError(error));
    } finally {
      state.busy = false;
      button.disabled = false;
      button.textContent = t("scenario.analyze", "Analyser la chanson");
    }
  };
}

function initGenerate() {
  const button = $("#scenario-generate-btn");
  if (!button) return;
  button.onclick = async () => {
    if (state.busy) return;
    try {
      if (!state.analysisId) {
        notice(t("scenario.analyze_first", "Analyse the song first"));
        return;
      }
      state.busy = true;
      button.disabled = true;
      button.textContent = t("scenario.generating", "Génération en cours…");
      const response = await api("/api/vyrola/scenario", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          analysis_id: state.analysisId,
          title: $("#scenario-title")?.value || "Untitled song",
          singer_id: $("#scenario-singer")?.value || "",
          style_direction: $("#scenario-style")?.value || "",
          decor: $("#scenario-decor")?.value || "",
          use_ollama: !!$("#scenario-use-ollama")?.checked
        })
      });
      const data = await response.json();
      state.scenarioId = data.id;
      state.scenario = data.scenario;
      renderScenario();
      runEstimateForSong($("#scenario-estimate"));
      const generatorLabel = data.scenario.generator === "deterministic"
        ? t("scenario.generator_deterministic", "mode déterministe (sans IA)")
        : data.scenario.generator;
      notice(`${t("scenario.ready", "Scenario ready")} — ${data.scenario.scene_count} ${t("scenario.scenes", "scenes")} (${generatorLabel})`);
    } catch (error) {
      notice(friendlyError(error));
    } finally {
      state.busy = false;
      button.disabled = false;
      button.textContent = t("scenario.generate", "Générer le scénario");
    }
  };
}

function initConcert() {
  const button = $("#concert-generate-btn");
  if (!button) return;
  button.onclick = async () => {
    if (state.busy) return;
    try {
      if (!state.analysisId) {
        notice(t("scenario.analyze_first", "Analyse the song first"));
        return;
      }
      state.busy = true;
      button.disabled = true;
      button.textContent = t("scenario.generating", "Génération en cours…");
      const concert = {
        venue: $("#concert-venue")?.value || "a magnificent theatre",
        lighting: $("#concert-lighting")?.value || "",
        decor: $("#concert-decor")?.value || "",
        audience: !!$("#concert-audience")?.checked,
        orchestra: {
          symphony: true,
          violins: Number($("#concert-violins")?.value || 0),
          cellos: Number($("#concert-cellos")?.value || 0),
          pianists: Number($("#concert-pianists")?.value || 0),
          choir: Number($("#concert-choir")?.value || 0)
        }
      };
      const response = await api("/api/vyrola/concert", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          analysis_id: state.analysisId,
          title: $("#scenario-title")?.value || "Christmas Concert",
          singer_id: $("#scenario-singer")?.value || "",
          concert
        })
      });
      const data = await response.json();
      state.scenarioId = data.id;
      state.scenario = data.scenario;
      renderScenario();
      notice(`✓ ${t("concert.ready", "Concert scenario ready")} — ${data.scenario.scene_count} ${t("scenario.scenes", "scenes")}`);
    } catch (error) {
      notice(friendlyError(error));
    } finally {
      state.busy = false;
      button.disabled = false;
      button.textContent = t("concert.generate", "Generate the concert scenario");
    }
  };
}

function initDiagnostics() {
  const button = $("#diagnostics-btn");
  if (!button) return;
  button.onclick = async () => {
    try {
      button.disabled = true;
      button.textContent = t("status.working", "Action en cours…");
      const response = await api("/api/vyrola/diagnostics");
      const report = await response.json();
      const out = $("#diagnostics-out");
      out.hidden = false;
      out.textContent = (report.checks || []).map(check => `[${check.ok ? "OK" : "--"}] ${check.message_en}`).join("\n")
        + "\n\n" + (report.suggested_actions || []).map(action => "* " + action.en).join("\n");
    } catch (error) {
      notice(friendlyError(error));
    } finally {
      button.disabled = false;
      button.textContent = t("diagnostics.run", "Run diagnostics");
    }
  };
}

function initMatrix() {
  const out = $("#engine-matrix-out");
  if (!out) return;
  api("/api/vyrola/engine-matrix?platform=" + (navigator.platform.toLowerCase().includes("mac") ? "mac" : "windows"))
    .then(response => response.json())
    .then(data => {
      out.innerHTML = "";
      for (const engine of data.engines || []) {
        const row = document.createElement("div");
        row.className = "vyrola-matrix-row";
        row.innerHTML = `<span class="engine-name">${engine.engine}</span>` +
          `<span class="vyrola-badge ${engine.status}">${engine.status.replace("_", " ")}</span>`;
        row.title = engine.notes;
        out.append(row);
      }
    })
    .catch(() => {});
}

function initEngineSelect() {
  const button = $("#engine-select-btn");
  if (!button) return;
  button.onclick = async () => {
    try {
      button.disabled = true;
      button.textContent = t("status.working", "Action en cours…");
      const response = await api("/api/vyrola/engine-select");
      const data = await response.json();
      const out = $("#engine-select-out");
      out.innerHTML = `<div class="vyrola-mode-note">🎛 <strong>${data.mode.replace("_", " ")}</strong> — ${data.mode_note}</div>`;
      for (const engine of data.engines || []) {
        const label = data.status_labels?.[engine.status]?.[document.documentElement.lang] || engine.status;
        const row = document.createElement("div");
        row.className = "vyrola-matrix-row";
        row.innerHTML = `<span class="engine-name">${engine.engine}</span>` +
          `<span class="vyrola-badge ${engine.status}">${label}</span>`;
        row.title = engine.reason;
        out.append(row);
      }
      for (const action of data.actions || []) {
        const line = document.createElement("div");
        line.className = "muted";
        line.textContent = "→ " + (action[document.documentElement.lang] || action.en);
        out.append(line);
      }
    } catch (error) {
      notice(friendlyError(error));
    } finally {
      button.disabled = false;
      button.textContent = t("engines.detect", "Detect engines");
    }
  };
}

export async function initScenario() {
  initAnalyze();
  initGenerate();
  initConcert();
  initDiagnostics();
  initMatrix();
  initEngineSelect();
  initTimelinePlayer();
  try {
    const response = await api("/api/vyrola/ollama");
    const status = await response.json();
    const box = $("#scenario-ollama-status");
    if (box) {
      box.textContent = status.available
        ? `Ollama ✓ ${status.openai_url || status.url} — ${status.suggested_model || "no model installed"}`
        : "Ollama not detected — deterministic scenario mode (free, offline).";
    }
  } catch {}
  window.addEventListener("resize", () => {
    if (state.songFile && state.ws) rebuildRegions();
  });
}

export { runEstimateForSong, friendlyError };
