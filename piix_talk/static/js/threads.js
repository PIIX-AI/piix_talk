// Threads (direct messages and group channels), new topics, the learner's status, and pings: colleagues
// writing on their own.

import { mentionsMe, messageIds, renderChat, revealNew, speakerOf } from "./chat.js";
import { KOFI, TIKTOK, WEBSITE, YOUTUBE, readPref, state, view, writePref } from "./core.js";
import { api, closeDialog, esc, formatTime, notify, openDialog, toast } from "./helpers.js";
import { LANGS, fromServer, lang, switchLang, t } from "./i18n.js";
import { avatarHtml, isOpen, loadUnread, openThreadKey, readOpenThread, render, renderSidebar, rerenderChat, setHead, setTab, stopTyping, tzMinutes } from "./shell.js";

// Back to chatting: the thread open last, or the welcome screen.
export function goChat() {
  const [kind, key] = readPref("thread", "").split(":");
  if ((kind === "person" && state.meta.people[key]) || (kind === "channel" && state.meta.channels[key])) {
    return openThread(kind, key);
  }
  goHome();
}

// The welcome screen, with no thread open.
export function goHome() {
  Object.assign(state, { kind: null, key: null, conv: null, thread: [] });
  setTab("dm");
}

export function threadInfo(kind, key) {
  if (kind === "person") {
    const p = state.meta.people[key];
    return { name: p.name, topics: p.topics, starter: p.name, to: p.name };
  }
  const c = state.meta.channels[key];
  return { name: `#${c.name}`, topics: c.topics, starter: t("Một thành viên"), to: `#${c.name}` };
}

export function renderDm() {
  if (!state.kind) return renderWelcome();
  renderChat();
}

// The landing page: a reason to start now (the streak, cards due, one conversation to pick up), then everyone to
// talk to. The list of people repeats the sidebar, so it shows only where the sidebar is hidden (phones).
export function renderWelcome() {
  setHead(`<span class="title-name">${state.name ? t("Chào {name}", { name: esc(state.name) }) : t("Chào bạn")} 👋</span>`);
  // A few suggested conversations with different people, the same for the whole day, so the page does not change
  // on every visit.
  const people = Object.keys(state.meta.people);
  const day = Math.floor(Date.now() / 86_400_000);
  const picks = [0, 1, 2].slice(0, people.length).map((i) => {
    const key = people[(day + i) % people.length];
    const person = state.meta.people[key];
    return { key, person, topic: person.topics[(day + i) % person.topics.length] };
  });
  view.innerHTML = `<section class="section page-intro accent today-strip" id="todayStrip">
      <span class="page-icon">🔥</span><div class="page-intro-body"><b>${t("Hôm nay luyện gì?")}</b><p class="muted">${t("Đang tải…")}</p></div></section>
    <section class="section suggest-card">
      <h2>${t("Gợi ý cuộc trò chuyện")}</h2>
      ${picks.map(({ key, person, topic }, i) => `<button type="button" class="person-card wide${i ? " extra" : ""}" data-start="${key}" data-topic="${esc(topic)}">${avatarHtml(key)}
        <span class="suggest-text"><b>“${esc(t(topic))}”</b><small>${t("với {name} · {role} · {name} sẽ nhắn trước", { name: esc(person.name), role: esc(t(person.role)) })}</small></span>
        <span class="go">${t("Bắt đầu")} →</span></button>`).join("")}
    </section>
    <section class="section phone-only">
    <h2>${t("Nhắn với ai?")}</h2>
    <div class="people-grid">${Object.entries(state.meta.people)
      .map(([key, p]) => `<button type="button" class="person-card" data-thread="person:${key}">${avatarHtml(key)}
        <span><b>${esc(p.name)}</b><small>${esc(t(p.role))} · ${esc(t(state.meta.registers[p.register]))}</small></span></button>`)
      .join("")}</div>
    <h2 style="margin-top:16px">${t("Kênh nhóm")}</h2>
    <div class="people-grid">${Object.entries(state.meta.channels)
      .map(([key, c]) => `<button type="button" class="person-card" data-thread="channel:${key}"><span class="avatar">#</span>
        <span><b>#${esc(c.name)}</b><small>${c.members.map((m) => esc(state.meta.people[m].name)).join(", ")}</small></span></button>`)
      .join("")}</div></section>
    <footer class="made-by">${supportHtml()}</footer>`;
  view.querySelectorAll("[data-thread]").forEach((b) => b.addEventListener("click", () => openThread(...b.dataset.thread.split(":"))));
  view.querySelectorAll("[data-start]").forEach((b) => b.addEventListener("click", () => openThread("person", b.dataset.start, b.dataset.topic)));
  fillTodayStrip();
}

// How to support the team and keep in touch: on the landing page and in the sidebar's dialog. The text writes Ko‑fi
// with a non-breaking hyphen (U+2011), so the name never splits across two lines.
export function supportHtml() {
  return `
      <p>${t("PIIX Talk miễn phí và mã nguồn mở. Nếu app giúp bạn luyện tiếng Anh, một ly cà phê trên Ko‑fi giúp nhóm có thêm thời gian làm tiếp. Ủng hộ là tự nguyện: app không khoá tính năng nào.")}</p>
      <p><a class="kofi" href="${KOFI}" target="_blank" rel="noopener noreferrer"><img src="/static/img/kofi.png" alt="" width="20" height="16">${t("Ủng hộ trên Ko-fi")}</a></p>
      <p>${t("Hoặc ủng hộ miễn phí bằng một lượt theo dõi kênh Ông Kể Chuyện Giấy của nhóm:")}
        <a href="${TIKTOK}" target="_blank" rel="noopener noreferrer">TikTok</a> ·
        <a href="${YOUTUBE}" target="_blank" rel="noopener noreferrer">YouTube</a></p>
      <p>${t("Theo dõi PIIX trên {site} để nhận bài viết và dự án mã nguồn mở mới, gửi ý tưởng bạn muốn nhóm làm, hoặc góp ý.", { site: `<a href="${WEBSITE}" target="_blank" rel="noopener noreferrer">piionix.com</a>` })}</p>`;
}

// The sidebar's support entry: the same note in a dialog, reachable from every screen.
document.getElementById("supportBtn").addEventListener("click", () => {
  const box = openDialog(`<h3>${t("Ủng hộ PIIX Talk")}</h3><div class="made-by in-dialog">${supportHtml()}</div>
    <div class="row-actions"><button class="btn" type="button" data-close>${t("Đóng")}</button></div>`);
  box.querySelector("[data-close]").addEventListener("click", closeDialog);
});

export const WEEKDAYS = ["CN", "T2", "T3", "T4", "T5", "T6", "T7"];

export function weekday(isoDate) {
  return t(WEEKDAYS[new Date(`${isoDate}T00:00`).getDay()]);
}

// The last seven days as dots, filled on the days the learner practised: the streak made visible.
export function weekDots(series) {
  const days = (series || []).slice(-7);
  if (!days.length) return "";
  return `<div class="week-dots" aria-label="${t("7 ngày qua")}">${days.map((d, i) => {
    const label = i === days.length - 1 ? t("Nay") : weekday(d.start);
    return `<span class="week-dot${d.actions ? " on" : ""}${i === days.length - 1 ? " today" : ""}" title="${t("{n} lượt", { n: d.actions })}"><i></i>${label}</span>`;
  }).join("")}</div>`;
}

// The streak and today's practice, with the one thing to do next: review what is due, or keep the streak going.
export async function fillTodayStrip() {
  const [p, review] = await Promise.all([
    api(`/api/progress?tz=${tzMinutes()}&span=7`),
    api(`/api/review/summary?tz=${tzMinutes()}`),
  ]).catch(() => [null, null]);
  const strip = view.querySelector("#todayStrip");
  if (!p || !strip) return;
  const due = Math.min(review.due, review.session_size);
  const said = p.today_active
    ? t("Hôm nay bạn đã luyện {n} lượt.", { n: p.today.actions })
    : t(p.streak ? "Hôm nay chưa luyện: vài câu là giữ được chuỗi." : "Chỉ cần 5 phút mỗi ngày.");
  strip.innerHTML = `<span class="page-icon">${p.streak ? "🔥" : "🌱"}</span>
    <div class="page-intro-body"><b>${p.streak ? t("{n} ngày liên tiếp", { n: p.streak }) : t("Bắt đầu chuỗi ngày học")}</b><p>${esc(said)}</p>
      ${due ? `<button class="btn primary small" type="button" id="stripReview">${t("Ôn {n} thẻ", { n: due })} · ${t("khoảng {n} phút", { n: Math.max(1, Math.round(due * 0.6)) })}</button>` : ""}</div>
    ${weekDots(p.series)}`;
  strip.querySelector("#stripReview")?.addEventListener("click", () => setTab("review"));
}

// topic: a topic to start right away (the landing page's suggestion).
export async function openThread(kind, key, topic = null) {
  Object.assign(state, { tab: "dm", kind, key, conv: null, thread: [], error: "", hasMore: false, loadingOlder: false });
  state.opened.clear();
  writePref("thread", `${kind}:${key}`);
  render();
  try {
    const { conversations, has_more: hasMore } = await api(`/api/threads/${kind}/${key}`);
    if (!isOpen(kind, key)) return;
    readOpenThread().catch(() => {});
    if (!conversations.length) return startTopic(kind, key, topic || "");
    state.hasMore = hasMore;
    state.thread = conversations.slice(0, -1);
    state.conv = conversations.at(-1);
    if (topic !== null) {
      renderDm();
      return startTopic(kind, key, topic);
    }
  } catch (err) {
    state.error = err.message;
  }
  if (isOpen(kind, key)) renderDm();
}

// The other side writes the first message of each topic.
export async function startTopic(kind, key, topic) {
  const thread = `${kind}:${key}`;
  state.opening = true;
  state.error = "";
  state.typing.add(thread);
  renderSidebar();
  if (isOpen(kind, key)) renderDm();
  let reveal = false;
  try {
    const conv = await api(`/api/threads/${kind}/${key}/topics`, { method: "POST", body: { topic } });
    if (state.kind === kind && state.key === key) {
      if (state.conv) state.thread.push(state.conv);
      state.conv = conv;
      conv.messages.forEach((m) => state.hidden.add(m.id));
      reveal = true;
    }
  } catch (err) {
    state.error = err.message;
  }
  state.opening = false;
  if (isOpen(kind, key)) renderDm();
  if (reveal) await revealNew(new Set());
  stopTyping(thread);
}

export function startFromDialog(kind, key, topic) {
  closeDialog();
  startTopic(kind, key, topic);
}

export function newTopicDialog() {
  const { kind, key } = state;
  const info = threadInfo(kind, key);
  const box = openDialog(`
    <h3>${t(kind === "channel" ? "Chủ đề mới trong {name}" : "Chủ đề mới với {name}", { name: esc(info.name) })}</h3><p>${t("{name} sẽ nhắn trước.", { name: esc(info.starter) })}</p>
    <div class="chips">
      <button type="button" class="chip" data-topic="">${kind === "channel" ? t("Để nhóm chọn") : t("Để {name} chọn", { name: esc(info.name) })}</button>
      ${info.topics.map((topic) => `<button type="button" class="chip" data-topic="${esc(topic)}">${esc(t(topic))}</button>`).join("")}
    </div>
    <input class="field" id="topicInput" style="margin-top:12px" placeholder="${t("Hoặc gõ chủ đề của bạn…")}" maxlength="120">
    <div class="row-actions">
      <button class="btn" type="button" data-close>${t("Huỷ")}</button>
      <button class="btn primary" type="button" data-go>${t("Bắt đầu")}</button>
    </div>`);
  const input = box.querySelector("#topicInput");
  box.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-topic]");
    if (chip) startFromDialog(kind, key, chip.dataset.topic);
    if (e.target.closest("[data-close]")) closeDialog();
    if (e.target.closest("[data-go]")) startFromDialog(kind, key, input.value.trim());
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.isComposing) startFromDialog(kind, key, input.value.trim());
  });
  input.focus();
}

// How often colleagues write: "fast" suits a short study session.
export const PACE_LABELS = { fast: "Nhanh · học ngắn", normal: "Vừa", slow: "Chậm" };

export function untilText(iso) {
  if (!iso) return "";
  const minutes = Math.ceil((new Date(iso) - new Date()) / 60000);
  return minutes <= 0 ? t("sắp tới") : t("khoảng {n} phút nữa", { n: minutes });
}

// What comes next and when, or what it is waiting on, so the learner knows why nobody has written.
export async function renderNextPings(box) {
  const open = openThreadKey();
  const next = await api(`/api/pings/next?open=${encodeURIComponent(open)}`);
  box.querySelectorAll("[data-pace]").forEach((b) => b.classList.toggle("active", b.dataset.pace === next.pace));
  box.querySelector("#nextPings").innerHTML = next.paused
    ? `<div class="next-item">⏸ ${t("Đang tạm dừng vì bạn đang bận hoặc offline.")}</div>`
    : next.items.map((i) => `<div class="next-item">${i.due ? "⏱" : "⏳"} ${esc(fromServer(i.note))}${i.due ? ` · <b>${untilText(i.due)}</b>` : ""}</div>`).join("");
}

// Status: busy (for a while or until switched back) and offline pause the pings.
export const STATUS_LABELS = { online: "Đang hoạt động", busy: "Bận", offline: "Offline" };

export function renderStatus() {
  const { status, until } = state.status;
  const nameEl = document.getElementById("meName");
  nameEl.textContent = state.name || t("Đặt tên của bạn");
  nameEl.classList.toggle("unset", !state.name);
  document.getElementById("statusDot").className = `status-dot ${status}`;
  document.getElementById("statusText").textContent = status === "busy" && until
    ? t("Bận đến {time}", { time: formatTime(until) })
    : t(STATUS_LABELS[status]);
}

export async function loadStatus() {
  const [status, profile] = await Promise.all([api("/api/status"), api("/api/profile")]);
  state.status = status;
  state.name = profile.name;
  renderStatus();
}

export async function saveName(name) {
  try {
    state.name = (await api("/api/profile", { method: "PUT", body: { name } })).name;
    renderStatus();
    toast(t("Đồng nghiệp sẽ gọi bạn là {name}", { name: state.name }));
    rerenderChat();
  } catch {
    toast(t("Tên chỉ gồm chữ, số, dấu cách, tối đa 30 ký tự"));
  }
}

// A status choice; the current one is marked, except a timed busy, which no choice matches exactly.
export function statusOption(status, minutes, label, hint) {
  const current = state.status.status === status && minutes === null && !(status === "busy" && state.status.until);
  return `<button type="button" class="option ${current ? "active" : ""}"
    data-status="${status}" data-minutes="${minutes ?? ""}"><span><span class="status-dot ${status}"></span> ${t(label)}</span><span>${hint && t(hint)}</span></button>`;
}

export async function saveNameFrom(input) {
  const name = input.value.trim();
  closeDialog();
  if (name && name !== state.name) await saveName(name);
}

export async function setStatus(status, minutes = null) {
  state.status = await api("/api/status", { method: "PUT", body: { status, minutes } });
  renderStatus();
  toast(t(status === "online" ? "Đồng nghiệp có thể nhắn cho bạn" : "Đồng nghiệp sẽ tạm ngừng nhắn cho bạn"));
  if (status === "online") setTimeout(() => checkPings().catch(() => {}), 1000);
}

document.getElementById("statusBtn").addEventListener("click", async () => {
  // A timed busy may have ended since the page last asked.
  await loadStatus().catch(() => {});
  const box = openDialog(`
    <h3>${t("Bạn")}</h3>
    <label class="field-label" for="nameInput">${t("Tên trong chat (để đồng nghiệp tag bạn: @tên)")}</label>
    <div class="name-row">
      <input class="field" id="nameInput" maxlength="30" placeholder="${t("Ví dụ: Linh")}" value="${esc(state.name)}">
      <button class="btn primary" type="button" id="nameSave">${t("Lưu")}</button>
    </div>
    <h3 style="margin-top:18px">${t("Nhịp đồng nghiệp nhắn")}</h3>
    <div class="chips" id="paceChips">${Object.entries(PACE_LABELS)
      .map(([pace, label]) => `<button type="button" class="chip" data-pace="${pace}">${t(label)}</button>`).join("")}</div>
    <div class="next-pings" id="nextPings"><span class="muted">${t("Đang xem lượt nhắn tiếp theo…")}</span></div>
    <h3 style="margin-top:18px">${t("Trạng thái")}</h3><p>${t("Khi bận hoặc offline, đồng nghiệp tạm ngừng nhắn trước. Bạn vẫn chat bình thường.")}
      ${state.status.until ? `<br><b>${t("Hiện tại: Bận đến {time}", { time: formatTime(state.status.until) })}</b>` : ""}</p>
    <div class="option-list">
      ${statusOption("online", null, "Đang hoạt động", "Nhận ping")}
      ${statusOption("busy", 30, "Bận 30 phút", "")}
      ${statusOption("busy", 60, "Bận 1 giờ", "")}
      ${statusOption("busy", 120, "Bận 2 giờ", "")}
      ${statusOption("busy", null, "Bận đến khi tôi tắt", "")}
      ${statusOption("offline", null, "Offline", "Ngừng ping")}
    </div>
    <h3 style="margin-top:18px">${t("Ngôn ngữ giao diện")}</h3>
    <div class="chips" id="langChips">${Object.entries(LANGS).map(([code, label]) =>
      `<button type="button" class="chip ${code === lang ? "active" : ""}" data-lang="${code}">${label}</button>`).join("")}</div>`);
  const nameInput = box.querySelector("#nameInput");
  box.querySelector("#nameSave").addEventListener("click", () => saveNameFrom(nameInput));
  nameInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.isComposing) saveNameFrom(nameInput);
  });
  if (!state.name) nameInput.focus();
  renderNextPings(box);
  box.querySelector("#paceChips").addEventListener("click", async (e) => {
    const pace = e.target.closest("[data-pace]")?.dataset.pace;
    if (!pace) return;
    await api("/api/pace", { method: "PUT", body: { pace } });
    renderNextPings(box);
    setTimeout(() => checkPings().catch(() => {}), 500);
  });
  box.querySelector("#langChips").addEventListener("click", (e) => {
    const code = e.target.closest("[data-lang]")?.dataset.lang;
    if (code && code !== lang) switchLang();
  });
  box.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-status]");
    if (!btn) return;
    closeDialog();
    await setStatus(btn.dataset.status, btn.dataset.minutes ? Number(btn.dataset.minutes) : null);
  });
});

// Pings: while the page is open, ask now and then whether someone writes. The server plans who; the page shows
// them typing (in the sidebar, and in the chat if it is open) while the model writes, then adds the messages.
export const PING_EVERY = 30_000;
export let pinging = false;

export async function checkPings() {
  if (pinging || state.pending.size || state.opening) return;
  // A timed busy status ends by itself: ask the server, which switches it back.
  const { status, until } = state.status;
  if (status === "busy" && until && new Date(until) <= new Date()) await loadStatus();
  if (state.status.status !== "online") return;
  pinging = true;
  let thread = "";
  try {
    const { plan } = await api("/api/pings", { method: "POST", body: { open: openThreadKey() } });
    if (!plan) return;
    thread = `${plan.kind}:${plan.key}`;
    state.typing.add(thread);
    state.pingTyping = thread;
    renderSidebar();
    if (isOpen(plan.kind, plan.key)) renderChat();
    let res;
    try {
      res = await api(`/api/pings/${plan.id}/run`, { method: "POST" });
    } finally {
      // From here the new messages show their own typing as they appear one by one.
      state.pingTyping = "";
    }
    if (isOpen(res.kind, res.key)) {
      // Already looking at it: add the new messages in place, one by one; revealing them marks them read.
      const before = res.conversation.id === state.conv?.id ? messageIds(state.conv) : new Set();
      if (res.conversation.id !== state.conv?.id && state.conv) state.thread.push(state.conv);
      state.conv = res.conversation;
      await revealNew(before);
      return;
    }
    await loadUnread();
    if (res.mention) {
      const message = [...res.conversation.messages].reverse().find(mentionsMe);
      const tagger = speakerOf(message);
      notify({
        kind: res.kind,
        key: res.key,
        speaker: message.speaker,
        title: t("{name} nhắc đến bạn trong {thread}", { name: tagger.name, thread: threadInfo(res.kind, res.key).name }),
        text: message.content,
        mention: true,
      });
    } else if (res.kind === "person") {
      // Channels just count up in the sidebar, like a real team chat; only DMs and tags get a notification.
      const message = res.conversation.messages.at(-1);
      const name = threadInfo(res.kind, res.key).name;
      notify({
        kind: res.kind,
        key: res.key,
        speaker: res.key,
        title: t(res.nudge ? "{name} đang chờ bạn trả lời" : "{name} nhắn cho bạn", { name }),
        text: message.content,
      });
    }
  } finally {
    pinging = false;
    if (thread) stopTyping(thread);
  }
}

setInterval(() => checkPings().catch(() => {}), PING_EVERY);
