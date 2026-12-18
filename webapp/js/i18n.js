// Vyrola multilingual interface — 12 verified languages + RTL support (Arabic).
// Fetches the verified bundle from /api/vyrola/i18n and applies it to every
// [data-i18n] and [data-ui] element. Only fully translated & verified languages
// returned by the server are activated.

import { $, $$, api } from "./core.js";

const state = {
  lang: "en",
  dir: "ltr",
  strings: {},
  ui: {},
  languages: ["en", "fr"],
  catalog: [],
};

export function currentLang() { return state.lang; }
export function currentDir() { return state.dir; }
export function currentCatalog() { return state.catalog; }
export function currentUi() { return state.ui; }

export function t(key, fallback = "") {
  return state.strings[key] || state.ui[key] || fallback;
}

function firstTextNode(el) {
  for (const node of el.childNodes) {
    if (node.nodeType === Node.TEXT_NODE && node.textContent.trim()) return node;
  }
  for (const node of el.childNodes) {
    if (node.nodeType === Node.TEXT_NODE) return node;
  }
  return null;
}

export function applyI18n() {
  $$("[data-i18n]").forEach(el => {
    const key = el.dataset.i18n;
    const value = state.strings[key];
    if (!value) return;
    const hasElements = [...el.children].length > 0;
    if (hasElements) {
      const node = firstTextNode(el);
      if (node) node.textContent = value + " ";
      else el.insertBefore(document.createTextNode(value + " "), el.firstChild);
    } else {
      el.textContent = value;
    }
  });
  $$("[data-ui]").forEach(el => {
    const key = el.dataset.ui;
    const value = state.ui[key] || state.strings["ui." + key];
    if (value) el.textContent = value;
  });
  $$("[data-i18n-aria]").forEach(el => {
    const value = state.strings[el.dataset.i18nAria];
    if (value) el.setAttribute("aria-label", value);
  });
  $$("[data-i18n-tooltip]").forEach(el => {
    const value = state.strings[el.dataset.i18nTooltip];
    if (!value) return;
    el.title = value;
    el.dataset.tooltip = value;
  });
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.dir === "rtl" ? "rtl" : "ltr";
  const codeUp = String(state.lang || "en").toUpperCase();
  const toggle = $("#lang-toggle");
  if (toggle) toggle.textContent = codeUp;
  const nxToggle = $("#nx-lang-toggle");
  if (nxToggle) nxToggle.textContent = `${codeUp} ▾`;
  document.dispatchEvent(new CustomEvent("vyrola:lang", {
    detail: { lang: state.lang, dir: state.dir, ui: state.ui, catalog: state.catalog },
  }));
}

export async function loadLanguage(lang) {
  try {
    const response = await api(`/api/vyrola/i18n?lang=${encodeURIComponent(lang)}`);
    const data = await response.json();
    state.lang = data.lang || "en";
    state.dir = data.dir === "rtl" ? "rtl" : "ltr";
    state.strings = data.strings || {};
    state.ui = data.ui || {};
    state.languages = Array.isArray(data.languages) ? data.languages : ["en", "fr"];
    state.catalog = Array.isArray(data.catalog) ? data.catalog : [];
    try { localStorage.setItem("vyrola-lang", state.lang); } catch {}
    applyI18n();
  } catch {
    // Server unavailable: keep embedded strings.
  }
  return state.lang;
}

export async function initI18n() {
  let stored = "";
  try { stored = (localStorage.getItem("vyrola-lang") || "").toLowerCase().slice(0, 2); } catch {}
  if (!stored) {
    stored = String(navigator.language || "fr").toLowerCase().slice(0, 2) || "fr";
  }
  await loadLanguage(stored);
  const toggle = $("#lang-toggle");
  if (toggle) {
    toggle.onclick = () => {
      const list = state.languages.length ? state.languages : ["en", "fr"];
      const next = list[(list.indexOf(state.lang) + 1) % list.length];
      loadLanguage(next);
    };
  }
}
