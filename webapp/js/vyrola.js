// Vyrola extras — pre-generation estimate strip and MP4 export presets.

import { $, $$, api, notice } from "./core.js";
import { t } from "./i18n.js";
import { runEstimateForSong } from "./scenario.js";

function initEstimateStrip() {
  const button = $("#vyrola-estimate-btn");
  if (!button) return;
  button.onclick = () => runEstimateForSong($("#vyrola-estimate-result"));
}

async function loadExportSources() {
  const select = $("#vyrola-export-source");
  if (!select) return;
  try {
    const response = await api("/api/vyrola/exports/sources");
    const data = await response.json();
    select.innerHTML = "";
    if (!(data.sources || []).length) {
      const option = document.createElement("option");
      option.textContent = "—";
      select.append(option);
      return;
    }
    for (const source of data.sources) {
      const option = document.createElement("option");
      option.value = source.path;
      option.textContent = `${source.name} (${(source.bytes / 1024 / 1024).toFixed(1)} MB)`;
      select.append(option);
    }
  } catch {
    // Server not reachable yet.
  }
}

function initExport() {
  const button = $("#vyrola-export-btn");
  if (!button) return;
  button.onclick = async () => {
    const source = $("#vyrola-export-source")?.value;
    const status = $("#vyrola-export-status");
    if (!source || source === "—") {
      notice("No finished video to export yet");
      return;
    }
    try {
      button.disabled = true;
      if (status) status.textContent = "…";
      const response = await api("/api/vyrola/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source,
          aspect: $("#vyrola-export-aspect")?.value || "16:9",
          quality: $("#vyrola-export-quality")?.value || "full_hd"
        })
      });
      const result = await response.json();
      if (status) {
        status.textContent = result.ran
          ? `✓ ${result.output} (${(result.bytes / 1024 / 1024).toFixed(1)} MB)`
          : result.command.join(" ");
      }
      notice("Export complete");
      await loadExportSources();
    } catch (error) {
      notice(error.message);
      if (status) status.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  };
}

export async function initVyrola() {
  initEstimateStrip();
  initExport();
  await loadExportSources();
  // Refresh the source list whenever the Finished Videos panel is opened.
  const outputsNav = document.querySelector('.nav[data-panel="outputs"]');
  if (outputsNav) outputsNav.addEventListener("click", () => loadExportSources());
}
