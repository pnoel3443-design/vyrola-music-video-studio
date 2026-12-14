// Mondo Music Video — Application Entry Point & Orchestrator.

import { $, $$, api, initThemeToggle, notice, option, state, text } from "./js/core.js";
import { setupLlamaGuide, setupOapGuide, setupOppGuide, setupVisionGuide, setupVocabGuide } from "./js/guides.js";
import { initComponentLabeling } from "./js/component_labeling.js";
import { initFileDropTargets } from "./js/file_drop.js";
import { initQuickStart } from "./js/quick_start.js";
import { initStoryboards, restoreStoryboards, refreshStoryboards } from "./js/storyboard.js";
import { initWorlds, loadWorlds } from "./js/worlds.js";
import { initQueue, loadQueue } from "./js/queue.js";
import { initInstrumentLibrary } from "./js/instruments.js";
import { initLibraryForms, loadActors, loadAgreements, loadStyles } from "./js/library.js";
import { initCaptionControls, initUpscaleForm, loadOutputs } from "./js/outputs.js";
import {
  initOperationControls,
  initProductionForms,
  loadUpdateStatus,
  loadSchemeNotice,
  initSubliminalControls,
  refreshServices,
  setupEventStream
} from "./js/production.js";
import { initNavigation, resolutionSelect, restoreProject, scheduleSave } from "./js/project.js";
import { initSettingsAndPicker, loadSettings } from "./js/settings.js";
import { initTooltips } from "./js/tooltips.js";
import { initOapCollection } from "./js/oap_collection.js";
import { initPanelProgress } from "./js/panel_progress.js";
import { setupVocabularyCustomizer, loadVocabularyCatalog } from "./js/vocabulary.js";
import { initVocabWorlds } from "./js/vocab-worlds.js";
import { initI18n } from "./js/i18n.js";
import { initSingers } from "./js/singers.js";
import { initScenario } from "./js/scenario.js";
import { initVyrola } from "./js/vyrola.js";
import { initMagic } from "./js/magic.js";

function populateCatalogControls() {
  const { catalog } = state;
  $$(".backend-select").forEach(select => {
    select.append(...Object.entries(catalog.backends).map(([key, card]) =>
      option(key, card.name, `${card.name}: ${card.description || key}`)
    ));
    select.onchange = () => {
      resolutionSelect(select.closest("form"));
      scheduleSave();
    };
  });

  for (const [name, levels] of Object.entries(catalog.ratings)) {
    const tip = `OAP rating ceiling for ${name.replaceAll("_", " ")}`;
    const label = text("label", name.replaceAll("_", " "), "", tip);
    const select = document.createElement("select");
    select.name = "rating_" + name;
    select.dataset.tooltip = tip;
    select.title = tip;
    select.append(...levels.map(level => option(level, level, `Content rating level: ${level}`)));
    select.onchange = scheduleSave;
    label.append(select);
    $(".ratings").append(label);

    const agreementLabel = text("label", name.replaceAll("_", " "), "", `Project content rating for ${name.replaceAll("_", " ")}`);
    const agreementSelect = document.createElement("select");
    agreementSelect.name = "content_" + name;
    agreementSelect.append(...levels.map(level => option(level, level)));
    agreementLabel.append(agreementSelect);
    $(".agreement-ratings").append(agreementLabel);
  }
}

async function initialize() {
  await initI18n();
  initThemeToggle();
  initTooltips();
  initComponentLabeling();
  setupOapGuide();
  setupOppGuide();
  setupLlamaGuide();
  setupVocabGuide();
  setupVisionGuide();
  loadUpdateStatus();
  loadSchemeNotice();

  state.catalog = await (await api("/api/catalog")).json();
  const version = await (await api("/api/version")).json();
  $("#version").textContent = version.version;
  $("#oap-version").textContent = state.catalog.oap_version;
  $("#opp-version").textContent = state.catalog.opp_version || "";

  populateCatalogControls();

  const [settings] = await Promise.all([
    loadSettings(),
    loadActors(),
    loadStyles(),
    loadOutputs(),
    loadAgreements(),
    loadWorlds(),
    loadQueue()
  ]);

  $$(".backend-select").forEach(select => {
    select.value = settings.backend;
    resolutionSelect(select.closest("form"));
  });

  initNavigation();
  initProductionForms();
  initQuickStart();
  initSubliminalControls();
  initOperationControls();
  initLibraryForms();
  initOapCollection();
  await initInstrumentLibrary();
  initWorlds();
  initStoryboards();
  initFileDropTargets();
  initSettingsAndPicker();
  initUpscaleForm();
  initQueue();

  // Custom presets must be in the profile select before a saved choice is restored.
  await loadVocabularyCatalog().catch(() => {});
  await restoreProject();
  initPanelProgress(settings, scheduleSave);
  restoreStoryboards();
  await refreshStoryboards();
  initCaptionControls();
  setupEventStream();
  await refreshServices();
  setupVocabularyCustomizer();
  initVocabWorlds();

  // Phase 3 — deferred loading: the advanced Vyrola panels initialise on first
  // use instead of at startup (keeps the studio light while preparing a project).
  const lazyInits = { singers: initSingers, scenario: initScenario, vyrola: initVyrola };
  const lazyDone = new Set();
  async function ensureLazy(name) {
    if (lazyDone.has(name) || !lazyInits[name]) return;
    lazyDone.add(name);
    try { await lazyInits[name](); } catch (error) { notice(error.message); }
  }
  window.vyrolaEnsureLazy = ensureLazy;
  document.querySelector(".shell > aside nav")?.addEventListener("click", event => {
    const nav = event.target.closest(".nav");
    if (!nav) return;
    const panel = nav.dataset.panel;
    if (panel === "singers") ensureLazy("singers");
    if (panel === "scenario") { ensureLazy("singers"); ensureLazy("scenario"); }
    if (panel === "outputs" || panel === "queue") ensureLazy("vyrola");
  });

  await initMagic();
  setInterval(() => { refreshServices(); }, 8000);
}

initialize().catch(error => notice(error.message));
