# Defaults to drop from a screen

Generated screens reach for the same few habits. Keep one only when it serves
the screen's task, and when its design contract (`design/contracts/`) says how:

- rows of cards that each repeat an icon, a title and a line of text;
- charts that decorate instead of answering a question the user has;
- panels nested inside panels;
- headlines filled with a gradient;
- frosted glass backgrounds;
- pills and badges on everything;
- every section entering the page with the same animation;
- a coloured bar down one side of a rounded card;
- glows: a coloured shadow with no offset, or a soft radial wash behind content;
- hard shadows with no blur, set off to one side;
- a small label over every heading, such as a numbered "01" or a chip above the
  main headline;
- easing that bounces or overshoots; ease out instead.

Letter-spacing stays near zero: headings are not pulled tight, body text is not
spread wide, and long passages are not set in capitals. A script whose letters
join gets letter-spacing 0, since any spacing breaks the joins (`i18n.md`).

Two are defects, not habits to weigh:

- **An inert control:** a link to `#`, a button with an empty handler, a
  "coming soon" button. Build it or leave it out.
- **Left and right in layout,** with the i18n module on: write start and end
  instead (`.claude/rules/i18n.md`), so one layout serves both directions. A
  drawing that must not mirror, such as a chart, is a scoped exception: put
  `majles-allow: <why>` in a comment on its line or the line above.

## Check these on the render

No source check sees them. Look at the screen, in each language:

- a big number with a small label, standing in for what the user came for;
- grid lines, stripes or blobs filling a background;
- a pulsing dot, a blinking cursor or a scrolling ticker that suggests live
  data the screen does not have;
- emoji or text symbols standing in for icons;
- a dialog where the content could sit in the page;
- a type scale too flat to show what comes first; lines longer than about 80
  characters; line height under 1.3, or under 1.5 for a script that sets taller;
- the same words repeated inside one card, and spacing so even that nothing
  groups;
- a heading closer to the block above it than to its own content;
- text under 4.5:1 contrast (3:1 when large), and skipped heading levels.

`majles lint` warns on inert controls, on colours hard-coded outside the token
files once the project has them, on a side bar on a rounded card, on glows, on
letter-spacing pulled tight (any below zero with the i18n module on), and, with
the i18n module on, on left and right in CSS and Tailwind; `--strict` fails on
all of them.

**Why:** these habits make a screen look generated rather than designed for its
user, and a control that does nothing tells them the product is unfinished.
