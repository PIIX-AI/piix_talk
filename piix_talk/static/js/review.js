// Review: the day's cards, hints, checking and grading an answer, and the end of a round.

import { PAGE, state, verdictOf, view } from "./core.js";
import { answerBoxHtml, coversMost, exampleList, fixedLabel, frameHtml, looseText, meaningHtml, patternBody, patternHintHtml, patternVisible, reviewFixing, understoodHtml, verdictLine } from "./feedback.js";
import { api, categoryLabel, confirmDialog, esc, formatDate, ico, kindCounts, pageIntro, speakBtn, toast } from "./helpers.js";
import { fromServer, t } from "./i18n.js";
import { learnBtn } from "./learn.js";
import { refreshReviewCount, setHead, setTab, tzMinutes } from "./shell.js";
import { goChat } from "./threads.js";

export const GRADES = [
  { key: "again", label: t("Quên"), hint: t("Ôn lại ngay") },
  { key: "hard", label: t("Hơi khó"), hint: t("Ngày mai") },
  { key: "good", label: t("Nhớ rồi"), hint: t("Giãn lịch") },
];

// A card checked and with its examples, the meaning and structure hints among them.
export function readyCard(item) {
  return prepareCard(item).then(() => loadExamples(item));
}

export function startReview(queue) {
  state.review = { ...FRESH_CARD, queue, index: 0, counts: { again: 0, hard: 0, good: 0 }, graded: new Set() };
}

export function renderReview() {
  setHead(`<span class="title-name">${ico("🔁")}${t("Ôn bài")}</span>`);
  if (state.review?.done) return renderReviewDone();
  if (state.review) return renderReviewCard();
  renderReviewHome();
}

export async function renderReviewHome() {
  view.innerHTML = `<section class="section"><div class="empty">${t("Đang tải…")}</div></section>`;
  const [data, mistakesData] = await Promise.all([api(`/api/review?tz=${tzMinutes()}`), api("/api/mistakes")]);
  if (state.tab !== "review" || state.review) return;
  const { phrase, mistake, due } = data.summary;
  const nextDue = [phrase.next_due_at, mistake.next_due_at].filter(Boolean).sort()[0];

  if (!phrase.total && !mistake.total) {
    view.innerHTML = `<section class="section"><div class="empty"><span class="icon">🔁</span>
      ${t("Chưa có gì để ôn. Cụm từ và lỗi từ các buổi luyện sẽ xuất hiện ở đây.")}
      <div class="setup-actions" style="margin-top:14px"><button class="btn primary" type="button" id="goPractice">${t("Bắt đầu luyện")}</button></div></div></section>`;
    view.querySelector("#goPractice").addEventListener("click", goChat);
    return;
  }

  const reviewedToday = data.reviewed_today;
  // One number to act on, the same as the sidebar badge: this round. What waits for later rounds is not today's job.
  const round = data.queue.length;
  const today = reviewedToday ? `<span class="good-note">${t("Hôm nay bạn đã ôn {n} thẻ", { n: reviewedToday })} 👏</span>` : "";
  // What the round holds, so the learner knows what kind of practice is coming.
  const kinds = { mistake: "{n} sửa lỗi", phrase: "{n} cụm từ" };
  const mix = Object.entries(kinds).map(([k, label]) => [data.queue.filter((x) => x.kind === k).length, label])
    .filter(([n]) => n).map(([n, label]) => `<span class="chip static">${t(label, { n })}</span>`).join("");
  view.innerHTML = `
    ${due
      ? pageIntro({ icon: "📚", tone: "accent", title: `${t(reviewedToday ? "Còn {n} thẻ cho bạn" : "Hôm nay có {n} thẻ cho bạn", { n: round })} · ${t("khoảng {n} phút", { n: Math.max(1, Math.round(round * 0.6)) })}`,
        text: `${mix ? `<span class="round-mix">${mix}</span>` : ""}${today}`,
        action: `<button class="btn primary" type="button" id="startReview">${t("Bắt đầu ôn")}</button>` })
      : pageIntro({ icon: "✅", tone: "good", title: `${t("Xong hết cho hôm nay")} 🎉`,
        text: `${today} ${nextDue ? t("Lượt tiếp theo: {when}.", { when: formatDate(nextDue) }) : ""}`,
        action: `<button class="btn primary" type="button" id="goPractice">${t("Luyện chat tiếp")}</button>` })}
    ${weakPointsHtml(mistakesData)}`;
  view.querySelector("#goPractice")?.addEventListener("click", goChat);
  view.querySelector("#weakLink")?.addEventListener("click", () => {
    state.mistakeCategory = view.querySelector("#weakLink").dataset.cat;
    state.mistakeLimit = PAGE;
    setTab("mistakes");
  });
  view.querySelector("#startReview")?.addEventListener("click", () => {
    startReview(data.queue);
    renderReview();
  });
  // Get the first card ready now, so the session starts without a wait; sorting old mistakes comes after it.
  (data.queue[0] ? readyCard(data.queue[0]) : Promise.resolve()).finally(sortOldMistakes);
}

// The kind of mistake the learner makes most, as one line that opens it in the Lỗi tab (which owns the list and the
// counts): counted the way that tab counts, by mistakes saved.
export function weakPointsHtml(mistakesData) {
  // "Other grammar" is a catch-all: it names no rule to watch out for.
  const [top] = kindCounts(mistakesData.items).filter(([kind]) => kind !== "grammar");
  if (!top || top[1] < 2) return "";
  return `<section class="section weak-line">${ico("📌")}${t("Hay sai nhất")}: <b>${esc(categoryLabel(top[0]))}</b>
    <button type="button" class="link-btn" id="weakLink" data-cat="${esc(top[0])}">${t("Xem các lỗi này")} →</button></section>`;
}

// Mistakes saved before they were sorted finely ("grammar") get their kind in the background, batch by batch,
// so the weak points say which rule the learner keeps breaking.
export async function sortOldMistakes() {
  if (state.sorting || state.allSorted) return;
  state.sorting = true;
  let sorted = 0;
  try {
    let left = 1;
    // The model answers one call at a time: stop while the learner reviews, so their checks do not wait.
    while (left && !state.review) {
      const res = await api("/api/mistakes/sort", { method: "POST" });
      sorted += res.sorted;
      left = res.sorted ? res.left : 0;
    }
    state.allSorted = !left;
  } catch {
    // The model is busy or missing: try again next time.
  }
  state.sorting = false;
  // Show the new weak points, once; with nothing sorted there is nothing new to show.
  if (sorted && state.tab === "review" && !state.review) renderReviewHome();
}

// A card's id in the page and its key in a session.
export function cardId(item) {
  return `${item.kind}-${item.id}`;
}

export function cardKey(item) {
  return `${item.kind}:${item.id}`;
}

// A pattern card asks for the learner's own sentence; its answer is a pattern with [slots].
export function isPatternCard(item) {
  return item.kind === "phrase" && /\[[^\]]+\]/.test(item.answer);
}

// A card's JSON column, parsed once and kept on the card: null when empty, false when unreadable.
export function parsedField(item, field) {
  const key = `${field}Data`;
  if (item[key] === undefined && item[field]) {
    try {
      item[key] = JSON.parse(item[field]);
    } catch {
      item[key] = false;
    }
  }
  return item[key] ?? null;
}

// The card's pattern and examples in other situations, so one card teaches more than one sentence. Made in the
// background while the learner answers, shown with the answer, and filled in place when it arrives.
export function examplesHtml(item) {
  const ex = parsedField(item, "examples");
  if (ex === false) return "";
  if (!ex) return `<div class="card-examples" ${fillAttr("examples", item)}><div class="muted">${ico("📐")}${t("Đang tìm thêm ví dụ…")}</div></div>`;
  if (!ex.examples?.length && !ex.pattern) return "";
  return `<div class="card-examples fb-pattern" ${fillAttr("examples", item)}><div class="fb-title">${ico("📐")}${t("Cấu trúc câu & ví dụ")}</div>
    ${patternBody({ ...ex, examples: (ex.examples || []).slice(0, 2) }, (e) => learnBtn(e.en, e.vi))}</div>`;
}

// Other ways to say the answer, each with its meaning and tone: one sentence learnt, several ways to say it.
export const TONES = { casual: "Thân mật", neutral: "Trung tính", formal: "Trang trọng" };

export function paraphrasesHtml(item) {
  const ex = parsedField(item, "examples");
  // While the examples are on their way, their own box says so; this one waits out of sight.
  if (ex === null) return `<div ${fillAttr("paraphrases", item)} hidden></div>`;
  if (!ex?.paraphrases?.length) return "";
  return `<div class="card-examples" ${fillAttr("paraphrases", item)}><div class="fb-title">${ico("🔄")}${t("Cách nói khác cùng ý")}</div>
    ${exampleList(ex.paraphrases, { label: (p) => ` <span class="tone ${esc(p.tone)}">${t(TONES[p.tone] || "")}</span>`, tools: (p) => learnBtn(p.en, p.vi) })}</div>`;
}

// Parts of a card drawn from its examples, which arrive while the learner answers: each waits in a placeholder
// marked with fillAttr and is drawn again in place when they come, so typing is not interrupted.
export const LATE_PARTS = {
  examples: examplesHtml,
  paraphrases: paraphrasesHtml,
  intent: (item) => meaningHtml(item, "intent"),
  answer: (item) => meaningHtml(item, "answer"),
  hint: (item) => patternHintHtml(item),
};

export function fillAttr(part, item) {
  return `data-fill="${part}:${cardId(item)}"`;
}

export function loadExamples(item) {
  // A card whose check failed is not final: its examples would be thrown away once it is checked.
  if (!item.checked || item.checked === "failed" || parsedField(item, "examples") !== null || item.examplesLoading) {
    return item.examplesLoading;
  }
  item.examplesLoading = api(`/api/review/${item.kind}/${item.id}/examples`, { method: "POST" })
    .then((ex) => { item.examplesData = ex; })
    .catch(() => { item.examplesData = false; })
    .then(() => {
      for (const el of view.querySelectorAll(`[data-fill$=":${cardId(item)}"]`)) {
        el.outerHTML = LATE_PARTS[el.dataset.fill.split(":")[0]](item);
      }
    });
  return item.examplesLoading;
}

// Where a phrase came up: the thread and the chat up to the message it came from, which is the last line. In
// that line the answer stays blank until the card is revealed; once the check has shortened or fixed the
// phrase, it is no longer word for word in the line, and the whole line stays blank.
export function sceneHtml(item) {
  const scene = parsedField(item, "scene");
  if (!scene?.lines?.length) return "";
  const source = scene.lines.at(-1);
  // Before the answer the line's words to say are never on the page, not even hidden: only a blank. After the
  // answer too: the answer shows once, in the verdict or the answer block, not again in the scene.
  const rows = scene.lines.map((l) => ({ who: l.who, html: l === source ? blankedLine(l.text, item.answer) : esc(l.text) }));
  return sceneBox(scene.label, rows);
}

// Who says the line to recall: the learner, or someone in the chat whose line they say in their place.
export function sceneSpeaker(item) {
  const who = parsedField(item, "scene")?.lines?.at(-1)?.who;
  return who && who !== "Bạn" ? who : "";
}

// Wrap the first occurrence of part in a <mark>, escaping everything.
export function highlight(text, part, cls) {
  const i = part ? text.toLowerCase().indexOf(part.toLowerCase()) : -1;
  if (i < 0) return esc(text);
  return `${esc(text.slice(0, i))}<mark class="${cls}">${esc(text.slice(i, i + part.length))}</mark>${esc(text.slice(i + part.length))}`;
}

// Every card is checked by the model once before its first review. A mistake: it confirms the mistake, builds a
// clean English sentence around it and rewrites the explanation. A phrase: it is made right in meaning, tone and
// grammar, and as short as it can be. Cards that were not real mistakes or not worth learning are dropped.
export function prepareCard(item) {
  if (!item || item.checked) return Promise.resolve();
  item.preparing ??= api(`/api/review/${item.kind}/${item.id}/prepare`, { method: "POST" })
    .then((card) => Object.assign(item, card))
    .catch(() => Object.assign(item, { checked: "failed" }));
  return item.preparing;
}

export async function showCard(r, item) {
  await prepareCard(item);
  if (state.review !== r || r.queue[r.index] !== item) return;
  if (item.skip) {
    r.queue.splice(r.index, 1);
    toast(t(item.kind === "phrase" ? "Bỏ qua 1 thẻ: cụm này không cần ôn" : "Bỏ qua 1 thẻ: kiểm tra lại thấy câu gốc không sai"));
    if (r.index >= r.queue.length) r.done = true;
  }
  if (state.tab === "review") renderReview();
}

// What the learner was answering when they made the mistake: the chat line before their message.
export function answeringHtml(item) {
  const scene = parsedField(item, "scene");
  const line = scene?.lines?.at(-2);
  return line ? sceneBox(scene.label, [{ who: line.who, html: esc(line.text) }]) : "";
}

// The chat lines around a card: rows of {who, html}, the html already escaped.
export function sceneBox(label, rows) {
  return `<div class="scene"><div class="scene-label">${ico("💬")}${esc(fromServer(label))}</div>${rows.map((r) =>
    `<div class="scene-line"><b>${esc(t(r.who))}</b><span>${r.html}</span></div>`).join("")}</div>`;
}

// The line to recall with the answer's place left blank (the whole line when the answer is not found in it).
export function blankedLine(text, answer) {
  const at = text.toLowerCase().indexOf(answer.toLowerCase());
  const blank = `<span class="blank" aria-label="${t("chỗ trống")}"></span>`;
  return at >= 0 ? `${esc(text.slice(0, at))}${blank}${esc(text.slice(at + answer.length))}` : blank;
}

export function mistakePrompt(item) {
  if (!item.checked) return `<div class="flash-ask">${t("Đang kiểm tra lại lỗi này…")}</div><div class="typing"><i></i><i></i><i></i></div>`;
  // The server gives an English sentence around the mistake, or none (never the raw message with Vietnamese).
  const sentence = item.sentence;
  if (!sentence) {
    return `<div class="flash-ask">${t("Cụm này sai, viết lại cho đúng")}</div><div class="flash-prompt wrong">${esc(item.prompt)}</div>
      ${meaningHtml(item, "intent")}`;
  }
  // A mark over the whole sentence leaves no "part" to retype.
  const whole = coversMost(sentence, item.prompt);
  // The badge already says it is a mistake to fix: the line only says what to type.
  const ask = t(whole ? "Gõ lại cả câu cho đúng." : "Gõ lại phần tô màu cho đúng (hoặc cả câu).");
  return `${answeringHtml(item)}<div class="flash-ask">${ask}</div>
    <div class="flash-sentence">${highlight(sentence, whole ? "" : item.prompt, "wrong")}</div>
    ${meaningHtml(item, "intent")}${patternHintHtml(item)}`;
}

// Hints built from the answer itself, so they are instant and never wrong. Level 1 shows each word's first
// letter; every further level reveals one more whole word, left to right, until the whole answer shows.
export function answerWords(answer) {
  return answer.trim().split(/\s+/);
}

export function hintLevels(answer) {
  return answerWords(answer).length + 1;
}

export function hintHtml(answer, level) {
  const words = answerWords(answer);
  const shown = level - 1;
  const parts = words.map((word, i) => {
    if (i < shown) return i === shown - 1 ? `<span class="hint-new">${esc(word)}</span>` : esc(word);
    // Keep the first letter and any punctuation; hide the other letters.
    let seen = false;
    return esc([...word].map((ch) => {
      if (!/[\p{L}\p{N}]/u.test(ch)) return ch;
      if (seen) return "_";
      seen = true;
      return ch;
    }).join(""));
  });
  return `${parts.join(" ")} <span class="hint-count">(${t("{n} từ", { n: words.length })})</span>`;
}

// The per-card part of a review session, cleared when a card ends.
export const FRESH_CARD = { revealed: false, check: null, answer: "", hint: 0, fix: null, more: false };

export function cardBadge(item) {
  if (item.kind === "mistake") return `${ico("📌")}${t("Sửa lỗi")} · ${esc(categoryLabel(item.category))}`;
  if (isPatternCard(item)) return `${ico("📐")}${t("Mẫu câu")}`;
  return answerWords(item.answer).length > 5 ? `${ico("💬")}${t("Câu")}` : `${ico("🧩")}${t("Cụm từ")}`;
}

export function renderReviewCard() {
  const r = state.review;
  const item = r.queue[r.index];
  const isPhrase = item.kind === "phrase";
  const isPattern = isPatternCard(item);
  if (!item.checked) showCard(r, item);
  // This card's examples (its hints come with them); the next card is got ready once this one is checked, so the
  // learner's check never waits behind it on the model.
  if (item.checked) loadExamples(item);
  const revealed = r.revealed;
  const check = r.check;
  // Remembering it only with a hint is not the same as knowing it: a partial hint suggests the shorter
  // interval, needing the whole answer spelled out counts as forgotten.
  const levels = hintLevels(item.answer);
  const hinted = !check || check.verdict !== "correct" ? "" : r.hint >= levels ? "again" : r.hint ? "hard" : "";
  const suggested = check ? hinted || verdictOf(check.verdict).grade : "";
  const nextGrade = GRADES.find((g) => g.key === suggested);
  const hidden = answerWords(item.answer).length - Math.max(r.hint - 1, 0);
  const canAnswer = Boolean(item.checked);
  const also = parsedField(item, "also_right") || [];
  // Progress counts cards, not turns: a forgotten card coming back does not make the session look longer.
  const total = new Set(r.queue.map(cardKey)).size;
  const repeat = r.graded.has(cardKey(item));
  // A structure hint already on the card: the 💡 button then gives the next level of help.
  const frame = parsedField(item, "examples")?.skeleton || parsedField(item, "examples")?.pattern;
  const shownHint = !isPattern && Boolean(frame) && patternVisible(r, item, frame);

  view.innerHTML = `
    <section class="section review-head">
      <div class="progress"><span style="width:${(r.graded.size / total) * 100}%"></span></div>
      <span class="card-sub">${repeat ? `${t("Ôn lại")} · ${r.graded.size}/${total}` : `${r.graded.size + 1}/${total}`}</span>
      <button class="btn small" type="button" id="stopReview">${t("Dừng")}</button>
    </section>
    <section class="section flash">
      <div class="card-head">
        <span class="badge ${isPhrase ? "vi" : "warn"}">${cardBadge(item)}</span>
        <button type="button" class="link-btn" id="dismissBtn" title="${t("Thẻ sai hoặc không cần ôn")}">${t("Bỏ thẻ")}</button>
      </div>
      ${isPhrase && !item.checked
        ? `<div class="flash-ask">${t("Đang kiểm tra lại cụm này…")}</div><div class="typing"><i></i><i></i><i></i></div>`
        : isPhrase
        ? `${sceneHtml(item)}<div class="flash-ask">${sceneSpeaker(item) ? t("Nếu bạn là {name}, nói bằng tiếng Anh", { name: esc(sceneSpeaker(item)) }) : t(item.scene ? "Trong tình huống trên, đến lượt bạn nói bằng tiếng Anh" : "Nói bằng tiếng Anh")}</div>
          <div class="flash-prompt vi">${esc(item.prompt)}</div>
          ${patternHintHtml(item)}`
        : mistakePrompt(item)}
      ${r.hint && !revealed ? `<div class="hint-line">${ico("💡")}${hintHtml(item.answer, r.hint)}</div>` : ""}
      ${reviewFixing(r) ? "" : `<textarea class="field" id="answer" rows="2" maxlength="500" placeholder="${t(isPattern ? "Viết câu của bạn…" : "Gõ câu trả lời của bạn…")}"
        ${revealed || !canAnswer ? "disabled" : ""}>${esc(r.answer)}</textarea>`}
      ${revealed ? revealedHtml(r, item, { isPattern, suggested, nextGrade, also })
      : `<div class="row-actions">
          ${isPattern ? "" : `<button class="btn" type="button" id="hintBtn" ${!canAnswer || r.hint >= levels ? "disabled" : ""}>${ico("💡")}${!r.hint ? t(shownHint ? "Gợi ý thêm" : "Gợi ý") : hidden ? t("Gợi ý thêm · còn {n} từ", { n: hidden }) : t("Đã hiện hết")}</button>`}
          <button class="btn primary" type="button" id="checkBtn" ${canAnswer ? "" : "disabled"}>${t("Kiểm tra")}</button>
        </div>`}
    </section>`;

  view.querySelector("#stopReview").addEventListener("click", () => {
    state.review = r.index ? { ...r, done: true } : null;
    renderReview();
  });
  view.querySelector("#dismissBtn")?.addEventListener("click", async () => {
    const where = t(isPhrase ? "Thẻ sai hoặc cụm này không cần ôn: nó sẽ không xuất hiện trong phần ôn bài nữa."
      : "Thẻ sai hoặc không cần ôn: lỗi này sẽ không xuất hiện trong phần ôn bài và tab Lỗi nữa.");
    const ok = await confirmDialog(t("Bỏ thẻ này?"), where, t("Bỏ thẻ"));
    if (!ok || state.review !== r) return;
    await api(`/api/review/${item.kind}/${item.id}/dismiss`, { method: "POST" });
    r.queue = r.queue.filter((x) => x !== item);
    Object.assign(r, FRESH_CARD);
    if (r.index >= r.queue.length) r.done = Boolean(r.index);
    if (!r.queue.length && !r.index) state.review = null;
    renderReview();
  });
  const input = view.querySelector("#answer");
  if (!revealed && input) {
    if (!input.disabled) input.focus();
    input.addEventListener("input", () => (r.answer = input.value));
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        checkAnswer();
      }
    });
    view.querySelector("#hintBtn")?.addEventListener("click", () => {
      r.hint = Math.min(r.hint + 1, hintLevels(item.answer));
      renderReviewCard();
    });
    view.querySelector("#checkBtn").addEventListener("click", checkAnswer);
  } else {
    view.querySelectorAll("[data-grade]").forEach((b) => b.addEventListener("click", () => gradeCard(b.dataset.grade)));
    view.querySelector("#giveUpBtn")?.addEventListener("click", () => {
      r.fix = { ...(r.fix || {}), shown: true };
      renderReviewCard();
    });
    view.querySelector("#moreBtn")?.addEventListener("click", () => {
      r.more = !r.more;
      renderReviewCard();
    });
    const fixBox = view.querySelector("#fixAnswer");
    if (fixBox) {
      // Wrong: first fix it, following the feedback; Enter checks the fix.
      fixBox.focus();
      fixBox.select();
      fixBox.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          checkFix();
        }
      });
      view.querySelector("#fixBtn").addEventListener("click", checkFix);
    } else {
      // Enter goes on to the next card.
      view.querySelector("#nextBtn")?.focus();
    }
  }
}

// The card after an answer, in the order the learner needs it: one verdict block (with the suggested answer when
// theirs was right but different), then on a wrong answer their own fix before anything else, then the answer and
// Tiếp, and the extras (explanation, other ways to say it, examples) folded away so a right answer moves on fast.
export function revealedHtml(r, item, { isPattern, suggested, nextGrade, also }) {
  const check = r.check;
  const correct = check?.verdict === "correct";
  const said = item.fixed_sentence || item.answer;
  const listen = speakBtn(said);
  const same = check && (["exact", "form"].includes(check.by) || [item.answer, item.fixed_sentence].some((a) => a && looseText(a) === looseText(r.answer)));
  const comment = check?.comment_vi;
  const fixedIt = r.fix?.check?.verdict === "correct";
  // Fixed on a later try: the first verdict shrinks to one line under the win, which is the news now.
  const verdict = fixedIt
    ? `<div class="first-try muted">${t("Lần đầu")}: ${verdictOf(check.verdict).icon} “${esc(r.answer)}”</div>`
    : check ? `<div class="verdict ${esc(check.verdict)}">
      <div>${verdictOf(check.verdict).icon} ${t(verdictOf(check.verdict).label)}${comment ? ` · ${esc(comment)}` : ""}</div>
      ${correct ? "" : understoodHtml(check)}
      ${correct && !same && !isPattern ? `<div class="suggested">${t("Đáp án gợi ý")}: <b>${esc(item.answer)}</b> ${listen}</div>` : ""}</div>` : "";
  if (reviewFixing(r)) return verdict + reviewFixHtml(r, item);
  // The fixed sentence only when it says more than the answer itself. What the learner just wrote right is not
  // shown back to them as the answer or as another right way.
  const fullSentence = item.fixed_sentence && looseText(item.fixed_sentence) !== looseText(item.answer);
  const own = fixedIt ? looseText(r.fix.answer) : "";
  const others = also.filter((a) => !sameAsOwn(a, own));
  const answer = correct ? "" : `<div class="flash-answer">
      ${sameAsOwn(item.answer, own) && !isPattern ? "" : `<div class="fb-title">${t(isPattern ? "Mẫu câu" : "Đáp án")}</div>
      <div class="answer-row"><span class="right-text">${isPattern ? frameHtml(item.answer) : esc(item.answer)}</span>${listen}</div>`}
      ${others.length ? `<div class="also-right">${t("Cũng đúng")}: ${others.map(esc).join(" · ")}</div>` : ""}
      ${fullSentence && !(own && looseText(item.fixed_sentence) === own) ? `<div class="flash-sentence small">${highlight(item.fixed_sentence, item.answer, "right")}</div>` : ""}
      ${item.explain ? `<div class="explain">${esc(item.explain)}</div>` : ""}
    </div>`;
  // One decision: Tiếp, with the grade it gives in its tooltip; the other two grades as small equal buttons.
  const next = suggested
    ? `<div class="next-bar"><button class="btn primary next-btn" type="button" id="nextBtn" data-grade="${suggested}"
        title="${nextGrade.label} · ${nextGrade.hint}">${t("Tiếp")} →</button>
      <div class="grade-alt">${GRADES.filter((g) => g.key !== suggested).map((g) => `<button type="button" class="btn small" data-grade="${g.key}" title="${g.hint}">${g.label}</button>`).join("")}</div></div>`
    : `<div class="grades">${GRADES.map((g) => `<button type="button" class="btn grade ${g.key}" data-grade="${g.key}">
        <span>${g.label}</span><small>${g.hint}</small></button>`).join("")}</div>`;
  const ex = parsedField(item, "examples");
  const parts = [
    correct && item.explain && t("giải thích"),
    (ex === null || ex?.paraphrases?.length) && t("cách nói khác"),
    (ex === null || ex?.examples?.length) && t("ví dụ"),
  ].filter(Boolean);
  const more = !parts.length ? ""
    : r.more
      ? `<div class="card-more">${correct && item.explain ? `<div class="explain">${esc(item.explain)}</div>` : ""}${paraphrasesHtml(item)}${examplesHtml(item)}</div>
        <button type="button" class="link-btn more-toggle" id="moreBtn">▴ ${t("Thu gọn")}</button>`
      : `<button type="button" class="link-btn more-toggle" id="moreBtn">▾ ${t("Xem thêm")}: ${parts.join(" · ")}</button>`;
  const head = fixedIt ? reviewFixHtml(r) + verdict : verdict;
  return head + answer + next + more;
}

// After a wrong answer the learner fixes it following the feedback, as many times as it takes: writing it right is
// the practice. The answer stays hidden until they ask for it ("Xem đáp án"), and even then they type it right to go
// on. The card's grade still comes from the first answer.
export function reviewFixHtml(r, item) {
  const f = r.fix || {};
  if (f.check?.verdict === "correct") {
    return `<div class="review-fix done">${fixedLabel(f)}: “${esc(f.answer)}”</div>`;
  }
  if (!r.check || r.check.verdict === "correct") return "";
  const shown = f.shown && item ? answerBoxHtml(item.kind === "mistake" && item.fixed_sentence || item.answer, item.answer) : "";
  return `<div class="review-fix"><div class="fb-title">${ico("✍️")}${t("Sửa lại theo nhận xét trên")}</div>
    ${f.check ? `<div class="retry-last ${esc(f.check.verdict)}">${verdictLine({ ...f.check, answer: f.answer }, t("Lần {n}", { n: f.tries }))}</div>` : ""}
    ${shown}
    <div class="retry-row"><textarea class="field" id="fixAnswer" rows="2" maxlength="500">${esc(f.shown ? "" : f.answer ?? r.answer)}</textarea>
      <button class="btn primary small" type="button" id="fixBtn">${t("Kiểm tra lại")}</button></div>
    ${f.shown ? "" : `<button type="button" class="link-btn reveal-btn" id="giveUpBtn">${ico("👀")}${t("Xem đáp án")}</button>`}</div>`;
}

export async function checkFix() {
  const r = state.review;
  const item = r.queue[r.index];
  const answer = view.querySelector("#fixAnswer").value.trim();
  if (!answer) return;
  const check = await postCheck(item, answer, view.querySelector("#fixBtn"), { retry: true });
  if (!check || state.review !== r) return;
  r.fix = { answer, check, tries: (r.fix?.tries || 0) + 1, shown: r.fix?.shown };
  if (state.tab === "review") renderReviewCard();
}

// Send an answer to be checked, the button showing it is busy; null (after saying why) when it failed.
export async function postCheck(item, answer, btn, { retry = false } = {}) {
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = t("Đang chấm…");
  try {
    return await api(`/api/review/${item.kind}/${item.id}/check`, { method: "POST", body: { answer, retry } });
  } catch (err) {
    toast(err.message);
    btn.disabled = false;
    btn.textContent = label;
    return null;
  }
}

export async function checkAnswer() {
  const r = state.review;
  const item = r.queue[r.index];
  const answer = r.answer.trim();
  if (!answer) return toast(t("Gõ câu trả lời trước; quên thì bấm 💡 Gợi ý"));
  const check = await postCheck(item, answer, view.querySelector("#checkBtn"));
  if (state.review !== r) return;
  // Shown with the answer either way; without a check (the model failed) the learner grades it themselves.
  r.check = check;
  r.revealed = true;
  if (state.tab === "review") renderReviewCard();
  // The learner reads the feedback now: time to get the next card ready.
  const next = r.queue.slice(r.index + 1).find((x) => !x.checked);
  if (next) readyCard(next);
}

export async function gradeCard(grade) {
  const r = state.review;
  const item = r.queue[r.index];
  view.querySelectorAll("[data-grade]").forEach((b) => (b.disabled = true));
  await api(`/api/review/${item.kind}/${item.id}/grade`, { method: "POST", body: { grade } });
  refreshReviewCount().catch(() => {});
  // Count each card once, by its first answer, so the totals add up to the cards reviewed.
  const key = cardKey(item);
  if (!r.graded.has(key)) {
    r.graded.add(key);
    r.counts[grade] += 1;
  }
  // A forgotten card comes back at the end of this session.
  if (grade === "again") r.queue.push(item);
  Object.assign(r, { ...FRESH_CARD, index: r.index + 1 });
  if (r.index >= r.queue.length) r.done = true;
  renderReview();
}

// The end of a round: what it brought, said by how it went, and one clear next step.
export async function renderReviewDone() {
  const { counts } = state.review;
  const total = counts.again + counts.hard + counts.good;
  const [icon, cheer] = counts.good === total ? ["🎉", t("Nhớ hết, tuyệt vời!")]
    : counts.again === 0 ? ["💪", t("Xong rồi, nhớ gần hết!")]
    : counts.good + counts.hard >= total / 2 ? ["👏", `${t("Xong {n} thẻ", { n: total })} · ${t("{n} thẻ sẽ quay lại sớm", { n: counts.again })}`]
    : ["🌱", `${t("Xong {n} thẻ", { n: total })} · ${t("ôn thêm vài lần là nhớ")}`];
  view.innerHTML = `<section class="section review-done"><div class="done-icon">${icon}</div><h2>${esc(cheer)}</h2>
    <div class="tiles three">${GRADES.map((g) => `<div class="tile ${g.key}">
      <span class="tile-value">${counts[g.key]}</span><span class="tile-label">${g.label}</span></div>`).join("")}</div>
    <p class="muted" id="doneToday"></p>
    <div class="done-actions"><button class="btn primary" type="button" id="goPractice">${t("Chat tiếp")}</button><span id="moreSlot"></span></div>
    <button type="button" class="link-btn" id="backReview">${t("Về trang ôn bài")}</button></section>`;
  view.querySelector("#goPractice").addEventListener("click", () => {
    state.review = null;
    goChat();
  });
  view.querySelector("#backReview").addEventListener("click", () => {
    state.review = null;
    renderReview();
  });
  // What is left for today decides the second button: another round, or nothing more to do.
  const data = await api(`/api/review?tz=${tzMinutes()}`).catch(() => null);
  if (!data || !state.review?.done || state.tab !== "review") return;
  view.querySelector("#doneToday").textContent = `${t("Hôm nay bạn đã ôn {n} thẻ.", { n: data.reviewed_today })}${data.queue.length ? "" : ` ${t("Hết thẻ cho hôm nay rồi")} 🎉`}`;
  if (!data.queue.length) return;
  view.querySelector("#moreSlot").outerHTML = `<button class="btn" type="button" id="moreReview">${t("Ôn {n} thẻ nữa", { n: data.queue.length })}</button>`;
  view.querySelector("#moreReview").addEventListener("click", () => {
    startReview(data.queue);
    readyCard(data.queue[0]);
    renderReview();
  });
}

// An answer the learner just wrote themselves (own, loosened), which is not shown back to them as the answer.
export function sameAsOwn(answer, own) {
  return Boolean(own) && (looseText(answer) === own || own.includes(looseText(answer)));
}
