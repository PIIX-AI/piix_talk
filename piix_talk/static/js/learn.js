// Saving a phrase or sentence for review (+ Ôn), and listening to one (🔊).

import { state, view } from "./core.js";
import { api, esc, speak, toast } from "./helpers.js";
import { t } from "./i18n.js";

// Saving any English phrase or sentence for review. Buttons carry data-learn (English) and optionally
// data-learn-vi; without a Vietnamese meaning the server asks the model for one.
export function learnBtn(en, vi = "", messageId = null) {
  const key = en.trim().toLowerCase();
  if (state.savedPhrases.has(key)) return `<button type="button" class="link-btn saved" disabled>✓ ${t("Đã lưu")}</button>`;
  return `<button type="button" class="link-btn" data-learn="${esc(en)}" data-learn-vi="${esc(vi)}" data-learn-msg="${messageId ?? ""}">+ ${t("Ôn")}</button>`;
}

export async function learn(btn) {
  btn.disabled = true;
  btn.textContent = t("Đang kiểm tra…");
  try {
    const messageId = Number(btn.dataset.learnMsg) || null;
    const saved = await api("/api/phrases", { method: "POST", body: { en: btn.dataset.learn, vi: btn.dataset.learnVi || "", message_id: messageId } });
    state.savedPhrases.add(btn.dataset.learn.trim().toLowerCase());
    btn.classList.add("saved");
    if (saved.skip) {
      btn.textContent = t("Không cần ôn");
      toast(t("Không lưu: cụm này quá cơ bản để ôn"));
    } else {
      btn.textContent = `✓ ${t("Đã lưu")}`;
      toast(saved.changed ? t("Đã sửa gọn rồi lưu: “{en}” = {vi}", { en: saved.en, vi: saved.vi }) : t("Đã thêm vào ôn bài"));
    }
  } catch (err) {
    btn.disabled = false;
    btn.textContent = `+ ${t("Ôn")}`;
    toast(err.message);
  }
}

view.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-learn]");
  if (btn && !btn.disabled) learn(btn);
  const text = e.target.closest("[data-speak]")?.dataset.speak;
  if (text) speak(text);
});
