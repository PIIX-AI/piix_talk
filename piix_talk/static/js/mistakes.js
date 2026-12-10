// The Mistakes tab.

import { PAGE, state, view } from "./core.js";
import { mistakeCard } from "./feedback.js";
import { api, categoryLabel, confirmDialog, esc, ico, kindCounts, pageIntro, toast } from "./helpers.js";
import { t } from "./i18n.js";
import { setHead } from "./shell.js";

export async function renderMistakes() {
  setHead(`<span class="title-name">${ico("📌")}${t("Lỗi")}</span>`);
  view.innerHTML = `<section class="section"><div class="empty">${t("Đang tải…")}</div></section>`;
  const all = await api("/api/mistakes");
  if (state.tab !== "mistakes") return;
  const { stats } = all;
  if (!stats.length) {
    view.innerHTML = `<section class="section"><div class="empty"><span class="icon">📌</span>${t("Chưa ghi nhận lỗi nào. Luyện thêm vài lượt nhé!")}</div></section>`;
    return;
  }
  const cat = state.mistakeCategory;
  // Kinds by how many mistakes of each the learner has, most first: the main ones as chips, the rare ones (and the
  // catch-all "other grammar") folded into one "Khác" chip, so the filter stays one short row.
  const counts = kindCounts(all.items);
  const main = counts.filter(([c, n]) => c !== "grammar" && n > 1).slice(0, 5);
  const rest = counts.filter(([c]) => !main.some(([k]) => k === c));
  const top = main[0];
  const restKinds = new Set(rest.map(([k]) => k));
  const items = cat === "__rest" ? all.items.filter((m) => restKinds.has(m.category)) : cat ? all.items.filter((m) => m.category === cat) : all.items;
  const shown = items.slice(0, state.mistakeLimit);

  view.innerHTML = `
    ${pageIntro({ icon: "📌", tone: "warn", title: top ? t("Bạn hay sai nhất: {kind}", { kind: esc(categoryLabel(top[0])) }) : t("Lỗi đã ghi nhận") })}
    <section class="section">
      <div class="chips">${kindChip("", t("Tất cả"), all.items.length, cat)}${main.map(([c, n]) => kindChip(c, categoryLabel(c), n, cat)).join("")}${rest.length ? kindChip("__rest", t("Khác"), rest.reduce((n, [, k]) => n + k, 0), cat) : ""}</div>
      <div class="mistake-grid">${shown.map((m) => mistakeCard(m, { remove: true })).join("")}</div>
      ${items.length > shown.length ? `<div class="more"><button class="btn" type="button" id="moreBtn">${t("Xem tiếp")}</button></div>` : ""}
    </section>`;

  view.querySelectorAll("[data-cat]").forEach((b) =>
    b.addEventListener("click", () => {
      state.mistakeCategory = b.dataset.cat;
      state.mistakeLimit = PAGE;
      renderMistakes();
    }));
  view.querySelector("#moreBtn")?.addEventListener("click", () => {
    state.mistakeLimit += PAGE;
    renderMistakes();
  });
  view.querySelectorAll("[data-delete]").forEach((b) =>
    b.addEventListener("click", async () => {
      if (!(await confirmDialog(t("Xoá lỗi này?"), t("Lỗi sẽ không xuất hiện trong phần ôn bài nữa."), t("Xoá")))) return;
      await api(`/api/mistakes/${b.dataset.delete}`, { method: "DELETE" });
      toast(t("Đã xoá lỗi"));
      renderMistakes();
    }));
}

// A filter chip for a kind of mistake, with how many there are; active is the kind shown now.
export function kindChip(key, label, count, active) {
  return `<button type="button" class="chip cat ${key === active ? "active" : ""}" data-cat="${esc(key)}">${esc(label)} <span class="count">${count}</span></button>`;
}
