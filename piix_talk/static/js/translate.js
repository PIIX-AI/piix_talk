// The Translate tab.

import { state, view } from "./core.js";
import { changedWords } from "./feedback.js";
import { api, esc, ico, speakBtn, toast } from "./helpers.js";
import { t } from "./i18n.js";
import { learnBtn } from "./learn.js";
import { setHead } from "./shell.js";

// One phrase worth learning sits under the translation; a whole section only when there are several.
export function phraseCard(p) {
  return `<article class="card">
        <div class="phrase-en">${esc(p.en)}</div>
        <div class="phrase-vi">${esc(p.vi)}</div>
        <div class="tools">${speakBtn(p.en)}${learnBtn(p.en, p.vi)}</div></article>`;
}

export function renderTranslate() {
  setHead(`<span class="title-name">${ico("🌐")}${t("Dịch")}</span>`);
  const tr = state.translate;
  const r = tr.result;
  const english = r && r.source === "vi";
  view.innerHTML = `
    <section class="section">
      <textarea class="field" id="trInput" rows="3" maxlength="1000"
        placeholder="${t("Gõ tiếng Việt để xem cách nói tiếng Anh, hoặc dán tiếng Anh để xem nghĩa… (Enter để dịch)")}">${esc(tr.text)}</textarea>
      <div class="tr-actions">
        <button class="btn primary" type="button" id="trBtn" ${tr.loading ? "disabled" : ""}>${t(tr.loading ? "Đang dịch…" : "Dịch")}</button>
      </div>
      ${r || tr.loading ? "" : `<div class="tr-examples"><span class="muted">${t("Thử")}:</span>${TRANSLATE_TRIES.map((x) => `<button type="button" class="chip" data-try="${esc(x)}">${esc(x)}</button>`).join("")}</div>`}
    </section>
    ${r ? `
    <section class="section">
      <h2>${t(english ? "Tiếng Anh" : "Tiếng Việt")}</h2>
      <div class="tr-row">
        <div class="tr-main">${esc(r.translation)}</div>
        <div class="tools">${english ? speakBtn(r.translation) + learnBtn(r.translation, tr.text) : speakBtn(tr.text) + learnBtn(tr.text, r.translation)}</div>
      </div>
      ${distinctVersions(r).map((a) => `<div class="tr-row">
        <span class="tr-style">${t(a.style === "professional" ? "Trang trọng" : "Thân mật")}</span>
        <div>${esc(a.text)}</div>
        <div class="tools">${speakBtn(a.text)}${learnBtn(a.text, tr.text)}</div></div>`).join("")}
      ${r.phrases.length === 1 ? `<div class="tr-row"><span class="tr-style">${t("Cụm nên học")}</span>${phraseCard(r.phrases[0])}</div>` : ""}
    </section>
    ${r.phrases.length > 1 ? `<section class="section">
      <h2>${t("Từ, cụm nên học")}</h2>
      <div class="cards">${r.phrases.map(phraseCard).join("")}</div>
    </section>` : ""}` : ""}`;

  const input = view.querySelector("#trInput");
  input.addEventListener("input", () => (tr.text = input.value));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      runTranslate();
    }
  });
  view.querySelector("#trBtn").addEventListener("click", runTranslate);
  view.querySelectorAll("[data-try]").forEach((b) => b.addEventListener("click", () => {
    tr.text = b.dataset.try;
    runTranslate();
  }));
  if (!tr.loading) input.focus();
}

// Things a learner at work often wants to say, to start from when the box is empty.
// They are Vietnamese to translate, in either interface language.
export const TRANSLATE_TRIES = ["Cho mình xin thêm một ngày để làm xong nhé", "Mình chưa hiểu ý bạn lắm", "Để mình kiểm tra lại rồi báo bạn"]; // i18n: as is

// The other versions only when they say it differently: one that changes a word or two of the translation, or of
// another version, is the same sentence again.
export function distinctVersions(r) {
  const kept = [r.translation];
  return r.alternatives.filter((a) => {
    if (kept.some((k) => changedWords(k, a.text).length <= 2)) return false;
    kept.push(a.text);
    return true;
  });
}

export async function runTranslate() {
  const tr = state.translate;
  const text = tr.text.trim();
  if (!text || tr.loading) return;
  tr.loading = true;
  renderTranslate();
  try {
    tr.result = await api("/api/translate", { method: "POST", body: { text } });
    tr.text = text;
  } catch (err) {
    toast(err.message);
  }
  tr.loading = false;
  if (state.tab === "translate") renderTranslate();
}
