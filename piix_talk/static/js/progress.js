// The progress page: today, badges, real skill, charts with tooltips, the calendar and the week.

import { state, view } from "./core.js";
import { fixHtml } from "./feedback.js";
import { api, categoryLabel, esc, ico } from "./helpers.js";
import { lang, t } from "./i18n.js";
import { avatarHtml, setHead, tzMinutes } from "./shell.js";
import { goChat, threadInfo, weekday } from "./threads.js";

// Progress: each day at a glance, any span from a week to all time, to see the work pay off and keep going.

export const SPAN_LABELS = { 7: t("7 ngày"), 30: t("30 ngày"), 90: t("3 tháng"), 365: t("1 năm"), all: t("Tất cả") };
// Days of practice in a span before mistakes are compared half against half (one day has no halves), and in all
// before the year's calendar shows.
export const COMPARE_DAYS = 2;
export const CALENDAR_DAYS = 14;

export async function renderProgress() {
  setHead(`<span class="title-name">${ico("📊")}${t("Tiến bộ")}</span>`);
  if (!view.querySelector(".hero")) view.innerHTML = `<section class="section"><div class="empty">${t("Đang tải…")}</div></section>`;
  const year = state.progressYear ? `&year=${state.progressYear}` : "";
  const p = await api(`/api/progress?tz=${tzMinutes()}&span=${state.progressSpan}${year}`);
  if (state.tab !== "progress") return;
  const scroll = view.scrollTop;
  // The charts show from the first day studied in the span: one day is already something to see.
  const days = p.span_summary.active_days;
  const trends = days
    ? `${progressSkill(p)}${progressActivity(p.series, p.bucket)}${progressMiniCharts(p.series, p.bucket)}`
    : `<section class="section teaser">${ico("📈")}${t("Chưa có buổi học nào trong khoảng này. Học một buổi là biểu đồ của bạn hiện ra ngay.")}</section>`;
  view.innerHTML = `${progressHero(p)}${progressBadges(p.achievements)}
    <section class="section span-bar"><div class="segmented">${Object.entries(SPAN_LABELS).map(([k, label]) =>
      `<button type="button" class="${k === p.span ? "active" : ""}" data-span="${k}">${label}</button>`).join("")}</div>
      ${spanSummary(p.span_summary)}</section>
    ${trends}${progressWeak(p.categories, days >= COMPARE_DAYS)}${progressPartners(p.partners)}
    ${days ? progressHours(p.hours) : ""}${progressCalendar(p)}${progressWeek(p)}`;
  view.scrollTop = scroll;
  // The calendar opens on the latest weeks, at its right end, where the learner's days are.
  const cal = view.querySelector(".calendar");
  if (cal) cal.scrollLeft = cal.scrollWidth;
  view.querySelector("#goPractice")?.addEventListener("click", goChat);
  view.querySelectorAll("[data-span]").forEach((b) => b.addEventListener("click", () => {
    state.progressSpan = b.dataset.span;
    renderProgress();
  }));
  view.querySelectorAll("[data-year]").forEach((b) => b.addEventListener("click", () => {
    state.progressYear = b.dataset.year ? Number(b.dataset.year) : null;
    renderProgress();
  }));
}

export function percent(part, whole) {
  return whole ? Math.round((100 * part) / whole) : null;
}

// Study time, short: minutes, hours and minutes, or just hours once it is many.
export function minutesText(m) {
  if (m >= 600) return t("{n} giờ", { n: Math.round(m / 60) });
  return m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? String(m % 60).padStart(2, "0") : ""}` : t("{n} phút", { n: m });
}

// How today went, in one line, about effort rather than marks: praise first, the usual day (once there are enough
// days for one) only as a reference, never a target far away, and a nudge only when nothing was done yet. The
// number itself is in the tiles right below.
export function dayVerdict(p) {
  const a = p.today.actions, usual = p.usual_actions;
  if (!p.today_active) {
    return { title: t("Hôm nay bạn chưa học"),
      text: t(p.streak ? "Nhắn vài câu hoặc ôn 5 thẻ để giữ chuỗi nhé." : "Chỉ cần 5 phút: nhắn vài câu với đồng nghiệp hoặc ôn 5 thẻ.") };
  }
  // The streak's number is in the box beside the verdict: the text does not say it again.
  const keep = ` ${t(p.streak > 1 ? "Mai quay lại để nối dài chuỗi nhé!" : "Quay lại ngày mai để bắt đầu chuỗi ngày học nhé.")}`;
  const done = `${t("Hôm nay bạn đã luyện rồi")} 🎉`;
  if (usual === null) return { title: done, text: `${t("Mỗi lượt là một lần luyện phản xạ.")}${keep}` };
  if (a >= usual * 1.2) return { title: `${t("Hôm nay bạn luyện nhiều hơn mọi ngày")} 🚀`, text: t("Ngày thường khoảng {n} lượt. Cố gắng tuyệt vời!", { n: usual }) };
  if (a >= usual * 0.6) return { title: `${t("Đều đặn như mọi ngày")} 💪`, text: t("Kiên trì mỗi ngày là cách nhớ lâu nhất.") };
  if (usual - a <= 10) return { title: done, text: t("Thêm {n} lượt nữa là bằng ngày thường.", { n: usual - a }) };
  return { title: done, text: `${t("Mỗi lượt là một lần luyện phản xạ.")}${keep}` };
}

// The top of the page: today, in one block. The streak beside the verdict, then today's few numbers once each.
export function progressHero(p) {
  const v = dayVerdict(p), day = p.today;
  const best = p.totals.best_streak > p.streak ? `<small>${t("Kỷ lục: {n} ngày", { n: p.totals.best_streak })}</small>` : "";
  const streak = `<div class="streak-box"><span class="streak-flame">${p.streak ? "🔥" : "✨"}</span>
      <span class="streak-value">${p.streak}</span><span class="streak-label">${t("ngày liên tiếp")}</span>${best}</div>`;
  const acc = percent(day.clean, day.graded);
  const diff = acc !== null && p.usual_accuracy !== null ? acc - p.usual_accuracy : null;
  // Only what today holds: a tile with nothing in it says nothing (a 0 reads as a failure).
  const tiles = p.today_active ? `<div class="tiles four hero-tiles">
    ${statTile("✍️", day.actions, t("Lượt luyện"), actionsBreakdown(day), "vi")}
    ${acc === null ? "" : statTile("✅", `${acc}%`, t("Câu đúng ngữ pháp"), diff ? deltaChip(diff, "%", { title: t("so với ngày thường") }) : "", acc >= 50 ? "good" : "")}
    ${day.fixed ? statTile("🩹", day.fixed, t("Lỗi tự sửa được")) : ""}
    ${statTile("⏱️", minutesText(day.minutes), t("Thời gian học"))}</div>` : "";
  return `<section class="section page-intro good hero">${streak}
    <div class="page-intro-body"><b>${esc(v.title)}</b><p>${esc(v.text)}</p>
      ${p.today_active ? "" : `<button class="btn primary small" type="button" id="goPractice">${t("Học ngay")}</button>`}</div>${tiles}</section>`;
}

// What the practice count is made of: messages sent, tries at fixing one, review answers.
export function actionsBreakdown(s) {
  return [s.messages && t("{n} tin", { n: s.messages }), s.tries && t("{n} lần sửa", { n: s.tries }), s.reviews && t("{n} thẻ ôn", { n: s.reviews })].filter(Boolean).join(" · ");
}

// A change as a chip: green when it went the good way, with ▲ / ▼ for up and down; "như cũ" when unchanged.
export function deltaChip(diff, unit = "", { fewerIsBetter = false, title = "" } = {}) {
  if (!diff) return `<span class="delta flat">${t("như cũ")}</span>`;
  const good = fewerIsBetter ? diff < 0 : diff > 0;
  const words = fewerIsBetter ? `${t(diff < 0 ? "giảm" : "tăng")} ` : "";
  return `<span class="delta ${good ? "up" : "down"}"${title ? ` title="${esc(title)}"` : ""}>${diff > 0 ? "▲" : "▼"} ${words}${Math.abs(diff)}${unit}</span>`;
}

export function statTile(icon, value, label, sub = "", kind = "") {
  return `<div class="tile ${kind}"><span class="tile-icon">${icon}</span><span class="tile-value">${value}</span>
    <span class="tile-label">${label}</span>${sub ? `<span class="tile-sub">${sub}</span>` : ""}</div>`;
}

export function formatDay(iso) {
  const [y, m, d] = iso.split("-");
  return lang === "en" ? `${monthName(Number(m))} ${Number(d)}, ${y}` : `${Number(d)}/${Number(m)}/${y}`;
}

// A month, short: T12 in Vietnamese, Dec in English.
export const MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function monthName(m) {
  return lang === "en" ? MONTHS_EN[m - 1] : `T${m}`;
}

// Milestones: the ones earned, small, and the next one or two within reach, one line each.
export function progressBadges(list) {
  const earned = list.filter((a) => a.level);
  const next = list.filter((a) => a.goal).sort((a, b) => (b.value - b.reached) / (b.goal - b.reached) - (a.value - a.reached) / (a.goal - a.reached)).slice(0, 2);
  if (!earned.length && !next.length) return "";
  return `<section class="section"><h2>${t("Huy hiệu")}</h2>
    ${earned.length ? `<div class="badge-row">${earned.map((a) => `<span class="badge-chip" title="${esc(t(a.title))}: ${t("cấp {n}", { n: a.level })}">${ico(a.icon)}${esc(t(a.title))} · ${a.reached}</span>`).join("")}</div>` : ""}
    ${next.map((a) => {
      const pct = ((a.value - a.reached) / (a.goal - a.reached)) * 100;
      return `<div class="badge-next"><span class="badge-icon">${a.icon}</span><span class="badge-next-text">${t("Còn {n} nữa để đạt {badge}", { n: a.goal - a.value, badge: `<b>${esc(t(a.title))} · ${a.goal}</b>` })}</span>
        <span class="tile-track"><span style="width:${Math.min(pct, 100)}%"></span></span></div>`;
    }).join("")}</section>`;
}

export function spanSummary(s) {
  // A label after its number agrees with it in English: 1 day, 2 days.
  const items = [[`${ico("✍️")}${s.actions}`, t("lượt luyện", { n: s.actions })], [`${ico("💬")}${s.messages}`, t("câu", { n: s.messages })],
    ...(s.accuracy === null ? [] : [[`${ico("✅")}${s.accuracy}%`, t("câu đúng")]]),
    [`${ico("⏱️")}${minutesText(s.minutes)}`, t("học")], [`${ico("📅")}${s.active_days}`, t("ngày có học", { n: s.active_days })]];
  return `<div class="span-summary">${items.map(([v, l]) => `<span><b>${v}</b> ${l}</span>`).join("")}</div>`;
}

// A bucket's label: a day, the first day of a week, or a month (with the year when it starts one).
export function bucketLabel(b, size, i) {
  const [y, m, d] = b.start.split("-").map(Number);
  if (size === "month") return m === 1 || i === 0 ? `${monthName(m)}/${String(y).slice(2)}` : monthName(m);
  return lang === "en" ? `${m}/${d}` : `${d}/${m}`;
}

// One tooltip for every chart, the hours of the day and the calendar ([data-chart-tip]): it follows the pointer over
// a bucket, and a tap shows it on a phone, where a title tooltip never shows.
export const chartTip = document.getElementById("chartTip");
export let tipOver = null, tipSize = null;

export function showChartTip(e) {
  const hit = e.target.closest?.("[data-chart-tip]") || null;
  if (hit !== tipOver) {
    tipOver?.classList.remove("on");
    tipOver = hit;
    if (!hit) return chartTip.classList.add("hidden");
    hit.classList.add("on");
    const [head, ...rows] = hit.dataset.chartTip.split("\n");
    chartTip.innerHTML = `<b>${esc(head)}</b>${rows.map((r) => `<div>${esc(r)}</div>`).join("")}`;
    chartTip.classList.remove("hidden");
    tipSize = chartTip.getBoundingClientRect();
  }
  if (!hit) return;
  // Beside the pointer, kept inside the window.
  const { width, height } = tipSize;
  const left = Math.min(e.clientX + 14, window.innerWidth - width - 8);
  const top = e.clientY - height - 12 < 8 ? e.clientY + 16 : e.clientY - height - 12;
  chartTip.style.transform = `translate(${Math.max(8, left)}px, ${top}px)`;
}

view.addEventListener("pointermove", showChartTip);
view.addEventListener("pointerdown", showChartTip);
export function hideChartTip() {
  tipOver?.classList.remove("on");
  tipOver = null;
  chartTip.classList.add("hidden");
}

view.addEventListener("pointerleave", hideChartTip);
view.addEventListener("scroll", hideChartTip, { passive: true });

// A bucket as the tooltip names it: the day, the week's first and last day, or the month.
export function bucketName(b, size) {
  const [y, m, d] = b.start.split("-").map(Number);
  if (size === "month") return lang === "en" ? `${monthName(m)} ${y}` : `Tháng ${m}/${y}`;
  if (size === "week") {
    const [, em, ed] = b.end.split("-").map(Number);
    return lang === "en" ? `Week of ${monthName(m)} ${d} – ${monthName(em)} ${ed}` : `Tuần ${d}/${m} – ${ed}/${em}`;
  }
  return lang === "en" ? `${weekday(b.start)}, ${monthName(m)} ${d}` : `${weekday(b.start)}, ${d}/${m}`;
}

// A chart's columns, one per bucket: where each one's middle is, and the band they span.
export class Columns {
  constructor(left, step, top, height) {
    Object.assign(this, { left, step, top, height });
  }

  x(i) {
    return this.left + this.step * i + this.step / 2;
  }
}

// The total of a stacked bar: its parts added up.
export function stackTotal(s, stack) {
  return stack.reduce((n, b) => n + (s[b.key] || 0), 0);
}

// The whole height of each bucket's column answers a hover or a tap with its numbers, so a short bar or a lone dot
// need not be hit exactly. lines: the rows of the tooltip for one bucket.
export function hitColumns(series, size, cols, lines) {
  return series.map((s, i) => {
    const tip = [bucketName(s, size), ...lines(s)].join("\n");
    return `<rect class="chart-hit" x="${cols.x(i) - cols.step / 2}" y="${cols.top}" width="${cols.step}" height="${cols.height}" data-chart-tip="${esc(tip)}"/>`;
  }).join("");
}

// A chart over the buckets: bars for one value, optionally a line for a percentage on its own scale.
// Bars can be stacked (bars: several {key, cls, label}), e.g. the practice count by what it was made of.
export function seriesChart(series, size, { bars: stack, line, width = 700, height = 200, unit = "", lineUnit = "%", lineMax = 100 }) {
  const w = width, h = height, top = 14, bottom = 26, left = 6, right = line ? 36 : 6;
  const plotH = h - top - bottom, step = (w - left - right) / Math.max(series.length, 1), barW = Math.min(step * 0.6, 40);
  const maxBar = Math.max(1, ...series.map((s) => stackTotal(s, stack)));
  const cols = new Columns(left, step, top, plotH);
  const labelEvery = Math.ceil(series.length / (w > 400 ? 10 : 5));
  const bars = series.map((s, i) => {
    let y = top + plotH;
    const parts = stack.map((b) => {
      const v = s[b.key] || 0, bh = (v / maxBar) * plotH;
      y -= bh;
      return v ? `<rect class="chart-bar ${b.cls || ""}" x="${cols.x(i) - barW / 2}" y="${y}" width="${barW}" height="${Math.max(bh, 2)}" rx="2"/>` : "";
    }).join("");
    const show = (series.length - 1 - i) % labelEvery === 0;
    return `<g>${parts}</g>
      ${show ? `<text class="chart-label" x="${cols.x(i)}" y="${h - 7}" text-anchor="middle">${bucketLabel(s, size, i)}</text>` : ""}`;
  }).join("");
  const hits = hitColumns(series, size, cols, (s) => [
    `${stackTotal(s, stack)}${unit}`,
    ...(stack.length > 1 ? stack.map((b) => `· ${s[b.key] || 0} ${b.label}`) : []),
    ...(line && s[line] !== null ? [`${s[line]}${lineUnit} ${t("câu đúng")}`] : []),
  ]);
  let overlay = "";
  if (line) {
    const pts = series.map((s, i) => [cols.x(i), s[line]]).filter(([, v]) => v !== null).map(([px, v]) => [px, top + plotH - (v / lineMax) * plotH, v]);
    overlay = [0, 50, 100].map((a) => {
      const gy = top + plotH - (a / 100) * plotH;
      return `<line class="chart-grid" x1="${left}" x2="${w - right}" y1="${gy}" y2="${gy}"/><text class="chart-label" x="${w - right + 6}" y="${gy + 4}">${Math.round((a / 100) * lineMax)}${lineUnit}</text>`;
    }).join("")
      + (pts.length > 1 ? `<polyline class="chart-line" points="${pts.map(([px, py]) => `${px},${py}`).join(" ")}"/>` : "")
      + pts.map(([px, py]) => `<circle class="chart-dot" cx="${px}" cy="${py}" r="${series.length > 40 ? 2.5 : 4}"/>`).join("");
  }
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img">${overlay}${bars}${hits}</svg>`;
}

// A small line chart for one value, its points joined across empty buckets.
export function lineChart(series, size, key, { unit = "", area = false, empty = t("chưa có dữ liệu") }) {
  const w = 340, h = 140, top = 12, bottom = 22, left = 6, right = 6;
  const plotH = h - top - bottom, step = (w - left - right) / Math.max(series.length, 1);
  const vals = series.map((s) => s[key]);
  const max = Math.max(1, ...vals.filter((v) => v !== null));
  const cols = new Columns(left, step, top, plotH);
  const pts = vals.map((v, i) => [cols.x(i), v]).filter(([, v]) => v !== null).map(([px, v]) => [px, top + plotH - (v / max) * plotH, v]);
  if (!pts.length) return `<div class="empty small">${t("Chưa có dữ liệu")}</div>`;
  const path = pts.map(([px, py]) => `${px},${py}`).join(" ");
  const fill = area ? `<polygon class="chart-area" points="${pts[0][0]},${top + plotH} ${path} ${pts.at(-1)[0]},${top + plotH}"/>` : "";
  const first = bucketLabel(series[0], size, 0), last = bucketLabel(series.at(-1), size, series.length - 1);
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img">${fill}<polyline class="chart-line" points="${path}"/>
    ${pts.length < 40 ? pts.map(([px, py]) => `<circle class="chart-dot" cx="${px}" cy="${py}" r="3"/>`).join("") : ""}
    ${hitColumns(series, size, cols, (s) => [s[key] === null ? empty : `${s[key]}${unit}`])}
    <text class="chart-label" x="${left}" y="${h - 6}">${first}</text><text class="chart-label" x="${w - right}" y="${h - 6}" text-anchor="end">${last}</text>
    <text class="chart-label" x="${left}" y="${top}">${max}${unit}</text></svg>`;
}

// The practice count, stacked by what it was made of, with the share of sentences written right.
export const ACTION_PARTS = [
  { key: "messages", cls: "", label: t("tin nhắn") },
  { key: "tries", cls: "tries", label: t("lần sửa") },
  { key: "reviews", cls: "reviews", label: t("thẻ ôn") },
];

export function progressActivity(series, size) {
  return `<section class="section"><h2>${ico("✍️")}${t("Lượt luyện")}</h2>
    <div class="chart-legend"><span><i class="key bar"></i>${t("Tin nhắn")}</span><span><i class="key bar tries"></i>${t("Sửa lại")}</span>
      <span><i class="key bar reviews"></i>${t("Ôn bài")}</span><span><i class="key line"></i>${t("Tỉ lệ câu đúng")}</span></div>
    ${seriesChart(series, size, { bars: ACTION_PARTS, line: "accuracy", unit: ` ${t("lượt")}` })}</section>`;
}

export function progressMiniCharts(series, size) {
  return `<div class="mini-charts">
    <section class="section"><h2>${ico("⏱️")}${t("Thời gian học")}</h2>${seriesChart(series, size, { bars: [{ key: "minutes" }], unit: ` ${t("phút")}`, width: 340, height: 160 })}</section>
    <section class="section"><h2>${ico("✏️")}${t("Độ dài câu trung bình")}</h2><p class="muted small">${t("Câu dài dần là bạn nói trôi chảy hơn.")}</p>${lineChart(series, size, "words", { unit: ` ${t("từ / câu")}`, empty: t("không nhắn câu nào") })}</section>
    <section class="section"><h2>${ico("🧩")}${t("Cụm từ & lỗi đã lưu")}</h2><p class="muted small">${t("Tổng số thẻ tích luỹ được để ôn.")}</p>${lineChart(series, size, "saved", { area: true, unit: ` ${t("thẻ")}` })}</section>
  </div>`;
}

// Skill rather than effort: mistakes per 100 words over the span (writing easier sentences does not flatter it),
// and whether old mistakes come back, the clearest sign that learning stuck.
export function progressSkill(p) {
  const o = p.old_mistakes, rate = p.span_summary.errors_per_100;
  const back = o.old
    ? `<div class="skill-big"><b>${o.repeated}</b>/${o.old}</div>
      <div class="muted small">${t("lỗi cũ (mắc từ {n} ngày trước trở lên) bị lặp lại trong khoảng này", { n: o.after_days })}${o.repeated ? "" : ` · ${t("tuyệt vời!")}`}</div>
      ${o.examples.map((e) => `<div class="skill-repeat">${fixHtml(e)}</div>`).join("")}`
    : `<div class="muted small">${t("Cần ít nhất {n} ngày dữ liệu: lỗi mắc từ {n} ngày trước mà không lặp lại là bạn đã nhớ.", { n: o.after_days })}</div>`;
  return `<div class="mini-charts">
    <section class="section"><h2>${ico("🎯")}${t("Lỗi trên 100 từ")}</h2>
      <p class="muted small">${t("Càng thấp càng tốt. Viết câu dễ hơn không làm số này đẹp lên, nên nó đo năng lực thật.")}${rate === null ? "" : ` ${t("Khoảng này")}: <b>${rate}</b>.`}</p>
      ${lineChart(p.series, p.bucket, "errors_per_100", { unit: ` ${t("lỗi / 100 từ")}`, empty: t("không nhắn câu nào") })}</section>
    <section class="section"><h2>${ico("🔁")}${t("Lỗi cũ có quay lại không?")}</h2>${back}</section>
  </div>`;
}

// Which kinds of mistake are getting rarer: the first half of the span against the second.
// With too few days, the halves of the span are a day each: no trend, so no change is shown.
export function progressWeak(categories, trend) {
  if (!categories.length) return "";
  const max = Math.max(...categories.map((c) => Math.max(c.early, c.late)));
  return `<section class="section"><h2>${t("Các loại lỗi")}</h2>
    ${trend ? `<div class="chart-legend"><span><i class="key weak-before"></i>${t("Nửa đầu")}</span><span><i class="key weak-now"></i>${t("Nửa sau")}</span></div>` : ""}
    <div class="weak-chart">${categories.map((c) => {
      // Fewer mistakes is the good direction.
      const status = !trend ? "" : c.early ? deltaChip(c.late - c.early, "", { fewerIsBetter: true }) : `<span class="delta flat">${t("mới")}</span>`;
      return `<div class="weak-row"><span class="weak-name">${esc(categoryLabel(c.category))}</span>
        <span class="weak-bars"><i class="before" style="width:${(c.early / max) * 100}%"></i><i class="now" style="width:${(c.late / max) * 100}%"></i></span>
        <b>${c.count}</b>${status}</div>`;
    }).join("")}</div></section>`;
}

// A thread's avatar and name, or null for a conversation from before people and channels existed (it names nobody).
export function partnerOf(thread) {
  const [kind, key] = thread.split(":");
  if (kind === "person" && state.meta.people[key]) return [avatarHtml(key, true), threadInfo(kind, key).name];
  if (kind === "channel" && state.meta.channels[key]) return [`<span class="avatar small">#</span>`, threadInfo(kind, key).name];
  return null;
}

// Who the learner talks to most: people and channels.
export function progressPartners(all) {
  const list = all.filter((p) => partnerOf(p.thread));
  if (!list.length) return "";
  const max = list[0].messages;
  return `<section class="section"><h2>${t("Bạn trò chuyện nhiều nhất với")}</h2><div class="partner-list">${list.map((p) => {
    const [avatar, name] = partnerOf(p.thread);
    return `<div class="partner-row">${avatar}<span class="partner-name">${esc(name)}</span>
      <span class="partner-bar"><i style="width:${(p.messages / max) * 100}%"></i></span><b>${p.messages}</b></div>`;
  }).join("")}</div></section>`;
}

// When in the day the learner studies, and when they write best.
export function progressHours(hours) {
  const total = hours.reduce((n, h) => n + h.messages, 0);
  if (!total) return "";
  const max = Math.max(...hours.map((h) => h.messages));
  const busiest = hours.reduce((a, b) => (b.messages > a.messages ? b : a));
  const best = hours.filter((h) => h.messages >= 5 && h.accuracy !== null).sort((a, b) => b.accuracy - a.accuracy)[0];
  return `<section class="section"><h2>${t("Giờ học trong ngày")}</h2>
    <p class="muted">${t("Bạn hay học nhất lúc {hour}", { hour: `<b>${busiest.hour}h</b>` })}${best ? `, ${t("viết đúng nhất lúc {hour} ({n}% câu đúng)", { hour: `<b>${best.hour}h</b>`, n: best.accuracy })}` : ""}.</p>
    <div class="hours">${hours.map((h) => `<span class="hour-col" data-chart-tip="${h.hour}h – ${h.hour + 1}h\n${t("{n} câu", { n: h.messages })}${h.accuracy === null ? "" : `\n${h.accuracy}% ${t("câu đúng")}`}">
      <i style="height:${(h.messages / max) * 100}%"></i><small>${h.hour % 3 === 0 ? h.hour : ""}</small></span>`).join("")}</div></section>`;
}

// How dark a day's square is, from 0 (nothing done) to 4.
export function activityLevel(n) {
  return n === 0 ? 0 : n < 5 ? 1 : n < 15 ? 2 : n < 30 ? 3 : 4;
}

// A year of days, a square each, darker the more was done; earlier years one click away.
export function progressCalendar(p) {
  const days = p.calendar;
  const firstWeekday = (new Date(`${days[0].date}T00:00:00`).getDay() + 6) % 7;
  const cells = [...Array(firstWeekday).fill(`<span class="day-cell pad"></span>`), ...days.map((d) =>
    `<span class="day-cell l${activityLevel(d.count)}" data-chart-tip="${esc(formatDay(d.date))}\n${t("{n} lượt luyện", { n: d.count })}"></span>`)];
  // A month's name over the column where it starts.
  const months = [];
  days.forEach((d, i) => {
    if (d.date.endsWith("-01") || i === 0) months.push({ col: Math.floor((i + firstWeekday) / 7), name: monthName(Number(d.date.slice(5, 7))) });
  });
  const active = days.filter((d) => d.count).length;
  // A year of squares with a handful of days is nearly all empty: the calendar comes once there is a month's worth.
  if (!p.calendar_year && p.totals.active_days < CALENDAR_DAYS) return "";
  const years = p.years.length > 1 || p.calendar_year
    ? `<div class="segmented small"><button type="button" class="${p.calendar_year ? "" : "active"}" data-year="">${t("12 tháng gần đây")}</button>
      ${p.years.map((y) => `<button type="button" class="${p.calendar_year === y ? "active" : ""}" data-year="${y}">${y}</button>`).join("")}</div>` : "";
  return `<section class="section"><h2>${t("Lịch học")}${p.calendar_year ? ` · ${t("{n} ngày có học", { n: active })}` : ""}</h2>${years}
    <div class="calendar"><div class="calendar-days"><span></span><span>${t("T2")}</span><span></span><span>${t("T4")}</span><span></span><span>${t("T6")}</span><span></span><span>${t("CN")}</span></div>
      <div class="calendar-body"><div class="calendar-months">${months.map((m) => `<span style="grid-column:${m.col + 1}">${m.name}</span>`).join("")}</div>
      <div class="calendar-grid">${cells.join("")}</div></div></div>
    <div class="calendar-legend">${t("Ít")} ${[0, 1, 2, 3, 4].map((l) => `<span class="day-cell l${l}"></span>`).join("")} ${t("Nhiều")}</div></section>`;
}

// One number this week, with how it changed from last week.
export function weekRow(label, now, before, unit = "") {
  return `<div class="week-row"><span>${label}</span><b>${now === null ? "–" : `${now}${unit}`}</b>
      ${now !== null && before !== null ? deltaChip(now - before, unit) : ""}</div>`;
}

// This week against the last, once there is a last week to compare with: each number with how it changed.
export function progressWeek(p) {
  const a = p.this_week, b = p.last_week;
  if (!b.actions) return "";
  return `<section class="section"><h2>${t("Tuần này so với tuần trước")}</h2>
    <div class="week">${weekRow(t("Lượt luyện"), a.actions, b.actions)}${weekRow(t("Số ngày có học"), a.active_days, b.active_days)}
      ${weekRow(t("Tỉ lệ câu đúng"), a.accuracy, b.accuracy, "%")}${weekRow(t("Thẻ đã ôn"), a.reviews, b.reviews)}${weekRow(t("Lỗi tự sửa được"), a.fixed, b.fixed)}</div></section>`;
}
