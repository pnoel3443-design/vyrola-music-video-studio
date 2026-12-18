// VYROLA ULTIMATE — Official Premium Home Controller
// Connects the faithful obsidian-and-crimson UI directly to real VYROLA,
// NEXORA and Mondo endpoints. Never fakes engine readiness, progress, ETAs,
// social stats or export completion.

import { $, api, copyToClipboard, notice as coreNotice, upload } from "./core.js";
import { currentCatalog, currentLang, currentUi, loadLanguage, t as i18nT } from "./i18n.js";

const PROJECT_STORAGE_KEY = "vyrola-nx-project";

const state = {
  step: 1,
  type: "tiktok",
  style: "cinematic",
  fitMode: "contain",
  safeZone: "none",
  previewDevice: "phone",
  previewAspect: "9:16",
  projectId: "",
  projectTitle: "Nouveau projet",
  saveState: "new", // new | dirty | saving | saved | error
  savedAt: "",
  scenarioId: "",
  scenario: null,
  song: "",
  songLabel: "",
  uploadedVideos: [], // { name, file, url }
  images: [],
  narrationFile: "",
  subtitlesUrl: "",
  lastExport: "",
  lastExportBytes: 0,
  finalDuration: 0,
  exportDirHandle: null,
  sceneOutputs: {}, // { [idx]: { url, isAi, resolution } }
  hybridPlan: null,
  enginesSnapshot: null, // last /api/vyrola/engines payload
  renderStartedAt: 0,
  elapsedTimer: null,
  progressTimer: null,
  wmTimer: null,
  busy: false,
  rendering: false,
  paused: false,
  cancelled: false,
  contentLang: "fr",
  activePreviewKey: "",
  notifications: [],
  unreadNotifs: 0,
  demoMeta: null,
  currentPreviewKind: "empty", // empty | image | video
  activeSample: null, // inspiration id when browsing non-generated sample
  liveStage: "", // active stage pill during generation
};

const ASPECT_TO_DEVICE = { "9:16": "phone", "4:5": "tablet", "16:9": "desktop", "1:1": "square" };
const DEVICE_TO_ASPECT = { phone: "9:16", tablet: "4:5", desktop: "16:9", square: "1:1" };
const INSPIRATIONS = [
  { id: "cinema", labelFr: "Cinéma", labelEn: "Cinema", thumb: "/assets/vyrola/preview-welcome-thumb.webp", full: "/assets/vyrola/preview-welcome.webp", isDefault: true },
  { id: "nature", labelFr: "Nature", labelEn: "Nature", thumb: "/assets/vyrola/insp-nature.webp", full: "/assets/vyrola/insp-nature.webp" },
  { id: "coast", labelFr: "Littoral", labelEn: "Coast", thumb: "/assets/vyrola/insp-coast.webp", full: "/assets/vyrola/insp-coast.webp" },
  { id: "city", labelFr: "Ville", labelEn: "City", thumb: "/assets/vyrola/insp-city.webp", full: "/assets/vyrola/insp-city.webp" },
  { id: "travel", labelFr: "Voyage", labelEn: "Travel", thumb: "/assets/vyrola/insp-travel.webp", full: "/assets/vyrola/insp-travel.webp" },
];

const TYPE_ALIASES = {
  ad: "pub",
  humoristic: "humour",
  short_film: "cinema",
  documentary: "doc",
  reels: "instagram",
};

const TYPE_PRESETS = {
  tiktok:    { fr: "TikTok", en: "TikTok", direction: "punchy vertical social video, crisp hook, dynamic framing", music: false },
  instagram: { fr: "Reels", en: "Reels", direction: "polished aesthetic vertical reel, clean smooth transitions", music: false },
  youtube:   { fr: "YouTube", en: "YouTube", direction: "engaging widescreen YouTube video, structured pacing, clear visuals", music: false },
  pub:       { fr: "Publicité", en: "Advertisement", direction: "high-end commercial product advertisement, sleek lighting, refined look", music: false },
  product:   { fr: "Produit", en: "Product showcase", direction: "premium studio product showcase, crisp reflections, clean macro details", music: false },
  story:     { fr: "Story", en: "Story", direction: "fast vertical story highlight, direct framing, immediate clarity", music: false },
  music:     { fr: "Clip musical", en: "Music video", direction: "cinematic music video, expressive stage lights, rhythmic editing", music: true },
  cuisine:   { fr: "Recette de cuisine", en: "Cooking recipe", direction: "appetizing cooking video, modern kitchen, tactile close-ups", music: false },
  cinema:    { fr: "Court-métrage", en: "Short film", direction: "narrative cinematic short film, atmospheric storytelling, filmic depth", music: false },
  doc:       { fr: "Documentaire", en: "Documentary", direction: "authentic documentary cinematography, natural light, composed frames", music: false },
  humour:    { fr: "Vidéo humour", en: "Comedy video", direction: "bright crisp comedy sketch, sharp timing, expressive staging", music: false },
};

const STYLES = [
  { id: "cinematic", opt: "cinematic", fr: "Cinématographique", en: "Cinematic", descFr: "Éclairage soigné et mouvements fluides", descEn: "Refined lighting and smooth motion", thumb: "/assets/vyrola/cat-cinema.webp", grad: "linear-gradient(135deg,#7a1d24,#1c0a0d)" },
  { id: "photorealistic", opt: "photorealistic", fr: "Photoréaliste", en: "Photorealistic", descFr: "Rendu naturel et textures fidèles", descEn: "Natural look and crisp textures", thumb: "", grad: "linear-gradient(135deg,#334155,#0f172a)" },
  { id: "pub", opt: "pub", fr: "Publicitaire", en: "Commercial", descFr: "Esthétique studio et contraste maîtrisé", descEn: "Studio aesthetic and crisp contrast", thumb: "/assets/vyrola/cat-pub.webp", grad: "linear-gradient(135deg,#991b1b,#18181b)" },
  { id: "doc", opt: "doc", fr: "Documentaire", en: "Documentary", descFr: "Cadres posés et lumière authentique", descEn: "Composed frames and authentic light", thumb: "/assets/vyrola/cat-doc.webp", grad: "linear-gradient(135deg,#3f6212,#14200c)" },
  { id: "fantasy", opt: "fantasy", fr: "Fantastique", en: "Fantasy", descFr: "Atmosphère onirique et lumières dramatiques", descEn: "Dreamlike mood and dramatic rays", thumb: "", grad: "linear-gradient(135deg,#581c87,#1e1b4b)" },
  { id: "animation", opt: "cartoon", fr: "Animation", en: "Animation", descFr: "Visuels stylisés et couleurs expressives", descEn: "Stylized visuals and bold palette", thumb: "/assets/vyrola/cat-humour.webp", grad: "linear-gradient(135deg,#b45309,#451a03)" },
  { id: "music", opt: "cinematic", fr: "Musical", en: "Musical", descFr: "Énergie scénique et montage rythmé", descEn: "Stage energy and rhythmic pacing", thumb: "/assets/vyrola/cat-music.webp", grad: "linear-gradient(135deg,#be123c,#1e0b16)" },
  { id: "christmas", opt: "cinematic", fr: "Noël", en: "Christmas", descFr: "Ambiance festive, chaleureuse et dorée", descEn: "Warm, festive golden lighting", thumb: "", grad: "linear-gradient(135deg,#9f1239,#78350f)" },
  { id: "custom", opt: "cinematic", fr: "Personnalisé", en: "Custom", descFr: "Décrivez librement votre direction visuelle", descEn: "Describe your own visual direction", thumb: "", grad: "linear-gradient(135deg,#27272a,#09090b)" },
];

const MODE_HINTS = {
  auto:    { fr: "Automatique choisit le meilleur réglage réellement disponible sur votre machine.", en: "Automatic picks the best setting actually available on your machine." },
  express: { fr: "Express : animation caméra rapide via FFmpeg sur vos images ou cartes (pas de vidéo IA).", en: "Express: fast FFmpeg camera animation on images or cards (not AI video)." },
  turbo:   { fr: "Turbo : vidéo IA accélérée (nécessite un moteur vidéo IA local installé).", en: "Turbo: accelerated AI video (requires an installed local AI video engine)." },
  premium: { fr: "Premium : vidéo IA équilibrée pour un meilleur niveau de détail.", en: "Premium: balanced AI video for higher detail." },
  cinema:  { fr: "Cinéma : qualité maximale supportée par votre matériel (temps plus long).", en: "Cinema: maximum quality supported by your hardware (longer runtime)." },
};

const DIMENSIONS = {
  "16:9": { "480p": [854, 480], "720p": [1280, 720], "1080p": [1920, 1080], "4k": [3840, 2160] },
  "9:16": { "480p": [480, 854], "720p": [720, 1280], "1080p": [1080, 1920], "4k": [2160, 3840] },
  "1:1":  { "480p": [480, 480], "720p": [720, 720],  "1080p": [1080, 1080], "4k": [2160, 2160] },
  "4:5":  { "480p": [480, 600], "720p": [720, 900],  "1080p": [1080, 1350], "4k": [2160, 2700] },
};

const UI_STRINGS = {
  fr: {
    "nav.home": "Accueil", "nav.create": "Nouvelle création", "nav.projects": "Mes projets",
    "nav.storyboards": "Storyboards", "nav.media": "Médias", "nav.templates": "Modèles et styles",
    "nav.timeline": "Montage Timeline", "nav.history": "Historique", "nav.settings": "Paramètres",
    "nav.help": "Aide et ressources", "sys.local": "Système local",
    "sys.license": "Licence définitive", "sys.license_sub": "Achat unique · 100 % local",
    "step.1": "Votre idée", "step.2": "Storyboard", "step.3": "Validation", "step.4": "Création",
    "hero.eyebrow": "NOUVELLE CRÉATION",
    "hero.sub": "Décrivez votre idée. VYROLA imagine votre storyboard et vous accompagne jusqu'à la vidéo finale.",
    "tool.text": "Texte", "tool.images": "Images", "tool.video": "Vidéo", "tool.audio": "Audio", "tool.voice": "Dictée", "tool.viral": "Recréer",
    "ideas.label": "Idées populaires", "ideas.demo": "Charger l'exemple SITEVORYX",
    "set.duration": "Durée", "set.duration_sub": "Longueur de votre vidéo",
    "set.format": "Format", "set.format_sub": "Optimisé pour vos canaux",
    "set.style": "Style", "set.style_sub": "L'univers visuel",
    "set.quality": "Qualité", "set.quality_sub": "Équilibre vitesse / détail",
    "set.resolution": "Résolution", "set.resolution_sub": "Export final compatible",
    "set.audio": "Son & texte", "set.audio_sub": "Narration, sous-titres, musique",
    "expert.title": "Options avancées", "expert.sub": "VYROLA choisit les meilleurs paramètres pour vous.",
    "cta.step1": "Générer mon storyboard", "cta.step2": "Valider mon storyboard",
    "cta.step3": "Créer ma vidéo", "cta.step4": "Exporter ma vidéo",
    "preview.eyebrow": "APERÇU MULTI-APPAREILS",
  },
  en: {
    "nav.home": "Home", "nav.create": "New creation", "nav.projects": "My projects",
    "nav.storyboards": "Storyboards", "nav.media": "Media", "nav.templates": "Templates & styles",
    "nav.timeline": "Timeline editor", "nav.history": "History", "nav.settings": "Settings",
    "nav.help": "Help & resources", "sys.local": "Local system",
    "sys.license": "Lifetime license", "sys.license_sub": "One-time purchase · Local",
    "step.1": "Your idea", "step.2": "Storyboard", "step.3": "Validation", "step.4": "Creation",
    "hero.eyebrow": "NEW CREATION",
    "hero.sub": "Describe your idea. VYROLA builds your storyboard and guides you to the final video.",
    "tool.text": "Text", "tool.images": "Images", "tool.video": "Video", "tool.audio": "Audio", "tool.voice": "Dictate", "tool.viral": "Recreate",
    "ideas.label": "Popular ideas", "ideas.demo": "Load SITEVORYX example",
    "set.duration": "Duration", "set.duration_sub": "Length of your video",
    "set.format": "Format", "set.format_sub": "Optimized for your channels",
    "set.style": "Style", "set.style_sub": "Visual universe",
    "set.quality": "Quality", "set.quality_sub": "Speed vs detail balance",
    "set.resolution": "Resolution", "set.resolution_sub": "Compatible final export",
    "set.audio": "Sound & text", "set.audio_sub": "Narration, subtitles, music",
    "expert.title": "Advanced options", "expert.sub": "VYROLA picks the best parameters for you.",
    "cta.step1": "Generate my storyboard", "cta.step2": "Validate my storyboard",
    "cta.step3": "Create my video", "cta.step4": "Export my video",
    "preview.eyebrow": "MULTI-DEVICE PREVIEW",
  },
};

function lang() { return (document.documentElement.lang || "fr").toLowerCase().startsWith("en") ? "en" : "fr"; }
function fr() { return lang() === "fr"; }

function normType(raw) {
  const key = String(raw || "tiktok").toLowerCase();
  return TYPE_ALIASES[key] || (TYPE_PRESETS[key] ? key : "tiktok");
}

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function basename(pathStr) { return String(pathStr || "").split(/[/\\]/).pop() || ""; }

function fmtClock(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function fmtBytes(bytes) {
  const b = Number(bytes || 0);
  if (b >= 1024 * 1024) return `${(b / (1024 * 1024)).toFixed(2)} Mo`;
  if (b >= 1024) return `${(b / 1024).toFixed(1)} Ko`;
  return `${b} o`;
}

function notify(message, { toast = true } = {}) {
  if (!message) return;
  const text = String(message).trim();
  state.notifications.unshift({ time: new Date().toLocaleTimeString(), text });
  if (state.notifications.length > 40) state.notifications.pop();
  state.unreadNotifs++;
  const dot = $("#nx-notif-dot");
  if (dot) {
    dot.textContent = state.unreadNotifs > 9 ? "9+" : String(state.unreadNotifs);
    dot.hidden = false;
  }
  if (toast) coreNotice(text);
}

function status(message, step = 1) {
  const box = $(step === 4 || step === 3 ? "#nx-status-3" : "#nx-status");
  if (box) box.textContent = message || "";
}

function setSaveState(kind, { refreshTime = true } = {}) {
  state.saveState = kind;
  if (kind === "saved" && refreshTime) {
    const now = new Date();
    state.savedAt = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
  } else if (kind === "new") {
    state.savedAt = "";
  }
  const wrap = $("#nx-save-state");
  const label = $("#nx-save-label");
  if (!wrap || !label) return;
  wrap.className = `nx-save-state is-${kind}`;
  const stamp = state.savedAt ? ` (${state.savedAt})` : "";
  const map = {
    new:    fr() ? "Nouveau projet" : "New project",
    dirty:  fr() ? "Non enregistré" : "Unsaved changes",
    saving: fr() ? "Sauvegarde…" : "Saving…",
    saved:  fr() ? `Projet sauvegardé${stamp}` : `Project saved${stamp}`,
    error:  fr() ? "Sauvegarde impossible" : "Save failed",
  };
  label.textContent = map[kind] || "";
}

function markDirty() {
  if (state.saveState !== "saving") setSaveState("dirty");
}

function setProjectTitle(title) {
  const clean = (title || "").trim() || (fr() ? "Nouveau projet" : "New project");
  state.projectTitle = clean;
  const el = $("#nx-project-title");
  if (el) el.textContent = clean;
}

function setProjectId(id) {
  state.projectId = id;
  window.vyrolaProjectId = id;
  try { localStorage.setItem(PROJECT_STORAGE_KEY, id); } catch {}
}

function newProjectId() {
  return `nx-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

function currentDuration() {
  const val = Number($("#nx-duration")?.value || 15);
  return Math.max(5, Math.min(3600, Number.isFinite(val) ? val : 15));
}

function currentDimensions() {
  const fmt = $("#nx-format")?.value || "9:16";
  const res = $("#nx-resolution")?.value || "1080p";
  const pair = (DIMENSIONS[fmt] || DIMENSIONS["9:16"])[res] || [1080, 1920];
  return { width: pair[0], height: pair[1], format: fmt, resolution: res };
}

function currentStyleObj() {
  return STYLES.find(s => s.id === state.style) || STYLES[0];
}

function styleDirectionText() {
  const preset = TYPE_PRESETS[state.type] || TYPE_PRESETS.tiktok;
  if (state.style === "custom") {
    const c = ($("#nx-style-custom")?.value || "").trim();
    return c ? `${c}; ${preset.direction}` : preset.direction;
  }
  const st = currentStyleObj();
  return `${st.en} style (${st.descEn}); ${preset.direction}`;
}

function collectEngineOptions() {
  const opts = {};
  const modelKey = ($("#nx-model-key")?.value || "").trim();
  const steps = Number($("#nx-steps")?.value || 0);
  const encoder = $("#nx-encoder")?.value || "auto";
  const decoder = $("#nx-decoder")?.value || "auto";
  const interp = $("#nx-interpolation")?.value || "auto";
  const quant = $("#nx-quantization")?.value || "auto";
  const mem = $("#nx-memory-mode")?.value || "auto";
  const upscaler = $("#nx-upscaler")?.value || "fast_lanczos";
  const compilePol = $("#nx-compile-policy")?.value || "auto";
  const segScenes = $("#nx-segment-scenes")?.value || "off";
  const redFps = $("#nx-reduced-fps-rife")?.value || "off";
  const priority = ($("#nx-priority")?.value || "").trim().toLowerCase();
  if (modelKey) opts.model_key = modelKey;
  if (steps > 0) opts.steps = steps;
  if (encoder !== "auto") opts.encoder = encoder;
  if (decoder !== "auto") opts.decoder = decoder;
  if (interp !== "auto") opts.interpolation = interp;
  if (quant !== "auto") opts.quantization = quant;
  if (mem !== "auto") opts.memory_mode = mem;
  if (upscaler !== "fast_lanczos") opts.upscaler = upscaler;
  if (compilePol === "multi_only") opts.compile_only_multi_scene = true;
  else if (compilePol === "off") opts.compile = false;
  if (segScenes === "on") opts.segment_long_scenes = true;
  if (redFps !== "off") opts.reduced_fps_rife = redFps;
  if (state.selectedLora && state.selectedLora.id) {
    opts.lora_id = state.selectedLora.id;
    opts.lora_strength = Number(state.selectedLora.strength ?? 0.7);
  }
  if (priority && priority !== "balanced") opts.priority = priority;
  const rawExtra = ($("#nx-engine-extra")?.value || "").trim();
  if (rawExtra) {
    try { Object.assign(opts, JSON.parse(rawExtra)); }
    catch { /* validated when user launches */ }
  }
  return opts;
}

function imageRecordFor(scene) {
  if (!scene?.image_id) return null;
  const target = String(scene.image_id);
  return state.images.find(img => img.id === target || img.file === target || img.file.replace(/\.[^.]+$/, "") === target) || null;
}

function fmtShortDur(seconds) {
  const total = Math.max(0, Math.round(Number(seconds) || 0));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

function fmtExactDur(seconds) {
  const n = Math.max(0, Number(seconds) || 0);
  const rounded = Math.round(n * 10) / 10;
  if (Math.abs(rounded - Math.round(rounded)) < 0.01) {
    return `${Math.round(rounded)} s`;
  }
  return fr() ? `${rounded.toFixed(1).replace(".", ",")} s` : `${rounded.toFixed(1)} s`;
}

const HUMAN_STATUS = {
  installed_tested: { fr: "Installé et testé", en: "Installed & tested" },
  installed_untested: { fr: "Installé (non testé)", en: "Installed (not tested)" },
  theoretical: { fr: "Compatible en théorie", en: "Compatible in theory" },
  not_installed: { fr: "À installer", en: "To install" },
  not_recommended: { fr: "Non recommandé", en: "Not recommended" },
  incompatible: { fr: "Incompatible", en: "Incompatible" },
  paid_external: { fr: "Service externe payant", en: "External paid service" },
  detected: { fr: "Détecté", en: "Detected" },
  installed: { fr: "Installé", en: "Installed" },
  tested: { fr: "Testé", en: "Tested" },
  operational: { fr: "Opérationnel", en: "Operational" },
  to_install: { fr: "À installer", en: "To install" },
  unverified: { fr: "Non vérifié", en: "Unverified" },
  cli_tested_mac_m2: { fr: "Testé en CLI (Mac M2)", en: "CLI tested (Mac M2)" },
  tested_local: { fr: "Testé localement", en: "Tested locally" },
  not_tested: { fr: "Non vérifié", en: "Unverified" },
  blocked: { fr: "Exclu (licence)", en: "Excluded (license)" },
};

const HUMAN_RUN_KIND = {
  new_prompt: { fr: "Nouveau prompt (cache froid)", en: "New prompt (cold cache)" },
  cached_prompt: { fr: "Prompt en cache (chaud)", en: "Cached prompt (warm cache)" },
  standard: { fr: "Standard", en: "Standard" },
  unknown: { fr: "Inconnu", en: "Unknown" },
};

function humanStatus(code) {
  const rec = HUMAN_STATUS[String(code || "").trim()];
  if (!rec) return String(code || "—");
  return fr() ? rec.fr : rec.en;
}

function humanRunKind(code) {
  const rec = HUMAN_RUN_KIND[String(code || "").trim()];
  if (!rec) return String(code || "—");
  return fr() ? rec.fr : rec.en;
}

function updateRenderLockUi() {
  const locked = Boolean(state.rendering);
  const banner = $("#nx-render-lock-banner");
  if (banner) {
    banner.hidden = !locked;
    banner.textContent = fr()
      ? "Rendu en cours — l'ajout, la suppression et la réorganisation des scènes sont verrouillés jusqu'à la fin (ou l'annulation) du rendu."
      : "Rendering in progress — adding, deleting, or reordering scenes is locked until rendering finishes or is cancelled.";
  }
  const addBtn = $("#nx-add-scene-btn");
  if (addBtn) addBtn.disabled = locked;
  document.querySelectorAll('[data-sw-add="scene"]').forEach(b => { b.disabled = locked; });
}

function updateExportMismatch() {
  const el = $("#nx-export-mismatch");
  if (!el) return;
  const projFmt = $("#nx-format")?.value || "9:16";
  const prevFmt = state.previewAspect || "9:16";
  if (projFmt === prevFmt) {
    el.hidden = true;
    el.textContent = "";
  } else {
    el.hidden = false;
    el.textContent = fr()
      ? `Export : ${projFmt} · Aperçu : ${prevFmt}`
      : `Export: ${projFmt} · Preview: ${prevFmt}`;
  }
}

function updatePreviewSpec() {
  const fmt = $("#nx-format")?.value || "9:16";
  const scenes = state.scenario?.scenes || [];
  const hasScenes = scenes.length > 0;
  const totalDur = hasScenes
    ? scenes.reduce((acc, s) => acc + (Number(s.duration) || Math.max(1, (s.end_second || 0) - (s.start_second || 0)) || 4), 0)
    : currentDuration();
  const res = $("#nx-resolution")?.value || "1080p";
  const resLabels = { "480p": "480p", "720p": "HD", "1080p": "Full HD", "4k": "4K" };
  const note = $("#nx-play-note");
  if (note) {
    if (hasScenes) {
      note.textContent = fr()
        ? `Durée totale : ${fmtShortDur(totalDur)} · ${scenes.length} scène${scenes.length > 1 ? "s" : ""} · Format : ${fmt} · Qualité : ${resLabels[res] || res}`
        : `Total: ${fmtShortDur(totalDur)} · ${scenes.length} scene${scenes.length > 1 ? "s" : ""} · Format: ${fmt} · Quality: ${resLabels[res] || res}`;
    } else {
      note.textContent = fr()
        ? `Durée cible : ${fmtShortDur(totalDur)} · Aucune scène · Format : ${fmt} · Qualité : ${resLabels[res] || res}`
        : `Target: ${fmtShortDur(totalDur)} · No scenes yet · Format: ${fmt} · Quality: ${resLabels[res] || res}`;
    }
  }
  if (state.currentPreviewKind === "empty") {
    const sub = $("#nx-poster-sub");
    const sample = state.activeSample ? INSPIRATIONS.find(x => x.id === state.activeSample) : null;
    if (sub) {
      sub.textContent = sample && !sample.isDefault
        ? (fr() ? `Exemple d'inspiration (${sample.labelFr}) · Non généré` : `Inspiration example (${sample.labelEn}) · Not generated`)
        : (fr() ? "Illustration d'accueil · Aucun média généré" : "Welcome illustration · No generated media");
    }
  }
  updateExportMismatch();
}

function setActiveSidebar(key) {
  document.querySelectorAll(".nx-side-nav .nx-side-item").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.side === key);
  });
}

function closeDrawer() {
  $("#nx-app")?.classList.remove("is-drawer-open");
}

function applyUiLang() {
  const code = (currentLang() || document.documentElement.lang || "fr").toLowerCase().slice(0, 2);
  const fallback = UI_STRINGS[code] || (code === "fr" ? UI_STRINGS.fr : UI_STRINGS.en);
  const dict = { ...fallback, ...currentUi() };
  document.querySelectorAll("[data-ui]").forEach(el => {
    const val = dict[el.dataset.ui];
    if (val) el.textContent = val;
  });
  const h1 = $("#nx-hero-title");
  if (h1) {
    const heroMap = {
      fr: 'Que voulez-vous <span class="nx-accent">créer ?</span>',
      en: 'What do you want to <span class="nx-accent">create?</span>',
      de: 'Was möchtest du <span class="nx-accent">erstellen?</span>',
      es: '¿Qué quieres <span class="nx-accent">crear?</span>',
      it: 'Cosa vuoi <span class="nx-accent">creare?</span>',
      pt: 'O que você quer <span class="nx-accent">criar?</span>',
      nl: 'Wat wil je <span class="nx-accent">maken?</span>',
      pl: 'Co chcesz <span class="nx-accent">stworzyć?</span>',
      ar: 'ماذا تريد أن <span class="nx-accent">تُنشئ؟</span>',
      zh: '你想<span class="nx-accent">创作</span>什么？',
      ja: '何を<span class="nx-accent">作成</span>しますか？',
      ko: '무엇을 <span class="nx-accent">만들까요?</span>',
    };
    h1.innerHTML = heroMap[code] || heroMap.en;
  }
  if (state.currentPreviewKind === "empty") {
    const label = fr() ? "Votre création apparaîtra ici." : "Your creation will appear here.";
    const pt = $("#nx-preview-title");
    if (pt) pt.textContent = label;
    const pst = $("#nx-poster-title");
    if (pst) pst.textContent = label;
  }
  const toggle = $("#nx-lang-toggle");
  if (toggle) {
    toggle.textContent = `${code.toUpperCase()} ▾`;
    const lbl = i18nT("ui.lang.picker_title", i18nT("lang.label", "Language"));
    toggle.title = lbl;
    toggle.setAttribute("aria-label", lbl);
  }
  const retBtn = $("#nx-creation-return");
  if (retBtn) retBtn.textContent = i18nT("nx.return_creation", fr() ? "← Retour à la création" : "← Back to creation");
  renderStyleMenu();
  updateStyleTrigger();
  updateModeHint();
  updateResolutionHint();
  updateSystemPill();
  updatePreviewSpec();
  refreshSceneSwitcher(state.currentPreviewKind === "empty" ? `insp-${state.activeSample || "cinema"}` : "");
  setSaveState(state.saveState, { refreshTime: false });
}

// ------------------------------------------------------------------ stepper (4 steps: Idée / Storyboard / Validation / Création)
function showStep(step) {
  if (step > 1 && !state.scenario) {
    notify(fr() ? "Générez d'abord votre storyboard à l'étape 1." : "Generate your storyboard first at step 1.");
    return;
  }
  state.step = step;
  for (const i of [1, 2, 3, 4]) {
    const pane = $(`#nx-pane-${i}`);
    if (pane) pane.hidden = i !== step;
  }
  document.querySelectorAll(".nx-step").forEach(btn => {
    const n = Number(btn.dataset.step);
    const unlocked = n === 1 || Boolean(state.scenario);
    btn.classList.toggle("active", n === step);
    btn.classList.toggle("done", unlocked && n < step);
    btn.classList.toggle("disabled", !unlocked);
    const numEl = btn.querySelector(".num");
    if (numEl) numEl.textContent = (unlocked && n < step) ? "✓" : String(n);
  });
  document.querySelectorAll(".nx-step-line").forEach(line => {
    const n = Number(line.dataset.line);
    line.classList.toggle("done", n < step && Boolean(state.scenario));
  });

  if (step === 1) setActiveSidebar("home");
  if (step === 2) { setActiveSidebar("storyboards"); renderScenes(); refreshHybridBanner(); }
  if (step === 3) { refreshValidationPane(); }
  if (step === 4) {
    renderRenders();
    refreshQueueStatus();
    refreshLivePills();
    syncExportDefaults();
    syncPublishFields();
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// ------------------------------------------------------------------ multi-device preview (independent of export format!)
function setPreviewDevice(device, { aspect, syncFormat = false } = {}) {
  const validDev = ["phone", "tablet", "desktop", "square"].includes(device) ? device : "phone";
  const validAspect = ["9:16", "16:9", "1:1", "4:5"].includes(aspect) ? aspect : (DEVICE_TO_ASPECT[validDev] || "9:16");
  state.previewDevice = validDev;
  state.previewAspect = validAspect;
  const stage = $("#nx-device-stage");
  if (stage) {
    stage.dataset.device = validDev;
    stage.dataset.aspect = validAspect;
  }
  document.querySelectorAll("#nx-aspect-pills .nx-dev-btn, [data-preview-aspect]").forEach(btn => {
    const active = btn.dataset.device ? btn.dataset.device === validDev : btn.dataset.previewAspect === validAspect;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
  if (syncFormat) selectFormat(validAspect, { syncPreview: false });
  updateExportMismatch();
  updatePreviewSpec();
}

function setPreviewAspect(aspect, { syncFormat = false } = {}) {
  const valid = ["9:16", "16:9", "1:1", "4:5"].includes(aspect) ? aspect : "9:16";
  setPreviewDevice(ASPECT_TO_DEVICE[valid] || "phone", { aspect: valid, syncFormat });
}

function setPreviewFit(fit) {
  state.fitMode = ["contain", "crop", "fill"].includes(fit) ? fit : "contain";
  const box = $("#nx-player-box");
  if (box) {
    box.classList.toggle("fit-crop", state.fitMode === "crop");
    box.classList.toggle("fit-fill", state.fitMode === "fill");
  }
  document.querySelectorAll("#nx-fit-pills button").forEach(b => {
    b.classList.toggle("active", b.dataset.fit === state.fitMode);
  });
  const expFit = $("#nx-export-fit");
  if (expFit) expFit.value = state.fitMode === "contain" ? "pad" : state.fitMode;
}

function setSafeZone(zone) {
  state.safeZone = zone;
  const el = $("#nx-safezone");
  const tag = $("#nx-safezone-tag");
  if (el) el.hidden = zone === "none";
  const labels = { tiktok: "Simulation · Zones TikTok", reels: "Simulation · Zones Reels", shorts: "Simulation · Zones Shorts" };
  if (tag && labels[zone]) tag.textContent = labels[zone];
  document.querySelectorAll("#nx-safe-pills button").forEach(b => {
    b.classList.toggle("active", b.dataset.safe === zone);
  });
}

function setTransportEnabled(enabled) {
  const tr = $("#nx-transport");
  if (tr) tr.hidden = !enabled;
  const play = $("#nx-tr-play"), stop = $("#nx-tr-stop");
  if (play) play.disabled = !enabled;
  if (stop) stop.disabled = !enabled;
  if (!enabled) {
    if ($("#nx-play-bar")) $("#nx-play-bar").style.width = "0%";
    if ($("#nx-play-time")) $("#nx-play-time").textContent = "00:00 / 00:00";
    updatePlayIcon(false);
  }
}

function updatePlayIcon(playing) {
  const ico = $("#nx-tr-play-ico");
  if (!ico) return;
  ico.innerHTML = playing
    ? '<rect x="6" y="5" width="4" height="14" rx="1" fill="currentColor" stroke="none"/><rect x="14" y="5" width="4" height="14" rx="1" fill="currentColor" stroke="none"/>'
    : '<path d="M7 5l12 7-12 7V5z" fill="currentColor" stroke="none"/>';
}

function showWelcomePoster(sample = null) {
  const item = sample && typeof sample === "object" ? sample : INSPIRATIONS[0];
  state.currentPreviewKind = "empty";
  state.activeSample = item.id;
  const video = $("#nx-video"), img = $("#nx-preview-img"), poster = $("#nx-poster");
  if (video) { video.pause(); video.removeAttribute("src"); video.load(); video.hidden = true; }
  if (img) { img.removeAttribute("src"); img.hidden = true; }
  if (poster) poster.hidden = false;
  const art = $("#nx-poster-art");
  if (art) {
    art.src = item.full;
    art.alt = item.isDefault
      ? (fr() ? "Illustration cinématographique d'accueil (clap et bobine de film)" : "Welcome cinema illustration (clapperboard and film reel)")
      : (fr() ? `Exemple d'inspiration : ${item.labelFr} (non généré)` : `Inspiration example: ${item.labelEn} (not generated)`);
  }
  const badge = $("#nx-res-badge");
  if (badge) {
    badge.className = "badge is-sample";
    badge.textContent = item.isDefault
      ? (fr() ? "ILLUSTRATION D'ACCUEIL" : "WELCOME ILLUSTRATION")
      : (fr() ? "EXEMPLE · INSPIRATION" : "SAMPLE · INSPIRATION");
  }
  const heading = fr() ? "Votre création apparaîtra ici." : "Your creation will appear here.";
  if ($("#nx-preview-title")) $("#nx-preview-title").textContent = heading;
  if ($("#nx-poster-title")) $("#nx-poster-title").textContent = heading;
  const resetBtn = $("#nx-poster-reset");
  if (resetBtn) {
    resetBtn.hidden = Boolean(item.isDefault);
    resetBtn.textContent = fr() ? "Revenir à l'illustration" : "Back to illustration";
  }
  setTransportEnabled(false);
  updatePreviewSpec();
}

function resetPreview() {
  showWelcomePoster(null);
}

function loadPreviewImage(url, badgeText = "", titleText = "") {
  if (!url) return;
  state.currentPreviewKind = "image";
  state.activeSample = null;
  const video = $("#nx-video"), img = $("#nx-preview-img"), poster = $("#nx-poster");
  if (video) { video.pause(); video.hidden = true; }
  if (poster) poster.hidden = true;
  if (img) { img.src = url; img.hidden = false; }
  const badge = $("#nx-res-badge");
  if (badge) { badge.className = "badge"; badge.textContent = badgeText || (fr() ? "IMAGE" : "IMAGE"); }
  const title = $("#nx-preview-title");
  if (title && titleText) title.textContent = titleText;
  setTransportEnabled(false);
}

function loadPreviewVideo(url, badgeText = "", titleText = "", { isAi = false, isFinal = false } = {}) {
  const video = $("#nx-video"), img = $("#nx-preview-img"), poster = $("#nx-poster");
  if (!video || !url) return;
  state.currentPreviewKind = "video";
  state.activeSample = null;
  if (img) img.hidden = true;
  if (poster) poster.hidden = true;
  video.hidden = false;
  try { video.pause(); } catch {}
  if ($("#nx-play-bar")) $("#nx-play-bar").style.width = "0%";
  const scrub0 = $("#nx-scrub");
  if (scrub0) scrub0.setAttribute("aria-valuenow", "0");
  if ($("#nx-play-time")) $("#nx-play-time").textContent = "00:00 / --:--";
  updatePlayIcon(false);
  const srcUrl = (url.startsWith("/api/vyrola/") && !url.includes("?t=") && !url.includes("&t="))
    ? `${url}${url.includes("?") ? "&" : "?"}t=${Date.now()}`
    : url;
  video.src = srcUrl;
  try { video.load(); } catch {}
  const badge = $("#nx-res-badge");
  if (badge) {
    badge.className = `badge${isFinal ? " is-final" : isAi ? " is-ai" : ""}`;
    badge.textContent = badgeText || (isFinal ? "FINAL" : isAi ? "VIDÉO IA" : "CAMÉRA · PAS IA");
  }
  const title = $("#nx-preview-title");
  if (title && titleText) title.textContent = titleText;
  setTransportEnabled(true);
  video.onloadedmetadata = () => {
    const dur = Number(video.duration || 0);
    if (isFinal && dur > 0) {
      state.finalDuration = dur;
      const finCap = document.querySelector('#nx-scene-switcher [data-sw-scene="final"] .nx-thumb-cap');
      if (finCap) finCap.textContent = `Final · ${fmtExactDur(dur)}`;
    }
    if (badge && video.videoWidth) {
      const durSuffix = dur > 0 ? ` · ${fmtExactDur(dur)}` : "";
      badge.textContent = `${video.videoWidth}×${video.videoHeight} · ${badgeText || (isFinal ? "FINAL" : isAi ? "VIDÉO IA" : "CAMÉRA")}${durSuffix}`;
    }
    if ($("#nx-play-time")) $("#nx-play-time").textContent = `00:00 / ${fmtClock(dur)}`;
  };
  video.ontimeupdate = () => {
    const pct = video.duration ? (video.currentTime / video.duration) * 100 : 0;
    if ($("#nx-play-bar")) $("#nx-play-bar").style.width = `${pct}%`;
    const scrub = $("#nx-scrub");
    if (scrub) scrub.setAttribute("aria-valuenow", String(Math.round(pct)));
    if ($("#nx-play-time")) $("#nx-play-time").textContent = `${fmtClock(video.currentTime)} / ${fmtClock(video.duration)}`;
  };
  video.onplay = () => updatePlayIcon(true);
  video.onpause = () => updatePlayIcon(false);
  video.onended = () => updatePlayIcon(false);
}

function refreshSceneSwitcher(activeKey = "") {
  const box = $("#nx-scene-switcher");
  if (!box) return;
  const labelEl = $("#nx-strip-label");
  const tagEl = $("#nx-strip-tag");
  const scenes = state.scenario?.scenes || [];

  // Before any storyboard or export exists: show clearly labeled timeless inspiration examples (never fake scenes!)
  if (!scenes.length && !state.lastExport) {
    if (labelEl) labelEl.textContent = fr() ? "Exemples d'inspiration" : "Inspiration examples";
    if (tagEl) tagEl.textContent = fr() ? "Non générés" : "Not generated";
    const curSample = activeKey.startsWith("insp-") ? activeKey.slice(5) : (state.currentPreviewKind === "empty" ? (state.activeSample || "cinema") : "");
    const tiles = INSPIRATIONS.map(item => {
      const lbl = fr() ? item.labelFr : item.labelEn;
      const isAct = curSample === item.id;
      return `<button type="button" class="nx-thumb-tile${isAct ? " active" : ""}" data-sw-insp="${esc(item.id)}" aria-pressed="${isAct}" title="${esc(fr() ? `Exemple d'inspiration : ${lbl} (non généré)` : `Inspiration example: ${lbl} (not generated)`)}">
        <img src="${esc(item.thumb)}" alt="${esc(lbl)}" loading="lazy">
        <span class="nx-thumb-cap">${esc(lbl)}</span>
      </button>`;
    });
    tiles.push(`<button type="button" class="nx-thumb-tile is-add" data-sw-add="import" title="${esc(fr() ? "Importer vos propres images" : "Import your own images")}">
      <svg class="nx-ico nx-ico-sm" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>
      <span>${esc(fr() ? "Importer" : "Import")}</span>
    </button>`);
    box.innerHTML = tiles.join("");
    box.querySelectorAll("[data-sw-insp]").forEach(btn => {
      btn.onclick = () => {
        const found = INSPIRATIONS.find(x => x.id === btn.dataset.swInsp);
        if (!found) return;
        showWelcomePoster(found);
        refreshSceneSwitcher(`insp-${found.id}`);
      };
    });
    box.querySelector('[data-sw-add="import"]')?.addEventListener("click", () => $("#nx-image-input")?.click());
    updatePreviewSpec();
    return;
  }

  // Real storyboard / project scenes
  if (labelEl) labelEl.textContent = fr() ? "Scènes du storyboard" : "Storyboard scenes";
  if (tagEl) tagEl.textContent = fr()
    ? `${scenes.length} scène${scenes.length > 1 ? "s" : ""}`
    : `${scenes.length} scene${scenes.length > 1 ? "s" : ""}`;
  const tiles = [];
  for (const s of scenes) {
    const k = String(s.index);
    const out = state.sceneOutputs[k];
    const imgRec = imageRecordFor(s);
    const durVal = Number(s.duration || Math.max(0.5, (s.end_second || 0) - (s.start_second || 0)) || 4);
    const thumbUrl = imgRec ? `/api/vyrola/images/file/${encodeURIComponent(imgRec.thumbnail || imgRec.file)}` : "";
    const cls = `nx-thumb-tile${activeKey === k ? " active" : ""}${out ? " is-done" : ""}`;
    const body = thumbUrl
      ? `<img src="${esc(thumbUrl)}" alt="S${s.index + 1}" loading="lazy">`
      : `<span class="nx-thumb-ph">S${s.index + 1}</span>`;
    tiles.push(`<button type="button" class="${cls}" data-sw-scene="${esc(k)}" title="${esc(s.title || `Scène ${s.index + 1}`)}">${body}<span class="nx-thumb-cap">S${s.index + 1} · ${esc(fmtExactDur(durVal))}${out ? (out.isAi ? " · IA" : " · ▶") : ""}</span></button>`);
  }
  if (state.lastExport) {
    const finLabel = state.finalDuration > 0 ? `Final · ${fmtExactDur(state.finalDuration)}` : "Final";
    tiles.push(`<button type="button" class="nx-thumb-tile is-done${activeKey === "final" ? " active" : ""}" data-sw-scene="final" title="${esc(fr() ? "Lire le montage final" : "Play final montage")}"><span class="nx-thumb-ph" style="color:#00E5A0">▶</span><span class="nx-thumb-cap">${esc(finLabel)}</span></button>`);
  }
  tiles.push(`<button type="button" class="nx-thumb-tile is-add" data-sw-add="scene" title="${esc(fr() ? "Ajouter une scène au storyboard" : "Add a scene to storyboard")}">
    <svg class="nx-ico nx-ico-sm" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>
    <span>${esc(fr() ? "Ajouter" : "Add")}</span>
  </button>`);
  box.innerHTML = tiles.join("");
  box.querySelectorAll("[data-sw-scene]").forEach(btn => {
    btn.onclick = () => {
      const k = btn.dataset.swScene;
      if (k === "final" && state.lastExport) {
        state.activePreviewKey = "final";
        loadPreviewVideo(`/api/vyrola/exports/${encodeURIComponent(state.lastExport)}`, "FINAL", fr() ? "Montage final" : "Final montage", { isFinal: true });
        refreshSceneSwitcher("final");
        return;
      }
      const out = state.sceneOutputs[k];
      const sc = (state.scenario?.scenes || []).find(x => String(x.index) === k);
      if (out) {
        state.activePreviewKey = k;
        loadPreviewVideo(out.url, out.isAi ? "VIDÉO IA" : "CAMÉRA · PAS IA", sc?.title || `${fr() ? "Scène" : "Scene"} ${Number(k) + 1}`, { isAi: out.isAi });
        refreshSceneSwitcher(k);
      } else if (sc) {
        const imgRec = imageRecordFor(sc);
        if (imgRec) {
          loadPreviewImage(`/api/vyrola/images/file/${encodeURIComponent(imgRec.file)}`, fr() ? "IMAGE SCÈNE" : "SCENE IMAGE", sc.title || `Scène ${Number(k) + 1}`);
          refreshSceneSwitcher(k);
        } else {
          if (state.step === 1) showStep(2);
          const cards = document.querySelectorAll("#nx-scenes .nx-scene");
          cards[Number(k)]?.scrollIntoView({ behavior: "smooth", block: "center" });
          refreshSceneSwitcher(k);
        }
      }
    };
  });
  box.querySelector('[data-sw-add="scene"]')?.addEventListener("click", () => {
    if (state.rendering) {
      notify(fr() ? "Rendu en cours : impossible d'ajouter une scène maintenant." : "Rendering in progress: cannot add a scene right now.");
      return;
    }
    if (state.step !== 2) showStep(2);
    $("#nx-add-scene-btn")?.click();
  });
  updateRenderLockUi();
  updatePreviewSpec();
}

// ------------------------------------------------------------------ form controls (step 1)
function selectCategory(typeKey, { adapt = false, button = null } = {}) {
  state.type = normType(typeKey);
  document.querySelectorAll(".nx-cat-pill").forEach(pill => {
    const match = button ? pill === button : normType(pill.dataset.type) === state.type;
    pill.classList.toggle("selected", match);
  });
  if (adapt && button) {
    if (button.dataset.format) selectFormat(button.dataset.format);
    if (button.dataset.duration) selectDuration(button.dataset.duration);
    if (button.dataset.style) selectStyle(button.dataset.style);
  }
  markDirty();
}

function selectDuration(val) {
  const isCustom = val === "custom" || !["5", "10", "15", "30", "60"].includes(String(val));
  document.querySelectorAll("[data-duration-val]").forEach(btn => {
    btn.classList.toggle("active", isCustom ? btn.dataset.durationVal === "custom" : btn.dataset.durationVal === String(val));
  });
  const wrap = $("#nx-duration-custom-wrap");
  if (wrap) wrap.hidden = !isCustom;
  if (isCustom) {
    const inp = $("#nx-duration-custom");
    if (inp && val !== "custom") inp.value = String(Math.max(5, Math.min(3600, Number(val) || 45)));
    if ($("#nx-duration") && inp) $("#nx-duration").value = inp.value;
  } else if ($("#nx-duration")) {
    $("#nx-duration").value = String(val);
  }
  updatePreviewSpec();
  markDirty();
}

function selectFormat(fmt, { syncPreview = true } = {}) {
  const valid = ["9:16", "16:9", "1:1", "4:5"].includes(fmt) ? fmt : "9:16";
  if ($("#nx-format")) $("#nx-format").value = valid;
  document.querySelectorAll("[data-format-val]").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.formatVal === valid);
  });
  if (syncPreview) setPreviewAspect(valid, { syncFormat: false });
  updateResolutionHint();
  updatePreviewSpec();
  markDirty();
}

function renderStyleMenu() {
  const menu = $("#nx-style-menu");
  if (!menu) return;
  menu.innerHTML = STYLES.map(s => {
    const swatch = s.thumb
      ? `<span class="nx-style-swatch"><img src="${s.thumb}" alt=""></span>`
      : `<span class="nx-style-swatch" style="background:${s.grad}"></span>`;
    return `<button type="button" class="nx-style-opt ${s.id === state.style ? "active" : ""}" role="option" data-style-id="${s.id}">
      ${swatch}
      <span class="nx-style-meta"><b>${esc(fr() ? s.fr : s.en)}</b><small>${esc(fr() ? s.descFr : s.descEn)}</small></span>
    </button>`;
  }).join("");
  menu.querySelectorAll("[data-style-id]").forEach(btn => {
    btn.onclick = () => {
      selectStyle(btn.dataset.styleId);
      menu.hidden = true;
      $("#nx-style-trigger")?.setAttribute("aria-expanded", "false");
    };
  });
}

function updateStyleTrigger() {
  const s = currentStyleObj();
  const sw = $("#nx-style-swatch");
  if (sw) {
    sw.style.background = s.grad;
    sw.innerHTML = s.thumb ? `<img src="${s.thumb}" alt="">` : "";
  }
  if ($("#nx-style-name")) $("#nx-style-name").textContent = fr() ? s.fr : s.en;
  if ($("#nx-style-desc")) $("#nx-style-desc").textContent = fr() ? s.descFr : s.descEn;
  const cw = $("#nx-style-custom-wrap");
  if (cw) cw.hidden = s.id !== "custom";
}

function selectStyle(styleId) {
  state.style = STYLES.some(s => s.id === styleId) ? styleId : "cinematic";
  if ($("#nx-style")) $("#nx-style").value = state.style;
  updateStyleTrigger();
  document.querySelectorAll(".nx-style-opt").forEach(o => o.classList.toggle("active", o.dataset.styleId === state.style));
  markDirty();
}

function updateModeHint() {
  const mode = $("#nx-mode")?.value || "auto";
  const el = $("#nx-mode-hint");
  if (el) el.textContent = (MODE_HINTS[mode] || MODE_HINTS.auto)[lang()];
}

function selectMode(modeVal) {
  const valid = ["auto", "express", "turbo", "premium", "cinema"].includes(modeVal) ? modeVal : "auto";
  if ($("#nx-mode")) $("#nx-mode").value = valid;
  document.querySelectorAll("#nx-mode-group [data-mode]").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.mode === valid);
  });
  if (valid === "turbo" && $("#nx-quality")) $("#nx-quality").value = "fast";
  else if (valid === "premium" && $("#nx-quality")) $("#nx-quality").value = "balanced";
  else if (valid === "cinema" && $("#nx-quality")) $("#nx-quality").value = "ultra";
  updateModeHint();
  updateResolutionHint();
  updateSystemPill();
  updatePreviewSpec();
  markDirty();
}

function selectResolution(resVal) {
  const valid = ["480p", "720p", "1080p", "4k"].includes(resVal) ? resVal : "1080p";
  if ($("#nx-resolution")) $("#nx-resolution").value = valid;
  document.querySelectorAll("[data-res-val]").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.resVal === valid);
  });
  const expQ = $("#nx-export-quality");
  if (expQ) expQ.value = valid === "1080p" ? "full_hd" : valid;
  updateResolutionHint();
  updatePreviewSpec();
  markDirty();
}

function updateResolutionHint() {
  const el = $("#nx-res-hint");
  if (!el) return;
  const { width, height, format, resolution } = currentDimensions();
  const mode = $("#nx-mode")?.value || "auto";
  const eng = $("#nx-engine")?.value || "auto";
  const hasAi = (state.enginesSnapshot?.engines || []).some(e =>
    e.name !== "ffmpeg_motion" && ["installed_tested", "installed_untested"].includes(e.status)
  );
  const usingAi = (eng !== "ffmpeg_motion" && eng !== "auto") || (eng === "auto" && mode !== "express" && hasAi);
  const scaled = resolution === "1080p" || resolution === "4k";
  if (usingAi) {
    const nativeNote = mode === "turbo" ? "640×352 / 352×640" : "1280×704 / 704×1280";
    el.innerHTML = fr()
      ? `Génération native IA typique : <strong>${nativeNote}</strong> (${format}) · Export final : <strong>${width}×${height}</strong>${scaled ? " (redimensionné)" : ""}.`
      : `Typical native AI generation: <strong>${nativeNote}</strong> (${format}) · Final export: <strong>${width}×${height}</strong>${scaled ? " (resized)" : ""}.`;
  } else {
    el.innerHTML = fr()
      ? `Animation caméra FFmpeg : rendu direct <strong>${width}×${height}</strong> (natif sur vos images/cartes, pas de vidéo IA).`
      : `FFmpeg camera animation: rendered directly at <strong>${width}×${height}</strong> (native on images/cards, not AI video).`;
  }
}

// ------------------------------------------------------------------ honest system status (§7 — no technical names in topbar!)
function isEngineReady(e) {
  return Boolean(e && ["installed_tested", "installed_untested"].includes(e.status));
}

function evaluateReadiness() {
  if (state.rendering) return { kind: "busy", labelFr: "Génération en cours", labelEn: "Generating…" };
  if (state.busy) return { kind: "busy", labelFr: "Préparation en cours", labelEn: "Preparing…" };
  const snap = state.enginesSnapshot;
  if (!snap) return { kind: "checking", labelFr: "Vérification…", labelEn: "Checking…" };
  const engines = snap.engines || [];
  const byName = Object.fromEntries(engines.map(e => [e.name, e]));
  const ffmpegOk = isEngineReady(byName.ffmpeg_motion);
  if (!ffmpegOk) {
    return { kind: "action", labelFr: "Action nécessaire", labelEn: "Action required", reasonFr: "FFmpeg est requis pour le montage et l'export." };
  }
  const chosenEng = $("#nx-engine")?.value || "auto";
  const mode = $("#nx-mode")?.value || "auto";
  if (chosenEng !== "auto" && chosenEng !== "ffmpeg_motion" && !isEngineReady(byName[chosenEng])) {
    return { kind: "action", labelFr: "Action nécessaire", labelEn: "Action required", reasonFr: "Le moteur IA sélectionné dans les options avancées n'est pas installé." };
  }
  const anyAi = engines.some(e => e.name !== "ffmpeg_motion" && isEngineReady(e));
  if (["turbo", "premium", "cinema"].includes(mode) && !anyAi && chosenEng !== "ffmpeg_motion") {
    return { kind: "action", labelFr: "Action nécessaire", labelEn: "Action required", reasonFr: "Ce mode nécessite un moteur vidéo IA local installé (ouvrez l'assistant ou choisissez Express / Automatique)." };
  }
  return { kind: "ready", labelFr: "Système prêt", labelEn: "System ready" };
}

function updateSystemPill() {
  const pill = $("#nx-engine-pill");
  const label = $("#nx-engine-state");
  const sideLabel = $("#nx-side-sys-label");
  const sideDot = $("#nx-side-sys-dot");
  const st = evaluateReadiness();
  const txt = fr() ? st.labelFr : st.labelEn;
  if (label) label.textContent = txt;
  if (pill) {
    pill.classList.remove("is-ready", "is-busy", "is-action", "missing");
    if (st.kind === "ready") pill.classList.add("is-ready");
    else if (st.kind === "busy") pill.classList.add("is-busy");
    else if (st.kind === "action") { pill.classList.add("is-action", "missing"); }
    if (st.reasonFr) pill.title = st.reasonFr;
  }
  if (sideLabel) {
    sideLabel.textContent = st.kind === "ready" ? `✓ ${txt}` : txt;
    sideLabel.classList.toggle("is-ok", st.kind === "ready");
    sideLabel.classList.toggle("is-warn", st.kind === "action" || st.kind === "busy");
  }
  if (sideDot) {
    sideDot.classList.toggle("is-ok", st.kind === "ready");
    sideDot.classList.toggle("is-warn", st.kind === "action" || st.kind === "busy");
  }
}

async function refreshEngines() {
  try {
    state.enginesSnapshot = await api("/api/vyrola/engines").then(r => r.json());
  } catch {
    state.enginesSnapshot = { engines: [] };
  }
  updateSystemPill();
  updateResolutionHint();
}

// ------------------------------------------------------------------ media & text import (§9)
async function refreshImageLibrary() {
  try {
    const data = await api("/api/vyrola/images").then(r => r.json());
    state.images = data.images || [];
  } catch {}
  renderMediaBar();
}

function renderMediaBar() {
  const chips = $("#nx-media-chips");
  if (!chips) return;
  const parts = [];
  if (state.song) {
    parts.push(`<span class="nx-media-chip">Audio : ${esc(state.songLabel || state.song)}</span>`);
  }
  for (const v of state.uploadedVideos) {
    parts.push(`<span class="nx-media-chip">Vidéo : ${esc(v.name)}</span>`);
  }
  for (const img of state.images.slice(0, 6)) {
    const thumb = img.thumbnail || img.file;
    parts.push(`<span class="nx-media-chip"><img src="/api/vyrola/images/file/${encodeURIComponent(thumb)}" alt="">${esc(img.file)}</span>`);
  }
  if (state.images.length > 6) {
    parts.push(`<span class="nx-media-chip">+${state.images.length - 6}</span>`);
  }
  chips.innerHTML = parts.join("");
}

async function importImages(fileList) {
  const files = [...(fileList || [])];
  if (!files.length) return;
  const form = new FormData();
  for (const f of files) form.append("files", f);
  try {
    status(fr() ? "Importation des images…" : "Importing images…");
    const res = await api("/api/vyrola/images", { method: "POST", body: form }).then(r => r.json());
    await refreshImageLibrary();
    const first = (res.added || [])[0];
    if (first && state.currentPreviewKind === "empty") {
      loadPreviewImage(`/api/vyrola/images/file/${encodeURIComponent(first.file)}`, fr() ? "IMAGE IMPORTÉE" : "IMPORTED IMAGE", first.file);
    }
    notify(fr() ? `${(res.added || []).length} image(s) importée(s) (originaux conservés).` : `${(res.added || []).length} image(s) imported.`);
    status("");
    if (state.step === 2) renderScenes();
    markDirty();
  } catch (err) {
    notify(String(err?.message || err));
  }
}

async function importVideo(file) {
  if (!file) return;
  try {
    status(fr() ? "Importation de la vidéo…" : "Importing video…");
    const filename = await upload(file, "video");
    const objUrl = URL.createObjectURL(file);
    state.uploadedVideos.push({ name: file.name, file: filename, url: objUrl });
    loadPreviewVideo(objUrl, fr() ? "VIDÉO IMPORTÉE" : "IMPORTED VIDEO", file.name);
    renderMediaBar();
    notify(fr() ? `Vidéo importée : ${file.name}` : `Imported video: ${file.name}`);
    status("");
    markDirty();
  } catch (err) {
    notify(String(err?.message || err));
  }
}

async function importAudio(file) {
  if (!file) return;
  try {
    status(fr() ? "Importation de la musique…" : "Importing audio…");
    const filename = await upload(file, "song");
    state.song = filename;
    state.songLabel = file.name;
    if ($("#nx-music")) $("#nx-music").value = "auto";
    renderMediaBar();
    saveProject(false);
    notify(fr() ? `Audio importé : ${file.name}` : `Imported audio: ${file.name}`);
    status("");
  } catch (err) {
    notify(String(err?.message || err));
  }
}

function importTextFile(file) {
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    const area = $("#nx-prompt-text");
    if (!area) return;
    area.value = String(reader.result || "").slice(0, 4000);
    area.dispatchEvent(new Event("input"));
    notify(fr() ? `Texte importé : ${file.name}` : `Imported text: ${file.name}`);
  };
  reader.readAsText(file, "utf-8");
}

// ------------------------------------------------------------------ MAGIC PROMPT (§9 — preserves brand names!)
async function runMagicPrompt() {
  const area = $("#nx-prompt-text");
  const raw = (area?.value || "").trim();
  if (!raw) {
    notify(fr() ? "Saisissez d'abord une idée à améliorer." : "Enter an idea first to enhance.");
    return;
  }
  const btn = $("#nx-magic-prompt-btn");
  try {
    if (btn) btn.disabled = true;
    status(fr() ? "Amélioration MAGIC PROMPT en cours…" : "Enhancing with MAGIC PROMPT…");
    const userTerms = ($("#nx-brand-terms")?.value || "").split(",").map(s => s.trim()).filter(Boolean);
    const rawQuotes = [...raw.matchAll(/[«"]([^»"]{2,80})[»"]/g)].map(m => m[1].trim());
    const rawCaps = [...raw.matchAll(/\b[A-Z][A-Z0-9-]{2,}\b/g)].map(m => m[0]);
    const protectedTerms = [...new Set([...userTerms, ...rawQuotes, ...rawCaps])];
    const st = currentStyleObj();
    const eng = $("#nx-engine")?.value || "fastmetal";
    const res = await api("/api/vyrola/prompts/optimize", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        description: raw,
        engine: eng === "auto" ? "fastmetal" : eng,
        style: st.opt,
        mood: st.en.toLowerCase(),
        decor: (TYPE_PRESETS[state.type] || TYPE_PRESETS.tiktok).direction,
        use_ollama: true,
      }),
    }).then(r => r.json());
    let nextPrompt = (res.prompt || "").trim();
    if (!nextPrompt) throw new Error("Réponse vide.");

    // Guard brand accuracy against terms extracted from the ORIGINAL raw text
    if (protectedTerms.length) {
      const check = await api("/api/vyrola/brand-text/check", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: nextPrompt, terms: protectedTerms }),
      }).then(r => r.json()).catch(() => null);
      if (check && check.corrected) nextPrompt = check.corrected;
      const dropped = protectedTerms.filter(t => raw.includes(t) && !nextPrompt.includes(t));
      if (dropped.length) nextPrompt = `${nextPrompt} — ${dropped.join(" · ")}`;
    }

    area.value = nextPrompt.slice(0, 4000);
    area.dispatchEvent(new Event("input"));
    status("");
    notify(fr()
      ? `Prompt amélioré (${res.generator || "local"}) — vos marques ont été préservées.`
      : `Prompt enhanced (${res.generator || "local"}) — brand names preserved.`);
  } catch (err) {
    status("");
    notify(String(err?.message || err));
  } finally {
    if (btn) btn.disabled = false;
  }
}

// ------------------------------------------------------------------ projects & persistence
async function refreshProjects() {
  const wrap = $("#nx-recent-wrap");
  const box = $("#nx-projects");
  if (!box) return;
  try {
    const data = await api("/api/vyrola/projects").then(r => r.json());
    const items = (data.projects || []).slice(0, 3);
    if (wrap) wrap.hidden = items.length === 0;
    box.innerHTML = items.map(p => `<button type="button" class="nx-recent-item" data-project="${esc(p.id)}">
      <span class="meta"><b>${esc(p.title || p.id)}</b><small>${esc(p.step || "")}${p.settings?.format ? ` · ${esc(p.settings.format)}` : ""}</small></span>
      <svg class="nx-ico nx-ico-xs" style="color:var(--nx-muted)" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg>
    </button>`).join("");
    box.querySelectorAll("[data-project]").forEach(btn => {
      btn.onclick = () => resumeProject(btn.dataset.project);
    });
  } catch {}
}

function saveProject(pushHistory = true) {
  if (!state.projectId) setProjectId(newProjectId());
  const stepNames = { 1: "configuration", 2: "storyboard", 3: "validation", 4: "video" };
  setSaveState("saving");
  return api("/api/vyrola/projects", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      id: state.projectId,
      title: state.projectTitle || state.scenario?.title || "Nouveau projet",
      mode: "magic",
      step: stepNames[state.step] || "configuration",
      scenario_id: state.scenarioId,
      scenario: state.scenario,
      song: state.song,
      push_history: pushHistory,
      settings: {
        type: state.type,
        style: state.style,
        style_custom: ($("#nx-style-custom")?.value || "").trim(),
        description: ($("#nx-prompt-text")?.value || "").trim(),
        mode: $("#nx-mode")?.value || "auto",
        duration: String(currentDuration()),
        format: $("#nx-format")?.value || "9:16",
        engine: $("#nx-engine")?.value || "auto",
        quality: $("#nx-quality")?.value || "balanced",
        resolution: $("#nx-resolution")?.value || "720p",
        narration: $("#nx-narration")?.value || "none",
        music: $("#nx-music")?.value || "auto",
        subtitles: $("#nx-subtitles")?.value || "on",
        brand_terms: ($("#nx-brand-terms")?.value || "").trim(),
        fps: $("#nx-fps")?.value || "24",
        seed: $("#nx-seed")?.value || "0",
        steps: $("#nx-steps")?.value || "0",
        last_export: state.lastExport,
        scene_outputs: state.sceneOutputs,
        active_preview_key: state.activePreviewKey || "",
        content_lang: state.contentLang || $("#nx-content-lang")?.value || lang(),
        publish_title: ($("#nx-publish-title")?.value || "").trim(),
        publish_desc: ($("#nx-publish-desc")?.value || "").trim(),
        publish_tags: ($("#nx-publish-tags")?.value || "").trim(),
      },
    }),
  })
    .then(() => { setSaveState("saved"); refreshProjects(); })
    .catch(() => setSaveState("error"));
}

async function resumeProject(projectId) {
  if (!projectId) return;
  try {
    const data = await api(`/api/vyrola/projects/${encodeURIComponent(projectId)}/resume`).then(r => r.json());
    const project = data.project || {};
    setProjectId(project.id || projectId);
    setProjectTitle(project.title || projectId);
    state.scenarioId = project.scenario_id || "";
    state.scenario = project.scenario || null;
    state.song = project.song || "";
    state.songLabel = project.song || "";
    state.sceneOutputs = {};
    const s = project.settings || {};
    if (s.type) selectCategory(normType(s.type));
    if (s.style) selectStyle(s.style);
    if (s.style_custom && $("#nx-style-custom")) $("#nx-style-custom").value = s.style_custom;
    if (s.duration) selectDuration(s.duration);
    if (s.format) selectFormat(s.format);
    if (s.mode) selectMode(s.mode);
    if (s.resolution) selectResolution(s.resolution);
    if (s.engine && $("#nx-engine")) $("#nx-engine").value = s.engine;
    if (s.quality && $("#nx-quality")) $("#nx-quality").value = s.quality;
    if (s.narration && $("#nx-narration")) $("#nx-narration").value = s.narration;
    if (s.music && $("#nx-music")) $("#nx-music").value = s.music;
    if (s.subtitles && $("#nx-subtitles")) $("#nx-subtitles").value = s.subtitles;
    if (s.brand_terms && $("#nx-brand-terms")) $("#nx-brand-terms").value = s.brand_terms;
    if (s.fps && $("#nx-fps")) $("#nx-fps").value = s.fps;
    if (s.seed && $("#nx-seed")) $("#nx-seed").value = s.seed;
    if (s.steps && $("#nx-steps")) $("#nx-steps").value = s.steps;
    if ($("#nx-prompt-text")) {
      $("#nx-prompt-text").value = s.description || "";
      $("#nx-prompt-count").textContent = `${(s.description || "").length} / 4000`;
    }
    state.sceneOutputs = (s.scene_outputs && typeof s.scene_outputs === "object") ? { ...s.scene_outputs } : {};
    if (s.content_lang) {
      state.contentLang = s.content_lang;
      if ($("#nx-content-lang")) $("#nx-content-lang").value = s.content_lang;
      if ($("#nx-content-lang-pref")) $("#nx-content-lang-pref").value = s.content_lang;
    }
    if ($("#nx-publish-title")) $("#nx-publish-title").value = s.publish_title || "";
    if ($("#nx-publish-desc")) $("#nx-publish-desc").value = s.publish_desc || "";
    if ($("#nx-publish-tags")) $("#nx-publish-tags").value = s.publish_tags || "";
    // Also hydrate done scene outputs from the persisted render queue so previews never vanish.
    try {
      const q = await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}`).then(r => r.json());
      for (const job of q.jobs || []) {
        if (job.state === "done" && job.output) {
          const k = String(job.scene_index);
          if (!state.sceneOutputs[k]) {
            state.sceneOutputs[k] = {
              url: `/api/vyrola/renders/${encodeURIComponent(basename(job.output))}`,
              isAi: Boolean(job.is_ai_video),
              resolution: job.resolution || "",
            };
          }
        }
      }
    } catch {}
    await refreshImageLibrary();
    renderMediaBar();
    state.lastExport = s.last_export || "";
    state.activePreviewKey = s.active_preview_key || "";
    const restoredKeys = Object.keys(state.sceneOutputs).sort((a, b) => Number(a) - Number(b));
    if (state.lastExport && (!state.activePreviewKey || state.activePreviewKey === "final")) {
      state.activePreviewKey = "final";
      loadPreviewVideo(`/api/vyrola/exports/${encodeURIComponent(state.lastExport)}`, "FINAL", project.title || state.lastExport, { isFinal: true });
    } else if (state.activePreviewKey && state.sceneOutputs[state.activePreviewKey]) {
      const out = state.sceneOutputs[state.activePreviewKey];
      loadPreviewVideo(out.url, out.isAi ? "VIDÉO IA" : "CAMÉRA · PAS IA", `${fr() ? "Scène" : "Scene"} ${Number(state.activePreviewKey) + 1}`, { isAi: out.isAi });
    } else if (restoredKeys.length) {
      const lastK = restoredKeys[restoredKeys.length - 1];
      const out = state.sceneOutputs[lastK];
      state.activePreviewKey = lastK;
      loadPreviewVideo(out.url, out.isAi ? "VIDÉO IA" : "CAMÉRA · PAS IA", `${fr() ? "Scène" : "Scene"} ${Number(lastK) + 1}`, { isAi: out.isAi });
    } else if (state.scenario?.scenes?.length) {
      const firstImg = imageRecordFor(state.scenario.scenes[0]);
      if (firstImg) {
        loadPreviewImage(`/api/vyrola/images/file/${encodeURIComponent(firstImg.file)}`, fr() ? "SCÈNE 1" : "SCENE 1", state.scenario.scenes[0].title || "Scène 1");
      } else {
        resetPreview();
      }
    } else {
      resetPreview();
    }
    if (project.updated_at) {
      const d = new Date(project.updated_at);
      state.savedAt = Number.isNaN(d.getTime()) ? "" : `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
    } else {
      state.savedAt = "";
    }
    setSaveState("saved", { refreshTime: false });
    const stepMap = { configuration: 1, storyboard: 2, validation: 3, video: 4 };
    const stepNum = stepMap[data.step] || 1;
    showHome();
    showStep(state.scenario ? stepNum : 1);
    refreshSceneSwitcher(state.activePreviewKey || (state.lastExport ? "final" : ""));
    notify(fr() ? `Projet repris : ${project.title || projectId}` : `Resumed project: ${project.title || projectId}`);
  } catch (err) {
    notify(String(err?.message || err));
  }
}

function startFreshProject({ confirmIfDirty = true } = {}) {
  if (confirmIfDirty && (state.scenario || ($("#nx-prompt-text")?.value || "").trim())) {
    if (!confirm(fr() ? "Commencer un nouveau projet ? Les modifications non enregistrées seront remplacées." : "Start a new project? Unsaved edits will be cleared.")) return;
  }
  setProjectId(newProjectId());
  setProjectTitle(fr() ? "Nouveau projet" : "New project");
  state.scenario = null; state.scenarioId = ""; state.song = ""; state.songLabel = "";
  state.uploadedVideos = []; state.sceneOutputs = {}; state.lastExport = ""; state.activePreviewKey = "";
  state.narrationFile = ""; state.subtitlesUrl = ""; state.hybridPlan = null; state.demoMeta = null;
  if ($("#nx-prompt-text")) { $("#nx-prompt-text").value = ""; $("#nx-prompt-count").textContent = "0 / 4000"; }
  $("#nx-prompt-box")?.classList.remove("is-expanded");
  $("#nx-prompt-expand")?.setAttribute("aria-expanded", "false");
  if ($("#nx-brand-terms")) $("#nx-brand-terms").value = "";
  if ($("#nx-publish-title")) $("#nx-publish-title").value = "";
  if ($("#nx-publish-desc")) $("#nx-publish-desc").value = "";
  if ($("#nx-publish-tags")) $("#nx-publish-tags").value = "";
  if ($("#nx-export-results")) $("#nx-export-results").innerHTML = "";
  if ($("#nx-download-mp4")) $("#nx-download-mp4").hidden = true;
  renderMediaBar();
  resetPreview();
  refreshSceneSwitcher();
  refreshLivePills("");
  setSaveState("new");
  showHome();
  showStep(1);
}

async function deleteProject(projectId) {
  try {
    await api(`/api/vyrola/projects/${encodeURIComponent(projectId)}`, { method: "DELETE" });
    if (state.projectId === projectId) startFreshProject({ confirmIfDirty: false });
    await refreshProjects();
    notify(fr() ? "Projet supprimé." : "Project deleted.");
  } catch (err) {
    notify(String(err?.message || err));
  }
}

// ------------------------------------------------------------------ Step 1 -> Step 2 (create storyboard)
async function createStoryboard() {
  if (state.busy || state.rendering) return;
  const btn = $("#nx-create");
  try {
    state.busy = true;
    state.lastExport = "";
    state.sceneOutputs = {};
    state.hybridPlan = null;
    btn?.classList.add("busy");
    updateSystemPill();
    status(fr() ? "Analyse de votre demande et création du storyboard…" : "Building your storyboard…");

    const preset = TYPE_PRESETS[state.type] || TYPE_PRESETS.tiktok;
    const duration = currentDuration();
    const typed = ($("#nx-prompt-text")?.value || "").trim();
    const description = typed || (fr()
      ? `Une vidéo ${preset.fr.toLowerCase()} de ${duration} secondes, ambiance ${currentStyleObj().fr.toLowerCase()}.`
      : `A ${duration}-second ${preset.en.toLowerCase()} video, ${currentStyleObj().en.toLowerCase()} look.`);
    const direction = styleDirectionText();
    const useMusic = Boolean(state.song) && ($("#nx-music")?.value !== "none") && preset.music;

    if (state.projectTitle === "Nouveau projet" || state.projectTitle === "New project") {
      const autoTitle = typed ? typed.split(/[.!?\n]/)[0].trim().slice(0, 48) : `${preset[lang()]} · ${duration}s`;
      setProjectTitle(autoTitle || preset[lang()]);
    }

    let result;
    if (useMusic) {
      const analysis = await api("/api/vyrola/analyze", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ song: state.song, beats_per_bar: 4 }),
      }).then(r => r.json());
      result = await api("/api/vyrola/scenario", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          analysis_id: analysis.id, title: state.projectTitle,
          style_direction: `${direction}; ${description}`, decor: direction,
          use_ollama: true, target_scene_seconds: Math.max(4, Math.min(10, Math.round(duration / 5))),
        }),
      }).then(r => r.json());
    } else {
      // Short videos (<= 6 s) default to 1 continuous shot for single-pass speed & unbroken visual continuity
      // (users can still click "+ Ajouter" on step 2 to add cuts).
      const targetScenes = duration <= 6 ? 1 : Math.max(2, Math.min(12, Math.round(duration / 5) || 2));
      const exactSceneSec = Math.max(1.5, Math.min(10, Number((duration / targetScenes).toFixed(2))));
      const sbWrap = $("#nx-sb-progress");
      const sbLbl = $("#nx-sb-stage-label");
      const sbMeta = $("#nx-sb-stage-meta");
      const sbFill = $("#nx-sb-fill");
      const sbStages = $("#nx-sb-stages");
      const renderSbJob = job => {
        if (!sbWrap || !job) return;
        sbWrap.hidden = false;
        const pct = Math.max(0, Math.min(100, Number(job.percent || 0)));
        if (sbFill) sbFill.style.width = `${pct}%`;
        if (sbLbl) sbLbl.textContent = job.status === "done"
          ? (fr() ? "Storyboard prêt" : "Storyboard ready")
          : (fr() ? (job.stage_label_fr || "Création du storyboard…") : (job.stage_label_en || "Building storyboard…"));
        if (sbMeta) sbMeta.textContent = `${pct} % · ${fmtClock(job.elapsed_s || 0)}`;
        if (sbStages && Array.isArray(job.stages)) {
          sbStages.innerHTML = job.stages.map((s, i) => {
            const cls = s.done ? "is-done" : (i === job.stage_index && job.status === "running" ? "is-active" : "");
            return `<span class="nx-sb-pill ${cls}">${i + 1}. ${esc(fr() ? s.label_fr : s.label_en)}</span>`;
          }).join("");
        }
      };
      const payload = {
        title: state.projectTitle, description,
        project_type: state.type === "product" ? "pub" : state.type === "story" ? "tiktok" : state.type,
        style_direction: direction, duration_seconds: duration,
        scene_seconds: exactSceneSec,
        decor: direction, language: (state.contentLang || lang()).slice(0, 2) === "en" ? "en" : "fr",
        use_ollama: true,
      };
      try {
        const started = await api("/api/vyrola/scenario/simple/start", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }).then(r => r.json());
        if (!started?.job?.job_id) throw new Error(started?.detail || "start_failed");
        renderSbJob(started.job);
        const deadline = Date.now() + 180000;
        let finalJob = started.job;
        while (Date.now() < deadline && finalJob.status === "running") {
          await new Promise(r => setTimeout(r, 400));
          const polled = await api(`/api/vyrola/scenario/simple/job/${encodeURIComponent(finalJob.job_id)}`).then(r => r.json());
          if (polled?.job) { finalJob = polled.job; renderSbJob(finalJob); }
        }
        if (finalJob.status === "failed") throw new Error(finalJob.error || "Storyboard generation failed");
        result = { id: finalJob.scenario_id || started.scenario_id || `scn-${Date.now()}`, scenario: finalJob.scenario };
        setTimeout(() => { if (sbWrap) sbWrap.hidden = true; }, 2200);
      } catch (_startErr) {
        if (sbWrap) sbWrap.hidden = true;
        result = await api("/api/vyrola/scenario/simple", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }).then(r => r.json());
      }
    }

    state.scenarioId = result.id;
    state.scenario = result.scenario;
    if (state.images.length && state.scenario?.scenes?.length) {
      for (const sc of state.scenario.scenes) {
        if (!sc.image_id) {
          const img = state.images[sc.index % state.images.length];
          sc.image_id = img.id;
          sc.image_source = "personal";
        }
      }
      const firstImg = imageRecordFor(state.scenario.scenes[0]);
      if (firstImg && state.currentPreviewKind === "empty") {
        loadPreviewImage(`/api/vyrola/images/file/${encodeURIComponent(firstImg.file)}`, fr() ? "SCÈNE 1" : "SCENE 1", state.scenario.scenes[0].title || "Scène 1");
      }
    }

    if (!state.projectId) setProjectId(newProjectId());
    await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/sync`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenes: state.scenario?.scenes || [] }),
    }).catch(() => {});

    status("");
    await saveProject(true);
    refreshSceneSwitcher();
    showStep(2);
    document.dispatchEvent(new CustomEvent("vyrola:scenario-updated", { detail: { scenario: state.scenario, scenarioId: state.scenarioId, projectId: state.projectId } }));
  } catch (err) {
    const msg = String(err?.message || err);
    status(msg);
    notify(msg);
  } finally {
    state.busy = false;
    btn?.classList.remove("busy");
    updateSystemPill();
  }
}

// ------------------------------------------------------------------ Step 2 — Storyboard (§16)
async function refreshHybridBanner() {
  const banner = $("#nx-hybrid-banner");
  const scenes = state.scenario?.scenes || [];
  if (!banner || !scenes.length) { if (banner) banner.hidden = true; return; }
  try {
    const plan = await api("/api/vyrola/hybrid/plan", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenes, mode: $("#nx-mode")?.value || "auto" }),
    }).then(r => r.json());
    state.hybridPlan = plan;
    banner.hidden = false;
    banner.innerHTML = fr()
      ? `<b>Stratégie hybride</b> : ${plan.ai_video_scenes} scène(s) vidéo IA · ${plan.non_ai_scenes} scène(s) animation caméra / montage (pas de vidéo IA).`
      : `<b>Hybrid strategy</b>: ${plan.ai_video_scenes} AI video scene(s) · ${plan.non_ai_scenes} camera animation / montage scene(s) (not AI video).`;
  } catch { banner.hidden = true; }
}

function recomputeSceneTimes() {
  const scenes = state.scenario?.scenes || [];
  let t = 0;
  scenes.forEach((s, i) => {
    s.index = i; s.number = i + 1;
    const d = Number(s.duration || Math.max(1, (s.end_second || 0) - (s.start_second || 0)) || 4);
    s.duration = d; s.start_second = t; s.end_second = t + d;
    t += d;
  });
}

async function sceneAction(endpoint, payload) {
  if (state.rendering && /\/(add|delete|duplicate|move)$/.test(endpoint)) {
    notify(fr() ? "Rendu en cours : la structure du storyboard est verrouillée." : "Rendering in progress: storyboard structure is locked.");
    return;
  }
  try {
    const data = await api(endpoint, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then(r => r.json());
    state.scenario = data.scenario;
    renderScenes();
    if (state.step === 4) renderRenders();
    refreshSceneSwitcher();
    saveProject(true);
    document.dispatchEvent(new CustomEvent("vyrola:scenario-updated", { detail: { scenario: state.scenario, scenarioId: state.scenarioId, projectId: state.projectId } }));
  } catch (err) {
    notify(String(err?.message || err));
  }
}

function renderScenes() {
  const box = $("#nx-scenes");
  if (!box) return;
  const scenes = state.scenario?.scenes || [];
  box.innerHTML = "";
  if (!scenes.length) {
    box.innerHTML = `<p class="nx-muted">${fr() ? "Aucune scène pour l'instant." : "No scenes yet."}</p>`;
    return;
  }
  for (const sc of scenes) {
    const card = document.createElement("div");
    card.className = "nx-scene";
    const imgRec = imageRecordFor(sc);
    const out = state.sceneOutputs[String(sc.index)];
    const dur = Number(sc.duration || Math.max(1, (sc.end_second || 0) - (sc.start_second || 0)) || 4);
    const imgSrc = imgRec ? `/api/vyrola/images/file/${encodeURIComponent(imgRec.thumbnail || imgRec.file)}` : "";
    const statusLabel = out
      ? (fr() ? (out.isAi ? "Générée (IA)" : "Générée (caméra)") : (out.isAi ? "Done (AI)" : "Done (camera)"))
      : sc.locked ? (fr() ? "Verrouillée" : "Locked")
      : (fr() ? "Prête" : "Ready");

    card.innerHTML = `
      <div class="head">
        <div class="head-l"><b>${esc(sc.number ?? sc.index + 1)}</b><span>${esc(fmtExactDur(sc.start_second || 0))} → ${esc(fmtExactDur(sc.end_second || dur))} (${esc(fmtExactDur(dur))})</span></div>
        <span>${esc(statusLabel)}</span>
      </div>
      ${imgSrc
        ? `<div class="imgbox"><img src="${imgSrc}" alt=""></div>`
        : `<div class="imgbox">${fr() ? "Aucune image assignée" : "No image assigned"}</div>`}
      <div class="desc">${esc(sc.action || sc.title || "")}</div>
      ${sc.narration ? `<div class="meta-line"><b>${fr() ? "Voix" : "Voice"} :</b> ${esc(sc.narration)}</div>` : ""}
      <div class="meta-line">${esc([sc.shot_scale, sc.camera].filter(Boolean).join(" · "))}</div>
    `;

    const sel = document.createElement("select");
    sel.className = "nx-scene-select";
    sel.innerHTML = `<option value="">${fr() ? "— Média assigné (optionnel) —" : "— Assigned image (optional) —"}</option>` +
      state.images.map(img => `<option value="${esc(img.id)}" ${imgRec?.id === img.id ? "selected" : ""}>${esc(img.file)}</option>`).join("");
    sel.onchange = () => {
      if (state.scenarioId) {
        sceneAction("/api/vyrola/scenario/scene/edit", { scenario_id: state.scenarioId, index: sc.index, image_id: sel.value });
      } else {
        sc.image_id = sel.value;
        renderScenes();
        refreshSceneSwitcher();
        saveProject(true);
      }
    };
    card.append(sel);

    const btns = document.createElement("div");
    btns.className = "nx-scene-btns";
    const mkBtn = (label, fn, { disabled = false, danger = false, title = "" } = {}) => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = label; b.disabled = disabled;
      if (danger) b.className = "is-danger";
      if (title) b.title = title;
      b.onclick = fn;
      btns.append(b);
    };
    mkBtn(fr() ? "Aperçu" : "Preview", () => {
      if (out) loadPreviewVideo(out.url, out.isAi ? "VIDÉO IA" : "CAMÉRA · PAS IA", sc.title || `Scène ${sc.index + 1}`, { isAi: out.isAi });
      else if (imgRec) loadPreviewImage(`/api/vyrola/images/file/${encodeURIComponent(imgRec.file)}`, `SCÈNE ${sc.index + 1}`, sc.title || `Scène ${sc.index + 1}`);
      else notify(fr() ? "Assignez une image ou générez la scène pour l'aperçu." : "Assign an image or render this scene to preview.");
    });
    mkBtn(fr() ? "Modifier" : "Edit", () => {
      const txt = prompt(fr() ? "Description de la scène :" : "Scene description:", sc.action || "");
      if (txt === null || !txt.trim()) return;
      if (state.scenarioId) {
        sceneAction("/api/vyrola/scenario/scene/edit", { scenario_id: state.scenarioId, index: sc.index, action: txt.trim(), prompt: txt.trim() });
      } else {
        sc.action = txt.trim(); sc.prompt = txt.trim(); renderScenes(); saveProject(true);
      }
    });
    mkBtn(fr() ? "Durée" : "Duration", () => {
      const v = prompt(fr() ? "Durée (0.5 à 30 s) :" : "Duration (0.5–30 s):", String(dur));
      const num = Number(v);
      if (!Number.isFinite(num) || num < 0.5 || num > 30) return;
      if (state.scenarioId) {
        sceneAction("/api/vyrola/scenario/scene/edit", { scenario_id: state.scenarioId, index: sc.index, duration: num });
      } else {
        sc.duration = num; recomputeSceneTimes(); renderScenes(); saveProject(true);
      }
    });
    mkBtn("↑", () => {
      if (state.scenarioId) sceneAction("/api/vyrola/scenario/scene/move", { scenario_id: state.scenarioId, index: sc.index, offset: -1 });
      else { const [it] = scenes.splice(sc.index, 1); scenes.splice(sc.index - 1, 0, it); recomputeSceneTimes(); renderScenes(); saveProject(true); }
    }, { disabled: sc.index === 0 || sc.locked, title: fr() ? "Monter" : "Move up" });
    mkBtn("↓", () => {
      if (state.scenarioId) sceneAction("/api/vyrola/scenario/scene/move", { scenario_id: state.scenarioId, index: sc.index, offset: 1 });
      else { const [it] = scenes.splice(sc.index, 1); scenes.splice(sc.index + 1, 0, it); recomputeSceneTimes(); renderScenes(); saveProject(true); }
    }, { disabled: sc.index >= scenes.length - 1 || sc.locked, title: fr() ? "Descendre" : "Move down" });
    if (state.scenarioId) {
      mkBtn(fr() ? "Régénérer" : "Regen", () => sceneAction("/api/vyrola/scenario/scene", { scenario_id: state.scenarioId, index: sc.index }), { disabled: sc.locked });
      mkBtn(fr() ? "Dupliquer" : "Duplicate", () => sceneAction("/api/vyrola/scenario/scene/duplicate", { scenario_id: state.scenarioId, index: sc.index, offset: 0 }), { disabled: sc.locked });
    }
    mkBtn(sc.locked ? (fr() ? "Déverrouiller" : "Unlock") : (fr() ? "Verrouiller" : "Lock"), () => {
      if (state.scenarioId) sceneAction("/api/vyrola/scenario/scene/lock", { scenario_id: state.scenarioId, index: sc.index, locked: !sc.locked });
      else { sc.locked = !sc.locked; renderScenes(); saveProject(true); }
    });
    mkBtn(fr() ? "Image IA" : "AI image", () => openModal("imagegen", { prompt: sc.prompt || sc.action || "", sceneIndex: sc.index }));
    mkBtn(fr() ? "Supprimer" : "Delete", () => {
      if (!confirm(fr() ? `Supprimer la scène ${sc.number ?? sc.index + 1} ?` : `Delete scene ${sc.number ?? sc.index + 1}?`)) return;
      if (state.scenarioId) sceneAction("/api/vyrola/scenario/scene/delete", { scenario_id: state.scenarioId, index: sc.index, offset: 0 });
      else { scenes.splice(sc.index, 1); recomputeSceneTimes(); renderScenes(); saveProject(true); }
    }, { danger: true, disabled: sc.locked || scenes.length <= 1 });
    card.append(btns);
    box.append(card);
  }
  const meta = $("#nx-storyboard-meta");
  if (meta) {
    const tot = scenes.reduce((a, s) => a + Number(s.duration || (s.end_second - s.start_second) || 0), 0);
    meta.textContent = fr()
      ? `${scenes.length} scène(s) · ${fmtExactDur(tot)} au total · descriptions complètes`
      : `${scenes.length} scene(s) · ${fmtExactDur(tot)} total · full descriptions`;
  }
  updateRenderLockUi();
}

// ------------------------------------------------------------------ Step 3 — Validation (§8)
async function refreshValidationPane() {
  const scenes = state.scenario?.scenes || [];
  const totalDur = scenes.reduce((a, s) => a + Number(s.duration || (s.end_second - s.start_second) || 0), 0);
  const { width, height, format, resolution } = currentDimensions();
  const mode = $("#nx-mode")?.value || "auto";
  const st = currentStyleObj();

  const stats = $("#nx-val-stats");
  if (stats) {
    stats.innerHTML = `
      <div class="nx-val-stat"><small>${fr() ? "Format" : "Format"}</small><b>${esc(format)} · ${width}×${height}</b></div>
      <div class="nx-val-stat"><small>${fr() ? "Durée" : "Duration"}</small><b>${esc(fmtExactDur(totalDur))} (${scenes.length} ${fr() ? "scènes" : "scenes"})</b></div>
      <div class="nx-val-stat"><small>${fr() ? "Style" : "Style"}</small><b>${esc(fr() ? st.fr : st.en)}</b></div>
      <div class="nx-val-stat"><small>${fr() ? "Qualité" : "Quality"}</small><b>${esc(mode.toUpperCase())} · ${esc(resolution.toUpperCase())}</b></div>
    `;
  }

  const list = $("#nx-val-scenes");
  if (list) {
    list.innerHTML = scenes.map(s => `<div class="nx-val-item">
      <b>S${s.number ?? s.index + 1} (${esc(fmtExactDur(s.duration || 4))})</b>
      <span>${esc(s.action || s.title || "")}</span>
    </div>`).join("");
  }

  const resBox = $("#nx-val-resources");
  if (!resBox) return;
  resBox.innerHTML = `<h3>${fr() ? "Ressources & estimation" : "Resources & estimation"}</h3><p class="nx-muted">${fr() ? "Vérification locale…" : "Checking local hardware…"}</p>`;
  try {
    const totalDur = scenes.reduce((acc, s) => acc + Number(s.duration || 4), 0) || 15;
    const [hw, prof, plan, fmPlan, smartPlan, encInfo] = await Promise.all([
      api("/api/vyrola/hardware").then(r => r.json()).catch(() => ({})),
      api("/api/vyrola/performance/profile").then(r => r.json()).catch(() => ({ buckets: {} })),
      api("/api/vyrola/hybrid/plan", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenes, mode }),
      }).then(r => r.json()).catch(() => null),
      api("/api/vyrola/engines/fastmetal/plan", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode, aspect: format, resolution, seconds: scenes[0]?.duration || 2.5 }),
      }).then(r => r.json()).catch(() => null),
      api("/api/vyrola/smart-pipeline", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode, duration_seconds: totalDur, aspect: format,
          has_reference_images: Boolean(state.images && state.images.length),
          require_continuity: Boolean(state.images && state.images.length),
        }),
      }).then(r => r.json()).catch(() => null),
      api("/api/vyrola/export/encoders").then(r => r.json()).catch(() => null),
    ]);
    state.hybridPlan = plan;
    state.smartPipeline = smartPlan;
    const eng = $("#nx-engine")?.value || "auto";
    const buckets = Object.values(prof.buckets || {});
    const match = buckets.find(b => b.engine === eng || (eng === "auto" && b.summary?.wall_clock_seconds?.median));
    const etaText = match?.summary?.wall_clock_seconds?.median
      ? `~${fmtClock(Number(match.summary.wall_clock_seconds.median) * scenes.length)} (${fr() ? `basé sur ${match.summary.count} mesure(s) réelle(s)` : `based on ${match.summary.count} real sample(s)`})`
      : (fr() ? "Non mesuré sur cette machine (la première génération servira de référence)." : "Not yet measured on this machine.");
    const readiness = evaluateReadiness();
    const isUnified = hw.memory_architecture === "unified" || hw.gpu?.apple_silicon;
    const memLabel = isUnified
      ? (fr() ? `Mémoire unifiée ${esc(hw.ram_gb ?? "—")} Go (libre : ${esc(hw.free_ram_gb ?? "—")} Go)` : `Unified memory ${esc(hw.ram_gb ?? "—")} GB (free: ${esc(hw.free_ram_gb ?? "—")} GB)`)
      : (fr() ? `RAM ${esc(hw.ram_gb ?? "—")} Go (libre : ${esc(hw.free_ram_gb ?? "—")} Go)` : `RAM ${esc(hw.ram_gb ?? "—")} GB (free: ${esc(hw.free_ram_gb ?? "—")} GB)`);
    const mp = hw.memory_pressure || {};
    const mpNote = (mp.level === "warn" || mp.level === "critical")
      ? `<p style="color:#FDE68A"><b>${fr() ? "Pression mémoire" : "Memory pressure"} :</b> ${esc(mp.free_ram_pct ?? "?")}% ${fr() ? "libre" : "free"} · swap ${esc(mp.swap_used_mb ?? 0)} ${fr() ? "Mo" : "MB"}</p>`
      : "";
    const adjList = fmPlan && (eng === "fastmetal" || eng === "auto") ? (fr() ? fmPlan.adjustments_fr : fmPlan.adjustments_en) : [];
    const adjHtml = (adjList && adjList.length)
      ? `<p style="color:#BAE6FD;font-size:12px"><b>${fr() ? "Adaptation automatique" : "Auto-adaptation"} :</b> ${esc(adjList.join(" "))}</p>`
      : "";
    const smartHtml = smartPlan
      ? `<p style="font-size:12px"><b>MAGIC SMART AI :</b> ${esc(smartPlan.hardware_tier || "auto")} · ${esc(smartPlan.video_engine || "ffmpeg_motion")} (${smartPlan.is_ai_video ? (fr() ? "vidéo IA" : "AI video") : (fr() ? "animation FFmpeg" : "FFmpeg anim")}) · DAG GPU:${esc(smartPlan.budgets?.gpu_slots ?? 1)} / CPU:${esc(smartPlan.budgets?.cpu_slots ?? 2)}${smartPlan.native_resolution_locked ? ` · ${fr() ? "résolution native verrouillée" : "native res locked"}` : ""}</p>`
      : "";
    const encHtml = encInfo
      ? `<p style="font-size:12px"><b>${fr() ? "Encodeur vidéo détecté" : "Detected video encoder"} :</b> ${esc(encInfo.preferred_h264 || "libx264")}${encInfo.preferred_h264 && encInfo.preferred_h264 !== "libx264" ? ` (${fr() ? "repli libx264 auto" : "auto libx264 fallback"})` : ""}</p>`
      : "";
    resBox.innerHTML = `
      <h3>${fr() ? "Ressources & estimation" : "Resources & estimation"}</h3>
      <p><b>${fr() ? "Matériel détecté" : "Detected hardware"} :</b> ${memLabel} · ${fr() ? "Disque libre" : "Free disk"} : ${esc(hw.disk_free_gb ?? "—")} Go</p>
      ${mpNote}
      <p><b>${fr() ? "Répartition" : "Breakdown"} :</b> ${plan ? `${plan.ai_video_scenes} ${fr() ? "scène(s) vidéo IA" : "AI video scene(s)"} · ${plan.non_ai_scenes} ${fr() ? "animation caméra / montage (pas IA)" : "camera animation (not AI)"}` : "—"}</p>
      ${smartHtml}
      ${encHtml}
      ${adjHtml}
      <p><b>${fr() ? "Temps estimé" : "Estimated time"} :</b> ${esc(etaText)}</p>
      <p><b>${fr() ? "État" : "Status"} :</b> ${esc(fr() ? readiness.labelFr : readiness.labelEn)}${readiness.reasonFr ? ` — ${esc(readiness.reasonFr)}` : ""}</p>
    `;
  } catch (err) {
    resBox.innerHTML = `<h3>${fr() ? "Ressources & estimation" : "Resources & estimation"}</h3><p class="nx-muted">${esc(err?.message || err)}</p>`;
  }
}

// ------------------------------------------------------------------ Step 4 — Création, Magic Live Preview & Export (§15, §18)
function refreshLivePills(activeStage = state.liveStage, { isAi = false, errorStage = "" } = {}) {
  state.liveStage = activeStage || "";
  const scenes = state.scenario?.scenes || [];
  const doneCount = Object.keys(state.sceneOutputs || {}).length;
  const flags = {
    scenario: Boolean(state.scenario),
    storyboard: scenes.length > 0,
    scenes: scenes.length > 0 && doneCount >= scenes.length,
    narration: Boolean(state.narrationFile),
    subtitles: Boolean(state.subtitlesUrl || state.demoMeta?.subtitles_srt),
    montage: Boolean(state.lastExport),
  };
  document.querySelectorAll("[data-live]").forEach(el => {
    const k = el.dataset.live;
    const isDone = Boolean(flags[k]);
    const isAct = !isDone && activeStage === k;
    el.classList.toggle("done", isDone);
    el.classList.toggle("is-active", isAct && !isAi);
    el.classList.toggle("is-ai", isAct && isAi);
    el.classList.toggle("is-error", errorStage === k);
  });
}

function renderRenders() {
  const box = $("#nx-renders");
  if (!box) return;
  const scenes = state.scenario?.scenes || [];
  const planMap = Object.fromEntries((state.hybridPlan?.scenes || []).map(p => [p.scene_index, p]));
  box.innerHTML = "";
  for (const sc of scenes) {
    const card = document.createElement("div");
    const out = state.sceneOutputs[String(sc.index)];
    card.className = `nx-scene${out ? " is-done" : ""}`;
    card.id = `nx-render-${sc.index}`;
    const pinfo = planMap[sc.index];
    const stTxt = out
      ? (fr() ? `Terminée (${out.isAi ? "IA" : "caméra"})` : `Done (${out.isAi ? "AI" : "camera"})`)
      : (fr() ? "En attente" : "Pending");
    card.innerHTML = `
      <div class="head">
        <div class="head-l"><b>${esc(sc.number ?? sc.index + 1)}</b><span>${esc(fmtExactDur(sc.duration || 4))}</span></div>
        <span data-state>${esc(stTxt)}</span>
      </div>
      ${pinfo ? `<span class="strat-tag">${esc(fr() ? pinfo.label_fr : pinfo.label_en)}</span>` : ""}
      <div class="desc">${esc(sc.action || sc.title || "")}</div>
    `;
    const btns = document.createElement("div");
    btns.className = "nx-scene-btns";
    if (out) {
      const play = document.createElement("button");
      play.type = "button"; play.textContent = fr() ? "Voir dans l'aperçu" : "Preview";
      play.onclick = () => {
        loadPreviewVideo(out.url, out.isAi ? "VIDÉO IA" : "CAMÉRA · PAS IA", sc.title || `Scène ${sc.index + 1}`, { isAi: out.isAi });
        refreshSceneSwitcher(String(sc.index));
      };
      btns.append(play);
    }
    const rerun = document.createElement("button");
    rerun.type = "button"; rerun.textContent = fr() ? "Relancer cette scène" : "Render scene";
    rerun.onclick = () => renderSingleScene(sc);
    btns.append(rerun);
    if (out) {
      const refBtn = document.createElement("button");
      refBtn.type = "button";
      refBtn.textContent = out.isDraft ? (fr() ? "Raffiner (natif)" : "Refine (native)") : (fr() ? "Raffiner" : "Refine");
      refBtn.onclick = () => refineProjectScenes([sc.scene_id || `sc-${String(sc.index + 1).padStart(3, "0")}`]);
      btns.append(refBtn);
    }
    card.append(btns);
    box.append(card);
  }
}

async function refreshQueueStatus() {
  if (!state.projectId) return null;
  try {
    const q = await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}`).then(r => r.json());
    const done = q.done_count ?? 0;
    const total = q.total ?? 0;
    const summary = $("#nx-queue-summary");
    if (summary) summary.textContent = `${done}/${total} ${fr() ? "scènes" : "scenes"}${q.paused ? " · pause" : ""}`;
    const fill = $("#nx-prog-fill");
    if (fill) fill.style.width = total > 0 ? `${Math.round((done / total) * 100)}%` : "0%";
    for (const job of q.jobs || []) {
      if (job.state === "done" && job.output) {
        const k = String(job.scene_index);
        if (!state.sceneOutputs[k]) {
          state.sceneOutputs[k] = {
            url: `/api/vyrola/renders/${encodeURIComponent(basename(job.output))}`,
            isAi: Boolean(job.is_ai_video),
            resolution: job.resolution || "",
          };
        }
      }
      const card = $(`#nx-render-${job.scene_index}`);
      const label = card?.querySelector("[data-state]");
      if (!label) continue;
      card.classList.toggle("is-done", job.state === "done");
      card.classList.toggle("is-running", job.state === "running");
      card.classList.toggle("is-failed", job.state === "failed");
      if (job.state === "done") label.textContent = fr() ? "Terminée" : "Done";
      else if (job.state === "running") label.textContent = fr() ? "Traitement en cours…" : "Processing…";
      else if (job.state === "failed") label.textContent = `${fr() ? "Erreur" : "Error"} : ${job.error || ""}`;
      else if (job.state === "cancelled") label.textContent = fr() ? "Annulée" : "Cancelled";
      else label.textContent = fr() ? "En attente" : "Pending";
    }
    const partialWrap = $("#nx-export-partial-wrap");
    const partialLbl = $("#nx-export-partial-label");
    const expected = (state.scenario?.scenes || []).length || total;
    if (partialWrap) {
      const isPartial = expected > 0 && done > 0 && done < expected;
      partialWrap.hidden = !isPartial;
      if (partialLbl && isPartial) {
        partialLbl.textContent = fr()
          ? `Autoriser l'export partiel (${done}/${expected} scène(s) rendue(s) uniquement).`
          : `Allow partial export (only ${done}/${expected} scene(s) rendered).`;
      }
    }
    return q;
  } catch { return null; }
}

async function renderSingleScene(sc) {
  await refreshImageLibrary();
  const { width, height, format, resolution } = currentDimensions();
  const engine = $("#nx-engine")?.value || "auto";
  const quality = $("#nx-quality")?.value || "balanced";
  const mode = $("#nx-mode")?.value || "auto";
  const fps = Number($("#nx-fps")?.value || 24);
  const seed = Number($("#nx-seed")?.value || 0);
  const engineOptions = collectEngineOptions();
  const imgRec = imageRecordFor(sc) || (state.images.length ? state.images[sc.index % state.images.length] : null);
  const label = $(`#nx-render-${sc.index} [data-state]`);
  if (label) label.textContent = fr() ? "Traitement en cours…" : "Processing…";
  try {
    const result = await api("/api/vyrola/scene/render", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_id: state.projectId,
        scene_index: sc.index,
        image_file: imgRec ? imgRec.file : "",
        prompt: sc.prompt || sc.action || "",
        motion: sc.motion || sc.camera || "gentle drift",
        seconds: Math.max(0.5, Math.min(30, Number(sc.duration || 4))),
        fps, width, height, resolution: resolution || "auto",
        aspect: format, engine, quality, mode, seed,
        engine_options: engineOptions,
        title: sc.title || sc.action || `Scène ${sc.number || sc.index + 1}`,
      }),
    }).then(r => r.json());
    const url = result.preview_url || (result.relative_output ? `/api/vyrola/renders/${encodeURIComponent(basename(result.relative_output))}` : "");
    const isAi = Boolean(result.is_ai_video);
    if (url) {
      state.sceneOutputs[String(sc.index)] = { url, isAi, resolution: result.resolution || `${width}x${height}` };
      state.activePreviewKey = String(sc.index);
      loadPreviewVideo(url, isAi ? "VIDÉO IA" : "CAMÉRA · PAS IA", sc.title || `${fr() ? "Scène" : "Scene"} ${sc.index + 1}`, { isAi });
      refreshSceneSwitcher(String(sc.index));
      saveProject(false);
    }
    const adj = result.measured ? (fr() ? result.measured.adjustments_fr : result.measured.adjustments_en) : [];
    const noticeEl = $("#nx-engine-notice");
    if (noticeEl && adj && adj.length) {
      noticeEl.textContent = adj.join(" ");
      noticeEl.classList.add("is-info");
      noticeEl.hidden = false;
    }
    renderRenders();
    refreshLivePills();
    await refreshQueueStatus();
    return result;
  } catch (err) {
    if (label) label.textContent = `${fr() ? "Erreur" : "Error"} : ${String(err?.message || err)}`;
    throw err;
  }
}

async function renderAllScenes() {
  if (state.rendering) return;
  // Snapshot scenes at launch so mutations cannot silently alter an active render batch.
  const scenes = (state.scenario?.scenes || []).map(s => ({ ...s }));
  if (!scenes.length) { notify(fr() ? "Aucune scène à générer." : "No scenes to render."); return; }

  const rawExtra = ($("#nx-engine-extra")?.value || "").trim();
  if (rawExtra) {
    try { JSON.parse(rawExtra); }
    catch { notify(fr() ? "JSON invalide dans les paramètres spécifiques au moteur." : "Invalid JSON in engine-specific parameters."); return; }
  }

  state.rendering = true;
  state.paused = false;
  state.cancelled = false;
  state.finalDuration = 0;
  state.renderStartedAt = Date.now();
  updateRenderLockUi();
  const launchBtn = $("#nx-render-all");
  if (launchBtn) launchBtn.disabled = true;
  const progBar = $("#nx-prog-bar");
  const progStage = $("#nx-prog-stage");
  const liveMeta = $("#nx-live-meta");
  const phaseDetail = $("#nx-live-phase-detail");
  const noticeEl = $("#nx-engine-notice");
  if (phaseDetail) { phaseDetail.hidden = true; phaseDetail.textContent = ""; }
  if (noticeEl) { noticeEl.hidden = true; noticeEl.textContent = ""; }
  progBar?.classList.add("is-indet");
  updateSystemPill();

  await refreshImageLibrary();
  await refreshHybridBanner();
  const engine = $("#nx-engine")?.value || "auto";
  const mode = $("#nx-mode")?.value || "auto";
  let stageLabel = fr() ? "Préparation…" : "Preparing…";
  let etaLabel = fr() ? "non mesuré" : "not measured";
  let doneNow = 0;

  try {
    const prof = await api("/api/vyrola/performance/profile").then(r => r.json());
    const match = Object.values(prof.buckets || {}).find(b => b.engine === engine || (engine === "auto" && b.summary?.wall_clock_seconds?.median));
    if (match?.summary?.wall_clock_seconds?.median) {
      etaLabel = `~${fmtClock(Number(match.summary.wall_clock_seconds.median) * scenes.length)} (${match.summary.count} mes.)`;
    }
  } catch {}

  clearInterval(state.elapsedTimer);
  let terminalState = ""; // "", "done", "failed", "partial_failed", "cancelled", "paused"
  let frozenTotalS = null;
  let prepElapsedS = 0;
  let lastRenderS = null;
  const tick = () => {
    const elapsed = frozenTotalS !== null ? frozenTotalS : Math.max(0, (Date.now() - state.renderStartedAt) / 1000);
    if (progStage) progStage.textContent = stageLabel;
    if (liveMeta) {
      if (terminalState) {
        const statusTxt = terminalState === "done" ? (fr() ? "Terminé" : "Done")
          : terminalState === "failed" ? (fr() ? "Échec" : "Failed")
          : terminalState === "partial_failed" ? (fr() ? "Partiel" : "Partial")
          : terminalState === "cancelled" ? (fr() ? "Annulé" : "Cancelled")
          : (fr() ? "En pause" : "Paused");
        const pctTxt = terminalState === "done" ? " · 100 %" : "";
        const showSplit = prepElapsedS >= 2 && lastRenderS !== null && lastRenderS >= 1;
        const splitTxt = showSplit
          ? (fr()
              ? ` (pré-encodage : ${fmtClock(prepElapsedS)} · rendu : ${fmtClock(lastRenderS)})`
              : ` (pre-encode: ${fmtClock(prepElapsedS)} · render: ${fmtClock(lastRenderS)})`)
          : "";
        liveMeta.textContent = fr()
          ? `${doneNow}/${scenes.length} scène(s)${pctTxt} · Temps total : ${fmtClock(elapsed)}${splitTxt} · ${statusTxt}`
          : `${doneNow}/${scenes.length} scene(s)${pctTxt} · Total time: ${fmtClock(elapsed)}${splitTxt} · ${statusTxt}`;
      } else {
        liveMeta.textContent = fr()
          ? `${doneNow}/${scenes.length} scène(s) · Temps écoulé : ${fmtClock(elapsed)} · Restant estimé : ${etaLabel}`
          : `${doneNow}/${scenes.length} scene(s) · Elapsed: ${fmtClock(elapsed)} · Est. remaining: ${etaLabel}`;
      }
    }
  };
  tick();
  state.elapsedTimer = setInterval(tick, 1000);

  clearInterval(state.progressTimer);
  state.progressTimer = setInterval(async () => {
    if (!state.rendering) return;
    try {
      const p = await api("/api/vyrola/engines/active-progress").then(r => r.json());
      if (!p || !p.active) return;
      const ph = fr() ? (p.phase_fr || p.phase) : (p.phase_en || p.phase);
      const stepTxt = p.step && p.steps_total ? ` (${p.step}/${p.steps_total})` : "";
      const metaBits = [p.model_key, p.resolution, p.fast_rife ? "RIFE 2×" : ""].filter(Boolean).join(" · ");
      if (phaseDetail) {
        phaseDetail.textContent = `${ph}${stepTxt}${metaBits ? ` — ${metaBits}` : ""} · ${fmtClock(p.elapsed_sec || 0)}`;
        phaseDetail.hidden = false;
      }
      if (typeof p.pct === "number" && scenes.length > 0) {
        const overall = Math.min(99, Math.round(((doneNow + p.pct / 100) / scenes.length) * 100));
        const fill = $("#nx-prog-fill");
        if (fill) fill.style.width = `${overall}%`;
        progBar?.classList.remove("is-indet");
      }
      const adj = fr() ? p.adjustments_fr : p.adjustments_en;
      if (noticeEl && adj && adj.length) {
        noticeEl.textContent = adj.join(" ");
        noticeEl.classList.toggle("is-info", p.memory_pressure?.level === "normal");
        noticeEl.hidden = false;
      }
    } catch {}
  }, 1500);

  const draftMode = Boolean($("#nx-draft-mode")?.checked);
  const duckMusic = Boolean($("#nx-duck-music")?.checked);
  const useHw = Boolean($("#nx-export-hw")?.checked ?? true);
  const { width, height, format, resolution } = currentDimensions();
  const quality = $("#nx-quality")?.value || "balanced";
  const fps = Number($("#nx-fps")?.value || 24);
  const seed = Number($("#nx-seed")?.value || 42);
  const engineOptions = collectEngineOptions();

  await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/sync`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenes }),
  }).catch(() => {});

  const priority = ($("#nx-priority")?.value || "balanced").trim();
  const lockedRefs = (state.references || []).filter(r => r && r.locked && (r.path || r.file));
  // Only generate FLUX.2 reference keyframes when user explicitly selected priority="continuity"
  // (with >= 2 scenes or locked refs) AND the local image engine is ready.
  // Plain T2V runs keep needsImages=false so Flux2Klein is never loaded alongside UMT5-XXL on 16 GB Macs.
  const wantContinuityImages = priority === "continuity" && (scenes.length >= 2 || lockedRefs.length > 0);
  let imageEngineReady = false;
  if (wantContinuityImages) {
    const imgSt = await api("/api/vyrola/image-engine/status").then(r => r.json()).catch(() => ({}));
    imageEngineReady = Boolean(imgSt?.flux2_installed || imgSt?.mflux_installed || imgSt?.installed || imgSt?.available);
  }
  const hasAnySceneImage = scenes.some(sc => Boolean(imageRecordFor(sc)));
  const needsImages = wantContinuityImages && imageEngineReady && scenes.some(sc => !imageRecordFor(sc));
  const anyImagePlanned = needsImages || hasAnySceneImage;
  const fmCount = (state.hybridPlan?.scenes || []).filter(p => p.engine === "fastmetal").length;
  const encoderOpt = $("#nx-encoder")?.value || "auto";
  const promptsList = scenes.map(s => (s.prompt || s.action || "").trim()).filter(Boolean);
  const uniquePrompts = [...new Set(promptsList)];
  // Only batch pre-encode UMT5 when running FastMetal T2V (>= 2 distinct prompts, no FLUX.2 I2V planned).
  if (!anyImagePlanned && encoderOpt !== "umt5_live" && (engine === "fastmetal" || engine === "fastmetal_lota" || (engine === "auto" && fmCount >= 2)) && uniquePrompts.length >= 2) {
    stageLabel = fr() ? "Pré-encodage batch des prompts…" : "Batch pre-encoding prompts…";
    tick();
    const prepT0 = Date.now();
    await api("/api/vyrola/engines/fastmetal/preencode", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompts: uniquePrompts, mode }),
    }).catch(() => {});
    prepElapsedS = (Date.now() - prepT0) / 1000;
  }
  // Never start MFLUX/FLUX.2 prompt pre-encode when no images are requested (avoids competing with FastMetal for 16 GB RAM).
  if (needsImages && uniquePrompts.length >= 2) {
    api("/api/vyrola/image-engine/preencode", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompts: uniquePrompts, mode: draftMode ? "express" : mode }),
    }).catch(() => {});
  }

  // Build optional audio tracks & subtitles so the parallel DAG assembles cleanly in 1 flow.
  const tracks = [];
  if (state.song && $("#nx-music")?.value !== "none") {
    tracks.push({ path: `uploads/${state.song}`, kind: "music", volume: 0.7 });
  }
  const narLang = $("#nx-narration")?.value || "none";
  const effNarLang = narLang !== "none" ? (state.langLayers?.narration || narLang) : "none";
  if (effNarLang !== "none") {
    const voiceInfo = await api("/api/vyrola/voice").then(r => r.json()).catch(() => ({ available: false }));
    if (voiceInfo.available) {
      const script = scenes.map(s => s.narration || s.action || "").filter(Boolean).join(". ");
      if (script) {
        const spoken = await api("/api/vyrola/voice/speak", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: script.slice(0, 4500), lang: effNarLang }),
        }).then(r => r.json()).catch(() => null);
        if (spoken?.file) {
          state.narrationFile = spoken.file;
          tracks.push({ path: `vyrola/narration/${spoken.file}`, kind: "voice", volume: 1.0 });
        }
      }
    }
  }
  const subtitles = [];
  if ($("#nx-subtitles")?.value === "on") {
    for (const sc of scenes) {
      const line = (sc.narration || sc.lyrics_excerpt || sc.action || "").trim();
      if (line) subtitles.push({ start: sc.start_second || 0, end: sc.end_second || 4, text: line });
    }
  }

  const firstSceneId = scenes.length ? (scenes[0].scene_id || `sc-${String((scenes[0].index ?? 0) + 1).padStart(3, "0")}`) : "";
  const dagScenes = scenes.map((sc, idx) => {
    const imgRec = imageRecordFor(sc) || (state.images.length ? state.images[sc.index % state.images.length] : null);
    const sid = sc.scene_id || `sc-${String(sc.index + 1).padStart(3, "0")}`;
    return {
      index: sc.index,
      scene_id: sid,
      title: sc.title || sc.action || `Scène ${sc.number || sc.index + 1}`,
      prompt: sc.prompt || sc.action || "",
      action: sc.action || "",
      narration: sc.narration || "",
      motion: sc.motion || sc.camera || "gentle drift",
      seconds: Math.max(0.5, Math.min(30, Number(sc.duration || 4))),
      image_file: imgRec ? imgRec.file : "",
      ...(needsImages && idx > 0 && !imgRec && firstSceneId ? { reference_from_scene_id: firstSceneId } : {}),
      ...(lockedRefs.length ? { reference_images: lockedRefs.slice(0, 4).map(r => r.path || r.file) } : {}),
      engine,
    };
  });

  const seenDone = new Set();
  try {
    stageLabel = fr()
      ? (draftMode ? "Lancement DAG parallèle (mode brouillon)…" : "Lancement DAG parallèle…")
      : (draftMode ? "Starting parallel DAG (draft mode)…" : "Starting parallel DAG…");
    refreshLivePills("scenes");
    tick();
    const briefText = `${$("#nx-prompt-text")?.value || ""} ${state.projectTitle || ""}`;
    const wantsNoText = /\b(sans\s+texte|no\s+text|without\s+text|ohne\s+text|sin\s+texto|senza\s+testo)\b/i.test(briefText);
    const totalPrepS = Math.max(prepElapsedS, (Date.now() - state.renderStartedAt) / 1000);
    const startRes = await api(`/api/vyrola/parallel/${encodeURIComponent(state.projectId)}/run`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: state.projectTitle || state.projectId,
        mode, draft_mode: draftMode, aspect: format,
        width: draftMode ? Math.min(width, 640) : width,
        height: draftMode ? Math.min(height, 360) : height,
        resolution: resolution || "auto", fps, engine, quality, seed,
        engine_options: engineOptions,
        prep_seconds: Number(totalPrepS.toFixed(1)),
        needs_images: needsImages,
        priority,
        require_i2v: anyImagePlanned, needs_video: true, include_final_assembly: true,
        audio_tracks: tracks, subtitles, duck_music: duckMusic, hardware: useHw,
        fit: $("#nx-export-fit")?.value || "pad",
        credits_text: wantsNoText ? "" : (state.projectTitle || ""),
        scenes: dagScenes,
      }),
    }).then(r => r.json());
    if (!startRes.started && !startRes.already_running) {
      throw new Error(startRes.detail || (fr() ? "Impossible de démarrer le moteur parallèle." : "Failed to start parallel engine."));
    }
    await refreshLiveProduction();

    while (!state.cancelled && !state.paused) {
      await new Promise(res => setTimeout(res, 900));
      const [pg, liveRes] = await Promise.all([
        api(`/api/vyrola/parallel/${encodeURIComponent(state.projectId)}`).then(r => r.json()).catch(() => null),
        api(`/api/vyrola/live/${encodeURIComponent(state.projectId)}`).then(r => r.json()).catch(() => null),
      ]);
      if (liveRes?.job) renderLiveProduction({ active: liveRes.job.active, job: liveRes.job });
      const sum = pg?.summary;
      const nodes = pg?.dag?.nodes || {};
      if (sum) {
        const vidStage = sum.by_stage?.video || { done: 0, total: scenes.length };
        doneNow = Number(vidStage.done || 0);
        const pct = Math.min(100, Math.round(Number(sum.progress || 0) * 100));
        const fill = $("#nx-prog-fill");
        if (fill) fill.style.width = `${pct}%`;
        if (pct > 0) progBar?.classList.remove("is-indet");
        const liveStatus = String(liveRes?.job?.status || "");
        const isTerminal = ["done", "failed", "cancelled", "partial_failed"].includes(liveStatus) || pct >= 100;
        if (isTerminal) {
          terminalState = ["done", "failed", "cancelled", "partial_failed"].includes(liveStatus) ? liveStatus : "done";
          const srvElapsed = Number(liveRes?.job?.elapsed_s || 0);
          frozenTotalS = srvElapsed > 0 ? srvElapsed : Math.max(0, (Date.now() - state.renderStartedAt) / 1000);
          if (typeof liveRes?.job?.prep_s === "number") prepElapsedS = liveRes.job.prep_s;
          lastRenderS = typeof liveRes?.job?.render_s === "number"
            ? liveRes.job.render_s
            : Math.max(0, frozenTotalS - prepElapsedS);
          etaLabel = "";
          if (fill && terminalState === "done") fill.style.width = "100%";
        } else if (liveRes?.job?.eta_reliable && typeof liveRes.job.eta_s === "number") {
          etaLabel = fmtClock(liveRes.job.eta_s);
        } else {
          etaLabel = fr() ? "estimation en cours…" : "estimating…";
        }
        stageLabel = (sum.by_stage?.assemble?.running || sum.by_stage?.chapter?.running)
          ? (fr() ? "Assemblage automatique (stream-copy si compatible)…" : "Assembling automatically (stream-copy if compatible)…")
          : (fr() ? `Rendu DAG parallèle : ${doneNow}/${scenes.length} scène(s)…` : `Parallel DAG render: ${doneNow}/${scenes.length} scene(s)…`);
        tick();

        let addedAny = false;
        for (const sc of dagScenes) {
          const vn = nodes[`video:${sc.scene_id}`];
          if (vn && vn.state === "done" && !seenDone.has(sc.scene_id)) {
            seenDone.add(sc.scene_id);
            const url = vn.meta?.preview_url || (vn.meta?.relative_output ? `/api/vyrola/renders/${encodeURIComponent(basename(vn.meta.relative_output))}` : "");
            if (url) {
              const isAi = Boolean(vn.meta?.is_ai_video);
              state.sceneOutputs[String(sc.index)] = { url, isAi, isDraft: draftMode, resolution: `${width}x${height}` };
              state.activePreviewKey = String(sc.index);
              loadPreviewVideo(url, isAi ? "VIDÉO IA" : (draftMode ? "BROUILLON · PAS IA" : "CAMÉRA · PAS IA"), sc.title, { isAi });
              refreshSceneSwitcher(String(sc.index));
              addedAny = true;
            }
          }
        }
        if (addedAny) { renderRenders(); refreshQueueStatus(); }
      }
      if (!pg?.running && sum && ["done", "failed", "partial_failed", "cancelled"].includes(sum.status)) {
        if (sum.status === "done") {
          const finalName = `${state.projectId}-montage.mp4`;
          const finalUrl = `/api/vyrola/exports/${encodeURIComponent(finalName)}`;
          state.lastExport = finalName;
          const probedDur = Number(nodes["assemble:final"]?.meta?.duration_s || 0);
          if (probedDur > 0) state.finalDuration = probedDur;
          state.activePreviewKey = "final";
          loadPreviewVideo(finalUrl, `FINAL ${format}`, state.projectTitle || finalName, { isFinal: true });
          refreshSceneSwitcher("final");
          const dl = $("#nx-download-mp4");
          if (dl) { dl.hidden = false; dl.href = `${finalUrl}?download=true`; dl.setAttribute("download", finalName); }
          const copied = Boolean(nodes["assemble:final"]?.meta?.stream_copied);
          notify(fr()
            ? `Vidéo prête${draftMode ? " (brouillon — raffinez les scènes validées)" : ""}${copied ? " · assemblage sans ré-encodage" : ""}.`
            : `Video ready${draftMode ? " (draft — refine approved scenes)" : ""}${copied ? " · lossless stream-copy" : ""}.`);
          saveProject(false);
        } else if (sum.status === "partial_failed" || sum.status === "failed") {
          notify(fr() ? "Certaines scènes ont échoué. Les scènes terminées sont conservées." : "Some scenes failed. Completed scenes are preserved.");
          refreshLivePills("", { errorStage: "scenes" });
        }
        break;
      }
    }
  } catch (err) {
    notify(String(err?.message || err));
    refreshLivePills("", { errorStage: "scenes" });
  } finally {
    clearInterval(state.elapsedTimer);
    clearInterval(state.progressTimer);
    progBar?.classList.remove("is-indet");
    if (phaseDetail) phaseDetail.hidden = true;
    state.rendering = false;
    updateRenderLockUi();
    if (launchBtn) launchBtn.disabled = false;
    if (!terminalState) {
      terminalState = state.cancelled ? "cancelled" : state.paused ? "paused" : "done";
      frozenTotalS = Math.max(0, (Date.now() - state.renderStartedAt) / 1000);
      lastRenderS = Math.max(0, frozenTotalS - prepElapsedS);
    }
    stageLabel = state.cancelled
      ? (fr() ? "Génération annulée" : "Generation cancelled")
      : state.paused
      ? (fr() ? `En pause (${doneNow}/${scenes.length})` : `Paused (${doneNow}/${scenes.length})`)
      : (fr() ? `Terminé (${doneNow}/${scenes.length})` : `Completed (${doneNow}/${scenes.length})`);
    tick();
    refreshLivePills("");
    refreshLiveProduction();
    refreshQueueStatus();
    updateSystemPill();
  }
}

async function assembleMontage() {
  try {
    const queue = await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}`).then(r => r.json());
    const clips = (queue.jobs || []).filter(j => j.state === "done" && j.output).map(j => j.output);
    if (!clips.length) { notify(fr() ? "Générez d'abord vos scènes." : "Render your scenes first."); return null; }

    const tracks = [];
    if (state.song && $("#nx-music")?.value !== "none") {
      tracks.push({ path: `uploads/${state.song}`, kind: "music", volume: 0.7 });
    }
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

    const subtitles = [];
    if ($("#nx-subtitles")?.value === "on") {
      for (const sc of state.scenario?.scenes || []) {
        const line = (sc.narration || sc.lyrics_excerpt || sc.action || "").trim();
        if (line) subtitles.push({ start: sc.start_second || 0, end: sc.end_second || 4, text: line });
      }
    }

    const { width, height, format, resolution } = currentDimensions();
    const mode = $("#nx-mode")?.value || "auto";
    status(fr() ? "Assemblage de la vidéo finale…" : "Assembling final video…", 4);
    const result = await api("/api/vyrola/montage", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_id: state.projectId, clips, audio_tracks: tracks, subtitles,
        fade_in: 0.3, fade_out: 0.8, width, height,
        fit: $("#nx-export-fit")?.value || "pad",
        credits_text: /\b(sans\s+texte|no\s+text|without\s+text|ohne\s+text|sin\s+texto|senza\s+testo)\b/i.test(`${$("#nx-prompt-text")?.value || ""} ${state.projectTitle || ""}`) ? "" : (state.projectTitle || ""),
        duck_music: Boolean($("#nx-duck-music")?.checked),
        hardware: Boolean($("#nx-export-hw")?.checked ?? true),
        quality_mode: mode,
      }),
    }).then(r => r.json());

    if (!result.output || !(result.bytes > 0)) {
      throw new Error(fr() ? "Le fichier de montage est vide ou introuvable." : "Montage output is missing or empty.");
    }
    state.lastExport = result.output;
    state.lastExportBytes = result.bytes;
    state.finalDuration = Number(result.duration || result.duration_s || result.total_seconds || 0);
    state.subtitlesUrl = result.subtitles_url || "";
    const finalUrl = `/api/vyrola/exports/${encodeURIComponent(result.output)}`;
    loadPreviewVideo(finalUrl, `FINAL ${format}`, state.projectTitle || result.output, { isFinal: true });
    refreshSceneSwitcher("final");

    const dl = $("#nx-download-mp4");
    if (dl) { dl.hidden = false; dl.href = `${finalUrl}?download=true`; dl.setAttribute("download", result.output); }
    const dlNar = $("#nx-dl-narration-btn");
    if (dlNar) {
      dlNar.hidden = !state.narrationFile;
      if (state.narrationFile) dlNar.href = `/api/vyrola/narration/${encodeURIComponent(state.narrationFile)}`;
    }
    const dlMus = $("#nx-dl-music-btn");
    if (dlMus) {
      dlMus.hidden = !state.song;
      if (state.song) dlMus.href = `/api/uploads/song/${encodeURIComponent(state.song)}`;
    }
    const copyTag = result.stream_copied ? (fr() ? " · sans ré-encodage" : " · stream-copy") : (result.encoder ? ` · ${result.encoder}` : "");
    status(fr() ? `Montage vérifié : ${result.output} (${fmtBytes(result.bytes)}, ${resolution}${copyTag})` : `Verified montage: ${result.output} (${fmtBytes(result.bytes)}${copyTag})`, 4);
    notify(fr() ? "Vidéo finale prête et vérifiée." : "Final video ready and verified.");
    refreshLivePills("");
    saveProject(false);
    return result;
  } catch (err) {
    const msg = String(err?.message || err);
    status(msg, 4);
    refreshLivePills("", { errorStage: "montage" });
    notify(msg);
    return null;
  }
}

function syncExportDefaults() {
  const fmt = $("#nx-format")?.value || "9:16";
  document.querySelectorAll('input[name="nx-exp-fmt"]').forEach(cb => {
    cb.checked = cb.value === fmt;
  });
  const res = $("#nx-resolution")?.value || "720p";
  if ($("#nx-export-quality")) $("#nx-export-quality").value = res === "1080p" ? "full_hd" : res;
  if ($("#nx-val-attest")?.checked && $("#nx-export-attest")) $("#nx-export-attest").checked = true;
}

function readWatermarkConfig() {
  const enabled = Boolean($("#nx-wm-enabled")?.checked);
  if (!enabled) return null;
  return {
    enabled: true,
    text: ($("#nx-wm-text")?.value || "").trim(),
    logo_file: ($("#nx-wm-logo-file")?.value || "").trim(),
    mode: $("#nx-wm-mode")?.value || "fixed",
    position: $("#nx-wm-pos")?.value || "bottom_right",
    opacity: Math.max(0.1, Math.min(1, Number($("#nx-wm-opacity")?.value || 72) / 100)),
    size_pct: Math.max(4, Math.min(35, Number($("#nx-wm-size")?.value || 12))),
    interval_s: Math.max(1, Math.min(30, Number($("#nx-wm-interval")?.value || 3))),
  };
}

function updateWatermarkOverlay() {
  const el = $("#nx-wm-overlay");
  if (!el) return;
  clearInterval(state.wmTimer);
  const cfg = readWatermarkConfig();
  if (!cfg || (!cfg.text && !cfg.logo_file)) {
    el.hidden = true;
    return;
  }
  el.hidden = false;
  el.style.opacity = String(cfg.opacity);
  el.style.fontSize = `${Math.max(10, Math.round(cfg.size_pct * 1.15))}px`;
  if (cfg.logo_file) {
    el.innerHTML = `<img src="/api/vyrola/images/file/${encodeURIComponent(cfg.logo_file)}" alt="" style="max-height:${Math.round(cfg.size_pct * 3)}px">`;
  } else {
    el.textContent = cfg.text;
  }
  const place = pos => {
    el.style.top = ""; el.style.bottom = ""; el.style.left = ""; el.style.right = ""; el.style.transform = "";
    if (pos === "top_left") { el.style.top = "8px"; el.style.left = "10px"; }
    else if (pos === "top_right") { el.style.top = "8px"; el.style.right = "10px"; }
    else if (pos === "bottom_left") { el.style.bottom = "8px"; el.style.left = "10px"; }
    else if (pos === "center") { el.style.top = "50%"; el.style.left = "50%"; el.style.transform = "translate(-50%,-50%)"; }
    else { el.style.bottom = "8px"; el.style.right = "10px"; }
  };
  place(cfg.position);
  if (cfg.mode === "dynamic" || cfg.mode === "random" || cfg.mode === "floating") {
    const corners = ["bottom_right", "bottom_left", "top_left", "top_right"];
    let idx = 0;
    state.wmTimer = setInterval(() => {
      if (el.hidden) return;
      idx = cfg.mode === "random" ? (idx + 1 + Math.floor(Math.random() * 2)) % 4 : (idx + 1) % 4;
      place(corners[idx]);
    }, Math.max(1000, cfg.interval_s * 1000));
  }
}

function populateWatermarkLogos() {
  const sel = $("#nx-wm-logo-file");
  if (!sel) return;
  const cur = sel.value;
  sel.innerHTML = `<option value="">${fr() ? "Aucun (texte)" : "None (text)"}</option>` +
    (state.images || []).map(im => `<option value="${esc(im.file)}">${esc(im.name || im.file)}</option>`).join("");
  if (cur) sel.value = cur;
}

async function generateEditorialCopy({ force = false, autoSwitch = false } = {}) {
  const titleEl = $("#nx-publish-title");
  const descEl = $("#nx-publish-desc");
  const tagsEl = $("#nx-publish-tags");
  const metaEl = $("#nx-publish-meta");
  const genBtn = $("#nx-publish-gen-btn");
  if (!force && !autoSwitch && descEl?.value.trim() && tagsEl?.value.trim()) return;
  if (autoSwitch && state.publishDirty) {
    const ok = window.confirm(fr()
      ? "Vous avez modifié manuellement le texte éditorial. Remplacer par la version adaptée à la nouvelle plateforme / langue ?"
      : "You manually edited the editorial copy. Replace it with the copy for the new platform / language?");
    if (!ok) return;
    state.publishDirty = false;
  }
  const brief = ($("#nx-prompt-text")?.value || "").trim();
  const title = state.projectTitle || state.scenario?.title || "";
  const platform = $("#nx-publish-platform")?.value || "youtube";
  const selectedLang = $("#nx-content-lang")?.value || state.contentLang || lang();
  const language = selectedLang;
  const descriptionLanguage = (state.langLayers?.descriptions && state.langLayers.descriptions === selectedLang) ? state.langLayers.descriptions : selectedLang;
  const hashtagLanguage = (state.langLayers?.hashtags && state.langLayers.hashtags === selectedLang) ? state.langLayers.hashtags : selectedLang;
  if (!brief && !title) {
    if (force) notify(fr() ? "Décrivez d'abord votre vidéo ou créez un projet." : "Describe your video or create a project first.");
    return;
  }
  if (genBtn) genBtn.disabled = true;
  if (metaEl) metaEl.textContent = fr() ? "Génération / chargement du texte éditorial…" : "Loading editorial copy…";
  try {
    const res = await api("/api/vyrola/publish-copy", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_id: state.projectId || "",
        brief, title, platform, language,
        description_language: descriptionLanguage,
        hashtag_language: hashtagLanguage,
        use_ollama: true,
        force_regenerate: Boolean(force),
      }),
    }).then(r => r.json());
    if (titleEl && (force || autoSwitch || !titleEl.value.trim())) titleEl.value = res.title || "";
    if (descEl && (force || autoSwitch || !descEl.value.trim())) descEl.value = res.description || "";
    if (tagsEl && (force || autoSwitch || !tagsEl.value.trim())) tagsEl.value = (res.hashtags || []).join(" ");
    state.publishDirty = false;
    state.lastPublishCopy = res;
    if (metaEl) {
      const lim = res.limits || {};
      const src = res.cache_hit ? (fr() ? "cache" : "cached") : (res.generator || "local");
      metaEl.textContent = `${res.platform_label || platform} · ${(language || "fr").toUpperCase()} · `
        + `${(titleEl?.value || "").length}/${lim.title_max || 100} car. titre · `
        + `${(descEl?.value || "").length}/${lim.desc_max || 2200} car. desc. · ${src}`;
    }
    if (force) {
      saveProject(false);
      notify(fr() ? `Texte éditorial généré (${res.platform_label || platform}, ${res.generator || "local"}).` : `Editorial copy generated (${res.platform_label || platform}).`);
    }
  } catch (err) {
    if (metaEl) metaEl.textContent = "";
    if (force) notify(String(err?.message || err));
  } finally {
    if (genBtn) genBtn.disabled = false;
  }
}

function syncPublishFields() {
  populateWatermarkLogos();
  const descEl = $("#nx-publish-desc"), tagsEl = $("#nx-publish-tags");
  if (state.demoMeta) {
    if (descEl && !descEl.value.trim()) descEl.value = state.demoMeta.description_fr || "";
    if (tagsEl && !tagsEl.value.trim() && Array.isArray(state.demoMeta.hashtags)) {
      tagsEl.value = state.demoMeta.hashtags.filter(t => String(t).toLowerCase() !== "#vyrola").join(" ");
    }
    return;
  }
  generateEditorialCopy({ force: false });
}

async function runBatchExport() {
  const resBox = $("#nx-export-results");
  const stBox = $("#nx-status-4");
  const attested = Boolean($("#nx-export-attest")?.checked);
  if (!attested) {
    notify(fr() ? "Cochez la confirmation avant d'exporter." : "Please confirm before exporting.");
    return;
  }
  const expectedScenes = (state.scenario?.scenes || []).length;
  const renderedScenes = Object.keys(state.sceneOutputs || {}).length;
  const allowPartial = Boolean($("#nx-export-partial")?.checked);
  if (expectedScenes > 0 && renderedScenes < expectedScenes && !allowPartial && !state.lastExport) {
    notify(fr()
      ? `Seulement ${renderedScenes}/${expectedScenes} scène(s) rendue(s). Cochez « Autoriser l'export partiel » ou terminez le rendu.`
      : `Only ${renderedScenes}/${expectedScenes} scene(s) rendered. Check "Allow partial export" or finish rendering.`);
    return;
  }
  const ratios = [...document.querySelectorAll('input[name="nx-exp-fmt"]:checked')].map(cb => cb.value);
  if (!ratios.length) {
    notify(fr() ? "Sélectionnez au moins un format." : "Select at least one format.");
    return;
  }
  if (!state.lastExport) {
    const assembled = await assembleMontage();
    if (!assembled || !state.lastExport) return;
  }
  const quality = $("#nx-export-quality")?.value || "720p";
  const fit = $("#nx-export-fit")?.value || "pad";
  const fps = Number($("#nx-fps")?.value || 24);
  const watermark = readWatermarkConfig();
  const singlePass = Boolean($("#nx-export-single-pass")?.checked ?? true);
  const useHw = Boolean($("#nx-export-hw")?.checked ?? true);
  const qualityMode = $("#nx-mode")?.value || "balanced";
  const btn = $("#nx-export-run");
  if (btn) btn.disabled = true;
  if (resBox) resBox.innerHTML = "";
  if (stBox) stBox.textContent = fr()
    ? `Export de ${ratios.length} format(s)${singlePass && ratios.length >= 2 ? " (1 passe)" : ""}…`
    : `Exporting ${ratios.length} format(s)${singlePass && ratios.length >= 2 ? " (single pass)" : ""}…`;

  let ok = 0;
  const verifyAndRenderExport = async (ratio, out) => {
    if (!out || !out.ran || !(out.bytes > 0) || !out.download_url) {
      throw new Error(fr() ? "Fichier d'export vide ou non vérifié." : "Export file empty or unverified.");
    }
    const probe = await fetch(out.download_url, { headers: { Range: "bytes=0-0" } });
    if (!probe.ok && probe.status !== 206) throw new Error(`HTTP ${probe.status}`);
    ok++;
    let savedLocal = "";
    if (state.exportDirHandle) {
      try {
        const blob = await fetch(out.download_url).then(r => r.blob());
        const fh = await state.exportDirHandle.getFileHandle(out.output, { create: true });
        const writable = await fh.createWritable();
        await writable.write(blob);
        await writable.close();
        savedLocal = ` · ${fr() ? "copié dans" : "saved to"} ${state.exportDirHandle.name}/`;
      } catch {}
    }
    const kindNote = fr() ? (out.label_fr || out.target_resolution) : (out.label_en || out.target_resolution);
    const encNote = out.encoder ? ` · ${out.encoder}` : "";
    resBox?.insertAdjacentHTML("beforeend", `<div class="nx-queue-bar">
      <span><b>${esc(ratio)}</b> · ${esc(kindNote)} · ${esc(fmtBytes(out.bytes))}${esc(encNote)}${esc(savedLocal)}</span>
      <a class="nx-download-btn" href="${esc(out.download_url)}" download="${esc(out.output)}">${fr() ? "Télécharger" : "Download"}</a>
    </div>`);
  };

  if (singlePass && ratios.length >= 2) {
    try {
      const bundle = await api("/api/vyrola/export/batch", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source: `vyrola/exports/${state.lastExport}`,
          attested: true, dry_run: false, single_pass: true,
          hardware: useHw, quality_mode: qualityMode,
          fast_preset: qualityMode !== "cinema",
          watermark,
          specs: ratios.map(r => ({ aspect: r, quality, fit, fps })),
        }),
      }).then(r => r.json());
      for (const out of (bundle.outputs || [])) {
        try { await verifyAndRenderExport(out.aspect || "?", out); }
        catch (err) {
          resBox?.insertAdjacentHTML("beforeend", `<div class="nx-queue-bar"><span><b>${esc(out.aspect || "?")}</b> — ${esc(err?.message || err)}</span></div>`);
        }
      }
    } catch (err) {
      resBox?.insertAdjacentHTML("beforeend", `<div class="nx-queue-bar"><span>${esc(err?.message || err)}</span></div>`);
    }
  } else {
    for (const ratio of ratios) {
      try {
        const out = await api("/api/vyrola/export", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            source: `vyrola/exports/${state.lastExport}`,
            aspect: ratio, quality, fit, fps, attested: true, dry_run: false,
            allow_partial: allowPartial,
            expected_scenes: expectedScenes || null,
            rendered_scenes: renderedScenes || null,
            watermark,
          }),
        }).then(r => r.json());
        await verifyAndRenderExport(ratio, out);
      } catch (err) {
        resBox?.insertAdjacentHTML("beforeend", `<div class="nx-queue-bar"><span><b>${esc(ratio)}</b> — ${esc(err?.message || err)}</span></div>`);
      }
    }
  }
  if (stBox) stBox.textContent = fr() ? `${ok}/${ratios.length} export(s) vérifié(s).` : `${ok}/${ratios.length} verified export(s).`;
  if (btn) btn.disabled = false;
  if (ok > 0) notify(fr() ? `Export terminé (${ok} fichier(s) vérifié(s)).` : `Export finished (${ok} verified file(s)).`);
}

function buildSrtText() {
  const fmtSrt = s => {
    const ms = Math.max(0, Math.round((s || 0) * 1000));
    const hh = String(Math.floor(ms / 3600000)).padStart(2, "0");
    const mm = String(Math.floor((ms % 3600000) / 60000)).padStart(2, "0");
    const ss = String(Math.floor((ms % 60000) / 1000)).padStart(2, "0");
    const mmm = String(ms % 1000).padStart(3, "0");
    return `${hh}:${mm}:${ss},${mmm}`;
  };
  return (state.scenario?.scenes || []).map((sc, i) => {
    const line = (sc.narration || sc.action || sc.title || "").trim();
    return `${i + 1}\n${fmtSrt(sc.start_second || 0)} --> ${fmtSrt(sc.end_second || (sc.start_second || 0) + 4)}\n${line}\n`;
  }).join("\n");
}

function downloadBlob(blob, filename) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

async function downloadThumbnail() {
  const video = $("#nx-video");
  if (video && !video.hidden && video.videoWidth > 0) {
    const c = document.createElement("canvas");
    c.width = video.videoWidth; c.height = video.videoHeight;
    c.getContext("2d")?.drawImage(video, 0, 0, c.width, c.height);
    c.toBlob(b => b && downloadBlob(b, `${state.projectId || "vyrola"}-miniature.png`), "image/png");
    return;
  }
  const firstImg = state.images[0];
  if (firstImg) {
    const a = document.createElement("a");
    a.href = `/api/vyrola/images/file/${encodeURIComponent(firstImg.file)}`;
    a.download = firstImg.file;
    a.click();
    return;
  }
  notify(fr() ? "Aucune image ou vidéo chargée pour capturer une miniature." : "No video or image available to capture a thumbnail.");
}

async function loadSitevoryxDemo() {
  try {
    const aspect = $("#nx-format")?.value || "9:16";
    status(fr() ? "Chargement de l'exemple SITEVORYX…" : "Loading SITEVORYX example…");
    const demo = await api("/api/vyrola/demo/sitevoryx", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ aspect, render_clips: false }),
    }).then(r => r.json());
    setProjectId(demo.project_id || "demo-sitevoryx");
    setProjectTitle("SITEVORYX");
    state.scenarioId = "";
    state.scenario = { id: "demo-sitevoryx", title: demo.brand, scenes: demo.scenes || [] };
    state.sceneOutputs = {};
    state.lastExport = "";
    state.demoMeta = demo;
    selectCategory("pub");
    selectStyle("pub");
    selectDuration(String(Math.round(demo.total_duration || 22)));
    if ($("#nx-brand-terms")) $("#nx-brand-terms").value = "SITEVORYX";
    if ($("#nx-prompt-text")) {
      const txt = `${demo.description_fr}\n\n${(demo.hashtags || []).join(" ")}`;
      $("#nx-prompt-text").value = txt;
      $("#nx-prompt-count").textContent = `${txt.length} / 4000`;
    }
    setPreviewAspect(aspect, { syncFormat: true });
    await refreshProjects();
    setSaveState("saved");
    status("");
    notify(demo.slogan);
    showStep(2);
  } catch (err) {
    status("");
    notify(String(err?.message || err));
  }
}

async function undoRedo(kind) {
  if (!state.projectId) return;
  try {
    const data = await api(`/api/vyrola/projects/${encodeURIComponent(state.projectId)}/${kind}`, { method: "POST" }).then(r => r.json());
    if (data.scenario) {
      state.scenario = data.scenario;
      renderScenes();
      if (state.step === 4) renderRenders();
    }
    notify(kind === "undo" ? (fr() ? "Modification annulée." : "Undone.") : (fr() ? "Modification rétablie." : "Redone."));
  } catch (err) {
    notify(String(err?.message || err));
  }
}

// ------------------------------------------------------------------ modals
function openModal(kind, opts = {}) {
  document.querySelectorAll(".nx-modal-back").forEach(el => el.remove());
  const back = document.createElement("div");
  back.className = "nx-modal-back";
  const modal = document.createElement("div");
  modal.className = "nx-modal";
  modal.setAttribute("role", "dialog");
  modal.setAttribute("aria-modal", "true");
  const close = document.createElement("button");
  close.className = "close"; close.textContent = "✕"; close.setAttribute("aria-label", "Fermer");
  const onKey = e => { if (e.key === "Escape") dismiss(); };
  const dismiss = () => { document.removeEventListener("keydown", onKey); back.remove(); };
  close.onclick = dismiss;
  back.onclick = e => { if (e.target === back) dismiss(); };
  document.addEventListener("keydown", onKey);
  modal.append(close);
  back.append(modal);
  document.body.append(back);

  const views = {
    publish: async () => {
      modal.insertAdjacentHTML("beforeend", `<h3>Publier sur les réseaux sociaux</h3><p class="nx-muted">Chargement des plateformes officielles (2026)…</p>`);
      const data = await api("/api/vyrola/social/platforms").then(r => r.json());
      const curPlat = $("#nx-publish-platform")?.value || "youtube";
      const curTitle = ($("#nx-publish-title")?.value || state.projectTitle || "").trim();
      const curDesc = ($("#nx-publish-desc")?.value || "").trim();
      const curTags = ($("#nx-publish-tags")?.value || "").trim().split(/\s+/).filter(Boolean);
      const platforms = data.platforms || [];
      const optsHtml = platforms.map(p => `<option value="${esc(p.id)}" ${p.id === curPlat ? "selected" : ""}>${esc(p.label)} (${p.connected ? "connecté" : "mode assisté"})</option>`).join("");
      modal.innerHTML = "";
      modal.append(close);
      modal.insertAdjacentHTML("beforeend", `
        <h3>Publication sociale (API officielle ou mode assisté)</h3>
        <p class="nx-muted" style="font-size:12px">VYROLA ne publie jamais automatiquement sans votre confirmation explicite et n'affiche « Publié » qu'après confirmation réelle de la plateforme. Coffre jetons : <b>${esc(data.vault_backend || "local")}</b>.</p>
        <label class="nx-field"><span>Destination</span><select data-role="pub-plat">${optsHtml}</select></label>
        <div data-role="pub-info" class="nx-muted" style="font-size:11.5px;margin:6px 0 10px;padding:8px;border-radius:8px;background:rgba(15,23,42,.55)"></div>
        <label class="nx-field"><span>Titre</span><input type="text" data-role="pub-title" value="${esc(curTitle)}"></label>
        <label class="nx-field"><span>Description</span><textarea rows="3" data-role="pub-desc">${esc(curDesc)}</textarea></label>
        <label class="nx-field"><span>Hashtags</span><input type="text" data-role="pub-tags" value="${esc(curTags.join(" "))}"></label>
        <label class="nx-attest-row"><input type="checkbox" data-role="pub-ai" checked><span>Déclarer comme contenu généré / modifié par IA (recommandé EU AI Act)</span></label>
        <label class="nx-attest-row"><input type="checkbox" data-role="pub-rights"><span>Je confirme disposer des droits sur la vidéo, l'audio et les visuels.</span></label>
        <label class="nx-attest-row"><input type="checkbox" data-role="pub-confirm"><span>Je confirme explicitement préparer / déclencher cette publication.</span></label>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">
          <button type="button" class="nx-btn-primary" data-role="pub-go-assist">Préparer en mode assisté (gratuit)</button>
          <button type="button" class="nx-btn-ghost" data-role="pub-go-api">Envoyer via API officielle</button>
          <a class="nx-btn-ghost" data-role="pub-studio" target="_blank" rel="noopener noreferrer">Ouvrir la page officielle ↗</a>
        </div>
        <div data-role="pub-result" style="margin-top:10px;font-size:12px"></div>
      `);
      const sel = modal.querySelector('[data-role="pub-plat"]');
      const infoBox = modal.querySelector('[data-role="pub-info"]');
      const studioLink = modal.querySelector('[data-role="pub-studio"]');
      const resBox = modal.querySelector('[data-role="pub-result"]');
      const renderInfo = () => {
        const p = platforms.find(x => x.id === sel.value) || platforms[0];
        if (!p) return;
        infoBox.innerHTML = `<b>${esc(p.api_name)}</b><br>Compte : ${esc(p.account_type)}<br>Approbation : ${esc(p.approval_note_fr)}<br>Coût : ${esc(p.cost_note_fr)}<br>Quota : ${esc(p.quota_note_fr)}`;
        if (studioLink) studioLink.href = p.studio_url || "#";
      };
      sel?.addEventListener("change", renderInfo);
      renderInfo();
      const runPub = async preferAssisted => {
        const rights = Boolean(modal.querySelector('[data-role="pub-rights"]')?.checked);
        const confirm = Boolean(modal.querySelector('[data-role="pub-confirm"]')?.checked);
        const aiGen = Boolean(modal.querySelector('[data-role="pub-ai"]')?.checked);
        const title = modal.querySelector('[data-role="pub-title"]')?.value || "";
        const description = modal.querySelector('[data-role="pub-desc"]')?.value || "";
        const hashtags = (modal.querySelector('[data-role="pub-tags"]')?.value || "").split(/\s+/).filter(Boolean);
        const draftRes = await api("/api/vyrola/social/draft", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ project_id: state.projectId || "project", platform: sel.value, title, description, hashtags, ai_generated: aiGen }),
        }).then(r => r.json());
        const pubRes = await api("/api/vyrola/social/publish", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ draft_id: draftRes.draft.draft_id, explicit_user_confirmation: confirm, rights_attested: rights, prefer_assisted: preferAssisted }),
        }).then(r => r.json());
        if (pubRes.copy_all_text) { try { await copyToClipboard(pubRes.copy_all_text); } catch (_) {} }
        resBox.innerHTML = `<div style="padding:8px;border-radius:8px;background:${pubRes.published ? "rgba(34,197,94,.18)" : pubRes.ok ? "rgba(0,217,255,.14)" : "rgba(239,68,68,.18)"}">`
          + `<b>Statut : ${esc(pubRes.status || "inconnu")}</b><br>${esc(pubRes.message_fr || pubRes.error || "")}`
          + (pubRes.copy_all_text ? `<br><span class="nx-muted">Texte complet copié dans le presse-papiers.</span>` : "")
          + (pubRes.platform_url ? `<br><a href="${esc(pubRes.platform_url)}" target="_blank" rel="noopener noreferrer">${esc(pubRes.platform_url)}</a>` : "")
          + `</div>`;
      };
      modal.querySelector('[data-role="pub-go-assist"]')?.addEventListener("click", () => runPub(true));
      modal.querySelector('[data-role="pub-go-api"]')?.addEventListener("click", () => runPub(false));
    },
    wizard: async () => {
      modal.insertAdjacentHTML("beforeend", `<h3>Assistant d'installation &amp; paramètres</h3><p class="nx-muted">Détection matérielle réelle en cours…</p>`);
      const [plan, diag, fmCache] = await Promise.all([
        api("/api/vyrola/install/plan").then(r => r.json()),
        api("/api/vyrola/diagnostics").then(r => r.json()).catch(() => ({})),
        api("/api/vyrola/engines/fastmetal/cache").then(r => r.json()).catch(() => ({ entries: 0, mb: 0 })),
      ]);
      const hw = plan.machine || {};
      const fm = diag.fastmetal || {};
      const av = plan.av_conflict || fm.av_conflict;
      const isUnified = plan.memory_architecture === "unified" || hw.family === "mac_apple_silicon";
      const memHtml = isUnified
        ? (fr() ? `<b>Mémoire unifiée :</b> ${esc(plan.ram_gb || 0)} Go (pas de VRAM séparée)` : `<b>Unified memory:</b> ${esc(plan.ram_gb || 0)} GB (no separate VRAM)`)
        : `<b>RAM :</b> ${esc(plan.ram_gb || 0)} Go · <b>VRAM :</b> ${esc(plan.vram_gb || plan.amd_vram_gb || 0)} Go`;
      const mp = plan.memory_pressure || diag.memory_pressure || {};
      const mpLine = (mp.free_ram_pct != null)
        ? ` · <b>${fr() ? "Pression" : "Pressure"} :</b> ${esc(mp.free_ram_pct)}% ${fr() ? "libre" : "free"}, swap ${esc(mp.swap_used_mb ?? 0)} Mo`
        : "";
      const ollamaStatus = (plan.ollama_models || []).length
        ? `${esc(plan.ollama_models.join(", "))}${plan.ollama_running === false ? (fr() ? " (serveur arrêté)" : " (daemon stopped)") : ""}`
        : (plan.ollama_binary ? (fr() ? "installé, aucun modèle" : "installed, no models") : (fr() ? "non détecté" : "not detected"));
      const modelsHtml = (plan.recommended_models || []).map(m => `<tr>
        <td><b>${esc(m.name)}</b><br><small class="nx-muted">${esc(m.license)}</small></td>
        <td>${esc(m.size_gb)} Go<br><small class="nx-muted">disque ≥ ${esc(m.disk_gb)} Go</small></td>
        <td>${esc(fr() ? (m.status_fr || (m.already_present ? "Détecté · Réutilisé" : (m.fits_disk ? "À confirmer" : "Disque faible"))) : (m.status_en || (m.already_present ? "Detected · Reused" : "To confirm")))}</td>
        <td>${m.already_present ? "—" : `<button type="button" class="nx-media-btn" data-confirm-model="${esc(m.id)}">${fr() ? "Confirmer" : "Confirm"}</button>`}</td>
      </tr>`).join("");
      const engHtml = (plan.engine_install || []).map(e => `<tr>
        <td><b>${esc(e.engine)}</b></td>
        <td>${esc(humanStatus(e.status))}</td>
        <td>${(e.models || []).length ? esc(e.models.join(", ")) : "—"}</td>
      </tr>`).join("");
      modal.innerHTML = ""; modal.append(close);
      modal.insertAdjacentHTML("beforeend", `
        <h3>${fr() ? "Assistant d'installation — VYROLA ULTIMATE" : "Setup Wizard — VYROLA ULTIMATE"}</h3>
        <p class="nx-muted">${esc(fr() ? (plan.note_fr || "") : (plan.note_en || ""))}</p>
        <div class="nx-wizard-step">
          <h4>${fr() ? "1. Matériel & dépendances détectés" : "1. Detected hardware & dependencies"}</h4>
          <p style="font-size:12.5px"><b>Plateforme :</b> ${esc(hw.family || "")} · ${esc(hw.system || "")} ${esc(hw.machine || "")} · ${memHtml}${mpLine} · <b>${fr() ? "Disque libre" : "Free disk"} :</b> ${esc(plan.disk_free_gb || 0)} Go</p>
          <p class="nx-muted" style="margin-top:4px">Ollama : ${ollamaStatus} · FastVideo : ${esc(fm.repo || (fr() ? "non trouvé" : "not found"))} · Cache embeddings : ${esc(fmCache.entries || 0)} entrée(s) (${esc(fmCache.mb || 0)} Mo)</p>
          ${av?.both_installed ? `<p style="font-size:11.5px;color:#f59e0b;margin-top:4px">${esc(fr() ? av.note_fr : av.note_en)}</p>` : ""}
        </div>
        <div class="nx-wizard-step">
          <h4>2. Moteurs locaux (détection réelle)</h4>
          <table><tr><th>Moteur</th><th>Statut</th><th>Poids vérifiés</th></tr>${engHtml}</table>
        </div>
        <div class="nx-wizard-step">
          <h4>3. Modèles compatibles (aucun téléchargement sans autorisation · restant : ${esc(plan.total_download_gb)} Go)</h4>
          <table><tr><th>Modèle &amp; licence</th><th>Taille</th><th>État</th><th>Action</th></tr>${modelsHtml || `<tr><td colspan="4">Aucun modèle lourd recommandé sur cette machine.</td></tr>`}</table>
          <div id="nx-wizard-cmd"></div>
        </div>
        <div class="nx-wizard-step">
          <h4>4. Maintenance &amp; réparation</h4>
          <div class="nx-queue-actions">
            <button type="button" class="nx-media-btn" id="nx-wiz-repair">Rafraîchir / réparer</button>
            <button type="button" class="nx-media-btn" id="nx-wiz-purge-cache">Vider cache temporaire</button>
            <button type="button" class="nx-media-btn" id="nx-wiz-perf">Profil de performance</button>
            <button type="button" class="nx-media-btn" id="nx-wiz-models">Catalogue complet</button>
          </div>
          <p id="nx-wiz-out" class="nx-muted" style="margin-top:8px"></p>
        </div>
        <div class="nx-wizard-step" id="nx-wiz-compat-wrap">
          <h4 data-ui="platform.compat_title">5. Compatibilité plateformes (Mac / Windows)</h4>
          <p class="nx-muted" id="nx-wiz-nv-msg" style="font-size:12px">Chargement du diagnostic plateformes…</p>
          <div id="nx-wiz-compat-table" style="overflow-x:auto;font-size:11.5px;margin-top:6px"></div>
        </div>
        <div class="nx-wizard-step" id="nx-wiz-cloud-wrap">
          <h4 data-ui="cloud.title">6. Rendu cloud optionnel (désactivé par défaut)</h4>
          <p class="nx-muted" style="font-size:12px" data-ui="cloud.subtitle">Mode par défaut : 100 % local. Optionnel : aperçu TURBO local + rendu final PREMIUM sur votre propre GPU RunPod (aucun compte, aucun paiement intégré, application jamais exposée sur Internet).</p>
          <label style="display:flex;gap:8px;align-items:center;font-size:12.5px;margin:6px 0">
            <input type="checkbox" id="nx-cloud-enabled"> <span id="nx-cloud-mode-lbl">100 % local</span>
          </label>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:12px">
            <label>URL Pod RunPod<input type="url" id="nx-cloud-url" placeholder="https://xxxx-8000.proxy.runpod.net"></label>
            <label>GPU cible<select id="nx-cloud-tier">
              <option value="rtx_4090_24gb">RTX 4090 (24 Go)</option>
              <option value="a40_48gb">A40 (48 Go)</option>
              <option value="l40s_48gb">L40S (48 Go)</option>
              <option value="a100_80gb">A100 (80 Go)</option>
            </select></label>
            <label style="grid-column:span 2">Clé API RunPod (stockée localement, jamais affichée ni journalisée)
              <input type="password" id="nx-cloud-key" autocomplete="off" placeholder="Laisser vide pour ne pas modifier">
            </label>
          </div>
          <p style="margin-top:8px"><button type="button" class="nx-media-btn" id="nx-cloud-save">Enregistrer les réglages cloud</button> <span id="nx-cloud-msg" class="nx-muted" style="font-size:11.5px;margin-left:8px"></span></p>
        </div>
      `);
      modal.querySelectorAll("[data-confirm-model]").forEach(btn => {
        btn.onclick = async () => {
          if (!confirm("Confirmez-vous vouloir afficher la commande de téléchargement pour ce modèle (plusieurs Go) ?")) return;
          const r = await api("/api/vyrola/models/confirm", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ model_id: btn.dataset.confirmModel, confirmed: true }),
          }).then(x => x.json());
          const box = modal.querySelector("#nx-wizard-cmd");
          if (box) box.innerHTML = `<p style="font-size:12px;margin-top:8px">Commande avec reprise automatique :</p><code class="nx-cmd-box">${esc(r.install_cmd || r.next_fr || "")}</code>`;
        };
      });
      modal.querySelector("#nx-wiz-repair")?.addEventListener("click", async () => {
        const r = await api("/api/vyrola/install/repair", { method: "POST" }).then(x => x.json());
        const out = modal.querySelector("#nx-wiz-out");
        if (out) out.textContent = r.message_fr || "OK";
        refreshEngines();
      });
      modal.querySelector("#nx-wiz-purge-cache")?.addEventListener("click", async () => {
        const r = await api("/api/vyrola/cache/purge", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind: "temp" }) }).then(x => x.json());
        const out = modal.querySelector("#nx-wiz-out");
        if (out) out.textContent = `Cache temporaire vidé : ${r.removed || 0} entrée(s) (${Math.round((r.freed_bytes || 0) / 1024)} Ko).`;
      });
      modal.querySelector("#nx-wiz-perf")?.addEventListener("click", () => openModal("perf"));
      modal.querySelector("#nx-wiz-models")?.addEventListener("click", () => openModal("models"));
      api("/api/vyrola/platform/compatibility").then(r => r.json()).then(cd => {
        const msg = modal.querySelector("#nx-wiz-nv-msg");
        if (msg && cd?.nvidia_readiness) msg.textContent = cd.nvidia_readiness.message_fr || "";
        const tbl = modal.querySelector("#nx-wiz-compat-table");
        if (tbl && Array.isArray(cd?.matrix)) {
          tbl.innerHTML = `<table><tr><th>Fonction</th><th>Mac 16 Go</th><th>Windows NVIDIA</th><th>Linux CPU</th></tr>` +
            cd.matrix.map(r => `<tr><td>${esc(r.feature_fr)}</td><td>${esc(r.mac_m2_16gb)}</td><td>${esc(r.windows_nvidia)}</td><td>${esc(r.linux_cpu_sandbox)}</td></tr>`).join("") +
            `</table>`;
        }
      }).catch(() => {});
      api("/api/vyrola/cloud/status").then(r => r.json()).then(cs => {
        const cb = modal.querySelector("#nx-cloud-enabled");
        const lbl = modal.querySelector("#nx-cloud-mode-lbl");
        const url = modal.querySelector("#nx-cloud-url");
        const tier = modal.querySelector("#nx-cloud-tier");
        const msg = modal.querySelector("#nx-cloud-msg");
        if (cb) cb.checked = Boolean(cs?.enabled);
        if (lbl) lbl.textContent = cs?.label_fr || "100 % local";
        if (url && cs?.pod_url) url.value = cs.pod_url;
        if (tier && cs?.gpu_tier) tier.value = cs.gpu_tier;
        if (msg && cs?.key_configured) msg.textContent = `Clé enregistrée (${cs.key_masked}).`;
      }).catch(() => {});
      modal.querySelector("#nx-cloud-save")?.addEventListener("click", async () => {
        const body = {
          enabled: Boolean(modal.querySelector("#nx-cloud-enabled")?.checked),
          pod_url: (modal.querySelector("#nx-cloud-url")?.value || "").trim(),
          gpu_tier: modal.querySelector("#nx-cloud-tier")?.value || "rtx_4090_24gb",
        };
        const rawKey = (modal.querySelector("#nx-cloud-key")?.value || "").trim();
        if (rawKey) body.api_key = rawKey;
        const r = await api("/api/vyrola/cloud/settings", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
        }).then(x => x.json());
        const keyIn = modal.querySelector("#nx-cloud-key");
        if (keyIn) keyIn.value = "";
        const lbl = modal.querySelector("#nx-cloud-mode-lbl");
        if (lbl) lbl.textContent = r?.label_fr || "100 % local";
        const msg = modal.querySelector("#nx-cloud-msg");
        if (msg) msg.textContent = r?.key_configured ? `Enregistré (${r.key_masked}).` : "Enregistré (100 % local / aucune clé).";
      });
    },
    models: async () => {
      const data = await api("/api/vyrola/models").then(r => r.json());
      modal.insertAdjacentHTML("beforeend", `<h3>${fr() ? "Catalogue des modèles locaux" : "Local model catalog"}</h3>
        <p class="nx-muted">${esc(fr() ? (data.policy_fr || "") : (data.policy_en || ""))}</p>
        <table><tr><th>${fr() ? "Modèle" : "Model"}</th><th>${fr() ? "Taille" : "Size"}</th><th>${fr() ? "Licence" : "License"}</th><th>${fr() ? "Statut" : "Status"}</th></tr>
        ${(data.models || []).map(m => `<tr><td><b>${esc(m.name)}</b>${m.downloaded ? ` <small style="color:#00E5A0">· ${fr() ? "Détecté" : "Detected"}</small>` : ""}</td><td>${esc(m.size_gb)} Go</td><td>${esc(m.license)}</td><td>${esc(fr() ? (m.test_status_label_fr || humanStatus(m.test_status)) : (m.test_status_label_en || humanStatus(m.test_status)))}</td></tr>`).join("")}</table>`);
    },
    projects: async () => {
      const data = await api("/api/vyrola/projects").then(r => r.json());
      const rows = (data.projects || []).map(p => `<tr>
        <td><b>${esc(p.title || p.id)}</b></td>
        <td>${esc(p.step || "")}</td>
        <td>${esc(p.settings?.format || "—")}</td>
        <td class="nx-project-actions">
          <button type="button" class="nx-media-btn" data-open-proj="${esc(p.id)}">Ouvrir</button>
          <button type="button" class="nx-media-btn" data-del-proj="${esc(p.id)}">Supprimer</button>
        </td></tr>`).join("");
      modal.insertAdjacentHTML("beforeend", `<h3>Mes projets</h3>
        <p style="margin:10px 0"><button type="button" class="nx-btn-primary" id="nx-new-proj" style="padding:8px 14px;font-size:12.5px">+ Nouveau projet</button></p>
        <table><tr><th>Titre</th><th>Étape</th><th>Format</th><th>Actions</th></tr>
        ${rows || `<tr><td colspan="4" class="nx-muted">Aucun projet enregistré.</td></tr>`}</table>`);
      modal.querySelector("#nx-new-proj")?.addEventListener("click", () => { dismiss(); startFreshProject({ confirmIfDirty: false }); });
      modal.querySelectorAll("[data-open-proj]").forEach(b => b.onclick = async () => { await resumeProject(b.dataset.openProj); dismiss(); });
      modal.querySelectorAll("[data-del-proj]").forEach(b => b.onclick = async () => {
        if (!confirm("Supprimer ce projet ?")) return;
        await deleteProject(b.dataset.delProj);
        openModal("projects");
      });
    },
    storyboards: async () => {
      const data = await api("/api/vyrola/scenarios").then(r => r.json()).catch(() => ({ scenarios: [] }));
      const rows = (data.scenarios || []).map(s => `<tr>
        <td><b>${esc(s.title || s.id)}</b></td><td>${esc(s.scene_count)} scène(s)</td>
        <td><button type="button" class="nx-media-btn" data-open-scn="${esc(s.id)}">Charger</button></td></tr>`).join("");
      modal.insertAdjacentHTML("beforeend", `<h3>Storyboards enregistrés</h3>
        <table><tr><th>Titre</th><th>Scènes</th><th>Action</th></tr>
        ${rows || `<tr><td colspan="3" class="nx-muted">Aucun storyboard enregistré.</td></tr>`}</table>`);
      modal.querySelectorAll("[data-open-scn]").forEach(b => b.onclick = async () => {
        const res = await api(`/api/vyrola/scenarios/${encodeURIComponent(b.dataset.openScn)}`).then(r => r.json());
        state.scenarioId = res.id; state.scenario = res.scenario;
        setProjectTitle(res.scenario?.title || "Storyboard");
        dismiss(); showStep(2);
      });
    },
    library: async () => {
      await refreshImageLibrary();
      modal.insertAdjacentHTML("beforeend", `<h3>Bibliothèque médias</h3>
        <p class="nx-muted">Vos originaux sont conservés sans modification.</p>
        <div class="nx-queue-actions" style="margin:12px 0">
          <button type="button" class="nx-media-btn" id="nx-m-up-img">+ Importer des images</button>
          <button type="button" class="nx-media-btn" id="nx-m-up-vid">+ Importer une vidéo</button>
          <button type="button" class="nx-media-btn" id="nx-m-up-aud">+ Importer une musique</button>
          <button type="button" class="nx-media-btn" id="nx-m-gen-img">Générer une image IA</button>
        </div>
        <div class="nx-scene-grid">${state.images.map(img => `
          <div class="nx-scene">
            <div class="imgbox"><img src="/api/vyrola/images/file/${encodeURIComponent(img.thumbnail || img.file)}" alt=""></div>
            <div class="meta-line">${esc(img.file)}</div>
            <div class="nx-scene-btns">
              <button type="button" data-prev-img="${esc(img.file)}">Aperçu</button>
              <button type="button" class="is-danger" data-del-img="${esc(img.file)}">Supprimer</button>
            </div>
          </div>`).join("") || `<p class="nx-muted">Aucune image importée.</p>`}</div>`);
      modal.querySelector("#nx-m-up-img")?.addEventListener("click", () => { dismiss(); $("#nx-image-input")?.click(); });
      modal.querySelector("#nx-m-up-vid")?.addEventListener("click", () => { dismiss(); $("#nx-video-input")?.click(); });
      modal.querySelector("#nx-m-up-aud")?.addEventListener("click", () => { dismiss(); $("#nx-audio-input")?.click(); });
      modal.querySelector("#nx-m-gen-img")?.addEventListener("click", () => openModal("imagegen"));
      modal.querySelectorAll("[data-prev-img]").forEach(b => b.onclick = () => {
        loadPreviewImage(`/api/vyrola/images/file/${encodeURIComponent(b.dataset.prevImg)}`, "MÉDIA", b.dataset.prevImg);
        dismiss();
      });
      modal.querySelectorAll("[data-del-img]").forEach(b => b.onclick = async () => {
        await api(`/api/vyrola/images/${encodeURIComponent(b.dataset.delImg)}`, { method: "DELETE" });
        await refreshImageLibrary(); openModal("library");
      });
    },
    templates: async () => {
      modal.insertAdjacentHTML("beforeend", `<h3>Modèles &amp; styles</h3>
        <p class="nx-muted">Choisissez un point de départ ou explorez le catalogue des modèles IA locaux.</p>
        <div class="nx-wizard-step">
          <h4>Exemple prêt à l'emploi</h4>
          <p class="nx-muted">Projet publicitaire complet SITEVORYX (5 scènes, narration FR, sous-titres, slogan exact).</p>
          <p style="margin-top:8px"><button type="button" class="nx-btn-primary" id="nx-t-sitevoryx" style="padding:8px 14px;font-size:12.5px">Charger SITEVORYX</button></p>
        </div>
        <div class="nx-wizard-step">
          <h4>Styles visuels</h4>
          <div class="nx-scene-grid">${STYLES.map(s => `<div class="nx-scene">
            <div style="display:flex;align-items:center;gap:10px">
              <span class="nx-style-swatch" style="background:${s.grad}">${s.thumb ? `<img src="${s.thumb}" alt="">` : ""}</span>
              <div><b>${esc(s.fr)}</b><div class="meta-line">${esc(s.descFr)}</div></div>
            </div>
            <div class="nx-scene-btns"><button type="button" data-pick-style="${s.id}">Appliquer</button></div>
          </div>`).join("")}</div>
        </div>
        <div class="nx-wizard-step" id="nx-lora-style-box">
          <h4 data-ui="lora.title">Style Vyrola (LoRA · optionnel)</h4>
          <p class="nx-muted" style="font-size:12px" data-ui="lora.subtitle">Désactivé par défaut. Aucun téléchargement ni entraînement automatique. Le mot-clé déclencheur est ajouté automatiquement au prompt.</p>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:8px">
            <select id="nx-lora-select" style="min-width:240px"><option value="">Aucun (désactivé)</option></select>
            <label style="font-size:12px"><span data-ui="lora.strength">Force</span> : <b id="nx-lora-strength-val">0.70</b>
              <input type="range" id="nx-lora-strength" min="0" max="1" step="0.05" value="0.70" disabled>
            </label>
          </div>
          <p class="nx-muted" id="nx-lora-status" style="font-size:11.5px;margin-top:6px"></p>
        </div>
        <p><button type="button" class="nx-media-btn" id="nx-t-models">Voir les modèles IA locaux</button></p>`);
      modal.querySelector("#nx-t-sitevoryx")?.addEventListener("click", () => { dismiss(); loadSitevoryxDemo(); });
      modal.querySelector("#nx-t-models")?.addEventListener("click", () => openModal("models"));
      modal.querySelectorAll("[data-pick-style]").forEach(b => b.onclick = () => {
        selectStyle(b.dataset.pickStyle); dismiss(); showStep(1);
      });
      try {
        const curEng = $("#nx-engine")?.value || "auto";
        const curMode = ($("#nx-mode")?.value || state.mode || "auto").toLowerCase();
        const ld = await api(`/api/vyrola/loras?engine=${encodeURIComponent(curEng)}&mode=${encodeURIComponent(curMode)}`).then(r => r.json());
        const sel = modal.querySelector("#nx-lora-select");
        const rng = modal.querySelector("#nx-lora-strength");
        const sval = modal.querySelector("#nx-lora-strength-val");
        const stEl = modal.querySelector("#nx-lora-status");
        if (sel && Array.isArray(ld.loras)) {
          const byId = {};
          ld.loras.forEach(item => {
            byId[item.id] = item;
            const o = document.createElement("option");
            o.value = item.id;
            o.disabled = !item.compatible || !item.installed;
            o.textContent = `${item.name_fr}${!item.compatible ? " [incompatible]" : (!item.installed ? " [non entraîné]" : "")}`;
            sel.appendChild(o);
          });
          if (state.selectedLora?.id && byId[state.selectedLora.id]?.compatible && byId[state.selectedLora.id]?.installed) {
            sel.value = state.selectedLora.id;
            if (rng) { rng.value = String(state.selectedLora.strength ?? 0.7); rng.disabled = false; }
            if (sval) sval.textContent = Number(rng?.value || 0.7).toFixed(2);
          }
          const syncLora = () => {
            const it = byId[sel.value];
            if (!it) {
              state.selectedLora = null;
              if (rng) rng.disabled = true;
              if (stEl) stEl.textContent = ld.policy_fr || "";
              return;
            }
            if (rng) rng.disabled = false;
            state.selectedLora = { id: it.id, strength: Number(rng?.value || it.default_strength), trigger_word: it.trigger_word };
            if (stEl) stEl.textContent = `${it.badge_fr} · Mot-clé : ${it.trigger_word}`;
          };
          sel.onchange = syncLora;
          if (rng) rng.oninput = () => { if (sval) sval.textContent = Number(rng.value).toFixed(2); syncLora(); };
          syncLora();
        }
      } catch {}
    },
    history: async () => {
      const [projs, srcs] = await Promise.all([
        api("/api/vyrola/projects").then(r => r.json()).catch(() => ({ projects: [] })),
        api("/api/vyrola/exports/sources").then(r => r.json()).catch(() => ({ sources: [] })),
      ]);
      modal.insertAdjacentHTML("beforeend", `<h3>Historique</h3>
        <div class="nx-queue-actions" style="margin:10px 0">
          <button type="button" class="nx-media-btn" id="nx-h-undo">↩ Annuler (projet actif)</button>
          <button type="button" class="nx-media-btn" id="nx-h-redo">↪ Rétablir</button>
        </div>
        <div class="nx-wizard-step">
          <h4>Exports &amp; rendus récents</h4>
          <table><tr><th>Fichier</th><th>Dossier</th><th>Taille</th><th>Action</th></tr>
          ${(srcs.sources || []).slice(0, 15).map(s => `<tr>
            <td>${esc(s.name)}</td><td>${esc(s.folder)}</td><td>${esc(fmtBytes(s.bytes))}</td>
            <td>${s.folder.includes("export") ? `<a class="nx-media-btn" href="/api/vyrola/exports/${encodeURIComponent(basename(s.path))}?download=true" download>Télécharger</a>` : "—"}</td>
          </tr>`).join("") || `<tr><td colspan="4" class="nx-muted">Aucun fichier pour le moment.</td></tr>`}</table>
        </div>
        <div class="nx-wizard-step">
          <h4>Projets récents</h4>
          <table><tr><th>Titre</th><th>Étape</th><th>Action</th></tr>
          ${(projs.projects || []).slice(0, 10).map(p => `<tr><td>${esc(p.title || p.id)}</td><td>${esc(p.step || "")}</td><td><button type="button" class="nx-media-btn" data-open-proj="${esc(p.id)}">Ouvrir</button></td></tr>`).join("")}</table>
        </div>`);
      modal.querySelector("#nx-h-undo")?.addEventListener("click", () => undoRedo("undo"));
      modal.querySelector("#nx-h-redo")?.addEventListener("click", () => undoRedo("redo"));
      modal.querySelectorAll("[data-open-proj]").forEach(b => b.onclick = async () => { await resumeProject(b.dataset.openProj); dismiss(); });
    },
    imagegen: async () => {
      const [st, engSt, refsData] = await Promise.all([
        api("/api/vyrola/image-gen/status").then(r => r.json()),
        api("/api/vyrola/image-engine/status").then(r => r.json()).catch(() => ({})),
        api("/api/vyrola/references").then(r => r.json()).catch(() => ({ references: [] })),
      ]);
      const imgOpts = (state.images || []).map(im => `<option value="${esc(im.file)}">${esc(im.file)}</option>`).join("");
      const refOpts = (refsData.references || []).filter(r => r.image_path).map(r =>
        `<option value="${esc(r.image_path)}">[${esc(r.category)}] ${esc(r.name)}</option>`).join("");
      const workerUp = Boolean(engSt?.worker?.running);
      modal.insertAdjacentHTML("beforeend", `<h3>${fr() ? "Générateur d'images IA local (MAGIC IMAGE ENGINE)" : "Local AI image generator (MAGIC IMAGE ENGINE)"}</h3>
        <p class="nx-muted">${st.available
          ? (fr() ? `Moteur local détecté (Apache-2.0 uniquement · worker persistant : ${workerUp ? "actif" : "prêt"} · Flux2KVCache OFF par défaut).`
                  : `Local engine detected (Apache-2.0 only · persistent worker: ${workerUp ? "active" : "ready"} · Flux2KVCache OFF by default).`)
          : (fr() ? "Aucun moteur d'image IA local (mflux / ComfyUI / sd-cli) détecté — VYROLA ne fabrique jamais de fausse image à la place."
                  : "No local AI image engine (mflux / ComfyUI / sd-cli) detected — VYROLA never fakes images.")}</p>
        <textarea data-role="prompt" rows="3" style="width:100%;margin:10px 0;padding:10px" placeholder="Décrivez l'image clé…">${esc(opts.prompt || "")}</textarea>
        <div class="nx-queue-actions" style="flex-wrap:wrap;gap:8px">
          <select data-role="model" class="nx-text-input">
            <option value="flux2_klein_4b">FLUX.2 [klein] 4B (Apache-2.0)</option>
            <option value="z_image_turbo">Z-Image-Turbo (Apache-2.0)</option>
          </select>
          <select data-role="mode" class="nx-text-input">
            <option value="auto">AUTO</option>
            <option value="express">EXPRESS</option>
            <option value="turbo">TURBO</option>
            <option value="premium">PREMIUM (natif verrouillé)</option>
            <option value="cinema">CINEMA (natif verrouillé)</option>
          </select>
          <select data-role="ref" class="nx-text-input">
            <option value="">${fr() ? "Sans référence (T2I)" : "No reference (T2I)"}</option>
            ${imgOpts}${refOpts}
          </select>
          <label style="display:flex;align-items:center;gap:5px;font-size:12px"><input type="checkbox" data-role="draft"> ${fr() ? "Brouillon rapide" : "Fast draft"}</label>
        </div>
        <div class="nx-queue-actions" style="margin-top:8px;flex-wrap:wrap;gap:8px">
          <button type="button" class="nx-btn-primary" data-role="run" style="padding:8px 14px;font-size:12.5px" ${st.available ? "" : "disabled"}>${fr() ? "Générer (hors ligne)" : "Generate (offline)"}</button>
          <button type="button" class="nx-btn-secondary" data-role="refine" style="padding:8px 12px;font-size:12px" ${st.available ? "" : "disabled"}>${fr() ? "Raffiner en natif" : "Refine native"}</button>
          <button type="button" class="nx-btn-ghost" data-role="preencode" style="padding:8px 12px;font-size:12px" ${st.available ? "" : "disabled"}>${fr() ? "Pré-encoder le storyboard" : "Pre-encode storyboard"}</button>
        </div>
        <p data-role="status" class="nx-muted" style="margin-top:8px"></p>`);
      const q = sel => modal.querySelector(`[data-role="${sel}"]`);
      const runImg = async ({ isRefine = false } = {}) => {
        const out = q("status");
        const p = (q("prompt")?.value || "").trim();
        if (!p) return;
        const { width, height, format } = currentDimensions();
        const mode = q("mode")?.value || "auto";
        const draft = !isRefine && Boolean(q("draft")?.checked);
        const refVal = q("ref")?.value || "";
        if (out) out.textContent = isRefine
          ? (fr() ? "Raffinage haute fidélité en cours…" : "Refining at native resolution…")
          : (fr() ? "Génération en cours…" : "Generating…");
        const url = isRefine ? "/api/vyrola/image-engine/refine" : "/api/vyrola/image-gen/generate";
        const r = await api(url, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            prompt: p, model_id: q("model")?.value || "flux2_klein_4b",
            mode: isRefine ? (mode === "cinema" ? "cinema" : "premium") : mode,
            aspect: format, draft,
            width: Math.min(width, 1024), height: Math.min(height, 1024),
            reference_image: refVal, allow_download: false,
          }),
        }).then(x => x.json());
        if (r.ok) {
          const dt = r.total_s ?? r.render_seconds ?? "?";
          if (out) out.textContent = `${fr() ? "Image créée" : "Image created"} : ${r.file} (${dt} s${draft ? " · brouillon" : ""}${isRefine ? " · natif" : ""})`;
          await refreshImageLibrary();
          loadPreviewImage(`/api/vyrola/images/file/${encodeURIComponent(r.file)}`, isRefine ? "IMAGE NATIF" : (draft ? "BROUILLON IA" : "IMAGE IA"), r.file);
        } else if (out) {
          out.textContent = r.message_fr || r.message_en || r.error || "Échec";
        }
      };
      q("run")?.addEventListener("click", () => runImg({ isRefine: false }));
      q("refine")?.addEventListener("click", () => runImg({ isRefine: true }));
      q("preencode")?.addEventListener("click", async () => {
        const out = q("status");
        const prompts = (state.scenario?.scenes || []).map(s => s.prompt || s.action || "").filter(Boolean);
        if (!prompts.length) {
          const cur = (q("prompt")?.value || "").trim();
          if (cur) prompts.push(cur);
        }
        if (!prompts.length) return;
        if (out) out.textContent = fr() ? `Pré-encodage de ${prompts.length} prompt(s)…` : `Pre-encoding ${prompts.length} prompt(s)…`;
        const r = await api("/api/vyrola/image-engine/preencode", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompts, mode: q("mode")?.value || "auto" }),
        }).then(x => x.json());
        if (out) out.textContent = r.skipped
          ? (fr() ? `Ignoré : ${r.reason}` : `Skipped: ${r.reason}`)
          : (fr() ? `Pré-encodés : ${r.encoded} · cache : ${r.cache_hits} (${r.elapsed_s} s)` : `Encoded: ${r.encoded} · cached: ${r.cache_hits} (${r.elapsed_s} s)`);
      });
    },
    references: async () => {
      const catLabelsFr = {
        character: "Personnage", face: "Visage", clothes: "Vêtements", animal: "Animal",
        vehicle: "Véhicule", product: "Produit", object: "Objet", decor: "Décor",
        lighting: "Lumière", palette: "Couleurs", motion: "Mouvement",
      };
      let activeCat = "all";
      const pid = state.projectId || "global";
      modal.insertAdjacentHTML("beforeend", `<h3>${fr() ? "Bibliothèque de références (11 catégories)" : "Reference library (11 categories)"}</h3>
        <p class="nx-muted">${fr() ? "Verrouillez vos visuels clés (visages, tenues, produits, véhicules, décors, lumières) pour maintenir la continuité entre les scènes." : "Lock key visuals (faces, outfits, products, vehicles, sets, lighting) to keep continuity across scenes."}</p>
        <form data-role="form" class="nx-ref-form">
          <input type="text" data-role="name" class="nx-text-input" placeholder="${fr() ? "Nom (ex. Veste rouge)" : "Name"}" required>
          <select data-role="cat" class="nx-text-input"></select>
          <input type="text" data-role="desc" class="nx-text-input" placeholder="${fr() ? "Description courte" : "Short description"}">
          <input type="file" data-role="file" accept="image/png,image/jpeg,image/webp">
          <button type="submit" class="nx-btn-primary" style="padding:7px 12px;font-size:12px">${fr() ? "Ajouter" : "Add"}</button>
        </form>
        <div data-role="tabs" class="nx-ref-tabs"></div>
        <div data-role="grid" class="nx-ref-grid"><p class="nx-muted">${fr() ? "Chargement…" : "Loading…"}</p></div>`);
      const q = sel => modal.querySelector(`[data-role="${sel}"]`);
      const loadRefs = async () => {
        const data = await api("/api/vyrola/references").then(r => r.json());
        const cats = data.categories || Object.keys(catLabelsFr);
        const sel = q("cat");
        if (sel && !sel.options.length) {
          sel.innerHTML = cats.map(c => `<option value="${esc(c)}">${esc(fr() ? (catLabelsFr[c] || c) : c)}</option>`).join("");
        }
        const tabs = q("tabs");
        if (tabs) {
          tabs.innerHTML = [`<button type="button" class="nx-ref-tab${activeCat === "all" ? " is-active" : ""}" data-cat="all">${fr() ? "Toutes" : "All"} (${(data.references || []).length})</button>`]
            .concat(cats.map(c => {
              const cnt = (data.references || []).filter(r => r.category === c).length;
              return `<button type="button" class="nx-ref-tab${activeCat === c ? " is-active" : ""}" data-cat="${esc(c)}">${esc(fr() ? (catLabelsFr[c] || c) : c)} (${cnt})</button>`;
            })).join("");
          tabs.querySelectorAll("[data-cat]").forEach(b => b.onclick = () => { activeCat = b.dataset.cat; loadRefs(); });
        }
        const items = (data.references || []).filter(r => activeCat === "all" || r.category === activeCat);
        const grid = q("grid");
        if (!grid) return;
        if (!items.length) {
          grid.innerHTML = `<p class="nx-muted">${fr() ? "Aucune référence dans cette catégorie." : "No references in this category."}</p>`;
          return;
        }
        grid.innerHTML = items.map(r => {
          const sw = (r.palette_hex || []).slice(0, 5).map(h => `<i style="background:${esc(h)}" title="${esc(h)}"></i>`).join("");
          return `<div class="nx-ref-card">
            ${r.image_url ? `<img src="${esc(r.image_url)}" alt="${esc(r.name)}">` : ""}
            <b>${esc(r.name)}</b>
            <small class="nx-muted">${esc(fr() ? (catLabelsFr[r.category] || r.category) : r.category)}</small>
            ${r.description ? `<span>${esc(r.description)}</span>` : ""}
            ${sw ? `<div class="nx-ref-swatches">${sw}</div>` : ""}
            <button type="button" class="nx-btn-ghost nx-btn-xs" data-del-ref="${esc(r.id)}">${fr() ? "Supprimer" : "Delete"}</button>
          </div>`;
        }).join("");
        grid.querySelectorAll("[data-del-ref]").forEach(b => b.onclick = async () => {
          await api(`/api/vyrola/references/${encodeURIComponent(b.dataset.delRef)}`, { method: "DELETE" });
          loadRefs();
        });
      };
      q("form")?.addEventListener("submit", async e => {
        e.preventDefault();
        const fd = new FormData();
        fd.append("name", (q("name")?.value || "").trim());
        fd.append("category", q("cat")?.value || "object");
        fd.append("project_id", pid);
        fd.append("description", (q("desc")?.value || "").trim());
        fd.append("locked", "true");
        const f = q("file")?.files?.[0];
        if (f) fd.append("file", f);
        const res = await api("/api/vyrola/references/upload", { method: "POST", body: fd }).then(r => r.json());
        if (res.ok) {
          q("form").reset();
          loadRefs();
          notify(fr() ? "Référence ajoutée." : "Reference added.");
        } else {
          notify(res.detail || (fr() ? "Erreur lors de l'ajout." : "Upload failed."));
        }
      });
      await loadRefs();
    },
    continuity: async () => {
      const pid = state.projectId || "project";
      const scenes = state.scenario?.scenes || [];
      modal.insertAdjacentHTML("beforeend", `<h3>${fr() ? "Inspection visuelle de continuité" : "Visual continuity inspection"}</h3>
        <p class="nx-muted">${fr() ? "Les scores PSNR/SSIM sont uniquement auxiliaires : inspectez visuellement vos personnages, véhicules, produits, textes (ex. SITEVORYX) et décors avant d'approuver." : "PSNR/SSIM scores are auxiliary only: visually inspect characters, vehicles, products, text, and sets before approving."}</p>
        <div class="nx-queue-actions" style="margin:8px 0">
          <button type="button" class="nx-btn-primary" data-role="build" style="padding:7px 14px;font-size:12px">${fr() ? "Générer la planche d'inspection (PNG + HTML)" : "Build inspection pack (PNG + HTML)"}</button>
          <a data-role="open-html" class="nx-download-btn" target="_blank" rel="noopener" hidden>${fr() ? "Ouvrir le rapport HTML" : "Open HTML report"}</a>
        </div>
        <div data-role="sheet"></div>
        <div data-role="list" class="nx-inspect-list"></div>`);
      const q = sel => modal.querySelector(`[data-role="${sel}"]`);
      const [refsData, revData] = await Promise.all([
        api("/api/vyrola/references").then(r => r.json()).catch(() => ({ references: [] })),
        api(`/api/vyrola/continuity/reviews/${encodeURIComponent(pid)}`).then(r => r.json()).catch(() => ({ reviews: {} })),
      ]);
      let reviews = revData.reviews || {};
      const renderRows = () => {
        const list = q("list");
        if (!list) return;
        if (!scenes.length) {
          list.innerHTML = `<p class="nx-muted">${fr() ? "Créez d'abord un storyboard pour inspecter vos scènes." : "Create a storyboard first to inspect scenes."}</p>`;
          return;
        }
        list.innerHTML = scenes.map(sc => {
          const sid = sc.scene_id || `sc-${String(sc.index + 1).padStart(3, "0")}`;
          const v = reviews[sid]?.verdict || "pending";
          const cls = v === "approved" ? "is-approved" : (v === "needs_regen" ? "is-regen" : "");
          return `<div class="nx-inspect-row ${cls}">
            <span><b>${esc(sid)}</b> · ${esc((sc.title || sc.action || "").slice(0, 80))} <small class="nx-muted">[${esc(v)}]</small></span>
            <span style="display:flex;gap:6px">
              <button type="button" class="nx-btn-ghost nx-btn-xs" data-verdict="approved" data-sid="${esc(sid)}">✓ ${fr() ? "Approuver" : "Approve"}</button>
              <button type="button" class="nx-btn-ghost nx-btn-xs" data-verdict="needs_regen" data-sid="${esc(sid)}">↻ ${fr() ? "À régénérer" : "Needs regen"}</button>
            </span>
          </div>`;
        }).join("");
        list.querySelectorAll("[data-verdict]").forEach(b => b.onclick = async () => {
          const sid = b.dataset.sid;
          const verdict = b.dataset.verdict;
          const r = await api("/api/vyrola/continuity/review", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ project_id: pid, scene_id: sid, verdict }),
          }).then(x => x.json());
          if (r.reviews) reviews = r.reviews;
          if (verdict === "needs_regen" && state.projectId) {
            await api(`/api/vyrola/parallel/${encodeURIComponent(state.projectId)}/invalidate/${encodeURIComponent(sid)}`, {
              method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ include_image: true, include_video: true }),
            }).catch(() => {});
          }
          renderRows();
        });
      };
      q("build")?.addEventListener("click", async () => {
        const firstRef = (refsData.references || []).find(r => r.image_path);
        const items = scenes.map(sc => {
          const sid = sc.scene_id || `sc-${String(sc.index + 1).padStart(3, "0")}`;
          const imgRec = imageRecordFor(sc);
          return {
            scene_id: sid, category: "scene", label: sc.title || sid,
            reference_image: firstRef ? firstRef.image_path : "",
            generated_image: imgRec ? imgRec.file : "",
            prompt: sc.prompt || sc.action || "",
            verdict: reviews[sid]?.verdict || "pending",
          };
        });
        const pack = await api("/api/vyrola/continuity/inspect-pack", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ project_id: pid, title: state.projectTitle || pid, items }),
        }).then(r => r.json());
        const link = q("open-html");
        if (link && pack.html_url) { link.href = pack.html_url; link.hidden = false; }
        const sheet = q("sheet");
        if (sheet && pack.sheet_url) {
          sheet.innerHTML = `<img src="${esc(pack.sheet_url)}?t=${Date.now()}" alt="Planche d'inspection" style="width:100%;max-height:260px;object-fit:contain;border-radius:8px;border:1px solid rgba(148,163,184,0.3);margin-top:6px">`;
        }
      });
      renderRows();
    },
    langlayers: async () => {
      const [layersRes, mlRes] = await Promise.all([
        api("/api/vyrola/multilingual/layers").then(r => r.json()).catch(() => ({ layers: {} })),
        api("/api/vyrola/multilingual").then(r => r.json()).catch(() => ({})),
      ]);
      const catalog = currentCatalog().length ? currentCatalog()
        : (mlRes?.audit?.active_languages || ["fr", "en"]).map(c => ({ code: c, native_name: c.toUpperCase() }));
      const cur = layersRes.layers || {};
      const rows = [
        ["ui", fr() ? "Interface (UI)" : "Interface (UI)"],
        ["content", fr() ? "Contenu / scénario" : "Content / script"],
        ["narration", fr() ? "Narration / voix off" : "Narration / voiceover"],
        ["descriptions", fr() ? "Descriptions publication" : "Publish descriptions"],
        ["hashtags", fr() ? "Hashtags" : "Hashtags"],
      ];
      const optsHtml = sel => catalog.map(it =>
        `<option value="${esc(it.code)}"${it.code === sel ? " selected" : ""}>${esc(it.code.toUpperCase())} — ${esc(it.native_name || it.english_name || it.code)}</option>`).join("");
      modal.insertAdjacentHTML("beforeend", `<h3>${fr() ? "5 couches de langue indépendantes" : "5 independent language layers"}</h3>
        <p class="nx-muted">${fr() ? "Choisissez séparément la langue de l'interface, du contenu, de la voix, des descriptions et des hashtags (12 langues vérifiées, RTL automatique pour l'arabe)." : "Configure UI, content, voice, descriptions, and hashtags independently across all 12 verified languages (automatic RTL for Arabic)."}</p>
        <div class="nx-layer-grid">
          ${rows.map(([k, lbl]) => `<div class="nx-layer-row"><label>${esc(lbl)}</label><select class="nx-text-input" data-layer="${esc(k)}">${optsHtml(cur[k] || "fr")}</select></div>`).join("")}
        </div>
        <div class="nx-queue-actions">
          <button type="button" class="nx-btn-primary" data-role="save" style="padding:8px 16px;font-size:12.5px">${fr() ? "Enregistrer les 5 couches" : "Save 5 layers"}</button>
        </div>`);
      modal.querySelector('[data-role="save"]')?.addEventListener("click", async () => {
        const payload = {};
        modal.querySelectorAll("[data-layer]").forEach(s => { payload[s.dataset.layer] = s.value; });
        const saved = await api("/api/vyrola/multilingual/layers", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ layers: payload }),
        }).then(r => r.json());
        state.langLayers = saved.layers || payload;
        if (state.langLayers.ui && state.langLayers.ui !== (currentLang() || "").slice(0, 2)) {
          await loadLanguage(state.langLayers.ui);
        }
        notify(fr() ? "Couches de langue enregistrées." : "Language layers saved.");
        dismiss();
      });
    },
    refine: async () => {
      const scenes = state.scenario?.scenes || [];
      if (!scenes.length || !state.projectId) {
        modal.insertAdjacentHTML("beforeend", `<h3>${fr() ? "Raffinage sélectif" : "Selective refine"}</h3><p class="nx-muted">${fr() ? "Aucune scène à raffiner." : "No scenes to refine."}</p>`);
        return;
      }
      modal.insertAdjacentHTML("beforeend", `<h3>${fr() ? "Raffinage sélectif (Brouillon → Natif)" : "Selective refine (Draft → Native)"}</h3>
        <p class="nx-muted">${fr() ? "Sélectionnez uniquement les scènes validées à relancer en résolution native verrouillée (PREMIUM ou CINEMA)." : "Select only approved scenes to re-render at locked native resolution (PREMIUM or CINEMA)."}</p>
        <div style="margin:10px 0">
          <select data-role="mode" class="nx-text-input">
            <option value="premium">PREMIUM (${fr() ? "résolution native, 512 tokens" : "native res, 512 tokens"})</option>
            <option value="cinema">CINEMA (${fr() ? "qualité maximale, libx264 logiciel" : "max quality, software libx264"})</option>
          </select>
        </div>
        <div class="nx-inspect-list">
          ${scenes.map(sc => {
            const sid = sc.scene_id || `sc-${String(sc.index + 1).padStart(3, "0")}`;
            return `<label class="nx-inspect-row"><span><input type="checkbox" data-ref-sid="${esc(sid)}" checked> <b>${esc(sid)}</b> · ${esc((sc.title || sc.action || "").slice(0, 70))}</span></label>`;
          }).join("")}
        </div>
        <div class="nx-queue-actions" style="margin-top:10px">
          <button type="button" class="nx-btn-primary" data-role="go" style="padding:8px 16px;font-size:12.5px">${fr() ? "Raffiner les scènes sélectionnées" : "Refine selected scenes"}</button>
        </div>`);
      modal.querySelector('[data-role="go"]')?.addEventListener("click", async () => {
        const sids = [...modal.querySelectorAll("[data-ref-sid]:checked")].map(c => c.dataset.refSid);
        if (!sids.length) return;
        const tMode = modal.querySelector('[data-role="mode"]')?.value || "premium";
        dismiss();
        await refineProjectScenes(sids, tMode);
      });
    },
    perf: async () => {
      const prof = await api("/api/vyrola/performance/profile").then(r => r.json());
      const rows = Object.values(prof.buckets || {}).map(b => {
        const s = b.summary || {};
        const rk = fr() ? (b.run_kind_label_fr || humanRunKind(b.run_kind)) : (b.run_kind_label_en || humanRunKind(b.run_kind));
        const cfgBits = [b.model_key, b.resolution, b.mode, b.frames ? `${b.frames}f` : "", b.rife_enabled ? "RIFE 2×" : ""].filter(Boolean).join(" · ");
        return `<tr><td>${esc(b.engine)}</td><td>${esc(cfgBits)}</td><td>${esc(rk)}</td>
          <td>${esc(s.count || 0)}</td>
          <td>${s.wall_clock_seconds?.median != null ? `${s.wall_clock_seconds.median} s` : "—"}</td>
          <td>${s.peak_mlx_gib?.max != null ? `${s.peak_mlx_gib.max} GiB` : "—"}</td></tr>`;
      }).join("");
      modal.insertAdjacentHTML("beforeend", `<h3>${fr() ? "Profil de performance mesuré" : "Measured performance profile"}</h3>
        <p class="nx-muted">${esc(fr() ? (prof.policy_fr || "Seules les mesures réellement exécutées sur cette machine sont affichées.") : (prof.policy_en || "Only real measurements recorded on this machine are shown."))}</p>
        <table><tr><th>${fr() ? "Moteur" : "Engine"}</th><th>Config</th><th>Cache</th><th>N</th><th>${fr() ? "Total méd." : "Median"}</th><th>${fr() ? "Pic MLX" : "Peak MLX"}</th></tr>
        ${rows || `<tr><td colspan="6" class="nx-muted">${fr() ? "Aucune mesure enregistrée pour l'instant." : "No measurements recorded yet."}</td></tr>`}</table>`);
    },
    viral: async () => {
      let lastAnalysis = null;
      modal.insertAdjacentHTML("beforeend", `<h3>${fr() ? "Analyser & recréer (100 % original)" : "Analyze & recreate (100% original)"}</h3>
        <p class="nx-muted">${fr()
          ? "Importez une vidéo locale pour analyser uniquement sa structure (rythme, coupes, silences, palette). VYROLA crée ensuite un storyboard 100 % original sur VOTRE sujet — aucune copie de vidéo, audio, texte ou personne protégée."
          : "Upload a local reference video to analyze only its structure (pacing, cuts, silences, palette). VYROLA then drafts a 100% original storyboard on YOUR topic — never copying protected footage, audio, text, or likenesses."}</p>
        <div class="nx-wizard-step">
          <h4>1. ${fr() ? "Vidéo de référence locale" : "Local reference video"}</h4>
          <input type="file" id="nx-vr-file" accept=".mp4,.mov,.m4v,.webm,.mkv,video/*">
          <button type="button" class="nx-btn-secondary" id="nx-vr-analyze" style="margin-top:8px">${fr() ? "Analyser la structure" : "Analyze structure"}</button>
          <div id="nx-vr-out" class="nx-muted" style="margin-top:8px"></div>
          <div id="nx-vr-kfs" class="nx-kf-strip"></div>
        </div>
        <div class="nx-wizard-step">
          <h4>2. ${fr() ? "Votre sujet 100 % original" : "Your 100% original topic"}</h4>
          <input type="text" id="nx-vr-topic" placeholder="${fr() ? "Ex. Présentation de notre nouvelle montre artisanale…" : "e.g. Showcase of our new artisan watch…"}" style="width:100%;margin-bottom:8px">
          <label class="nx-attest-row"><input type="checkbox" id="nx-vr-rights"><span>${fr()
            ? "Je confirme créer une œuvre 100 % originale sans copier ni violer de droits tiers."
            : "I confirm I am creating a 100% original work without copying or infringing third-party rights."}</span></label>
          <button type="button" class="nx-btn-primary" id="nx-vr-build" disabled style="margin-top:8px">${fr() ? "Créer le storyboard original" : "Build original storyboard"}</button>
        </div>`);
      const outEl = modal.querySelector("#nx-vr-out");
      const kfEl = modal.querySelector("#nx-vr-kfs");
      const buildBtn = modal.querySelector("#nx-vr-build");
      modal.querySelector("#nx-vr-analyze")?.addEventListener("click", async () => {
        const f = modal.querySelector("#nx-vr-file")?.files?.[0];
        if (!f) { if (outEl) outEl.textContent = fr() ? "Sélectionnez un fichier vidéo local." : "Choose a local video file."; return; }
        if (outEl) outEl.textContent = fr() ? "Upload et analyse FFmpeg en cours…" : "Uploading and running FFmpeg analysis…";
        try {
          const up = await upload("/api/vyrola/viral/upload", f).then(r => r.json());
          const an = await api("/api/vyrola/viral/analyze", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path: up.path }),
          }).then(r => r.json());
          lastAnalysis = an;
          if (outEl) outEl.innerHTML = `<b>${esc(an.duration)} s</b> · ${esc(an.aspect)} (${esc(an.width)}×${esc(an.height)}) · <b>${esc(an.shot_count)}</b> ${fr() ? "plan(s)" : "shot(s)"} · ${fr() ? "rythme" : "pacing"} : <b>${esc(fr() ? an.pacing_fr : an.pacing)}</b> · hook : ${esc(an.hook_seconds)} s`;
          if (kfEl) kfEl.innerHTML = (an.keyframes || []).map(k => `<div><img src="${esc(k.url)}" alt=""><small class="nx-muted">${esc(k.time)} s</small></div>`).join("");
          if (buildBtn) buildBtn.disabled = false;
        } catch (err) {
          if (outEl) outEl.textContent = String(err?.message || err);
        }
      });
      buildBtn?.addEventListener("click", async () => {
        if (!lastAnalysis) return;
        const topic = (modal.querySelector("#nx-vr-topic")?.value || "").trim();
        const attested = Boolean(modal.querySelector("#nx-vr-rights")?.checked);
        try {
          const res = await api("/api/vyrola/viral/recreate", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              analysis_id: lastAnalysis.analysis_id,
              original_topic: topic,
              language: state.contentLang || lang(),
              rights_attested: attested,
            }),
          }).then(r => r.json());
          state.scenario = res.scenario;
          state.scenarioId = "";
          if (res.aspect) selectFormat(res.aspect);
          if ($("#nx-prompt-text")) $("#nx-prompt-text").value = topic;
          setProjectTitle(topic.slice(0, 48));
          await saveProject(true);
          dismiss();
          showStep(2);
          notify(fr() ? "Storyboard original créé à partir du rythme analysé." : "Original storyboard created from analyzed pacing.");
        } catch (err) {
          notify(String(err?.message || err));
        }
      });
    },
    notifications: async () => {
      state.unreadNotifs = 0;
      const dot = $("#nx-notif-dot");
      if (dot) { dot.hidden = true; dot.textContent = "0"; }
      modal.insertAdjacentHTML("beforeend", `<h3>Notifications</h3>
        <div class="nx-val-list" style="margin-top:10px">${state.notifications.map(n =>
          `<div class="nx-val-item"><b>${esc(n.time)}</b><span>${esc(n.text)}</span></div>`
        ).join("") || `<p class="nx-muted">Aucune notification pour le moment.</p>`}</div>`);
    },
    help: async () => {
      modal.insertAdjacentHTML("beforeend", `<h3>Aide et ressources</h3>
        <p class="nx-muted">VYROLA ULTIMATE — Décrivez. Générez. Regardez. Publiez.</p>
        <div class="nx-wizard-step">
          <h4>Comment créer une vidéo en 4 étapes</h4>
          <p class="nx-muted">1. Décrivez votre idée et choisissez durée, format, style et qualité.<br>
          2. Affinez votre storyboard scène par scène (descriptions, images, ordre, durées).<br>
          3. Validez le résumé et les ressources locales.<br>
          4. Suivez la création en direct dans le grand aperçu, puis exportez vos formats finaux.</p>
        </div>
        <div class="nx-wizard-step">
          <h4>Installation &amp; dépannage</h4>
          <p class="nx-muted">Guides disponibles dans <code>docs/USER-GUIDE-FR.md</code>, <code>docs/INSTALL-MAC-WINDOWS.md</code> et <code>docs/TECHNICAL-GUIDE.md</code>.</p>
          <p style="margin-top:8px"><button type="button" class="nx-media-btn" id="nx-help-wiz">Ouvrir l'assistant d'installation</button></p>
        </div>`);
      modal.querySelector("#nx-help-wiz")?.addEventListener("click", () => openModal("wizard"));
    },
    license: async () => {
      const data = state.enginesSnapshot || await api("/api/vyrola/engines").then(r => r.json()).catch(() => ({ engines: [] }));
      modal.insertAdjacentHTML("beforeend", `<h3>Licence — VYROLA ULTIMATE</h3>
        <div class="nx-wizard-step">
          <h4>Achat définitif · 100 % local</h4>
          <p class="nx-muted">VYROLA ULTIMATE fonctionne localement sur votre ordinateur, sans compteur de crédits, sans abonnement obligatoire et sans limitation artificielle de génération.</p>
          <p class="nx-muted" style="margin-top:6px">Moteur applicatif : <b>POWERED BY NEXORA MAGIC AI ENGINE</b>.</p>
        </div>
        <div class="nx-wizard-step">
          <h4>Licences des moteurs &amp; composants tiers</h4>
          <table><tr><th>Composant</th><th>Licence</th></tr>
          ${(data.engines || []).map(e => `<tr><td>${esc(e.label)}</td><td>${esc(e.license_note_fr || "Voir documentation")}</td></tr>`).join("")}</table>
        </div>`);
    },
  };
  (views[kind] || views.wizard)().catch(err => {
    modal.insertAdjacentHTML("beforeend", `<p class="nx-muted">${esc(err?.message || err)}</p>`);
  });
}

// ------------------------------------------------------------------ navigation
function showHome() {
  if ($("#nx-app")) $("#nx-app").hidden = false;
  if ($("#nx-studio")) $("#nx-studio").hidden = true;
  if ($("#nx-creation-return")) $("#nx-creation-return").hidden = true;
}

function showStudioPro(panelName = "") {
  if ($("#nx-app")) $("#nx-app").hidden = true;
  if ($("#nx-studio")) $("#nx-studio").hidden = false;
  if ($("#nx-creation-return")) $("#nx-creation-return").hidden = false;
  const pro = $("#mode-pro");
  if (pro && !pro.classList.contains("active")) pro.click();
  if (panelName) document.querySelector(`.nav[data-panel="${CSS.escape(panelName)}"]`)?.click();
}

// ------------------------------------------------------------------ bind
function bind() {
  // Sidebar toggle & drawer
  $("#nx-sidebar-toggle")?.addEventListener("click", () => {
    const app = $("#nx-app");
    if (!app) return;
    if (window.innerWidth <= 1180) app.classList.toggle("is-drawer-open");
    else app.classList.toggle("is-collapsed");
  });
  $("#nx-side-backdrop")?.addEventListener("click", closeDrawer);

  // Sidebar items
  document.querySelectorAll("[data-side]").forEach(btn => {
    btn.addEventListener("click", () => {
      const side = btn.dataset.side;
      closeDrawer();
      if (side === "home") { showHome(); showStep(1); setActiveSidebar("home"); return; }
      if (side === "create") { startFreshProject({ confirmIfDirty: true }); return; }
      if (side === "projects") { openModal("projects"); return; }
      if (side === "storyboards") {
        if (state.scenario) { showHome(); showStep(2); }
        else openModal("storyboards");
        return;
      }
      if (side === "media") { openModal("library"); return; }
      if (side === "templates") { openModal("templates"); return; }
      if (side === "timeline") {
        document.dispatchEvent(new CustomEvent("vyrola:toggle-timeline", { detail: { scenario: state.scenario, scenarioId: state.scenarioId, projectId: state.projectId } }));
        return;
      }
      if (side === "history") { openModal("history"); return; }
      if (side === "settings") { openModal("wizard"); return; }
      if (side === "pro") { showStudioPro("video"); return; }
    });
  });

  // Topbar & footer controls
  $("#nx-project-title")?.addEventListener("click", () => {
    const next = prompt(fr() ? "Nom du projet :" : "Project name:", state.projectTitle);
    if (next !== null && next.trim()) {
      setProjectTitle(next.trim());
      saveProject(false);
    }
  });
  $("#nx-engine-pill")?.addEventListener("click", () => openModal("wizard"));
  $("#nx-wizard-btn")?.addEventListener("click", () => { closeDrawer(); openModal("wizard"); });
  $("#nx-side-brand")?.addEventListener("click", () => { closeDrawer(); openModal("wizard"); });
  $("#nx-license-btn")?.addEventListener("click", () => { closeDrawer(); openModal("license"); });
  $("#nx-settings-btn")?.addEventListener("click", () => openModal("wizard"));
  $("#nx-help-btn")?.addEventListener("click", () => openModal("help"));
  $("#nx-side-help-btn")?.addEventListener("click", () => { closeDrawer(); openModal("help"); });
  $("#nx-notif-btn")?.addEventListener("click", () => openModal("notifications"));
  $("#nx-lang-toggle")?.addEventListener("click", e => {
    e.stopPropagation();
    toggleLangMenu();
  });
  $("#nx-live-banner")?.addEventListener("click", () => {
    const dr = $("#nx-live-drawer");
    if (dr) dr.hidden = !dr.hidden;
  });
  $("#nx-live-close-btn")?.addEventListener("click", () => {
    const dr = $("#nx-live-drawer");
    if (dr) dr.hidden = true;
  });
  $("#nx-live-cancel-btn")?.addEventListener("click", cancelActiveLiveJob);
  $("#nx-live-inspect-btn")?.addEventListener("click", () => {
    const dr = $("#nx-live-drawer");
    if (dr) dr.hidden = true;
    openModal("continuity");
  });
  $("#nx-live-resume-btn")?.addEventListener("click", () => {
    const dr = $("#nx-live-drawer");
    if (dr) dr.hidden = true;
    if (state.projectId) { showStep(4); renderAllScenes(); }
  });
  $("#nx-refs-btn")?.addEventListener("click", () => openModal("references"));
  $("#nx-inspect-btn")?.addEventListener("click", () => openModal("continuity"));
  $("#nx-refine-btn")?.addEventListener("click", () => openModal("refine"));
  document.addEventListener("click", e => {
    const menu = $("#nx-lang-menu");
    if (menu && !menu.hidden && !menu.contains(e.target) && e.target !== $("#nx-lang-toggle")) {
      menu.hidden = true;
      $("#nx-lang-toggle")?.setAttribute("aria-expanded", "false");
    }
  });
  $("#nx-back-home")?.addEventListener("click", showHome);
  $("#nx-brand-home")?.addEventListener("click", e => { e.preventDefault(); showHome(); });

  // Stepper & back buttons
  document.querySelectorAll(".nx-step").forEach(btn => {
    btn.addEventListener("click", () => showStep(Number(btn.dataset.step)));
  });
  document.querySelectorAll("[data-goto-step]").forEach(btn => {
    btn.addEventListener("click", () => showStep(Number(btn.dataset.gotoStep)));
  });

  // Prompt & imports
  $("#nx-prompt-text")?.addEventListener("input", e => {
    const c = $("#nx-prompt-count");
    if (c) c.textContent = `${e.target.value.length} / 4000`;
    markDirty();
  });
  $("#nx-prompt-expand")?.addEventListener("click", () => {
    const box = $("#nx-prompt-box");
    const btn = $("#nx-prompt-expand");
    if (!box) return;
    const expanded = box.classList.toggle("is-expanded");
    btn?.setAttribute("aria-expanded", String(expanded));
    btn?.setAttribute("aria-label", expanded
      ? (fr() ? "Réduire la description" : "Collapse description")
      : (fr() ? "Agrandir la description" : "Expand description"));
  });
  $("#nx-poster-reset")?.addEventListener("click", () => {
    showWelcomePoster(null);
    refreshSceneSwitcher("insp-cinema");
  });
  $("#nx-magic-prompt-btn")?.addEventListener("click", runMagicPrompt);
  $("#nx-add-text-btn")?.addEventListener("click", () => $("#nx-text-input")?.click());
  $("#nx-text-input")?.addEventListener("change", e => importTextFile(e.target.files?.[0]));
  $("#nx-add-images-btn")?.addEventListener("click", () => $("#nx-image-input")?.click());
  $("#nx-image-input")?.addEventListener("change", e => importImages(e.target.files));
  $("#nx-add-video-btn")?.addEventListener("click", () => $("#nx-video-input")?.click());
  $("#nx-video-input")?.addEventListener("change", e => importVideo(e.target.files?.[0]));
  $("#nx-add-audio-btn")?.addEventListener("click", () => $("#nx-audio-input")?.click());
  $("#nx-audio-input")?.addEventListener("change", e => importAudio(e.target.files?.[0]));
  $("#nx-music")?.addEventListener("change", e => {
    if (e.target.value === "import") $("#nx-audio-input")?.click();
    markDirty();
  });
  $("#nx-mic")?.addEventListener("click", () => {
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) { notify(fr() ? "Dictée vocale indisponible dans ce navigateur." : "Speech recognition unavailable in this browser."); return; }
    const r = new Rec(); r.lang = fr() ? "fr-FR" : "en-US";
    r.onresult = ev => {
      const a = $("#nx-prompt-text");
      if (a) { a.value = `${a.value} ${ev.results[0][0].transcript}`.trim().slice(0, 4000); a.dispatchEvent(new Event("input")); }
    };
    r.start();
    notify(fr() ? "Dictée active : parlez…" : "Listening…");
  });

  // Ideas pills
  document.querySelectorAll(".nx-cat-pill").forEach(pill => {
    pill.addEventListener("click", () => selectCategory(pill.dataset.type, { adapt: true, button: pill }));
  });
  $("#nx-load-sitevoryx-btn")?.addEventListener("click", loadSitevoryxDemo);
  $("#nx-recent-all")?.addEventListener("click", () => openModal("projects"));

  // Duration / Format / Style / Quality / Resolution
  document.querySelectorAll("[data-duration-val]").forEach(btn => {
    btn.addEventListener("click", () => selectDuration(btn.dataset.durationVal));
  });
  $("#nx-duration-custom")?.addEventListener("input", e => {
    if ($("#nx-duration")) $("#nx-duration").value = e.target.value;
    updatePreviewSpec(); markDirty();
  });
  document.querySelectorAll("[data-format-val]").forEach(btn => {
    btn.addEventListener("click", () => selectFormat(btn.dataset.formatVal));
  });
  document.querySelectorAll("[data-preview-aspect]").forEach(btn => {
    btn.addEventListener("click", () => setPreviewDevice(btn.dataset.device, { aspect: btn.dataset.previewAspect, syncFormat: false }));
  });
  $("#nx-style-trigger")?.addEventListener("click", e => {
    e.stopPropagation();
    const menu = $("#nx-style-menu");
    if (!menu) return;
    menu.hidden = !menu.hidden;
    $("#nx-style-trigger")?.setAttribute("aria-expanded", String(!menu.hidden));
  });
  document.addEventListener("click", e => {
    if (!e.target.closest?.("#nx-style-wrap")) {
      const m = $("#nx-style-menu");
      if (m && !m.hidden) { m.hidden = true; $("#nx-style-trigger")?.setAttribute("aria-expanded", "false"); }
    }
    if (!e.target.closest?.(".nx-preview-head")) {
      const pm = $("#nx-preview-menu");
      if (pm && !pm.hidden) { pm.hidden = true; $("#nx-preview-menu-btn")?.setAttribute("aria-expanded", "false"); }
    }
  });
  document.querySelectorAll("#nx-mode-group [data-mode]").forEach(btn => {
    btn.addEventListener("click", () => selectMode(btn.dataset.mode));
  });
  document.querySelectorAll("[data-res-val]").forEach(btn => {
    btn.addEventListener("click", () => selectResolution(btn.dataset.resVal));
  });
  $("#nx-engine")?.addEventListener("change", () => { updateSystemPill(); updateResolutionHint(); markDirty(); });

  // Expert actions
  $("#nx-gen-image-btn")?.addEventListener("click", () => openModal("imagegen", { prompt: $("#nx-prompt-text")?.value || "" }));
  $("#nx-open-wizard-expert")?.addEventListener("click", () => openModal("wizard"));
  $("#nx-perf-profile-btn")?.addEventListener("click", () => openModal("perf"));
  $("#nx-plan-hybrid-btn")?.addEventListener("click", async () => {
    if (!state.scenario) { notify(fr() ? "Créez d'abord un storyboard." : "Create a storyboard first."); return; }
    await refreshHybridBanner();
    notify(fr() ? "Stratégie hybride actualisée." : "Hybrid plan updated.");
  });
  $("#nx-preencode-btn")?.addEventListener("click", async () => {
    const prompts = (state.scenario?.scenes || []).map(s => s.prompt || s.action || "").filter(Boolean);
    if (!prompts.length) { notify(fr() ? "Créez d'abord un storyboard." : "Create a storyboard first."); return; }
    notify(fr() ? "Pré-encodage batch UMT5 lancé…" : "Starting batch UMT5 pre-encode…");
    const r = await api("/api/vyrola/engines/fastmetal/preencode", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompts }),
    }).then(x => x.json()).catch(e => ({ ok: false, message_fr: String(e) }));
    notify(r.ok ? `Pré-encodage : ${r.encoded} encodé(s), ${r.already_cached} en cache (${r.wall_clock_seconds} s).` : (r.message_fr || r.message_en));
  });

  // Preview menu & real transport controls
  $("#nx-preview-menu-btn")?.addEventListener("click", e => {
    e.stopPropagation();
    const pm = $("#nx-preview-menu");
    if (!pm) return;
    pm.hidden = !pm.hidden;
    $("#nx-preview-menu-btn")?.setAttribute("aria-expanded", String(!pm.hidden));
  });
  document.querySelectorAll("#nx-fit-pills button").forEach(b => b.addEventListener("click", () => setPreviewFit(b.dataset.fit)));
  document.querySelectorAll("#nx-safe-pills button").forEach(b => b.addEventListener("click", () => setSafeZone(b.dataset.safe)));

  const video = $("#nx-video");
  $("#nx-tr-play")?.addEventListener("click", () => {
    if (!video || video.hidden) return;
    if (video.paused) video.play().catch(() => {});
    else video.pause();
  });
  $("#nx-tr-stop")?.addEventListener("click", () => {
    if (!video || video.hidden) return;
    video.pause(); video.currentTime = 0; updatePlayIcon(false);
  });
  $("#nx-scrub")?.addEventListener("click", e => {
    if (!video || !video.duration) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    video.currentTime = ratio * video.duration;
  });
  $("#nx-scrub")?.addEventListener("keydown", e => {
    if (!video || !video.duration) return;
    if (e.key === "ArrowRight") { e.preventDefault(); video.currentTime = Math.min(video.duration, video.currentTime + 5); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); video.currentTime = Math.max(0, video.currentTime - 5); }
  });
  $("#nx-tr-vol")?.addEventListener("input", e => {
    if (video) { video.volume = Number(e.target.value); video.muted = video.volume === 0; }
  });
  $("#nx-tr-mute")?.addEventListener("click", () => {
    if (!video) return;
    video.muted = !video.muted;
    if ($("#nx-tr-vol")) $("#nx-tr-vol").value = video.muted ? "0" : String(video.volume || 1);
  });
  $("#nx-tr-fs")?.addEventListener("click", () => {
    const box = $("#nx-player-box");
    if (!document.fullscreenElement) box?.requestFullscreen?.().catch(() => {});
    else document.exitFullscreen?.().catch(() => {});
  });

  // Step CTAs & queue controls
  $("#nx-create")?.addEventListener("click", createStoryboard);
  $("#nx-validate")?.addEventListener("click", () => showStep(3));
  $("#nx-val-refresh")?.addEventListener("click", refreshValidationPane);
  $("#nx-start-creation")?.addEventListener("click", () => {
    showStep(4);
    renderAllScenes();
  });
  $("#nx-render-all")?.addEventListener("click", renderAllScenes);
  $("#nx-assemble")?.addEventListener("click", assembleMontage);
  $("#nx-export-run")?.addEventListener("click", runBatchExport);
  $("#nx-export-dir-btn")?.addEventListener("click", async () => {
    if (!window.showDirectoryPicker) {
      notify(fr() ? "Votre navigateur téléchargera directement dans votre dossier Téléchargements." : "Your browser will save directly to your Downloads folder.");
      return;
    }
    try {
      state.exportDirHandle = await window.showDirectoryPicker({ mode: "readwrite" });
      if ($("#nx-export-dir-label")) $("#nx-export-dir-label").textContent = `${state.exportDirHandle.name}/`;
    } catch {}
  });
  $("#nx-dl-srt-btn")?.addEventListener("click", () => {
    if (state.subtitlesUrl) {
      const a = document.createElement("a"); a.href = state.subtitlesUrl; a.download = `${state.projectId}.srt`; a.click();
    } else {
      downloadBlob(new Blob([buildSrtText()], { type: "application/x-subrip;charset=utf-8" }), `${state.projectId || "vyrola"}.srt`);
    }
  });
  $("#nx-dl-thumb-btn")?.addEventListener("click", downloadThumbnail);
  $("#nx-creation-return")?.addEventListener("click", showHome);
  $("#nx-viral-btn")?.addEventListener("click", () => openModal("viral"));
  $("#nx-image-first-btn")?.addEventListener("click", () => {
    const firstPrompt = state.scenario?.scenes?.[0]?.prompt || $("#nx-prompt-text")?.value || "";
    openModal("imagegen", { prompt: firstPrompt });
  });
  $("#nx-publish-gen-btn")?.addEventListener("click", () => { state.publishDirty = false; generateEditorialCopy({ force: true }); });
  $("#nx-publish-open-btn")?.addEventListener("click", () => openModal("publish"));
  $("#nx-publish-platform")?.addEventListener("change", () => generateEditorialCopy({ autoSwitch: true }));
  for (const pid of ["#nx-publish-title", "#nx-publish-desc", "#nx-publish-tags"]) {
    $(pid)?.addEventListener("input", () => { state.publishDirty = true; });
  }
  $("#nx-priority")?.addEventListener("change", e => { state.priority = e.target.value || "balanced"; markDirty(); });
  const syncContentLang = (val, { refreshCopy = false } = {}) => {
    state.contentLang = val || "fr";
    if ($("#nx-content-lang")) $("#nx-content-lang").value = state.contentLang;
    if ($("#nx-content-lang-pref")) $("#nx-content-lang-pref").value = state.contentLang;
    markDirty();
    if (refreshCopy && ($("#nx-publish-desc") || $("#nx-publish-tags"))) {
      generateEditorialCopy({ autoSwitch: true });
    }
  };
  $("#nx-content-lang")?.addEventListener("change", e => syncContentLang(e.target.value, { refreshCopy: true }));
  $("#nx-content-lang-pref")?.addEventListener("change", e => syncContentLang(e.target.value, { refreshCopy: false }));
  const refreshWmBadge = () => {
    const b = $("#nx-wm-badge");
    const on = Boolean($("#nx-wm-enabled")?.checked);
    if (b) { b.textContent = on ? (fr() ? "Activé" : "On") : (fr() ? "Désactivé" : "Off"); b.classList.toggle("is-on", on); }
  };
  for (const id of ["#nx-wm-enabled", "#nx-wm-text", "#nx-wm-logo-file", "#nx-wm-mode", "#nx-wm-pos", "#nx-wm-opacity", "#nx-wm-size", "#nx-wm-interval"]) {
    $(id)?.addEventListener("input", () => { refreshWmBadge(); updateWatermarkOverlay(); });
    $(id)?.addEventListener("change", () => { refreshWmBadge(); updateWatermarkOverlay(); });
  }
  $("#nx-wm-upload")?.addEventListener("change", async e => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const up = await api("/api/vyrola/watermark/upload", { method: "POST", body: fd }).then(r => r.json());
      if (!up?.ok) throw new Error(up?.detail || "Upload failed");
      await populateWatermarkLogos();
      const sel = $("#nx-wm-logo-file");
      if (sel) {
        if (![...sel.options].some(o => o.value === up.filename)) {
          const opt = document.createElement("option");
          opt.value = up.filename; opt.textContent = up.filename; sel.append(opt);
        }
        sel.value = up.filename;
      }
      if ($("#nx-wm-enabled")) $("#nx-wm-enabled").checked = true;
      refreshWmBadge();
      updateWatermarkOverlay();
      notify(fr() ? `Logo filigrane importé : ${up.filename}` : `Watermark logo uploaded: ${up.filename}`);
    } catch (err) {
      notify(String(err?.message || err));
    }
  });
  $("#nx-copy-publish-btn")?.addEventListener("click", async () => {
    const t = ($("#nx-publish-title")?.value || "").trim();
    const d = ($("#nx-publish-desc")?.value || "").trim();
    const h = ($("#nx-publish-tags")?.value || "").trim();
    const combined = [t, d, h].filter(Boolean).join("\n\n");
    if (!combined) return;
    await copyToClipboard(combined);
    notify(fr() ? "Titre, description et hashtags copiés." : "Title, description and hashtags copied.");
  });

  $("#nx-add-scene-btn")?.addEventListener("click", () => {
    if (state.rendering) {
      notify(fr() ? "Rendu en cours : impossible d'ajouter une scène maintenant." : "Rendering in progress: cannot add a scene right now.");
      return;
    }
    const scenes = state.scenario?.scenes || [];
    if (!scenes.length) return;
    if (state.scenarioId) {
      sceneAction("/api/vyrola/scenario/scene/add", { scenario_id: state.scenarioId, index: scenes.length - 1 });
    } else {
      scenes.push({ scene_id: `sc-${Date.now().toString(36)}`, index: scenes.length, number: scenes.length + 1, duration: 4, title: `Scène ${scenes.length + 1}`, action: "Décrivez cette nouvelle scène.", narration: "" });
      recomputeSceneTimes(); renderScenes(); saveProject(true);
    }
  });
  $("#nx-check-brand-btn")?.addEventListener("click", async () => {
    const rawTerms = ($("#nx-brand-terms")?.value || "").split(",").map(s => s.trim()).filter(Boolean);
    const allText = (state.scenario?.scenes || []).map(s => `${s.action || ""} ${s.narration || ""}`).join("\n");
    const r = await api("/api/vyrola/brand-text/check", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: allText, terms: rawTerms.length ? rawTerms : undefined }),
    }).then(x => x.json());
    notify(r.ok ? (fr() ? "Toutes les marques sont orthographiées exactement." : "All brand terms are spelled accurately.")
      : `Termes manquants ou altérés : ${(r.missing || []).join(", ")}`);
  });
  $("#nx-undo-btn-2")?.addEventListener("click", () => undoRedo("undo"));
  $("#nx-redo-btn-2")?.addEventListener("click", () => undoRedo("redo"));
  $("#nx-pause-btn")?.addEventListener("click", async () => {
    state.paused = !state.paused;
    await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/pause`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ paused: state.paused }),
    }).catch(() => {});
    refreshQueueStatus();
    notify(state.paused ? (fr() ? "File en pause." : "Queue paused.") : (fr() ? "File reprise." : "Queue resumed."));
  });
  $("#nx-cancel-btn")?.addEventListener("click", async () => {
    state.cancelled = true;
    clearInterval(state.progressTimer);
    if (state.projectId) {
      try {
        await api(`/api/vyrola/parallel/${encodeURIComponent(state.projectId)}/cancel`, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}),
        }).catch(() => {});
        const res = await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/cancel`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        }).then(r => r.json());
        const stopped = Number(res?.stopped_engine_processes || 0);
        notify(stopped > 0
          ? (fr() ? `Rendu arrêté immédiatement (${stopped} processus moteur stoppé).` : `Render stopped immediately (${stopped} engine process halted).`)
          : (fr() ? "Annulation demandée : la file et le moteur parallèle ont été stoppés." : "Cancellation requested: queue and parallel engine stopped."));
        refreshQueueStatus();
        refreshLiveProduction();
        return;
      } catch {}
    }
    notify(fr() ? "Arrêt demandé." : "Stop requested.");
  });
  $("#nx-retry-btn")?.addEventListener("click", async () => {
    await api(`/api/vyrola/queue/${encodeURIComponent(state.projectId)}/retry-failed`, { method: "POST" }).catch(() => {});
    await refreshQueueStatus();
    renderAllScenes();
  });
  const toggleTl = () => document.dispatchEvent(new CustomEvent("vyrola:toggle-timeline", { detail: { scenario: state.scenario, scenarioId: state.scenarioId, projectId: state.projectId } }));
  $("#nx-timeline-toggle")?.addEventListener("click", toggleTl);
  $("#nx-timeline-toggle-2")?.addEventListener("click", toggleTl);

  document.addEventListener("vyrola:lang", applyUiLang);
  document.addEventListener("vyrola:timeline-changed", e => {
    if (e.detail?.scenario) {
      state.scenario = e.detail.scenario;
      renderScenes();
      if (state.step === 4) renderRenders();
      saveProject(true);
    }
  });
}

export function initNxHome() {
  if (!$("#nx-app")) return;
  try {
    setProjectId(localStorage.getItem(PROJECT_STORAGE_KEY) || newProjectId());
  } catch {
    setProjectId(newProjectId());
  }
  renderStyleMenu();
  updateStyleTrigger();
  updateModeHint();
  updateResolutionHint();
  setPreviewDevice("phone", { aspect: "9:16", syncFormat: false });
  showWelcomePoster(null);
  refreshSceneSwitcher("insp-cinema");
  updatePreviewSpec();
  setSaveState("new");
  bind();
  applyUiLang();
  refreshImageLibrary();
  refreshEngines();
  refreshProjects().then(async () => {
    try {
      const savedId = localStorage.getItem(PROJECT_STORAGE_KEY);
      if (savedId && !state.scenario) {
        const list = await api("/api/vyrola/projects").then(r => r.json()).catch(() => ({ projects: [] }));
        const hit = (list.projects || []).find(p => p.id === savedId && (p.scenario_id || p.scenario || p.settings?.last_export));
        if (hit) await resumeProject(savedId);
      }
    } catch {}
  });
  showStep(1);
  setInterval(() => {
    if (!$("#nx-app")?.hidden && !state.rendering) refreshEngines();
  }, 60_000);
}

let _activeLiveJobId = "";

function toggleLangMenu() {
  const menu = $("#nx-lang-menu");
  const btn = $("#nx-lang-toggle");
  if (!menu || !btn) return;
  if (!menu.hidden) {
    menu.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    return;
  }
  const catalog = currentCatalog().length ? currentCatalog() : [
    { code: "fr", native_name: "Français" }, { code: "en", native_name: "English" },
  ];
  const cur = (currentLang() || document.documentElement.lang || "fr").toLowerCase().slice(0, 2);
  menu.innerHTML = catalog.map(item => (
    `<button type="button" class="nx-lang-opt${item.code === cur ? " is-active" : ""}" role="menuitem" data-lang="${esc(item.code)}">`
    + `<span class="nx-lang-code">${esc(item.code.toUpperCase())}</span>`
    + `<span>${esc(item.native_name || item.english_name || item.code)}</span>`
    + `</button>`
  )).join("");
  menu.querySelectorAll("[data-lang]").forEach(el => {
    el.addEventListener("click", async () => {
      menu.hidden = true;
      btn.setAttribute("aria-expanded", "false");
      await loadLanguage(el.dataset.lang);
    });
  });
  const sep = document.createElement("div");
  sep.className = "nx-lang-sep";
  menu.appendChild(sep);
  const layersBtn = document.createElement("button");
  layersBtn.type = "button";
  layersBtn.className = "nx-lang-opt";
  layersBtn.textContent = fr() ? "⚙ 5 couches de langue…" : "⚙ 5 language layers…";
  layersBtn.addEventListener("click", () => {
    menu.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    openModal("langlayers");
  });
  menu.appendChild(layersBtn);
  menu.hidden = false;
  btn.setAttribute("aria-expanded", "true");
}

function renderLiveProduction(data) {
  const banner = $("#nx-live-banner");
  const drawer = $("#nx-live-drawer");
  if (!banner) return;
  const active = Boolean(data && data.active && data.job);
  const job = active ? data.job : null;
  _activeLiveJobId = job ? String(job.job_id || "") : "";
  // Show permanent red banner on all pages while either backend live job OR local state.rendering is active.
  const isBusy = active || Boolean(state.rendering);
  banner.hidden = !isBusy;
  document.body.classList.toggle("nx-has-live-job", isBusy);
  // Mirror the permanent red banner when #nx-studio (Studio Pro) is visible so it appears on ALL pages.
  const studioHidden = Boolean($("#nx-studio")?.hidden ?? true);
  const portal = $("#nx-live-banner-studio");
  if (portal) {
    if (isBusy && !studioHidden) {
      portal.onclick = () => { showHome(); const dr = $("#nx-live-drawer"); if (dr) dr.hidden = false; };
      portal.textContent = i18nT("ui.live.banner", "CRÉATION EN COURS — VOIR MA VIDÉO ET SA PROGRESSION");
      portal.hidden = false;
    } else {
      portal.hidden = true;
    }
  }
  if (!isBusy) return;

  const meta = $("#nx-live-banner-meta");
  if (meta) {
    if (job && job.total_scenes > 0) {
      meta.textContent = `${job.completed_scenes || 0}/${job.total_scenes} · ${fmtClock(job.elapsed_s || 0)}`;
    } else if (job) {
      meta.textContent = fmtClock(job.elapsed_s || 0);
    } else {
      meta.textContent = "";
    }
  }
  if (!job || !drawer) return;
  const nameEl = $("#nx-live-job-name");
  if (nameEl) nameEl.textContent = job.title || job.project_id || job.job_id || "";
  const badge = $("#nx-live-kind-badge");
  if (badge) {
    badge.hidden = false;
    badge.textContent = job.is_ai_video
      ? i18nT("ui.live.ai_video", "AI Video")
      : i18nT("ui.live.ffmpeg_anim", "FFmpeg (image fixe)");
    badge.className = "nx-live-kind-badge " + (job.is_ai_video ? "is-ai" : "is-ffmpeg");
  }
  const elEl = $("#nx-live-elapsed");
  if (elEl) elEl.textContent = fmtClock(job.elapsed_s || 0);
  const etaEl = $("#nx-live-eta");
  if (etaEl) {
    const st = String(job.status || "");
    if (st === "done") {
      etaEl.textContent = fr() ? `Terminé · 100 % (${fmtClock(job.elapsed_s || 0)})` : `Done · 100% (${fmtClock(job.elapsed_s || 0)})`;
    } else if (st === "failed" || st === "partial_failed") {
      etaEl.textContent = fr() ? "Interrompu / échec" : "Failed";
    } else if (st === "cancelled") {
      etaEl.textContent = fr() ? "Annulé" : "Cancelled";
    } else if (job.eta_reliable && typeof job.eta_s === "number") {
      etaEl.textContent = fmtClock(job.eta_s);
    } else {
      etaEl.textContent = i18nT("ui.live.eta_unknown", fr() ? "Estimation en cours…" : "Estimating…");
    }
  }
  const scEl = $("#nx-live-scenes");
  if (scEl) scEl.textContent = `${job.completed_scenes || 0} / ${job.total_scenes || 0}`;
  const stages = job.stages || {};
  for (const key of ["storyboard", "images", "videos", "assembly"]) {
    const s = stages[key] || { done: 0, total: 0 };
    const pct = s.total > 0 ? Math.min(100, Math.round((s.done / s.total) * 100)) : 0;
    const bar = $(`#nx-live-bar-${key}`);
    if (bar) bar.style.width = `${pct}%`;
    const cnt = $(`#nx-live-cnt-${key}`);
    if (cnt) cnt.textContent = `${s.done || 0}/${s.total || 0}`;
  }
  const resumeBtn = $("#nx-live-resume-btn");
  if (resumeBtn) {
    resumeBtn.hidden = !["paused", "partial_failed", "cancelled"].includes(job.status);
  }
  const prevBox = $("#nx-live-previews");
  if (prevBox && Array.isArray(job.previews)) {
    prevBox.innerHTML = job.previews.slice(-8).map(p => {
      if (!p.url) return "";
      const media = p.kind === "video"
        ? `<video src="${esc(p.url)}" muted playsinline preload="metadata"></video>`
        : `<img src="${esc(p.url)}" alt="${esc(p.label || p.scene_id || "")}">`;
      return `<div class="nx-live-thumb">${media}<span>${esc(p.scene_id || p.label || "")}</span></div>`;
    }).join("");
  }
}

async function refineProjectScenes(sceneIds, targetMode = "premium") {
  if (!state.projectId || !sceneIds || !sceneIds.length) return;
  try {
    const r = await api(`/api/vyrola/parallel/${encodeURIComponent(state.projectId)}/refine`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scene_ids: sceneIds, mode: targetMode, include_image: true, include_video: true }),
    }).then(x => x.json());
    if (!r.ok) {
      notify(r.detail || (fr() ? "Raffinage impossible (aucun DAG trouvé pour ce projet)." : "Refine unavailable (no DAG found)."));
      return;
    }
    const draftCb = $("#nx-draft-mode");
    if (draftCb) draftCb.checked = false;
    const modeSel = $("#nx-mode");
    if (modeSel) modeSel.value = targetMode;
    notify(fr()
      ? `${sceneIds.length} scène(s) marquée(s) pour raffinage en ${targetMode.toUpperCase()}.`
      : `${sceneIds.length} scene(s) queued for ${targetMode.toUpperCase()} refine.`);
    showStep(4);
    await renderAllScenes();
  } catch (err) {
    notify(String(err?.message || err));
  }
}

async function refreshLiveProduction() {
  if (document.hidden) return;
  try {
    const data = await api("/api/vyrola/live").then(r => r.json());
    renderLiveProduction(data);
  } catch {
    renderLiveProduction({ active: false });
  }
}

async function cancelActiveLiveJob() {
  if (!_activeLiveJobId) return;
  state.cancelled = true;
  try {
    await api(`/api/vyrola/live/${encodeURIComponent(_activeLiveJobId)}/cancel`, { method: "POST" });
    await refreshLiveProduction();
  } catch {}
}

async function refreshStageBreakdownAndSwap(projectId) {
  const pid = projectId || state.project?.id || "_none";
  try {
    const d = await api(`/api/vyrola/perf/breakdown/${encodeURIComponent(pid)}`).then(r => r.json());
    const sw = $("#nx-swap-alert");
    if (sw) {
      if (d && d.swap_warning) {
        sw.hidden = false;
        sw.textContent = `⚠️ Swap élevé détecté (${d.swap_used_mb} Mo). Envisagez le mode TURBO ou fermez les applications lourdes pour limiter les ralentissements.`;
      } else {
        sw.hidden = true;
      }
    }
    const box = $("#nx-stage-breakdown");
    if (box) {
      if (d && d.measured && Array.isArray(d.breakdown)) {
        const items = d.breakdown
          .filter(x => typeof x.seconds === "number")
          .map(x => `<span style="display:inline-block;margin:2px 8px 2px 0;"><code>${esc(x.stage)}</code>: <b>${x.seconds}s</b>${x.pct != null ? ` (${x.pct}%)` : ""}</span>`)
          .join("");
        box.innerHTML = `<strong data-ui="speed.where_time">Où part le temps</strong> (total mesuré : ${d.total_seconds}s) — ${items}`;
        box.hidden = !items;
      } else {
        box.hidden = true;
      }
    }
  } catch {}
}

document.addEventListener("DOMContentLoaded", () => {
  initNxHome();
  api("/api/vyrola/multilingual/layers").then(r => r.json()).then(d => {
    if (d && d.layers) state.langLayers = d.layers;
  }).catch(() => {});
  refreshLiveProduction();
  refreshStageBreakdownAndSwap();
  setInterval(refreshLiveProduction, 3_000);
});
