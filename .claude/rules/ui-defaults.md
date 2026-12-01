# Defaults to drop from a screen

Generated screens reach for the same few habits. Keep one only when it serves
the screen's task, and when its design contract (`design/contracts/`) says how:

- rows of cards that each repeat an icon, a title and a line of text;
- charts that decorate instead of answering a question the user has;
- panels nested inside panels;
- headlines filled with a gradient;
- frosted glass backgrounds;
- pills and badges on everything;
- every section entering the page with the same animation.

Two are defects, not habits to weigh:

- **An inert control:** a link to `#`, a button with an empty handler, a
  "coming soon" button. Build it or leave it out.
- **Left and right in layout,** with the i18n module on: write start and end
  instead (`.claude/rules/i18n.md`), so one layout serves both directions. A
  drawing that must not mirror, such as a chart, is a scoped exception: put
  `majles-allow: <why>` in a comment on its line or the line above.

`majles lint` warns on inert controls, on colours hard-coded outside the token
files once the project has them, and, with the i18n module on, on left and
right in CSS and Tailwind; `--strict` fails on all three.

**Why:** these habits make a screen look generated rather than designed for its
user, and a control that does nothing tells them the product is unfinished.
