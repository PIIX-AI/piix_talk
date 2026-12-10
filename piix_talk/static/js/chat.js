// The chat screen: messages, reactions, explanations, tagging, suggestions and sending a turn.

import { state, view, writePref } from "./core.js";
import { feedbackHtml, isOpenFix, loadGuide, loadPattern, looseText, sendRetry } from "./feedback.js";
import { api, esc, formatDate, formatTime, ico, offerRecap, speakBtn, tagRegExp, toast } from "./helpers.js";
import { t } from "./i18n.js";
import { learnBtn } from "./learn.js";
import { allConvs, avatarHtml, loadOlder, openThreadKey, readOpenThread, refreshReviewCount, renderSidebar, rerenderChat, setHead, stopTyping } from "./shell.js";
import { newTopicDialog, threadInfo } from "./threads.js";

// Who wrote an assistant message.
export function speakerOf(m) {
  const person = state.meta.people[m.speaker];
  return person ? { name: person.name, avatar: avatarHtml(m.speaker) } : { name: "?", avatar: `<span class="avatar">?</span>` };
}

// Where each explained phrase first occurs in the message, in order and without overlaps. Positions are found in the
// raw text, not the escaped HTML, so a match can never land inside a tag or an entity.
export function phraseSpans(text, phrases) {
  const lower = text.toLowerCase();
  const spans = [];
  for (const p of phrases) {
    const at = p.en ? lower.indexOf(p.en.toLowerCase()) : -1;
    if (at < 0) continue;
    const end = at + p.en.length;
    if (spans.some((s) => at < s.end && end > s.start)) continue;
    spans.push({ start: at, end, vi: p.vi });
  }
  return spans.sort((a, b) => a.start - b.start);
}

// Plain text, escaped, with a tag of the learner highlighted; the tag is matched on the raw text too.
export function withLearnerTag(text) {
  if (!state.name) return esc(text);
  let html = "";
  let last = 0;
  for (const tag of text.matchAll(tagRegExp(state.name))) {
    html += `${esc(text.slice(last, tag.index))}<span class="mention">${esc(tag[0])}</span>`;
    last = tag.index + tag[0].length;
  }
  return html + esc(text.slice(last));
}

// A member's message with its explained phrases underlined and a tag of the learner highlighted.
export function memberText(m) {
  const text = m.content || "";
  let html = "";
  let last = 0;
  for (const span of phraseSpans(text, m.feedback?.explain?.phrases || [])) {
    const phrase = withLearnerTag(text.slice(span.start, span.end));
    html += `${withLearnerTag(text.slice(last, span.start))}<span class="explained" title="${esc(span.vi)}">${phrase}</span>`;
    last = span.end;
  }
  return html + withLearnerTag(text.slice(last));
}

// Phrases the learner is learning that they just used correctly in the chat.
export function usedHtml(used) {
  if (!used?.length) return "";
  return `<div class="used">${used.map((en) => `<span class="used-tag">✓ ${t("Đã dùng đúng")}: <b>${esc(en)}</b></span>`).join("")}</div>`;
}

// Practice targets of the topic, shown by meaning only: recalling the English is the exercise. A click peeks.
export function targetsHtml(conv) {
  const left = (conv?.targets || []).filter((x) => !x.used);
  if (!left.length) return "";
  return `<div class="targets"><span class="muted">${ico("🎯")}${t("Thử dùng trong chủ đề này")}:</span>
    ${left.map((x) => `<button type="button" class="target" data-target="${x.id}" title="${t("Bấm để xem gợi ý")}">
      ${esc(x.vi)}${state.peeked.has(x.id) ? ` = <b>${esc(x.en)}</b>` : ""}</button>`).join("")}</div>`;
}

export function mentionsMe(m) {
  return Boolean(state.name) && m.role === "assistant" && tagRegExp(state.name).test(m.content);
}

export function explainHtml(m) {
  if (state.explaining.has(m.id)) return `<div class="explain-box muted">${t("Đang giải thích…")}</div>`;
  const ex = m.feedback?.explain;
  if (!ex || !state.explained.has(m.id)) return "";
  return `<div class="explain-box">
    <div class="explain-gist">${esc(ex.gist_vi)}</div>
    ${ex.phrases.map((p) => `<div class="explain-phrase">
      <div><b>${esc(p.en)}</b> · <span class="vi">${esc(p.vi)}</span></div>
      ${p.note_vi ? `<div class="muted">${esc(p.note_vi)}</div>` : ""}
      <div class="tools">${speakBtn(p.en)}${learnBtn(p.en, p.vi, m.id)}</div></div>`).join("")}
  </div>`;
}

export async function toggleExplain(id) {
  const message = findMessage(id);
  if (!message) return;
  if (state.explained.has(id)) {
    state.explained.delete(id);
    return rerenderChat();
  }
  if (!message.feedback?.explain) {
    state.explaining.add(id);
    rerenderChat();
    try {
      const explain = await api(`/api/messages/${id}/explain`, { method: "POST" });
      message.feedback = { ...(message.feedback || {}), explain };
    } catch (err) {
      toast(err.message);
    }
    state.explaining.delete(id);
  }
  if (message.feedback?.explain) state.explained.add(id);
  rerenderChat();
}

export function messageHtml(m) {
  const partner = m.role === "assistant" ? speakerOf(m) : null;
  // A like on the last reply closes the topic; it shows as a reaction, like in a team chat.
  const liked = m.feedback?.liked;
  const canLike = m.id === lastReplyId() && !state.pending.has(state.conv?.id);
  const reaction = liked ? `<button type="button" class="reaction" data-like="${m.id}" title="${t("Bỏ thích")}">👍 1</button>` : "";
  const likeBtn = canLike && !liked ? `<button type="button" class="link-btn" data-like="${m.id}" title="${t("Kết thúc chủ đề")}">👍</button>` : "";
  // In a channel several people talk: show each one's role so the learner knows who they are talking to.
  const role = state.kind === "channel" ? t(state.meta.people[m.speaker]?.role || "") : "";
  if (m.role === "assistant") {
    const vi = m.feedback?.reply_vi;
    const show = vi && (state.showTranslation || state.opened.has(m.id));
    const toggle = !vi
      ? `<button type="button" class="link-btn" data-translate="${m.id}">${t("Tiếng Việt")}</button>`
      : state.showTranslation ? "" : `<button type="button" class="link-btn" data-open-vi="${m.id}">${t(show ? "Ẩn tiếng Việt" : "Tiếng Việt")}</button>`;
    const explainBtn = `<button type="button" class="link-btn" data-explain="${m.id}">${ico("💡")}${t(state.explained.has(m.id) ? "Ẩn giải thích" : "Giải thích")}</button>`;
    return `<div class="msg ${mentionsMe(m) ? "mentioned" : ""}">${partner.avatar}<div class="msg-body">${msgMeta(partner.name, m.created_at, role)}
      <div class="msg-text">${memberText(m)}</div>${show ? `<div class="translation">${esc(vi)}</div>` : ""}${explainHtml(m)}
      ${reaction}${liked && canLike ? `<div class="ended">${t("Chủ đề đã kết thúc. Lát nữa sẽ có người nhắn bạn chủ đề mới.")}</div>` : ""}
      <div class="msg-tools">${likeBtn}${speakBtn(m.content)}${toggle}${explainBtn}${learnBtn(m.content, vi || "", m.id)}</div>
      </div></div>`;
  }
  return `<div class="msg me"><span class="avatar me">${t("B")}</span><div class="msg-body">${msgMeta(t("Bạn"), m.created_at)}
    <div class="msg-text">${learnerText(m)}</div>${reactionsHtml(m.feedback?.reactions)}${usedHtml(m.feedback?.used)}${feedbackHtml(m.feedback, m.id, m.content)}</div></div>`;
}

// Emoji the members put on a learner message, grouped like a chat app: "👍 2" with the names on hover.
export function reactionsHtml(reactions) {
  if (!reactions?.length) return "";
  const byEmoji = new Map();
  for (const r of reactions) byEmoji.set(r.emoji, [...(byEmoji.get(r.emoji) || []), state.meta.people[r.speaker]?.name || r.speaker]);
  return `<div class="reactions">${[...byEmoji]
    .map(([emoji, names]) => `<span class="reaction small" title="${esc(names.join(", "))}">${emoji} ${names.length > 1 ? names.length : esc(names[0])}</span>`)
    .join("")}</div>`;
}

export const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Show the other side's new messages one at a time, with a typing indicator in between.
export async function revealNew(previousIds) {
  const fresh = (state.conv?.messages || []).filter((m) => m.role === "assistant" && !previousIds.has(m.id));
  fresh.forEach((m) => state.hidden.add(m.id));
  for (const m of fresh) {
    if (state.tab === "dm") renderChat();
    await sleep(Math.min(600 + m.content.length * 18, 2600));
    state.hidden.delete(m.id);
  }
  if (state.tab === "dm") renderChat();
  // They arrived while the learner was looking.
  if (fresh.length) await readOpenThread().catch(() => {});
}

export function messageIds(conv) {
  return new Set((conv?.messages || []).map((m) => m.id));
}

// The other side's last message in the current conversation, the one a like can close.
export function lastReplyId() {
  const last = state.conv?.messages.at(-1);
  return last?.role === "assistant" ? last.id : null;
}

export async function toggleLike(id) {
  const message = findMessage(id);
  if (!message) return;
  const liked = !message.feedback?.liked;
  try {
    message.feedback = await api(`/api/messages/${id}/like`, { method: "POST", body: { liked } });
    if (liked) toast(t("Đã kết thúc chủ đề"));
  } catch (err) {
    toast(err.message);
  }
  rerenderChat();
}

export function findMessage(id) {
  for (const conv of allConvs()) {
    const message = conv.messages.find((m) => m.id === id);
    if (message) return message;
  }
  return null;
}

export async function translateMessage(btn) {
  const id = Number(btn.dataset.translate);
  btn.disabled = true;
  btn.textContent = t("Đang dịch…");
  try {
    const feedback = await api(`/api/messages/${id}/translate`, { method: "POST" });
    const message = findMessage(id);
    if (message) message.feedback = feedback;
    state.opened.add(id);
  } catch (err) {
    toast(err.message);
  }
  rerenderChat();
}

export async function regradeMessage(btn) {
  const id = Number(btn.dataset.regrade);
  btn.disabled = true;
  btn.textContent = t("Đang chấm…");
  try {
    const feedback = await api(`/api/messages/${id}/grade`, { method: "POST" });
    const message = findMessage(id);
    if (message) message.feedback = feedback;
    refreshReviewCount().catch(() => {});
    toast(t("Đã chấm lại"));
  } catch (err) {
    toast(err.message);
  }
  rerenderChat();
}

// Typing "@" in a channel lists everyone, its members first, like a team chat; arrows move, Enter or Tab picks,
// Esc closes. Someone tagged from outside the channel joins in to answer.
export class MentionPicker {
  constructor(input, members) {
    this.input = input;
    this.members = members;
    this.everyone = [...members, ...Object.keys(state.meta.people).filter((k) => !members.includes(k))];
    this.popup = view.querySelector("#mentionPopup");
    this.matches = [];
    this.active = 0;
    // The picker is the listener itself: handleEvent gets the input's typing and blur and the popup's clicks.
    input.addEventListener("input", this);
    input.addEventListener("blur", this);
    this.popup.addEventListener("mousedown", this);
  }

  handleEvent(e) {
    if (e.type === "input") this.show();
    // Later than a click on an option, which the blur would otherwise hide first.
    if (e.type === "blur") setTimeout(this.close.bind(this), 150);
    if (e.type === "mousedown") {
      const option = e.target.closest("[data-pick]");
      if (!option) return;
      e.preventDefault();
      this.pick(option.dataset.pick);
    }
  }

  // The name typed after "@" up to the caret, or null when the caret is not in a tag.
  query() {
    return this.input.value.slice(0, this.input.selectionStart).match(/(?:^|\s)@(\p{L}*)$/u)?.[1] ?? null;
  }

  close() {
    this.matches = [];
    this.popup.classList.add("hidden");
  }

  show() {
    const q = this.query();
    this.matches = q === null ? [] : this.everyone.filter((k) => state.meta.people[k].name.toLowerCase().startsWith(q.toLowerCase()));
    if (!this.matches.length) return this.close();
    this.active = Math.min(this.active, this.matches.length - 1);
    this.popup.innerHTML = this.matches
      .map((k, i) => `<button type="button" class="mention-option ${i === this.active ? "active" : ""}" data-pick="${k}">
        ${avatarHtml(k, true)}<b>${esc(state.meta.people[k].name)}</b>
        <small>${esc(t(state.meta.people[k].role))}${this.members.includes(k) ? "" : ` · ${t("ngoài kênh")}`}</small></button>`)
      .join("");
    this.popup.classList.remove("hidden");
  }

  pick(k) {
    const input = this.input;
    const caret = input.selectionStart;
    const before = input.value.slice(0, caret).replace(/@\p{L}*$/u, `@${state.meta.people[k].name} `);
    input.value = before + input.value.slice(caret);
    input.selectionStart = input.selectionEnd = before.length;
    this.close();
    input.focus();
  }

  // Arrows move, Enter or Tab picks, Esc closes; true when the key was the picker's.
  handleKey(e) {
    if (!this.matches.length) return false;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      this.active = (this.active + (e.key === "ArrowDown" ? 1 : this.matches.length - 1)) % this.matches.length;
      this.show();
    } else if ((e.key === "Enter" || e.key === "Tab") && !e.isComposing) {
      this.pick(this.matches[this.active]);
    } else if (e.key === "Escape") {
      this.close();
    } else {
      return false;
    }
    e.preventDefault();
    return true;
  }
}

// The learner's own message, with the members they tagged highlighted.
export function learnerText(m) {
  const fb = m.feedback;
  // Once the learner has fixed it themselves, the message shows their fix in place: only the words that changed,
  // the old ones struck through and the new ones marked, so it is clear what the fix was.
  if (fb?.retry?.verdict === "correct") return diffHtml(m.content, fb.retry.fixed || fb.retry.answer);
  return withMentions(m.content);
}

// Two versions of a sentence word by word: the words they share as they are, the removed ones in <del> and the
// added ones in <ins> (a longest common run of words, which is plenty for one sentence).
export function diffHtml(before, after) {
  const a = before.split(/(\s+)/).filter((w) => w.trim());
  const b = after.split(/(\s+)/).filter((w) => w.trim());
  const ka = a.map(looseText), kb = b.map(looseText);
  const lcs = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lcs[i][j] = ka[i] === kb[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  // Mostly rewritten: one struck sentence and the new one read better than a word salad of marks.
  if (lcs[0][0] < Math.min(a.length, b.length) / 2) {
    return `<del>${withMentions(before)}</del> <ins>${withMentions(after)}</ins>`;
  }
  const out = [];
  let i = 0, j = 0;
  const dels = [], adds = [];
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && ka[i] === kb[j]) {
      flushChanges(out, dels, adds);
      out.push(withMentions(b[j]));
      i++;
      j++;
    } else if (j < b.length && (i >= a.length || lcs[i][j + 1] >= lcs[i + 1][j])) {
      adds.push(b[j++]);
    } else {
      dels.push(a[i++]);
    }
  }
  flushChanges(out, dels, adds);
  return out.join(" ");
}

// The words removed and added since the last shared one, struck and marked; the lists are emptied for the next run.
export function flushChanges(out, dels, adds) {
  if (dels.length) out.push(`<del>${withMentions(dels.join(" "))}</del>`);
  if (adds.length) out.push(`<ins>${withMentions(adds.join(" "))}</ins>`);
  dels.length = 0;
  adds.length = 0;
}

export function msgMeta(name, createdAt, role = "") {
  return `<div class="msg-meta"><b>${esc(name)}</b>${role ? `<span class="role-tag">${esc(role)}</span>` : ""}<span>${formatTime(createdAt)}</span></div>`;
}

export function typingHtml(who) {
  return `<div class="msg">${who.avatar}<div class="msg-body"><div class="msg-meta"><b>${esc(who.name)}</b><span>${t("đang nhập…")}</span></div>
    <div class="typing"><i></i><i></i><i></i></div></div></div>`;
}

export function withMentions(text) {
  let html = esc(text);
  for (const person of Object.values(state.meta.people)) {
    html = html.replace(tagRegExp(person.name), (tag) => `<span class="mention other">${tag}</span>`);
  }
  return html;
}


// How many messages the learner has written in the open thread: the composer's how-to hint is for the first few.
export function learnerMessages() {
  return allConvs().reduce((n, c) => n + c.messages.filter((m) => m.role === "user").length, 0);
}

// Suggested replies sit above the composer. Picking one puts it in the box to edit, never sends it: the learner
// still writes, and the message is still corrected.
export const SUGGEST_LABELS = { short: "Ngắn gọn", detail: "Có chi tiết", ask: "Hỏi lại" };

export function suggestionsHtml(conv) {
  const sug = state.suggest;
  if (!conv || sug?.convId !== conv.id) return "";
  if (sug.loading) return `<div class="suggestions"><div class="muted">${t("Đang nghĩ cách trả lời…")}</div></div>`;
  return `<div class="suggestions">
    <div class="suggestions-head"><span>${ico("💡")}${t("Gợi ý")}</span>
      <button type="button" class="link-btn" data-suggest-close aria-label="${t("Đóng gợi ý")}">×</button></div>
    <div class="suggestion-list">${sug.items.map((x, i) => `<button type="button" class="suggestion" data-suggest="${i}" title="${esc(x.vi)}">
      <span class="tag">${t(SUGGEST_LABELS[x.style])}</span><span class="suggestion-en">${esc(x.en)}</span>
      <span class="suggestion-vi">${esc(x.vi)}</span></button>`).join("")}</div>
  </div>`;
}

export async function loadSuggestions() {
  const conv = state.conv;
  if (!conv || state.suggest?.loading) return;
  // One thing at a time: a fix still open in this conversation comes first, and replies suggested now would answer
  // as if it were done.
  const open = conv.messages.filter((m) => m.role === "user" && isOpenFix(m.feedback)).at(-1);
  const box = open && view.querySelector(`[data-retry-input="${open.id}"]`);
  if (box) {
    box.scrollIntoView({ block: "center", behavior: "smooth" });
    box.focus({ preventScroll: true });
    return toast(t("Sửa câu trên trước nhé, rồi xem gợi ý"));
  }
  state.suggest = { convId: conv.id, loading: true, items: [] };
  rerenderChat();
  try {
    const { suggestions } = await api(`/api/conversations/${conv.id}/suggest`, { method: "POST" });
    state.suggest = { convId: conv.id, loading: false, items: suggestions };
  } catch (err) {
    state.suggest = null;
    toast(err.message);
  }
  if (state.conv?.id === conv.id) rerenderChat();
}

export function renderChat({ keepScroll = false } = {}) {
  const scrollTop = view.querySelector("#chat")?.scrollTop ?? 0;
  // Re-rendering rebuilds the composer: keep what the learner was typing, in this conversation only.
  const draft = view.dataset.conv === String(state.conv?.id) ? view.querySelector("#input")?.value ?? "" : "";
  const { kind, key } = state;
  const c = state.conv;
  const mine = c && state.pending.get(c.id);
  view.className = "chat-view";
  view.dataset.conv = c?.id ?? "";
  let title;
  if (kind === "person") {
    const p = state.meta.people[key];
    // The role is beside the name in the sidebar already; the header adds only the tone to write in.
    title = `${avatarHtml(key, true)}<span class="title-name">${esc(p.name)}</span><span class="title-sub">${esc(t(state.meta.registers[p.register]))}</span>`;
  } else {
    const ch = state.meta.channels[key];
    title = `<span class="hash">#</span><span class="title-name">${esc(ch.name)}</span><span class="title-sub">${t("{members} và bạn", { members: ch.members.map((m) => `${esc(state.meta.people[m].name)} (${esc(t(state.meta.people[m].role))})`).join(", ") })}</span>`;
  }
  setHead(
    title,
    `<button class="vi-toggle ${state.showTranslation ? "on" : ""}" id="viBtn" type="button" role="switch" aria-checked="${state.showTranslation}"
       title="${t("Hiện bản tiếng Việt dưới mỗi tin nhắn")}"><span class="switch"></span>${t("Tiếng Việt")}</button>
     <button class="btn small" id="topicBtn" type="button" ${state.opening || mine ? "disabled" : ""}>${t("Chủ đề mới")}</button>`,
  );
  const partner = kind === "channel"
    ? { name: t("Ai đó"), avatar: `<span class="avatar">…</span>` }
    : speakerOf({ speaker: kind === "person" ? key : "" });
  const typing = typingHtml(partner);
  const nextHidden = c?.messages.find((m) => state.hidden.has(m.id));
  const convs = [...state.thread, ...(c ? [c] : [])];
  const ready = c && !state.opening;
  view.innerHTML = `
    <div class="chat" id="chat">
      ${state.loadingOlder ? `<div class="history-edge">${t("Đang tải tin cũ…")}</div>` : ""}
      ${c && !state.hasMore && !state.loadingOlder ? `<div class="history-edge">${t("Đây là đầu cuộc trò chuyện với {name}", { name: esc(threadInfo(kind, key).name) })}</div>` : ""}
      ${convs.map((conv) => `<div class="divider"><span>${esc(t(conv.topic || "Chủ đề"))} · ${formatDate(conv.created_at)}</span></div>
        ${conv.messages.filter((m) => !state.hidden.has(m.id)).map(messageHtml).join("")}`).join("")}
      ${nextHidden ? typingHtml(speakerOf(nextHidden)) : ""}
      ${!nextHidden && kind && state.pingTyping === `${kind}:${key}` ? typing : ""}
      ${!c && !state.opening && !state.error ? `<div class="empty">${t("Đang tải…")}</div>` : ""}
      ${mine ? `<div class="msg me"><span class="avatar me">${t("B")}</span><div class="msg-body"><div class="msg-meta"><b>${t("Bạn")}</b></div>
        <div class="msg-text">${esc(mine)}</div></div></div>${typing}` : ""}
      ${state.opening ? typing : ""}
      ${state.error ? `<div class="error-line">${esc(state.error)}</div>` : ""}
    </div>
    <form class="composer" id="composer">
      <div class="mention-popup hidden" id="mentionPopup" role="listbox"></div>
      ${suggestionsHtml(c)}
      ${targetsHtml(c)}
      <div class="composer-box">
        <textarea id="input" rows="1" placeholder="${t(kind === "channel" ? "Nhắn vào {name}…" : "Nhắn cho {name}…", { name: esc(threadInfo(kind, key).to) })}" ${mine || !ready ? "disabled" : ""}></textarea>
        <button class="suggest-btn" type="button" id="suggestBtn" title="${t("Gợi ý trả lời")}" ${mine || !ready ? "disabled" : ""}>${ico("💡")}${t("Gợi ý")}</button>
        <button class="send" type="submit" aria-label="${t("Gửi")}" ${mine || !ready ? "disabled" : ""}>➤</button>
      </div>
      ${learnerMessages() < 3 ? `<div class="composer-hint">${t("Enter để gửi · Shift + Enter xuống dòng · chen tiếng Việt cũng được")}</div>` : ""}
    </form>`;

  document.getElementById("viBtn").addEventListener("click", () => {
    state.showTranslation = !state.showTranslation;
    state.opened.clear();
    writePref("showTranslation", state.showTranslation ? "1" : "0");
    rerenderChat();
  });
  document.getElementById("topicBtn")?.addEventListener("click", newTopicDialog);
  view.querySelector("#chat").addEventListener("click", (e) => {
    const openId = Number(e.target.closest("[data-open-vi]")?.dataset.openVi);
    if (openId) {
      state.opened.has(openId) ? state.opened.delete(openId) : state.opened.add(openId);
      rerenderChat();
    }
    const translateBtn = e.target.closest("[data-translate]");
    if (translateBtn) translateMessage(translateBtn);
    const regradeBtn = e.target.closest("[data-regrade]");
    if (regradeBtn) regradeMessage(regradeBtn);
    const moreBtn = e.target.closest("[data-more]");
    if (moreBtn) {
      const id = Number(moreBtn.dataset.more);
      if (!state.moreOpen.delete(id)) state.moreOpen.add(id);
      return rerenderChat();
    }
    const patternBtn = e.target.closest("[data-pattern]");
    if (patternBtn) {
      const id = Number(patternBtn.dataset.pattern);
      if (!state.patternShown.delete(id)) state.patternShown.add(id);
      if (state.patternShown.has(id) && !findMessage(id)?.feedback?.pattern) return loadPattern(id);
      return rerenderChat();
    }
    const likeBtn = e.target.closest("[data-like]");
    if (likeBtn) toggleLike(Number(likeBtn.dataset.like));
    const explainBtn = e.target.closest("[data-explain]");
    if (explainBtn) toggleExplain(Number(explainBtn.dataset.explain));
    const guideBtn = e.target.closest("[data-guide-load]");
    if (guideBtn) loadGuide(Number(guideBtn.dataset.guideLoad));
    const retryBtn = e.target.closest("[data-retry]");
    if (retryBtn) {
      const answer = view.querySelector(`[data-retry-input="${retryBtn.dataset.retry}"]`).value.trim();
      if (!answer) return toast(t("Gõ phần đã sửa trước"));
      retryBtn.disabled = true;
      retryBtn.textContent = t("Đang chấm…");
      sendRetry(Number(retryBtn.dataset.retry), answer);
    }
    const skipBtn = e.target.closest("[data-retry-skip]");
    if (skipBtn) sendRetry(Number(skipBtn.dataset.retrySkip), "");
  });
  view.querySelector("#chat").addEventListener("keydown", (e) => {
    const box = e.target.closest("[data-retry-input]");
    if (box && e.key === "Enter" && !e.isComposing) view.querySelector(`[data-retry="${box.dataset.retryInput}"]`).click();
  });

  const input = view.querySelector("#input");
  const form = view.querySelector("#composer");
  if (!input.disabled && draft) input.value = draft;
  input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = `${input.scrollHeight}px`;
  });
  const mention = new MentionPicker(input, kind === "channel" ? state.meta.channels[key].members : []);
  document.getElementById("suggestBtn").addEventListener("click", loadSuggestions);
  form.addEventListener("click", (e) => {
    const target = e.target.closest("[data-target]");
    if (target) {
      const id = Number(target.dataset.target);
      state.peeked.has(id) ? state.peeked.delete(id) : state.peeked.add(id);
      return rerenderChat();
    }
    if (e.target.closest("[data-suggest-close]")) {
      state.suggest = null;
      return rerenderChat();
    }
    const pick = e.target.closest("[data-suggest]");
    if (!pick) return;
    const picked = state.suggest.items[Number(pick.dataset.suggest)];
    input.value = picked.en;
    // On a phone the chips show the English only: the meaning comes with the tap.
    if (window.matchMedia("(max-width: 480px)").matches && picked.vi) toast(picked.vi);
    input.dispatchEvent(new Event("input"));
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  });
  input.addEventListener("keydown", (e) => {
    if (mention.handleKey(e)) return;
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    sendTurn(input.value);
  });
  const chat = view.querySelector("#chat");
  chat.addEventListener("scroll", () => {
    if (chat.scrollTop < 150) loadOlder();
  });
  if (keepScroll) {
    chat.scrollTop = scrollTop;
    return;
  }
  if (!input.disabled) input.focus();
  chat.scrollTop = chat.scrollHeight;
  // A short first page may not fill the screen, so there is nothing to scroll: load more right away.
  if (state.hasMore && chat.scrollHeight <= chat.clientHeight + 150) setTimeout(loadOlder, 0);
}

export async function sendTurn(raw) {
  const text = raw.trim();
  const conv = state.conv;
  if (!text || !conv || state.pending.has(conv.id)) return;
  // The thread shows someone typing in the sidebar until the last reply is on screen.
  const thread = openThreadKey();
  state.pending.set(conv.id, text);
  state.error = "";
  if (state.suggest?.convId === conv.id) state.suggest = null;
  state.typing.add(thread);
  renderChat();
  renderSidebar();
  const before = messageIds(conv);
  let sent = false;
  try {
    const updated = await api(`/api/conversations/${conv.id}/turns`, { method: "POST", body: { text } });
    sent = true;
    if (state.conv?.id === conv.id) {
      state.conv = updated;
      updated.messages.filter((m) => m.role === "assistant" && !before.has(m.id)).forEach((m) => state.hidden.add(m.id));
    }
    // Writing in the thread marks it read on the server, and revealing the replies reads them here.
    refreshReviewCount().catch(() => {});
    offerRecap();
  } catch (err) {
    if (state.conv?.id === conv.id) state.error = `${err.message}. ${t("Tin nhắn chưa được lưu, gửi lại nhé.")}`;
  }
  state.pending.delete(conv.id);
  if (state.tab === "dm" && state.conv?.id === conv.id) {
    renderChat();
    if (!sent) view.querySelector("#input").value = text;
    else await revealNew(before);
  }
  stopTyping(thread);
}
