// The end-of-session recap and its quiz.

import { usedHtml } from "./chat.js";
import { state, view } from "./core.js";
import { mistakeCard, pairHtml, patternBody } from "./feedback.js";
import { api, esc, formatDate, ico, pageIntro } from "./helpers.js";
import { t } from "./i18n.js";
import { startReview } from "./review.js";
import { setHead, setTab } from "./shell.js";

// The end-of-session recap: what this session brought, then a five-card quiz on it right away.
export async function renderRecap() {
  setHead(`<span class="title-name">${ico("📋")}${t("Tổng kết buổi học")}</span>`);
  view.innerHTML = `<section class="section"><div class="empty">${t("Đang tổng kết…")}</div></section>`;
  const r = await api("/api/recap");
  if (state.tab !== "recap") return;
  if (!r.messages) {
    view.innerHTML = `<section class="section"><div class="empty"><span class="icon">📋</span>${t("Bạn chưa nhắn tin nào. Nhắn vài câu rồi quay lại xem tổng kết nhé.")}</div></section>`;
    return;
  }
  // The latest session is the latest run of messages without a long break; it may have ended a while ago.
  const minutes = Math.max(1, Math.round((new Date(r.until) - new Date(r.since)) / 60000));
  const ago = Math.round((Date.now() - new Date(r.until)) / 60000);
  const ended = ago > 30;
  // What the session brought, in one line of what was done: the numbers over time belong to Tiến bộ, and a row of
  // zero tiles after a short session only discourages.
  const done = [
    t("{n} tin đã gửi", { n: r.messages }),
    r.fixed && t("{n} lỗi tự sửa được", { n: r.fixed }),
    r.mistakes.length && t("{n} lỗi thành thẻ ôn", { n: r.mistakes.length }),
    r.phrases.length && t("{n} cụm đã lưu", { n: r.phrases.length }),
  ].filter(Boolean).join(" · ");
  view.innerHTML = `
    ${pageIntro({ icon: "📋", tone: "vi", title: `${t(ended ? "Buổi học gần nhất" : "Buổi học này")} · ${t("{n} phút", { n: minutes })}`,
      text: `${esc(done)}.${ended ? ` ${t("Kết thúc lúc {when}.", { when: formatDate(r.until) })}` : ""}${r.quiz.length ? `<br>${t("Làm quiz ngắn để chốt lại: nhớ ngay giúp nhớ lâu hơn.")}` : ""}`,
      action: r.quiz.length ? `<button class="btn primary" type="button" id="startQuiz">${t("Làm quiz {n} câu", { n: r.quiz.length })}</button>` : "" })}
    ${r.mistakes.length ? `<section class="section"><h2>${t("Lỗi cần nhớ")}${r.mistakes.length > 3 ? ` <button type="button" class="link-btn" id="allMistakes">${t("Xem tất cả")} →</button>` : ""}</h2>
      <div class="mistake-grid">${r.mistakes.slice(0, 3).map((m) => mistakeCard(m)).join("")}</div></section>` : ""}
    ${r.phrases.length ? `<section class="section"><h2>${t("Cụm đã lưu để ôn")}</h2>${r.phrases.slice(0, 4).map(pairHtml).join("")}
      ${r.phrases.length > 4 ? `<div class="muted small">${t("và {n} cụm khác, sẽ có trong phần ôn bài.", { n: r.phrases.length - 4 })}</div>` : ""}</section>` : ""}
    ${r.patterns.length ? `<section class="section"><h2>${t("Cấu trúc câu")}</h2>
      ${r.patterns.map((p) => `<div class="recap-item">${patternBody({ ...p, examples: [] })}</div>`).join("")}</section>` : ""}
    ${r.used.length ? `<section class="section"><h2>${t("Đã dùng đúng trong hội thoại")}</h2>${usedHtml(r.used)}</section>` : ""}`;
  view.querySelector("#startQuiz")?.addEventListener("click", () => {
    startReview(r.quiz);
    setTab("review");
  });
  view.querySelector("#allMistakes")?.addEventListener("click", () => setTab("mistakes"));
}
