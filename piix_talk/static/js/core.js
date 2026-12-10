// Page elements, fixed labels and the one shared state object. Imports nothing, so it is ready before any
// other module runs.

export const view = document.getElementById("view");
export const overlay = document.getElementById("overlay");
export const toastEl = document.getElementById("toast");

export const AVATAR_COLORS = { sam: "#e8912d", jordan: "#2bac76", morgan: "#1d6fb8", alex: "#8e44ad", priya: "#d63c6b", taylor: "#5c6bc0" };
export const CATEGORY_LABELS = {
  agreement: "Chia động từ theo chủ ngữ",
  plural: "Danh từ số nhiều",
  past: "Thì quá khứ",
  perfect: "Hiện tại hoàn thành",
  verb_form: "Dạng động từ",
  missing_word: "Thiếu từ",
  pronoun: "Đại từ",
  grammar: "Ngữ pháp khác",
  word_form: "Dạng từ",
  tense: "Thì khác",
  word_choice: "Dùng từ",
  collocation: "Kết hợp từ",
  preposition: "Giới từ",
  article: "Mạo từ",
  word_order: "Trật tự từ",
  register: "Giọng điệu",
  spelling: "Chính tả",
  other: "Khác",
};
export const PAGE = 10;
// Who makes the app, and where to support it.
export const WEBSITE = "https://piionix.com";
export const KOFI = "https://ko-fi.com/piixteam";
// The team's storytelling channel: a follow is support that costs nothing.
export const TIKTOK = "https://www.tiktok.com/@ongkechuyengiay";
export const YOUTUBE = "https://www.youtube.com/@ongkechuyengiay";
export const VERDICTS = {
  correct: { icon: "✓", label: "Đúng", grade: "good" },
  close: { icon: "≈", label: "Gần đúng", grade: "hard" },
  wrong: { icon: "✗", label: "Chưa đúng", grade: "again" },
};

// A verdict the page does not know reads as not right yet, so a new one from the server cannot break the page.
export function verdictOf(key) {
  return VERDICTS[key] || VERDICTS.wrong;
}

export const state = {
  tab: "dm",
  meta: null,
  model: "",
  // The open thread: kind "person" (a DM) or "channel" (a group) and its key; its latest conversation, and the
  // earlier ones shown above it.
  kind: null,
  key: null,
  conv: null,
  thread: [],
  // Practice targets whose English the learner peeked at.
  peeked: new Set(),
  recapOffered: false,
  // Suggested replies for one conversation: { convId, loading, items }.
  suggest: null,
  // Older messages load page by page when scrolling up.
  hasMore: false,
  loadingOlder: false,
  opening: false,
  // Messages being sent, by conversation id: each shows only in its own conversation.
  pending: new Map(),
  error: "",
  mistakeCategory: "",
  mistakeLimit: PAGE,
  review: null,
  translate: { text: "", result: null, loading: false },
  // English phrases saved for review in this visit, so their "+ Ôn" shows as done everywhere.
  savedPhrases: new Set(),
  showTranslation: readPref("showTranslation", "1") === "1",
  // Translations opened one by one while the global switch is off.
  opened: new Set(),
  // Learner messages whose sentence pattern is being worked out, and those whose pattern is open.
  patternLoading: new Set(),
  patternShown: new Set(),
  // Messages whose full feedback is open (by default only the main point shows).
  moreOpen: new Set(),
  progressSpan: "7",
  sorting: false,
  allSorted: false,
  progressYear: null,
  guideLoading: new Set(),
  // New messages held back so they appear one by one, as if typed.
  hidden: new Set(),
  // Unread messages per thread ("channel:team" -> 3) and the threads where someone is typing right now.
  unread: { counts: {}, mentions: {} },
  // The thread a ping is being written in: its chat shows a typing row until the messages arrive.
  pingTyping: "",
  // The learner's name in chat; channel members tag them with it.
  name: "",
  // Messages whose explanation (gist, idioms, slang) is shown or loading.
  explained: new Set(),
  explaining: new Set(),
  typing: new Set(),
  // The learner's status: pings stop while busy or offline.
  status: { status: "online", until: null },
};

export function readPref(key, fallback) {
  try {
    // pii_talk.* is the key from before the rename, read so a learner keeps their settings.
    return localStorage.getItem(`piix_talk.${key}`) ?? localStorage.getItem(`pii_talk.${key}`) ?? fallback;
  } catch {
    return fallback;
  }
}

export function writePref(key, value) {
  try {
    localStorage.setItem(`piix_talk.${key}`, value);
  } catch {
    // Private mode: the choice just lasts for this visit.
  }
}
