// Boot: load what every screen needs, then open the chat.

import { state } from "./core.js";
import { api, toast } from "./helpers.js";
import { lang, switchLang, t, translatePage } from "./i18n.js";
import { loadModels, loadUnread, refreshReviewCount } from "./shell.js";
import { checkPings, goChat, loadStatus } from "./threads.js";

window.addEventListener("unhandledrejection", (e) => toast(e.reason?.message || t("Có lỗi xảy ra")));

translatePage(document.body);
// The switch names the other language in that language, so someone who cannot read this one still finds it.
const langBtn = document.getElementById("langBtn");
langBtn.textContent = lang === "vi" ? "EN" : "VI";
langBtn.title = lang === "vi" ? "Switch the interface to English" : "Chuyển giao diện sang tiếng Việt"; // i18n: as is
langBtn.addEventListener("click", switchLang);

state.meta = await api("/api/meta");
loadUnread().catch(() => {});
refreshReviewCount().catch(() => {});
loadModels().catch(() => {});
loadStatus().catch(() => {});
goChat();
// Coming back after a while should not wait a whole polling interval for a ping.
setTimeout(() => checkPings().catch(() => {}), 3000);
