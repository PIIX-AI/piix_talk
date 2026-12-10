// Small helpers every screen uses: escaping, the API call, toasts, dialogs, notifications, formatting.

import { CATEGORY_LABELS, overlay, state, toastEl } from "./core.js";
import { fromServer, lang, t } from "./i18n.js";
import { avatarHtml, setTab } from "./shell.js";
import { openThread } from "./threads.js";

export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

// An emoji before a label, with the same gap everywhere (a plain space renders tight next to emoji).
export function ico(emoji) {
  return `<span class="ico">${emoji}</span>`;
}

export function speakBtn(text) {
  return `<button type="button" class="link-btn" data-speak="${esc(text)}">${ico("🔊")}${t("Nghe")}</button>`;
}

export async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(errorText(data.detail));
  return data;
}

// The server's reason for refusing a request: its message, or the first field it rejected (a 422 lists them, with
// pydantic's "Value error, " in front of the message the app wrote).
export function errorText(detail) {
  if (typeof detail === "string") return fromServer(detail);
  const first = Array.isArray(detail) ? detail[0]?.msg : "";
  return first ? fromServer(first.replace(/^Value error, /, "")) : t("Có lỗi xảy ra");
}

export function toast(text) {
  toastEl.textContent = text;
  toastEl.classList.remove("hidden");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => toastEl.classList.add("hidden"), 2600);
}

// The study session started when the page was first opened in this tab; after a while of chatting, the learner
// is offered the recap.
export const RECAP_AFTER = 20 * 60_000;

export function sessionStart() {
  try {
    let start = sessionStorage.getItem("piix_talk.session");
    if (!start) {
      start = new Date().toISOString();
      sessionStorage.setItem("piix_talk.session", start);
    }
    return start;
  } catch {
    // Storage blocked: the session is this page load.
    sessionStart.fallback ??= new Date().toISOString();
    return sessionStart.fallback;
  }
}

export function offerRecap() {
  if (state.recapOffered || Date.now() - new Date(sessionStart()) < RECAP_AFTER) return;
  state.recapOffered = true;
  notify({
    title: t("Bạn đã học được một lúc rồi"),
    text: t("Xem tổng kết buổi học và làm quiz 5 câu để chốt lại nhé."),
    open: () => setTab("recap"),
  });
}

// Notifications for messages meant for the learner (a tag, a DM), as cards at the top right like a team chat.
// Clicking one opens its thread; they leave on their own after a while.
export const NOTICE_TIME = 8000;

export function notify({ kind, key, speaker, title, text, mention, open }) {
  const box = document.getElementById("notices");
  const card = document.createElement("div");
  card.className = `notice ${mention ? "mention" : "dm"}`;
  card.setAttribute("role", "button");
  card.tabIndex = 0;
  card.innerHTML = `${speaker ? avatarHtml(speaker) : `<span class="avatar me">📋</span>`}
    <div class="notice-body"><div class="notice-title">${esc(title)}</div><div class="notice-text">${esc(text)}</div></div>
    <button type="button" class="notice-close" aria-label="${t("Đóng")}">×</button>`;
  card.addEventListener("click", (e) => {
    dismissNotice(card);
    if (e.target.closest(".notice-close")) return;
    if (open) open();
    else openThread(kind, key);
  });
  box.prepend(card);
  // Keep at most three on screen.
  [...box.children].slice(3).forEach((old) => old.remove());
  setTimeout(dismissNotice, NOTICE_TIME, card);
}

export function dismissNotice(card) {
  card.classList.add("leaving");
  setTimeout(card.remove.bind(card), 200);
}

export function formatTime(iso) {
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

// Day and month as each language writes them: 10/12 in Vietnamese, Dec 10 in English.
export function formatDate(iso) {
  const d = new Date(iso);
  if (lang === "en") {
    const day = d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: sameYearAs(d) ? undefined : "numeric" });
    return `${day} · ${formatTime(iso)}`;
  }
  return `${d.getDate()}/${d.getMonth() + 1}${sameYearAs(d) ? "" : `/${d.getFullYear()}`} · ${formatTime(iso)}`;
}

export function sameYearAs(d) {
  return d.getFullYear() === new Date().getFullYear();
}

// Mistake kinds with how many mistakes of each, most first: [[kind, count], ...].
export function kindCounts(items) {
  const byKind = {};
  for (const m of items) byKind[m.category] = (byKind[m.category] || 0) + 1;
  return Object.entries(byKind).sort((a, b) => b[1] - a[1]);
}

export function categoryLabel(category) {
  return t(CATEGORY_LABELS[category] || "Khác");
}

export function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// A tag of someone in a message (@name), not part of a longer word. Not \b: in JavaScript it treats accented
// letters as non-word, so "@Tú" would never match.
export function tagRegExp(name) {
  return new RegExp(`@${escapeRegExp(name)}(?![\\p{L}\\p{N}])`, "giu");
}

export function speak(text) {
  if (!("speechSynthesis" in window)) return toast(t("Trình duyệt không hỗ trợ đọc"));
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-US";
  u.rate = 0.95;
  speechSynthesis.speak(u);
}

export function openDialog(html) {
  overlay.innerHTML = `<div class="dialog" role="dialog" aria-modal="true">${html}</div>`;
  overlay.classList.remove("hidden");
  return overlay.firstElementChild;
}

export function closeDialog() {
  overlay.classList.add("hidden");
  overlay.innerHTML = "";
}

overlay.addEventListener("click", (e) => {
  if (e.target === overlay) closeDialog();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !overlay.classList.contains("hidden")) closeDialog();
});

export function confirmDialog(title, body, okLabel) {
  return new Promise((resolve) => {
    const box = openDialog(`
      <h3>${esc(title)}</h3><p>${esc(body)}</p>
      <div class="row-actions">
        <button class="btn" data-act="no" type="button">${t("Giữ lại")}</button>
        <button class="btn primary" data-act="yes" type="button">${esc(okLabel)}</button>
      </div>`);
    box.addEventListener("click", (e) => {
      const act = e.target.closest("[data-act]")?.dataset.act;
      if (!act) return;
      closeDialog();
      resolve(act === "yes");
    });
  });
}

// The top of every page (progress, review, mistakes, recap): what it is about in one line, the one thing to do
// there, and its colour (good, accent, warn, vi). title and text are HTML, escaped by the caller.
export function pageIntro({ icon, title, text = "", tone = "accent", action = "" }) {
  return `<section class="section page-intro ${tone}"><span class="page-icon">${icon}</span>
    <div class="page-intro-body"><b>${title}</b>${text ? `<p>${text}</p>` : ""}${action}</div></section>`;
}
