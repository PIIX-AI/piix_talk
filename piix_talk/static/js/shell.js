// The app shell: the model picker, the sidebar, and switching between screens.

import { renderChat } from "./chat.js";
import { AVATAR_COLORS, state, view } from "./core.js";
import { api, closeDialog, esc, openDialog, toast } from "./helpers.js";
import { fromServer, t } from "./i18n.js";
import { renderMistakes } from "./mistakes.js";
import { renderProgress } from "./progress.js";
import { renderRecap } from "./recap.js";
import { renderReview } from "./review.js";
import { goHome, openThread, renderDm } from "./threads.js";
import { renderTranslate } from "./translate.js";

// Model picker

export async function loadModels() {
  const dot = document.getElementById("modelDot");
  const name = document.getElementById("modelName");
  try {
    const data = await api("/api/models");
    state.model = data.current;
    dot.className = data.current ? "dot ok" : "dot bad";
    // The model's name is for choosing one, not for every glance: it sits in the tooltip.
    name.textContent = t(data.current ? "AI sẵn sàng" : "Cần tải model");
    name.parentElement.title = data.current ? t("Model: {model} · bấm để đổi", { model: data.current }) : "";
    return data;
  } catch (err) {
    dot.className = "dot bad";
    name.textContent = t("LM Studio chưa chạy");
    throw err;
  }
}

document.getElementById("modelBtn").addEventListener("click", async () => {
  const server = await api("/api/lmstudio");
  let data;
  try {
    data = await loadModels();
  } catch (err) {
    const box = openDialog(`<h3>${t("Chưa kết nối LM Studio")}</h3><p>${esc(err.message)}</p>
      <p>${t("Mở LM Studio → Developer → Start Server, rồi load một model chat. Nếu server chạy ở cổng khác, sửa địa chỉ bên dưới.")}</p>
      ${serverForm(server)}
      <div class="row-actions"><button class="btn" type="button" data-close>${t("Đóng")}</button></div>`);
    box.querySelector("[data-close]").addEventListener("click", closeDialog);
    bindServerForm(box);
    return;
  }
  const box = openDialog(`
    <h3>${t("Chọn model")}</h3><p>${t("Chỉ các model đã được đo độ chính xác khi sửa câu và chấm bài.")}</p>
    <div class="option-list">${data.models.map((m) => modelOption(m, data.current)).join("")}</div>
    <p class="muted" id="downloadNote">${t("Hoặc tải trong LM Studio: tìm tên model rồi bấm Download.")}</p>
    ${serverForm(server)}`);
  bindServerForm(box);
  box.addEventListener("click", async (e) => {
    const missing = e.target.closest("[data-download]");
    if (missing) {
      await downloadModel(box, missing);
      return;
    }
    const model = e.target.closest("[data-model]")?.dataset.model;
    if (!model) return;
    await api("/api/models", { method: "PUT", body: { model } });
    closeDialog();
    await loadModels();
    toast(t("Đã chọn {model}", { model }));
  });
});

// A tested model: chosen with a click when LM Studio has it, else downloaded from here.
// A model with several builds was measured in one of them; LM Studio serves the one selected in it, which only
// LM Studio can change (My Models, the model's row).
function variantNote(m) {
  if (!m.variant || !m.serves || m.serves === m.variant) return "";
  const text = t("LM Studio đang dùng bản {serves}. Trong LM Studio, mở My Models và chọn bản {variant} của model này: đó là bản đã được kiểm tra.",
    { serves: esc(m.serves), variant: esc(m.variant) });
  return `<small class="warn">${text}</small>`;
}

function modelOption(m, current) {
  const build = m.variant ? ` · ${esc(m.variant)}` : "";
  const about = `<span class="model-about"><b>${esc(m.id)}${build}</b>
    <small>${esc(fromServer(m.note_vi))}</small>${variantNote(m)}</span>`;
  if (!m.downloaded) {
    return `<div class="option">${about}
      <button class="btn" type="button" data-download="${esc(m.id)}">${t("Tải về")} · ${m.size_gb} GB</button></div>`;
  }
  const active = m.id === current;
  return `<button type="button" class="option ${active ? "active" : ""}" data-model="${esc(m.id)}">
    ${about}<span>${active ? t("Đang dùng") : ""}</span></button>`;
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function progressText(job) {
  const done = job.total_size_bytes ? Math.floor((100 * (job.downloaded_bytes || 0)) / job.total_size_bytes) : 0;
  return `${t(job.status === "paused" ? "Tạm dừng" : "Đang tải")} · ${done}%`;
}

// LM Studio downloads the model in the background; its progress shows on the button. Done, the model is chosen.
// If LM Studio cannot (an older version, or another machine), the note says how to download it there.
async function downloadModel(box, button) {
  const model = button.dataset.download;
  const note = box.querySelector("#downloadNote");
  button.disabled = true;
  button.textContent = t("Đang bắt đầu…");
  try {
    let job = await api("/api/models/download", { method: "POST", body: { model } });
    while (job.status === "downloading" || job.status === "paused") {
      button.textContent = progressText(job);
      await sleep(2000);
      job = await api(`/api/models/download/${encodeURIComponent(job.job_id)}`);
    }
    if (job.status === "failed") throw new Error(t("LM Studio báo tải thất bại."));
    await api("/api/models", { method: "PUT", body: { model } });
    closeDialog();
    await loadModels();
    toast(t("Đã tải và chọn {model}", { model }));
  } catch (err) {
    button.disabled = false;
    button.textContent = t("Thử lại");
    note.textContent = `${err.message} ${t("Bạn có thể tải trong LM Studio (tìm {model} rồi bấm Download), hoặc chạy lms get {model}.", { model })}`;
  }
}

// Where LM Studio is: set here, it is kept in the app and wins over LMSTUDIO_URL; left empty, the app goes back
// to LMSTUDIO_URL (the environment or .env).
export function serverForm({ url, default: fallback }) {
  return `<h3 style="margin-top:18px">${t("Địa chỉ LM Studio")}</h3>
    <div class="name-row">
      <input class="field" id="serverInput" maxlength="200" value="${esc(url)}" placeholder="${esc(fallback)}" spellcheck="false">
      <button class="btn primary" type="button" id="serverSave">${t("Lưu")}</button>
    </div>
    <p class="muted" id="serverNote">${t("Để trống để dùng địa chỉ mặc định: {url}", { url: esc(fallback) })}</p>`;
}

export function bindServerForm(box) {
  const input = box.querySelector("#serverInput");
  box.querySelector("#serverSave").addEventListener("click", () => saveServer(box, input.value));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.isComposing) saveServer(box, input.value);
  });
}

// Save the address and try it: on success the dialog closes and the model list reloads; otherwise the reason
// shows under the field, and the address stays saved for when LM Studio is started.
export async function saveServer(box, url) {
  const note = box.querySelector("#serverNote");
  note.textContent = t("Đang thử kết nối…");
  try {
    const res = await api("/api/lmstudio", { method: "PUT", body: { url } });
    if (!res.ok) {
      note.textContent = `${t("Đã lưu {url}, nhưng chưa kết nối được.", { url: res.url })} ${fromServer(res.error)}`;
      return;
    }
    closeDialog();
    toast(t("Đã kết nối LM Studio ở {url} ({n} model)", { url: res.url, n: res.models }));
    await loadModels().catch(() => {});
  } catch (err) {
    note.textContent = err.message;
  }
}

// Sidebar and shell

export const sidebar = document.getElementById("sidebar");
export const scrim = document.getElementById("scrim");

export function toggleSidebar(open) {
  sidebar.classList.toggle("open", open);
  scrim.classList.toggle("show", open);
}

document.getElementById("menuBtn").addEventListener("click", () => toggleSidebar(true));
document.getElementById("homeBtn").addEventListener("click", () => {
  toggleSidebar(false);
  goHome();
});
scrim.addEventListener("click", () => toggleSidebar(false));

export function avatarHtml(key, small = false) {
  const person = state.meta.people[key];
  return `<span class="avatar${small ? " small" : ""}" style="background:${AVATAR_COLORS[key] || "#777"}">${esc(person ? person.name[0] : "?")}</span>`;
}

export function isOpen(kind, key) {
  return state.tab === "dm" && state.kind === kind && state.key === key;
}

// The open thread as "kind:key", or "" when no thread is open.
export function openThreadKey() {
  return state.tab === "dm" && state.kind ? `${state.kind}:${state.key}` : "";
}

// Every loaded conversation of the open thread, oldest first.
export function allConvs() {
  return [...state.thread, state.conv].filter(Boolean);
}

// Unread messages (counts) or tags (mentions) in a thread; the open one is being read.
export function badge(map, kind, key) {
  return isOpen(kind, key) ? 0 : state.unread[map][`${kind}:${key}`] || 0;
}

export function sideItem(kind, key, icon, name, sub = "") {
  const unread = badge("counts", kind, key);
  const typing = state.typing.has(`${kind}:${key}`);
  const right = typing
    ? `<span class="side-typing" title="${t("Đang nhập…")}"><i></i><i></i><i></i></span>`
    : unread
      ? `<span class="count ${badge("mentions", kind, key) || kind === "person" ? "" : "quiet"}">${badge("mentions", kind, key) ? "@ " : ""}${unread}</span>`
      : sub ? `<span class="side-sub">${esc(sub)}</span>` : "";
  return `<button type="button" class="side-item ${isOpen(kind, key) ? "active" : ""} ${unread ? "unread" : ""} ${typing ? "is-typing" : ""}" data-thread="${kind}:${key}">
    ${icon}<span class="side-name">${esc(name)}</span>${right}</button>`;
}

export function rerenderChat() {
  if (state.tab !== "dm" || !state.conv) return;
  const chat = view.querySelector("#chat");
  const atBottom = chat && chat.scrollHeight - chat.scrollTop - chat.clientHeight < 60;
  renderChat({ keepScroll: true });
  if (atBottom) {
    const after = view.querySelector("#chat");
    after.scrollTop = after.scrollHeight;
  }
}

// Render the chat again, keeping what the reader is looking at where it is while older messages come in above it.
export function rerenderInPlace() {
  const chat = view.querySelector("#chat");
  const fromBottom = chat.scrollHeight - chat.scrollTop;
  renderChat({ keepScroll: true });
  const after = view.querySelector("#chat");
  after.scrollTop = after.scrollHeight - fromBottom;
}

// Scrolling near the top loads the page of messages before the oldest one shown, keeping the reader's place.
export async function loadOlder() {
  const { kind, key } = state;
  const loaded = allConvs();
  const first = loaded[0]?.messages[0];
  if (state.loadingOlder || !state.hasMore || !kind || !first) return;
  state.loadingOlder = true;
  rerenderInPlace();
  try {
    const page = await api(`/api/threads/${kind}/${key}?before=${first.id}`);
    if (!isOpen(kind, key)) return;
    // The page runs oldest to newest; its last conversation may be the one already at the top.
    for (const conv of page.conversations.reverse()) {
      const top = allConvs()[0];
      if (top?.id === conv.id) top.messages = [...conv.messages, ...top.messages];
      else state.thread.unshift(conv);
    }
    state.hasMore = page.has_more;
  } catch (err) {
    toast(err.message);
  }
  state.loadingOlder = false;
  if (isOpen(kind, key)) rerenderInPlace();
}

// Someone stopped typing in a thread: update the sidebar, and the chat if it is the open one.
export function stopTyping(thread) {
  state.typing.delete(thread);
  renderSidebar();
  if (openThreadKey() === thread) rerenderChat();
}

export async function loadUnread() {
  state.unread = await api("/api/unread");
  renderSidebar();
}

// Mark the open thread read (new messages arrived while the learner was looking at it).
export async function readOpenThread() {
  if (state.tab !== "dm" || !state.kind) return;
  state.unread = await api(`/api/threads/${state.kind}/${state.key}/read`, { method: "POST" });
  renderSidebar();
}

export function renderSidebar() {
  document.getElementById("channels").innerHTML = Object.entries(state.meta.channels)
    .map(([key, c]) => sideItem("channel", key, `<span class="hash">#</span>`, c.name))
    .join("");
  document.getElementById("people").innerHTML = Object.entries(state.meta.people)
    .map(([key, p]) => sideItem("person", key, avatarHtml(key, true), p.name, t(p.role)))
    .join("");
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === state.tab));
  const unread = Object.entries(state.unread.counts).reduce((sum, [thread, n]) => sum + (isOpen(...thread.split(":")) ? 0 : n), 0);
  document.title = unread ? `(${unread}) PIIX Talk` : "PIIX Talk";
}

sidebar.addEventListener("click", (e) => {
  const thread = e.target.closest("[data-thread]")?.dataset.thread;
  const tab = e.target.closest("[data-tab]")?.dataset.tab;
  if (!thread && !tab) return;
  toggleSidebar(false);
  if (thread) openThread(...thread.split(":"));
  else setTab(tab);
});

// The learner's time zone, in minutes east of UTC: their day decides "today".
export function tzMinutes() {
  return -new Date().getTimezoneOffset();
}

export async function refreshReviewCount() {
  const summary = await api(`/api/review/summary?tz=${tzMinutes()}`);
  // The next session, not the whole backlog: a hundred due cards only discourages.
  const due = Math.min(summary.due, summary.session_size);
  const badge = document.getElementById("reviewCount");
  badge.textContent = due;
  badge.classList.toggle("hidden", !due);
}

export function setHead(title, actions = "") {
  document.getElementById("mainTitle").innerHTML = title;
  document.getElementById("mainActions").innerHTML = actions;
}

export function setTab(tab) {
  state.tab = tab;
  view.scrollTop = 0;
  render();
}

export function render() {
  view.className = "";
  renderSidebar();
  ({ dm: renderDm, translate: renderTranslate, review: renderReview, mistakes: renderMistakes, recap: renderRecap, progress: renderProgress })[state.tab]();
}
