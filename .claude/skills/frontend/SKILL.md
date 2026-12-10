---
name: frontend
description: UI conventions for piix_talk's static/js/ modules and styles.css - rendering, shared helpers, the fix-until-right flow, charts and tooltips, tokens and dark mode. Use before changing any screen.
---

# Frontend

ES modules in `static/js/` (one per screen or area, loaded from `main.js`, no build step) render every screen into
`#view` with template strings. `core.js` holds the DOM refs, constants and shared `state` and imports nothing, so
module cycles never meet an uninitialised binding. `styles.css` holds all styles.
No framework, no build step.

## Shared helpers (use them, don't re-inline)

| Need | Helper |
|---|---|
| Escape text into HTML | `esc` |
| An emoji label | `ico("🔊")` |
| Listen / save for review | `speakBtn(text)`, `learnBtn(en, vi, messageId)` |
| Mark a part of a sentence | `highlight(text, part, "right" or "wrong")` |
| A page's top block | `pageIntro({ icon, title, text, tone, action })` |
| Loose comparison of English | `looseText` |
| The answer box while retyping | `answerBoxHtml(sentence, right)` |
| "Tự sửa được" / "Đã gõ lại đúng" | `fixedLabel({ shown, tries })` |
| Back to the welcome screen | `goHome()` |
| Day names | `weekday(isoDate)` |

## The fix-until-right flow

- Chat (`retryHtml`) and review (`reviewFixHtml`) keep the box open until the answer is right. "Xem đáp án" only shows
  the answer; there is no skip.
- Text shown while fixing (`note.hint_vi`, `retry.comment_vi`, `guide.effect_vi`) comes already masked from the server.
  The client never blanks words itself.

## Charts

- `seriesChart` (bars, optional % line) and `lineChart` (one value) both add `hitColumns`: a full-height transparent
  column per bucket carrying `data-chart-tip`. One tooltip (`#chartTip`) answers hover and tap for anything with
  `data-chart-tip`, the hours of the day and the calendar included. Don't use `title=` for data: it never shows on a
  phone.
- Charts show from the first studied day of a span; only the half-against-half mistake comparison waits for
  `COMPARE_DAYS`.

## Style

- The look is drawn by hand with no library: white surfaces, near-black text and primary buttons (`--grad-primary`),
  pill buttons and chips, edges drawn as 1px shadows (`--shadow-control`, `--shadow-hairline`) and layered shadows
  (`--shadow` for cards, `--shadow-btn`, `--shadow-overlay` for dialogs, popovers and toasts). Blue (`--accent`) marks
  what is selected or focused, not decoration; no gradient washes. Hover and press are a tint over the fill
  (`.btn::before`).
- Colours are tokens on `:root`, redefined for dark mode. Never a literal colour in a rule.
- Layouts must work at 390px wide: check phone and desktop screenshots (see dev-workflow).
- Don't repeat information on one screen (the streak once, a label once), and don't show tiles with nothing in them.
- Motion respects `prefers-reduced-motion`.
- All learner-facing text is Vietnamese, warm and short.
