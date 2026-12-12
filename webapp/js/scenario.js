// Scenario & Timeline — analysis, scenario generation, storyboard timeline
// with waveform and per-scene regeneration (Vyrola).

import { $, $$, api, notice } from "./core.js";
import { t } from "./i18n.js";

const state = {
  songFile: "",
  analysisId: "",
  analysis: null,
  scenarioId: "",
  scenario: null
};

const ROLE_COLORS = {
  opening: "#2f6bff", development: "#1d4ed8", highlight: "#35e0ff",
  contrast: "#7c5cff", climax: "#ff5fa2", outro: "#0ea5e9"
};

async function uploadSong(file) {
  const body = new FormData();
  body.append("file", file);
  const response = await api("/api/upload?kind=song", { method: "POST", body });
  const data = await response.json();
  return data.file;
}

function drawWaveform(peaks, duration) {
  const canvas = $("#scenario-waveform");
  if (!canvas) return;
  const width = canvas.clientWidth || 800;
  const height = 90;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.clearRect(0, 0, width, height);

  const gradient = ctx.createLinearGradient(0, 0, width, 0);
  gradient.addColorStop(0, "#2f6bff");
  gradient.addColorStop(1, "#35e0ff");
  ctx.fillStyle = gradient;

  const barWidth = width / peaks.length;
  peaks.forEach((peak, index) => {
    const bar = Math.max(2, peak * (height - 12));
    ctx.fillRect(index * barWidth, (height - bar) / 2, Math.max(barWidth - 1, 1), bar);
  });

  // Scene separators over the waveform.
  const scenes = state.scenario?.scenes || [];
  ctx.strokeStyle = "rgba(255,255,255,0.35)";
  for (const scene of scenes) {
    const x = (scene.start_second / (duration || state.analysis?.duration_seconds || 1)) * width;
    ctx.beginPath();
    ctx.moveTo(x, 4);
    ctx.lineTo(x, height - 4);
    ctx.stroke();
  }
}

async function loadWaveform() {
  if (!state.songFile) return;
  try {
    const response = await api(`/api/waveform?song=${encodeURIComponent(state.songFile)}`);
    const data = await response.json();
    drawWaveform(data.peaks || [], data.duration);
  } catch {
    // Waveform optional — analysis and scenario still work.
  }
}

function renderAnalysis() {
  const box = $("#scenario-analysis-summary");
  const analysis = state.analysis;
  if (!box || !analysis) return;
  const emotion = analysis.emotion || {};
  box.hidden = false;
  box.innerHTML = "";
  const line = document.createElement("div");
  line.innerHTML =
    `<strong>${analysis.tempo_bpm} BPM</strong> · ${analysis.beats} beats · ${analysis.sections.length} sections<br>` +
    `Mood: <strong>${emotion.mood_en || "?"}</strong> / ${emotion.mood_fr || "?"}` +
    ` (valence ${emotion.valence ?? "?"}, arousal ${emotion.arousal ?? "?"})`;
  box.append(line);
}

function renderScenario() {
  const scenario = state.scenario;
  const synopsis = $("#scenario-synopsis");
  const timeline = $("#scenario-timeline");
  const scenes = $("#scenario-scenes");
  if (!scenario || !synopsis || !timeline || !scenes) return;

  synopsis.hidden = false;
  synopsis.innerHTML = `<strong>${t("scenario.synopsis", "Synopsis")}</strong> — ${scenario.synopsis}`;
  timeline.innerHTML = "";
  scenes.innerHTML = "";

  const duration = state.analysis?.duration_seconds || 1;
  scenario.scenes.forEach((scene, index) => {
    const block = document.createElement("button");
    block.type = "button";
    block.className = "vyrola-timeline-block";
    block.style.background = `linear-gradient(160deg, ${ROLE_COLORS[scene.role_en] || "#2f6bff"}, rgba(5,11,24,0.55))`;
    block.style.flexGrow = String(Math.max(1, scene.end_second - scene.start_second));
    block.innerHTML = `<span class="tl-role">${scene.role_en}</span><span class="tl-time">${scene.start_second}s → ${scene.end_second}s</span>`;
    block.onclick = () => {
      $$(".vyrola-timeline-block").forEach(node => node.classList.remove("active"));
      block.classList.add("active");
      document.getElementById(`vyrola-scene-${index}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    };
    timeline.append(block);

    const card = document.createElement("article");
    card.className = "vyrola-scene";
    card.id = `vyrola-scene-${index}`;
    const head = document.createElement("div");
    head.className = "vyrola-scene-head";
    head.innerHTML =
      `<strong>#${scene.index + 1} · ${scene.role_en} / ${scene.role_fr}</strong>` +
      `<span class="vyrola-chip">${scene.start_second}s → ${scene.end_second}s</span>` +
      `<span class="vyrola-chip">${scene.shot_scale}</span>` +
      `<span class="vyrola-chip">${scene.mood_en} / ${scene.mood_fr}</span>`;
    const regen = document.createElement("button");
    regen.className = "quiet";
    regen.textContent = t("scenario.regenerate", "Regenerate this scene");
    regen.onclick = async () => {
      if (!state.scenarioId) return;
      try {
        const response = await api("/api/vyrola/scenario/scene", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ scenario_id: state.scenarioId, index: scene.index })
        });
        const data = await response.json();
        state.scenario = data.scenario;
        renderScenario();
        notice(`Scene ${scene.index + 1} regenerated`);
      } catch (error) {
        notice(error.message);
      }
    };
    head.append(regen);
    const prompt = document.createElement("pre");
    prompt.textContent = scene.prompt;
    card.append(head, prompt);
    scenes.append(card);
  });
  loadWaveform();
}

function renderEstimate(container, estimate) {
  if (!container) return;
  container.hidden = false;
  container.innerHTML =
    `<div>⏱ ${t("estimate.time", "Estimated time")}: <strong>${estimate.time_estimate_minutes} min</strong></div>` +
    `<div>🧠 ${t("estimate.memory", "Estimated memory")}: <strong>${estimate.memory_estimate_gb} GB</strong>` +
    (estimate.memory_detected_gb ? ` (${estimate.memory_detected_gb} GB ${estimate.memory_detected_gb ? "detected" : ""})` : "") + `</div>` +
    `<div>🎬 ${t("estimate.jobs", "Render jobs")}: <strong>${estimate.render_jobs}</strong> · ${estimate.shots_estimate} shots · ${estimate.total_frames} frames</div>` +
    `<div class="${estimate.cost_estimate.total > 0 ? "warn" : "free"}">💰 ${t("estimate.cost", "Possible external cost")}: ` +
    `<strong>${estimate.cost_estimate.total > 0 ? estimate.cost_estimate.total : t("estimate.free", "Local run — estimated external cost 0.")}</strong></div>` +
    (estimate.memory_warning ? `<div class="warn">⚠ ${estimate.memory_warning}</div>` : "") +
    `<div class="muted">${t("common.estimate_note", "Estimates only — nothing is charged without your explicit approval.")}</div>`;
}

async function runEstimateForSong(target) {
  const duration = state.analysis?.duration_seconds || 0;
  if (!duration) {
    notice("Analyse a song first — the estimate needs its duration");
    return;
  }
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
}

function initAnalyze() {
  const button = $("#scenario-analyze-btn");
  if (!button) return;
  button.onclick = async () => {
    try {
      const input = $("#scenario-song");
      let song = state.songFile;
      if (input?.files?.length) {
        song = await uploadSong(input.files[0]);
        state.songFile = song;
      }
      if (!song) {
        notice("Choose an MP3 or WAV file first");
        return;
      }
      button.disabled = true;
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
      loadWaveform();
      notice(data.cached ? "Analysis loaded (cached)" : "Song analysed — beats, energy and emotion mapped");
    } catch (error) {
      notice(error.message);
    } finally {
      button.disabled = false;
    }
  };
}

function initGenerate() {
  const button = $("#scenario-generate-btn");
  if (!button) return;
  button.onclick = async () => {
    try {
      if (!state.analysisId) {
        notice("Analyse the song first");
        return;
      }
      button.disabled = true;
      const response = await api("/api/vyrola/scenario", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          analysis_id: state.analysisId,
          title: $("#scenario-title")?.value || "Untitled song",
          singer_id: $("#scenario-singer")?.value || "",
          style_direction: $("#scenario-style")?.value || "",
          use_ollama: !!$("#scenario-use-ollama")?.checked
        })
      });
      const data = await response.json();
      state.scenarioId = data.id;
      state.scenario = data.scenario;
      renderScenario();
      runEstimateForSong($("#scenario-estimate"));
      notice(`Scenario ready — ${data.scenario.scene_count} scenes (${data.scenario.generator})`);
    } catch (error) {
      notice(error.message);
    } finally {
      button.disabled = false;
    }
  };
}

function initDiagnostics() {
  const button = $("#diagnostics-btn");
  if (!button) return;
  button.onclick = async () => {
    try {
      button.disabled = true;
      const response = await api("/api/vyrola/diagnostics");
      const report = await response.json();
      const out = $("#diagnostics-out");
      out.hidden = false;
      out.textContent = (report.checks || []).map(check => `[${check.ok ? "OK" : "--"}] ${check.message_en}`).join("\n")
        + "\n\n" + (report.suggested_actions || []).map(action => "* " + action.en).join("\n");
    } catch (error) {
      notice(error.message);
    } finally {
      button.disabled = false;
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

export async function initScenario() {
  initAnalyze();
  initGenerate();
  initDiagnostics();
  initMatrix();
  try {
    const response = await api("/api/vyrola/ollama");
    const status = await response.json();
    const box = $("#scenario-ollama-status");
    if (box) {
      box.textContent = status.available
        ? `Ollama ✓ ${status.url} — ${status.suggested_model || "no model installed"}`
        : "Ollama not detected — deterministic scenario mode (free, offline).";
    }
  } catch {}
  window.addEventListener("resize", () => {
    if (state.songFile) loadWaveform();
  });
}

export { runEstimateForSong };
