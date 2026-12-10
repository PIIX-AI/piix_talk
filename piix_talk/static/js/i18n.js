// The interface language. The Vietnamese text in the code is the key: t() gives its English when the learner chose
// English and a translation exists, and the Vietnamese otherwise, so a missing translation never leaves a blank.
// What the model writes for the learner (explanations, translations) stays Vietnamese: the app teaches English to
// Vietnamese speakers. Messages the server writes go through fromServer(), which also reads them against the keys
// with {placeholders}; t() matches whole keys only, so a topic the learner typed is never mistaken for a pattern.

import { readPref, writePref } from "./core.js";

// Each language by its own name.
export const LANGS = { vi: "Tiếng Việt", en: "English" };
export const lang = readPref("lang", "vi") === "en" ? "en" : "vi";
document.documentElement.lang = lang;

// A key with {placeholders} as a pattern that finds their values in a finished message from the server.
export function keyPattern(key) {
  const names = [];
  const source = key.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{(\w+)\}/g, (_, name) => {
    names.push(name);
    return "([\\s\\S]+?)";
  });
  return { re: new RegExp(`^${source}$`), names };
}

// Values put into a translation: {name} becomes vars.name.
export function fill(text, vars) {
  return text.replace(/\{(\w+)\}/g, (whole, name) => (name in vars ? String(vars[name]) : whole));
}

// How much fixed text a key has around its placeholders: the more, the surer a match.
export function fixedLength(key) {
  return key.replace(/\{\w+\}/g, "").length;
}

// The English table, with the keys that have placeholders ready to match server messages, surest first.
export class Phrasebook {
  constructor(table) {
    this.table = table;
    this.patterns = Object.keys(table).filter((k) => /\{\w+\}/.test(k))
      .sort((a, b) => fixedLength(b) - fixedLength(a))
      .map((key) => ({ key, ...keyPattern(key) }));
  }

  // An entry is a string, or {one, other} for a count in vars.n.
  entry(key, vars) {
    const found = this.table[key];
    if (found === undefined || typeof found === "string") return found;
    return vars.n === 1 ? found.one : found.other;
  }

  say(text, vars) {
    const found = this.entry(text, vars);
    return fill(found ?? text, vars);
  }

  // A value found in a server message: a count as a number (for one/other), a label in English, anything else as is.
  value(text) {
    if (/^\d+$/.test(text)) return Number(text);
    return typeof this.table[text] === "string" ? this.table[text] : text;
  }

  // A finished message (from the server) read against the keys with placeholders; the values it carries are
  // translated too when they are labels themselves (a role, a topic).
  match(text) {
    for (const { key, re, names } of this.patterns) {
      const m = text.match(re);
      if (!m) continue;
      const vars = Object.fromEntries(names.map((name, i) => [name, this.value(m[i + 1])]));
      return fill(this.entry(key, vars), vars);
    }
    return null;
  }
}

export async function loadPhrasebook() {
  if (lang === "vi") return new Phrasebook({});
  const res = await fetch("/static/i18n/en.json");
  return new Phrasebook(res.ok ? await res.json() : {});
}

export const phrasebook = await loadPhrasebook();

export function t(text, vars = {}) {
  if (lang === "vi") return fill(text, vars);
  return phrasebook.say(text, vars);
}

// A message the server wrote (an error, a note on the next ping, a card's place in the chat), whole or with values
// in it: "Không tìm thấy thẻ", or "Nhắn riêng với Jordan (Quản lý)" against "Nhắn riêng với {name} ({role})".
export function fromServer(text) {
  if (lang === "vi" || !text) return text;
  return phrasebook.entry(text, {}) ?? phrasebook.match(text) ?? text;
}

// The page's fixed text (index.html), translated once at start: its text and its tooltips and labels.
export function translatePage(root) {
  if (lang === "vi") return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.nodeValue.trim();
    if (text) node.nodeValue = node.nodeValue.replace(text, () => t(text));
  }
  for (const el of root.querySelectorAll("[title], [aria-label], [placeholder]")) {
    for (const attr of ["title", "aria-label", "placeholder"]) {
      if (el.hasAttribute(attr)) el.setAttribute(attr, t(el.getAttribute(attr)));
    }
  }
}

// Switching reloads the page: every screen, and the page's fixed text, is drawn again in the new language.
export function switchLang() {
  writePref("lang", lang === "vi" ? "en" : "vi");
  location.reload();
}
