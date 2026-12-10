// The correction under each of the learner's messages, and fixing a mistake until it is right.

import { findMessage } from "./chat.js";
import { state, verdictOf, view } from "./core.js";
import { api, categoryLabel, esc, formatDate, ico, speakBtn, toast } from "./helpers.js";
import { t } from "./i18n.js";
import { learnBtn } from "./learn.js";
import { fillAttr, highlight, isPatternCard, parsedField } from "./review.js";
import { allConvs, refreshReviewCount, rerenderChat } from "./shell.js";

// Under a corrected sentence: listen to it and save it (when there is one), its pattern, and a small ↻ to regrade.
export function feedbackTools(text, fb, messageId, content) {
  const listen = text ? `${speakBtn(text)}${learnBtn(text, "", messageId)}` : "";
  const regrade = `<button type="button" class="link-btn icon" data-regrade="${messageId}" title="${t("Thấy chấm chưa đúng? Chấm lại")}" aria-label="${t("Chấm lại")}">↻</button>`;
  return `<div class="tools">${listen}${patternBtn(fb, messageId, content)}${regrade}</div>`;
}

// A mistake at a glance: the fix first, then its kind, how often and when, with listen (and delete) at hand.
export function mistakeCard(m, { remove = false } = {}) {
  return `<article class="mistake-card">
    <div class="mistake-meta"><span class="badge warn" title="${esc(categoryLabel(m.category))}">${esc(categoryLabel(m.category))}</span>
      ${m.times > 1 ? `<span>${t("{n} lần", { n: m.times })}</span>` : ""}${m.created_at ? `<span>${formatDate(m.created_at)}</span>` : ""}
      <span class="card-tools"><button type="button" class="icon-btn" data-speak="${esc(m.right)}" title="${t("Nghe")}">🔊</button>
        ${remove ? `<button type="button" class="icon-btn" data-delete="${m.id}" title="${t("Xoá")}">🗑</button>` : ""}</span></div>
    ${fixHtml(m)}
    ${m.explain ? `<div class="explain">${esc(m.explain)}</div>` : ""}
  </article>`;
}

export function fixHtml(item) {
  return `<div class="fix"><span class="wrong">${esc(item.wrong)}</span><span class="right">${esc(item.right)}</span></div>`;
}

// Text compared loosely, for whether one fix is inside another.
export function overlapsText(a, b) {
  const x = looseText(a), y = looseText(b);
  return Boolean(x && y) && (x.includes(y) || y.includes(x));
}

// Each mistake's explanation, said once: the note's own explanation goes with the main mistake when it is about that
// one alone (one that covers two mistakes is no explanation of either), and a text already shown is not repeated.
export function explanations(fb, main) {
  const coversOne = fb.errors.filter((e) => overlapsText(e.wrong, fb.note?.wrong)).length <= 1;
  const said = new Set();
  const out = new Map();
  for (const e of [main, ...fb.errors.filter((x) => x !== main)].filter(Boolean)) {
    const text = (e === main && coversOne && fb.note?.explain_vi) || e.explain_vi || "";
    out.set(e, said.has(text) ? "" : text);
    said.add(text);
  }
  return out;
}

// Grammar mistakes, each with its fix and why. The main one is titled by its kind; the others are listed under
// "Lỗi khác", each tagged with its kind.
export function grammarHtml(fb, errors, explained, title = "") {
  if (!errors.length) return "";
  const items = errors.map((e) => {
    const explain = explained.get(e);
    return `<div class="grammar-item">${title ? "" : `<div class="grammar-tags"><span class="tag">${esc(categoryLabel(e.category))}</span></div>`}
      ${fixHtml(e)}${explain ? `<div class="explain">${esc(explain)}</div>` : ""}</div>`;
  });
  return `<div class="fb-row fb-grammar"><div class="fb-title">${title || t("Lỗi khác")}</div>${items.join("")}</div>`;
}

// The reusable frame of a sentence, with its [slots] marked: shown once asked for (📐), while it is worked out, and
// only when there is one.
export function patternHtml(fb, messageId) {
  if (!state.patternShown.has(messageId)) return "";
  const p = fb.pattern;
  if (!p) {
    return state.patternLoading.has(messageId)
      ? `<div class="fb-row fb-pattern"><div class="fb-title">${ico("📐")}${t("Cấu trúc câu")}</div><div class="muted">${t("Đang tìm cấu trúc câu…")}</div></div>`
      : "";
  }
  if (!p.pattern) return "";
  return `<div class="fb-row fb-pattern"><div class="fb-title">${ico("📐")}${t("Cấu trúc câu dùng lại được")}</div>
    ${patternBody(p)}
    <div class="tools">${learnBtn(p.pattern, p.use_vi || "", messageId)}</div></div>`;
}

// The 📐 button: for a sentence long enough to have a frame, until it turns out to have none.
export function patternBtn(fb, messageId, content) {
  const can = fb.pattern ? Boolean(fb.pattern.pattern) : content.trim().split(/\s+/).length >= 5;
  if (!can) return "";
  const open = state.patternShown.has(messageId);
  return `<button type="button" class="link-btn" data-pattern="${messageId}">${ico("📐")}${t(open ? "Ẩn cấu trúc" : "Cấu trúc câu")}</button>`;
}

// Text compared loosely: case, punctuation and spacing aside.
export function looseText(text) {
  return String(text || "").toLowerCase().replace(/[^\p{L}\p{N}' ]+/gu, " ").replace(/\s+/g, " ").trim();
}

export function pairHtml(p) {
  return `<div class="pair"><span class="vi">${esc(p.vi)}</span><span class="arrow">→</span><span class="en">${esc(p.en)}</span></div>`;
}

// Word-class symbols of a grammar formula, what they stand for,
// with a few words each, so a tooltip is easy to remember. (The server knows the same symbols: llm.FORMULA_SYMBOLS.)
export const FORMULA_SYMBOLS = {
  S: { label: "chủ ngữ (người/vật làm)", eg: "I, we, the team" },
  V: { label: "động từ", eg: "go, make, check" },
  "V-ing": { label: "động từ thêm -ing", eg: "going, testing" },
  "to V": { label: "to + động từ", eg: "to cache, to fix" },
  V2: { label: "động từ quá khứ", eg: "went, fixed, made" },
  V3: { label: "quá khứ phân từ", eg: "done, tested, written" },
  N: { label: "danh từ", eg: "data, meeting, bug" },
  O: { label: "tân ngữ (đối tượng)", eg: "it, the report, him" },
  Adj: { label: "tính từ", eg: "quick, stable, ready" },
  Adv: { label: "trạng từ", eg: "quickly, really" },
  Time: { label: "thời gian", eg: "tomorrow, by Friday" },
  Place: { label: "nơi chốn", eg: "at the office" },
};

export function symbolTip(keys) {
  return keys.map((k) => `${k} = ${t(FORMULA_SYMBOLS[k].label)} · ${t("vd")}: ${FORMULA_SYMBOLS[k].eg}`).join(" / ");
}

// The symbols a formula part is made of ("N", "Time/N", "V (condition)"), or none for plain words.
export function formulaSymbols(part) {
  const keys = part.replace(/\(.*?\)/g, "").replace(/[.?!,]+$/, "").split("/").map((k) => k.trim());
  return keys.every((k) => FORMULA_SYMBOLS[k]) ? keys : [];
}

// A pattern with what changes marked: [slots], or the symbols of a grammar formula ("S + V + O").
export function frameHtml(pattern) {
  if (!pattern.includes(" + ")) return esc(pattern).replace(/\[[^\]]+\]/g, (slot) => `<span class="slot">${slot}</span>`);
  return pattern.split(" + ").map((part) => {
    const keys = formulaSymbols(part);
    // A tooltip on hover, or on tap (focus) where there is no mouse.
    return keys.length ? `<span class="slot" tabindex="0" data-tip="${esc(symbolTip(keys))}">${esc(part.trim())}</span>` : esc(part.trim());
  }).join(` <span class="plus">+</span> `);
}

// What the symbols in a formula stand for, only those used.
export function formulaLegend(pattern) {
  if (!pattern?.includes(" + ")) return "";
  const used = [...new Set(pattern.split(" + ").flatMap(formulaSymbols))];
  return used.length ? `<div class="formula-legend">${used.map((k) => `<b>${esc(k)}</b> = ${t(FORMULA_SYMBOLS[k].label)}`).join(" · ")}</div>` : "";
}

// A pattern with its [slots] marked, when to use it, and its examples in English and Vietnamese.
export function patternBody(p, exampleTools = () => "") {
  const frame = frameHtml(p.pattern || "");
  return `${frame ? `<div class="pattern">${frame}</div>${formulaLegend(p.pattern)}` : ""}
    ${p.use_vi ? `<div class="explain">${esc(p.use_vi)}</div>` : ""}
    ${exampleList(p.examples, { tools: exampleTools })}`;
}

// English sentences with their meaning, a listen button and optional tools; label adds a tag after the English.
export function exampleList(items, { tools = () => "", label = () => "" } = {}) {
  if (!items?.length) return "";
  return `<div class="pattern-examples">${items.map((e) => `<div class="pattern-example">
      <div>${esc(e.en)}${label(e)}</div><div class="muted">${esc(e.vi)}</div>
      <div class="tools">${speakBtn(e.en)}${tools(e)}</div></div>`).join("")}</div>`;
}

export async function loadPattern(id) {
  if (state.patternLoading.has(id)) return;
  state.patternLoading.add(id);
  rerenderChat();
  try {
    const pattern = await api(`/api/messages/${id}/pattern`, { method: "POST" });
    const message = findMessage(id);
    if (message?.feedback) message.feedback.pattern = pattern;
    if (!pattern.pattern) toast(t("Câu này ngắn, không có cấu trúc riêng để dùng lại"));
  } catch (err) {
    toast(err.message);
  }
  state.patternLoading.delete(id);
  rerenderChat();
}

// Before the correction shows, the learner tries to fix their main mistake themselves: producing the fix sticks
// far better than reading it.
// A message whose main issue the learner is still fixing: until it is right, or they give up.
export function isOpenFix(fb) {
  return Boolean(fb?.quiz) && !["correct", "skipped"].includes(fb.retry?.verdict);
}

// The newest message still waiting for the learner's fix: only its guide is made without asking, so old fixes left
// open do not each cost a model call on every visit.
export function newestOpenFix() {
  return allConvs().flatMap((c) => c.messages).filter((m) => m.role === "user" && isOpenFix(m.feedback)).at(-1)?.id;
}

export const RETRY_TIRED = 3;

// Whether the marked part is most of the sentence: then there is no "part" to retype, only the whole sentence.
export function coversMost(sentence, part) {
  return Boolean(part) && part.trim().length >= 0.7 * sentence.trim().length;
}

// The learner's own fix of their main mistake, open until they type it right. The answer stays out of sight until
// they ask for it ("Xem đáp án"); even then the box stays: typing it right themselves is the practice. A wrong try
// unlocks one more hint, the structure of the right sentence.
export function retryHtml(fb, messageId, content) {
  // The server says whether it is a grammar mistake or a better way to say it (older feedback: by its card).
  const mistake = fb.quiz === "mistake" || (fb.quiz === true && Boolean(fb.card_id));
  // After a few tries the way out comes first: being stuck should not cost the learner their mood.
  const shown = Boolean(fb.retry?.shown);
  const tiredOf = !shown && (fb.retry?.tries || 0) >= RETRY_TIRED;
  const whole = coversMost(content, fb.note.wrong);
  const task = t(whole ? "Gõ lại cả câu cho đúng" : mistake ? "Sửa phần tô màu" : "Nói phần tô màu cách khác");
  // Until the answer is shown the rule comes without the fixed words (the server blanks them).
  const rule = shown ? fb.note.explain_vi : fb.note.hint_vi;
  return `<div class="feedback has-errors"><div class="fb-row retry">
    <div class="fb-title">${ico("✍️")}${task} · ${esc(categoryLabel(fb.note.category))}</div>
    <div class="retry-sentence">${highlight(content, whole ? "" : fb.note.wrong, "wrong")}</div>
    ${rule ? `<div class="guide-line">${ico("💡")}${esc(rule)}</div>` : ""}
    ${guideHtml(fb.guide, messageId, Boolean(fb.retry))}
    ${fb.retry?.verdict ? `<div class="retry-last ${esc(fb.retry.verdict)}">${verdictLine(fb.retry, t("Lần {n}", { n: fb.retry.tries }))}</div>` : ""}
    ${shown ? answerBoxHtml(fb.retry.answer_sentence || fb.note.right, fb.note.right) : ""}
    <div class="retry-row">
      <input class="field" data-retry-input="${messageId}" maxlength="500" placeholder="${t(shown ? "Nhìn đáp án, gõ lại cho đúng…" : whole ? "Gõ lại cả câu…" : "Gõ phần đã sửa…")}"
        title="${whole ? "" : t("Gõ phần đã sửa, hoặc cả câu")}" value="${esc(fb.retry?.answer || "")}">
      <button class="btn ${tiredOf ? "" : "primary "}small" type="button" data-retry="${messageId}">${t("Kiểm tra")}</button>
    </div>
    ${shown ? "" : `<button type="button" class="link-btn reveal-btn" data-retry-skip="${messageId}"
      title="${t("Xem đáp án rồi tự gõ lại cho đúng")}">${ico("👀")}${t("Xem đáp án")}${tiredOf ? ` · ${t("bạn đã thử nhiều lần rồi")}` : ""}</button>`}
    </div></div>`;
}

// The answer, once asked for, with the fixed words marked: the learner reads it, then types it themselves.
export function answerBoxHtml(sentence, right) {
  return `<div class="retry-answer"><div class="fb-title">${ico("👀")}${t("Đáp án · gõ lại cho đúng để tiếp tục")}</div>
    <div class="text">${highlight(sentence, right, "right")}</div></div>`;
}

// A fix found alone is a win; typed right after seeing the answer, it is practice done.
export function fixedLabel({ shown, tries }) {
  return shown ? `${ico("✓")}${t("Đã gõ lại đúng")}` : `${ico("🎉")}${t("Tự sửa được")}${tries > 1 ? ` ${t("sau {n} lần thử", { n: tries })}` : ""}`;
}

// The words a fix changes: those only in the wrong part and those only in the fixed one.
export function changedWords(wrong, right) {
  const a = looseText(wrong).split(" ").filter(Boolean), b = looseText(right).split(" ").filter(Boolean);
  return [...a.filter((w) => !b.includes(w)), ...b.filter((w) => !a.includes(w))];
}


// Help for fixing the mistake, made once per message while the learner reads the reply: how their message comes
// across next to what it should say, and, once they have tried (hinted), the structure of the right sentence, which
// shows the fixed words. Filled in place when it arrives.
export function guideHtml(guide, messageId, hinted = false) {
  if (!guide) {
    if (messageId !== newestOpenFix() && !state.guideLoading.has(messageId)) {
      return `<div class="guide" data-guide="${messageId}"><button type="button" class="link-btn" data-guide-load="${messageId}">${ico("💡")}${t("Xem gợi ý sửa")}</button></div>`;
    }
    loadGuide(messageId);
    return `<div class="guide muted" data-guide="${messageId}" data-hinted="${hinted ? 1 : ""}">${t("Đang chuẩn bị gợi ý sửa…")}</div>`;
  }
  if (guide.failed) return "";
  const effect = guide.effect_vi;
  const read = guide.understood_vi
    ? `<div class="contrast-side"><span class="contrast-label">${ico("👂")}${t("Người khác sẽ hiểu")}</span>“${esc(guide.understood_vi)}”${effect ? `<small>${esc(effect)}</small>` : ""}</div>`
    : "";
  const meant = guide.intent_vi ? `<div class="contrast-side meant"><span class="contrast-label">${ico("🎯")}${t("Ý cần nói")}</span>“${esc(guide.intent_vi)}”</div>` : "";
  return `<div class="guide" data-guide="${messageId}" data-hinted="${hinted ? 1 : ""}">
    ${read || meant ? `<div class="contrast">${read}${meant}</div>` : ""}
    ${guide.skeleton && hinted ? `<div class="pattern-hint"><div class="muted">${t("Gợi ý thêm · cấu trúc câu đúng")}:</div>
      <div class="pattern">${frameHtml(guide.skeleton)}</div></div>` : ""}
  </div>`;
}

export async function loadGuide(messageId) {
  if (state.guideLoading.has(messageId)) return;
  state.guideLoading.add(messageId);
  const waiting = view.querySelector(`[data-guide="${messageId}"]`);
  if (waiting) waiting.outerHTML = `<div class="guide muted" data-guide="${messageId}" data-hinted="${waiting.dataset.hinted || ""}">${t("Đang chuẩn bị gợi ý sửa…")}</div>`;
  let guide;
  try {
    guide = await api(`/api/messages/${messageId}/guide`, { method: "POST" });
  } catch {
    guide = { failed: true };
  }
  const message = findMessage(messageId);
  if (message?.feedback) message.feedback.guide = guide;
  const el = view.querySelector(`[data-guide="${messageId}"]`);
  if (el) el.outerHTML = guideHtml(guide, messageId, Boolean(el.dataset.hinted));
}

// One try at the fix: what was written, the verdict, why, and how it reads to someone else.
export function verdictLine(retry, label, after = "") {
  const v = verdictOf(retry.verdict);
  return `${v.icon} ${label}: “${esc(retry.answer)}” · ${t(v.label)}${after}${retry.comment_vi ? ` · ${esc(retry.comment_vi)}` : ""}${understoodHtml(retry, t("Lần này nghe như"))}`;
}

// A hint in the question. A phrase card shows the minimal structure of its own answer: the structure words kept, a
// few content words replaced by their word class ([danh từ], [tính từ]...), for the learner to fill in. It shows
// from the start only when it leaves at least half the answer to recall; otherwise it waits for 💡 Gợi ý or a wrong
// try, since copying it would be no recall at all. A pattern card is its own pattern, filled with the learner's ideas.
export function patternHintHtml(item) {
  const isPattern = isPatternCard(item);
  const ex = parsedField(item, "examples");
  const frame = isPattern ? item.answer : ex?.skeleton || ex?.pattern;
  const r = state.review;
  if (frame?.includes("[") || frame?.includes(" + ")) {
    if (!isPattern && r && !patternVisible(r, item, frame)) return `<div ${fillAttr("hint", item)} hidden></div>`;
    const how = t(isPattern ? "Gợi ý mẫu câu, điền vào chỗ trống bằng ý của bạn" : ex?.skeleton ? "Cấu trúc câu, điền từ phù hợp vào chỗ trống" : "Gợi ý mẫu câu");
    // The symbols explain themselves on hover or tap: no legend under every hint.
    return `<div class="pattern-hint" ${fillAttr("hint", item)}><div class="muted">${how}:</div>
      <div class="pattern">${frameHtml(frame)}</div></div>`;
  }
  return ex === null ? `<div ${fillAttr("hint", item)} hidden></div>` : "";
}

// Whether a structure hint shows on a card yet: after a wrong try, after 💡 Gợi ý, or from the start when it gives
// little away. A mistake card's hint keeps the fixed part as it is (or shows a wrong word left out), so it is the
// answer itself: it waits for a hint or a wrong try, as in the chat's own fix.
export function patternVisible(r, item, frame) {
  if (r.revealed) return reviewFixing(r);
  if (r.hint > 0) return true;
  return item.kind !== "mistake" && hidesEnough(frame, item.answer);
}

// Words that carry no meaning of their own, left out when weighing how much of an answer a hint gives away.
export const SMALL_WORDS = new Set("a an the of to for in on at and or but i we you he she they it is are am be was were my your our me so then that this".split(" "));

export function contentWords(text) {
  return looseText(text).split(" ").filter((w) => w && !SMALL_WORDS.has(w));
}

// Whether a structure hint leaves at least half of the answer's meaningful words to recall.
export function hidesEnough(frame, answer) {
  const kept = new Set(contentWords(frame.replace(/\[[^\]]*\]/g, " ").replace(/\s\+\s/g, " ")));
  const words = contentWords(answer);
  return !words.length || words.filter((w) => kept.has(w)).length <= words.length / 2;
}

// After a wrong answer the learner fixes it until it is right, even after asking to see the answer.
export function reviewFixing(r) {
  return Boolean(r.revealed && r.check && r.check.verdict !== "correct" && r.fix?.check?.verdict !== "correct");
}

// The answer's meaning in Vietnamese, from the card's examples. On a mistake it is the intent, so a mistake with more
// than one fix (made / am making) has one clear target; under a phrase's answer, what the other person understands.
export const MEANINGS = {
  intent: { cls: "intent", label: `${ico("🎯")}${t("Ý cần nói")}`, loading: `${ico("🎯")}${t("Đang dịch ý cần nói…")}` },
  answer: { cls: "understood", label: `${ico("👂")}${t("Người khác sẽ hiểu")}`, loading: `${ico("👂")}${t("Đang dịch đáp án…")}` },
};

export function meaningHtml(item, part) {
  const { cls, label, loading } = MEANINGS[part];
  const ex = parsedField(item, "examples");
  if (ex?.text_vi) return `<div class="${cls}" ${fillAttr(part, item)}>${label}: “${esc(ex.text_vi)}”</div>`;
  return ex === null ? `<div class="${cls} muted" ${fillAttr(part, item)}>${loading}</div>` : "";
}

// A wrong answer read back in Vietnamese as written, mistakes and all: what the other person would understand.
export function understoodHtml(check, label = t("Người khác sẽ hiểu câu của bạn là")) {
  return check.understood_vi ? `<div class="understood">${ico("👂")}${label}: “${esc(check.understood_vi)}”</div>` : "";
}

export async function sendRetry(id, answer) {
  const message = findMessage(id);
  if (!message) return;
  try {
    message.feedback = await api(`/api/messages/${id}/retry`, { method: "POST", body: { answer } });
    refreshReviewCount().catch(() => {});
  } catch (err) {
    toast(err.message);
  }
  rerenderChat();
  // Still not right: back to the box for another try.
  const box = view.querySelector(`[data-retry-input="${id}"]`);
  if (box && answer) {
    box.focus();
    box.select();
  }
}

export function feedbackHtml(fb, messageId, content) {
  // Emoji-only replies have nothing to correct.
  if (!fb || fb.skipped) return "";
  if (isOpenFix(fb)) return retryHtml(fb, messageId, content);
  if (fb.failed) {
    return `<div class="feedback failed"><div class="fb-row"><div class="fb-failed">${t("Không chấm được lượt này (model trả về lỗi). Tin nhắn vẫn được lưu.")}</div>
      <div class="tools"><button type="button" class="link-btn" data-regrade="${messageId}">↻ ${t("Chấm lại")}</button></div></div></div>`;
  }
  // Only what matters most shows at first: the main mistake and the natural way to say it; a correct sentence is
  // one line. The rest waits behind one button, so a turn reads in seconds. Regrading is a small ↻ at hand.
  const main = fb.errors.find((e) => e.main) || fb.errors[0];
  const others = fb.errors.filter((e) => e !== main);
  // A note outside the grammar list is about wording, not a grammar mistake: with no mistake it is the main point.
  const wording = fb.note?.has_issue && !fb.errors.some((e) => e.main)
    ? `<div class="fb-row fb-note"><div class="fb-title">${t("Gợi ý dùng từ")} · ${esc(categoryLabel(fb.note.category))}</div>
      ${fixHtml(fb.note)}<div class="explain">${esc(fb.note.explain_vi)}</div></div>`
    : "";
  const explained = explanations(fb, main);
  const mainHtml = main ? grammarHtml(fb, [main], explained, main.category === "grammar" ? t("Ngữ pháp") : `${t("Ngữ pháp")} · ${esc(categoryLabel(main.category))}`) : "";
  // Fixed it themselves: the fixed sentence is in their bubble already, so the card is one line of praise, with
  // the natural way to say it only when that says more; the mistake and its rule wait behind "Xem thêm".
  const solved = fb.retry?.verdict === "correct";
  const fixedText = solved ? fb.retry.fixed || fb.retry.answer : content;
  const sameAsTyped = looseText(fb.natural) === looseText(fixedText);
  const rows = [];
  if (solved) {
    const kind = main || fb.note?.has_issue ? ` · ${esc(categoryLabel((main || fb.note).category))}` : "";
    rows.push(`<div class="fb-row fb-oneline retry-result correct"><span class="win">${fixedLabel(fb.retry)}${kind}</span>
      ${sameAsTyped ? "" : `<span class="fb-natural-inline"><span class="muted">${t("Tự nhiên hơn")}:</span> ${esc(fb.natural)}</span>`}
      ${feedbackTools(sameAsTyped ? fixedText : fb.natural, fb, messageId, content)}</div>`);
  } else if (!main && !wording) {
    // Correct: one line, with the natural way to say it only when it differs.
    rows.push(`<div class="fb-row fb-oneline"><span class="fb-ok">✓ ${t("Câu đúng")}</span>
      ${sameAsTyped ? "" : `<span class="fb-natural-inline"><span class="muted">${t("Tự nhiên hơn")}:</span> ${esc(fb.natural)}</span>`}
      ${feedbackTools(sameAsTyped ? "" : fb.natural, fb, messageId, content)}</div>`);
  } else {
    rows.push(mainHtml);
    rows.push(`<div class="fb-row fb-natural"><div class="fb-title">${main ? "" : `✓ ${t("Đúng ngữ pháp")} · `}${t("Tự nhiên hơn")}</div>
      <div class="text">${esc(fb.natural)}</div>${feedbackTools(fb.natural, fb, messageId, content)}</div>`);
    if (!main) rows.push(wording);
  }
  const more = [
    solved && main && t("giải thích"),
    others.length && t("{n} lỗi khác", { n: others.length }),
    fb.vi_phrases?.length && t("Việt → Anh"),
    (main || solved) && wording && t("gợi ý dùng từ"),
  ].filter(Boolean);
  if (more.length && state.moreOpen.has(messageId)) {
    if (solved) rows.push(mainHtml);
    rows.push(grammarHtml(fb, others, explained));
    if (fb.vi_phrases?.length) {
      rows.push(`<div class="fb-row fb-vi"><div class="fb-title">${t("Tiếng Việt → Tiếng Anh")}</div>
      ${fb.vi_phrases.map(pairHtml).join("")}</div>`);
    }
    if (main || solved) rows.push(wording);
    rows.push(`<div class="fb-row fb-more"><button type="button" class="link-btn" data-more="${messageId}">▴ ${t("Thu gọn")}</button></div>`);
  } else if (more.length) {
    rows.push(`<div class="fb-row fb-more"><button type="button" class="link-btn" data-more="${messageId}">▾ ${t("Xem thêm")}: ${more.join(" · ")}</button></div>`);
  }
  rows.push(patternHtml(fb, messageId));
  return `<div class="feedback${fb.errors.length && !solved ? " has-errors" : ""}${solved || (!main && !wording) ? " compact" : ""}">${rows.join("")}</div>`;
}
