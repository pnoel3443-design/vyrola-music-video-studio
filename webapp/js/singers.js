// Virtual Singers — permanent library panel (Vyrola) + Magic Singer casting.
// "Cast in next video" syncs the singer into the Mondo actor cast (no duplicates),
// selects her in the Music Video project and persists the assignment.

import { $, $$, api, notice } from "./core.js";
import { t } from "./i18n.js";
import { loadActors } from "./library.js";
import { scheduleSave } from "./project.js";

let singers = [];
let selectedId = "";
let editingId = "";

async function loadSingers() {
  const response = await api("/api/vyrola/singers");
  const data = await response.json();
  singers = data.singers || [];
  renderLibrary();
  renderSingerOptions();
}

function castCheckbox(singerId) {
  return document.querySelector(`#cast-checkbox-list input[value="${CSS.escape(singerId)}"]`);
}

function renderSingerOptions() {
  const select = $("#scenario-singer");
  if (!select) return;
  const current = select.value;
  select.innerHTML = "";
  const none = document.createElement("option");
  none.value = "";
  none.textContent = "—";
  select.append(none);
  for (const singer of singers) {
    const option = document.createElement("option");
    option.value = singer.id;
    option.textContent = singer.name;
    select.append(option);
  }
  select.value = current || selectedId;
}

function renderLibrary() {
  const grid = $("#singer-list");
  if (!grid) return;
  grid.innerHTML = "";
  if (!singers.length) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = t("singers.empty", "No singers yet — create your first one.");
    grid.append(empty);
    return;
  }
  for (const singer of singers) {
    const card = document.createElement("article");
    card.className = "singer-card" + (singer.id === selectedId ? " selected" : "");

    const title = document.createElement("h3");
    title.textContent = singer.name;
    const tag = document.createElement("span");
    tag.className = "singer-tag";
    tag.textContent = t(`singers.gender.${singer.gender}`, singer.gender);
    if (castCheckbox(singer.id)?.checked) {
      const castTag = document.createElement("span");
      castTag.className = "singer-tag vyrola-cast-ok";
      castTag.textContent = `✓ ${t("singers.cast_in", "Distribuée dans le clip")}`;
      title.append(" ", castTag);
    }

    const appearance = document.createElement("p");
    appearance.textContent = singer.appearance || "";

    const voice = document.createElement("p");
    const bits = [singer.voice?.timbre, singer.voice?.range, singer.voice?.language].filter(Boolean);
    voice.textContent = bits.join(" · ");

    const refs = document.createElement("p");
    refs.textContent = `${(singer.references || []).length} × ${t("singers.references", "reference images")}`;

    const actions = document.createElement("div");
    actions.className = "singer-actions";

    const edit = document.createElement("button");
    edit.className = "quiet";
    edit.textContent = t("singers.edit", "Edit");
    edit.onclick = () => fillForm(singer);

    const cast = document.createElement("button");
    cast.className = "primary";
    cast.textContent = t("singers.use", "Cast in next video");
    cast.onclick = () => castSinger(singer, cast);

    actions.append(edit, cast);
    if (castCheckbox(singer.id)?.checked) {
      const uncast = document.createElement("button");
      uncast.className = "quiet";
      uncast.textContent = t("singers.uncast", "Retirer du clip");
      uncast.onclick = () => uncastSinger(singer);
      actions.append(uncast);
    }

    const del = document.createElement("button");
    del.className = "quiet";
    del.textContent = t("singers.delete", "Delete singer");
    del.onclick = async () => {
      if (!confirm(`${t("singers.delete", "Delete singer")} — ${singer.name}?`)) return;
      await api(`/api/vyrola/singers/${encodeURIComponent(singer.id)}`, { method: "DELETE" });
      if (selectedId === singer.id) selectedId = "";
      notice(`Singer deleted — ${singer.name}`);
      await loadSingers();
      renderRefs();
    };
    actions.append(del);

    card.append(title, tag, appearance, voice, refs, actions);
    grid.append(card);
  }
}

async function castSinger(singer, button) {
  try {
    if (button) { button.disabled = true; button.textContent = t("status.working", "Action en cours…"); }
    const response = await api(`/api/vyrola/singers/${encodeURIComponent(singer.id)}/cast`, { method: "POST" });
    const data = await response.json();
    await loadActors();
    const checkbox = castCheckbox(data.actor.id);
    if (checkbox && !checkbox.checked) {
      checkbox.checked = true;
      checkbox.dispatchEvent(new Event("change", { bubbles: true }));
    }
    const option = $("#scenario-singer");
    if (option) option.value = singer.id;
    selectedId = singer.id;
    try { localStorage.setItem("vyrola-cast-singer", singer.id); } catch {}
    scheduleSave();
    notice(`✓ ${singer.name} — ${t("singers.cast_ok", "distribuée dans le prochain clip (visible dans l'onglet Clip musical)")}`);
  } catch (error) {
    notice(String(error?.message || error));
  } finally {
    if (button) { button.disabled = false; button.textContent = t("singers.use", "Cast in next video"); }
    renderLibrary();
    renderRefs();
  }
}

async function uncastSinger(singer) {
  try {
    await api(`/api/vyrola/singers/${encodeURIComponent(singer.id)}/cast`, { method: "DELETE" });
    await loadActors();
  } catch {
    // Already absent from Mondo actors; still clear the local UI selection.
  }
  const checkbox = castCheckbox(singer.id);
  if (checkbox?.checked) {
    checkbox.checked = false;
    checkbox.dispatchEvent(new Event("change", { bubbles: true }));
  }
  try { localStorage.removeItem("vyrola-cast-singer"); } catch {}
  scheduleSave();
  notice(`${singer.name} — ${t("singers.uncast_ok", "retirée du clip")}`);
  renderLibrary();
}

function fillForm(singer) {
  editingId = singer.id;
  const form = $("#singer-form");
  if (!form) return;
  form.name.value = singer.name || "";
  form.gender.value = singer.gender || "neutral";
  form.appearance.value = singer.appearance || "";
  form.identity_notes.value = singer.identity_notes || "";
  form.timbre.value = singer.voice?.timbre || "";
  form.range.value = singer.voice?.range || "";
  form.language.value = singer.voice?.language || "";
  form.vibrato.value = singer.voice?.vibrato || "";
  selectedId = singer.id;
  renderLibrary();
  renderRefs();
}

function renderRefs() {
  const list = $("#singer-ref-list");
  const hint = $("#singer-ref-hint");
  if (!list) return;
  list.innerHTML = "";
  const singer = singers.find(item => item.id === selectedId);
  if (!singer) {
    if (hint) hint.textContent = "Select a singer in the library to manage their reference images. Up to 9 images per singer.";
    return;
  }
  if (hint) hint.textContent = `${singer.name} — ${(singer.references || []).length}/9`;

  for (const filename of singer.references || []) {
    const wrap = document.createElement("div");
    const img = document.createElement("img");
    img.className = "singer-ref-thumb";
    img.src = `/api/vyrola/singers/${encodeURIComponent(singer.id)}/references/${encodeURIComponent(filename)}`;
    img.alt = filename;
    const remove = document.createElement("button");
    remove.className = "quiet";
    remove.textContent = "×";
    remove.onclick = async () => {
      await api(`/api/vyrola/singers/${encodeURIComponent(singer.id)}/references/${encodeURIComponent(filename)}`,
        { method: "DELETE" });
      await loadSingers();
      renderRefs();
    };
    wrap.append(img, remove);
    list.append(wrap);
  }

  const uploadInput = document.createElement("input");
  uploadInput.type = "file";
  uploadInput.accept = "image/*";
  uploadInput.onchange = async () => {
    if (!uploadInput.files.length) return;
    const body = new FormData();
    body.append("file", uploadInput.files[0]);
    try {
      await api(`/api/vyrola/singers/${encodeURIComponent(singer.id)}/references`, { method: "POST", body });
      notice(t("singers.upload", "Add reference image"));
    } catch (error) {
      notice(String(error?.message || error));
    }
    await loadSingers();
    renderRefs();
  };
  list.append(uploadInput);
}

function initForm() {
  const form = $("#singer-form");
  if (!form) return;
  form.onsubmit = async event => {
    event.preventDefault();
    const payload = {
      id: editingId || form.name.value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48),
      name: form.name.value.trim(),
      gender: form.gender.value,
      appearance: form.appearance.value.trim(),
      identity_notes: form.identity_notes.value.trim(),
      voice: {
        timbre: form.timbre.value.trim(),
        range: form.range.value.trim(),
        language: form.language.value.trim(),
        vibrato: form.vibrato.value.trim()
      }
    };
    try {
      if (editingId) {
        const { id, ...patch } = payload;
        await api(`/api/vyrola/singers/${encodeURIComponent(editingId)}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(patch)
        });
        notice(`Singer updated — ${payload.name}`);
      } else {
        if (!payload.id) payload.id = "singer-" + Date.now().toString(36);
        await api("/api/vyrola/singers", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        notice(`Singer created — ${payload.name}`);
      }
      editingId = "";
      form.reset();
      await loadSingers();
      renderRefs();
    } catch (error) {
      notice(String(error?.message || error));
    }
  };
}

export async function initSingers() {
  initForm();
  try {
    await loadSingers();
    renderRefs();
    let stored = "";
    try { stored = localStorage.getItem("vyrola-cast-singer") || ""; } catch {}
    if (stored && singers.some(s => s.id === stored)) {
      selectedId = stored;
      const option = $("#scenario-singer");
      if (option) option.value = stored;
      renderLibrary();
      renderRefs();
    }
  } catch {
    // Server not reachable yet; the panel will load on demand.
  }
}

export { loadSingers };
