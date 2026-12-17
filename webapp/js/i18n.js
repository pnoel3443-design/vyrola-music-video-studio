// Vyrola bilingual interface — French / English.
// Fetches the string map from /api/vyrola/i18n and applies it to every
// [data-i18n] element. Elements with nested markup (like nav number badges)
// keep their child nodes: only the first text node is replaced.

import { $, $$, api } from "./core.js";

const state = {
  lang: "en",
  strings: {}
};

export function t(key, fallback = "") {
  return state.strings[key] || fallback;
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
  const label = t("lang.toggle", state.lang === "fr" ? "EN" : "FR");
  const toggle = $("#lang-toggle");
  if (toggle) toggle.textContent = label;
  const nxToggle = $("#nx-lang-toggle");
  if (nxToggle) nxToggle.textContent = label;
  document.dispatchEvent(new CustomEvent("vyrola:lang", { detail: { lang: state.lang } }));
}

export async function loadLanguage(lang) {
  try {
    const response = await api(`/api/vyrola/i18n?lang=${encodeURIComponent(lang)}`);
    const data = await response.json();
    state.lang = data.lang;
    state.strings = data.strings || {};
    try { localStorage.setItem("vyrola-lang", state.lang); } catch {}
    applyI18n();
  } catch {
    // Server unavailable: keep embedded English strings.
  }
  return state.lang;
}

export async function initI18n() {
  let stored = "";
  try { stored = localStorage.getItem("vyrola-lang") || ""; } catch {}
  if (stored !== "fr" && stored !== "en") {
    stored = (navigator.language || "en").toLowerCase().startsWith("fr") ? "fr" : "en";
  }
  await loadLanguage(stored);
  const toggle = $("#lang-toggle");
  if (toggle) {
    toggle.onclick = () => loadLanguage(state.lang === "fr" ? "en" : "fr");
  }
}
