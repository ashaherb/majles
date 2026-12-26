# Status

Owner: **main session**. The inputs to the status page, which
`tools/render_status.py` builds together with the slice headings in
`CLAUDE.md`'s `## Phases` and the diagrams in `docs/architecture.md`. The page
is read in under a minute: where the project is, what is happening, what comes
next, what it looks like and how it is built. It is republished to one stable
URL at each milestone (`.claude/rules/decisions.md`), and never holds a decision
that is not also in the repo. `CLAUDE.md`'s prose never reaches it.

```
docs/status/
  tldr.md      three to five lines, one statement per line: where the project is;
               one line says where to try the current version (.claude/rules/done.md)
  now.md       what is being built: a handful of one-line `- ` items
  next.md      what comes after: a handful of one-line `- ` items
  waiting.md   what waits on the developer: one numbered line each, newest last
  spend.md     spend against the budget, as a short table under a `# ` title
  screens/     screenshots from the latest try as the user (.claude/rules/done.md),
               named so they sort in the order a user meets them; not committed
    captions.md  optional, one `- <file>: <caption>` line per screenshot
  tries/       the try as the user before each "ready to try" (below); committed
    slice-N.md   one per slice, and its screenshots in slice-N/
    best-part.md slice 1's best part (.claude/rules/best-part.md), the same way
```

The page also shows "What we assumed for you": the entries in
`docs/assumptions.md` still marked `assumed`, which the developer has not
confirmed or lifted (`.claude/rules/assumptions.md`). With none, it is left out.

Every input is optional; the page leaves out a section whose input is missing
and lists what is missing at its foot. Write for the developer: short, plain,
no history. The renderer warns when the TLDR runs past five lines, or now or
next past seven. A screenshot without a caption is captioned from its file
name, without a leading number (`03-lesson-phone.png` reads "Lesson phone").

Publish the page with the screenshot files the renderer lists, at the same
relative paths (`screens/<file>` beside the page). `--root <dir>` renders
another project with this copy of the renderer.

## The try file

Before the developer hears a build is ready to try, a fresh `first-user` agent
does the blind try, then the main session uses it as the user
(`.claude/rules/done.md`, level 3) and writes `tries/slice-N.md`. `majles try-check slice-N` reads it
and exits 1 while a part is missing; `majles done-check slice-N` counts it too.

```markdown
By: the main session
Languages: en, ar
Art review: art-direction/reviews/2026-05-02-home-built.md

## Screens
- slice-1/home-phone-en.png
- slice-1/home-desktop-en.png
- slice-1/home-phone-ar.png
- slice-1/home-desktop-ar.png

## Blind try
- Played: <the person>, goal: <the goal>
- Finished without help: yes | no
- Stuck: <where, and why>: fixed | reported

## Against the developer's complaints
- "<a complaint in docs/direction.md>" (d-4): holds, <why>

## How it felt
<at least one honest line>

## Would trip over
<each thing, fixed or reported; or "nothing found">

## We assumed
- <the limit, in plain words, and what it costs> (A-N)
```

- **By:** who used it. A scripted run is an end-to-end test, not a try.
- **Screens:** paths relative to the try file. For every code on
  `Languages:`, at least one image whose file name holds `phone` and
  `-<code>`, and one with `desktop` (`home-phone-ar.png`). Every listed image
  must exist and be non-empty. A product with no screen writes
  `Screens: none, <why>` instead of the section.
- **Art review:** with the art director in the project, the reviews of the
  screens listed, as paths from the project's root, separated by commas. Each
  says `Verdict: Approved` and `Stage: built`, beside an example the developer
  gave. When the developer took a screen
  the art director sent back, a second line, `Art review: none, d-N`, cites
  their words.
- **Blind try:** from the `first-user` agent's report, whose brief held only
  the address, who it is and one goal. One `Stuck:` line per place, each ending
  `fixed` or `reported`, or `Stuck: nowhere`. `no` does not fail the check, but
  then a `Stuck:` line names the place. With `Screens: none`, the line
  `Blind try: none, <why>` may stand in for the section; so may
  `Blind try: none, no driver: <what is missing>` when nothing on the machine
  can open the app and take a tap, such as a phone game with no simulator.
- **Complaints:** each line names a complaint and says `holds` or `fails`.
- **Best part:** `best-part.md` has the same shape. Once the developer has
  tried it, it gains `Liked: d-N`, or `Waived: d-N` when they chose to go wider
  first; `majles done-check slice-1` looks for it.
- **We assumed:** up to three open assumptions that show in this build, said to
  the developer in the same words when they are told it is ready. Left out when
  none shows. Once they have tried it and let one stand,
  `majles assumptions --ours A-N --tried slice-N --said d-N` closes it, citing what
  they said after the try. It refuses one this section does not name.
- The other sections need one line that says something; an HTML comment does
  not count.

## The slice strip

One segment per `### Slice N. <name>` heading under `## Phases` in `CLAUDE.md`,
and one for a `### Slices N to M` heading. The chip comes from the heading or the
first line under it (`Built`, `Gate open`, `In progress`, `Not started`, `Done`).
The slice named first in `## Current phase` is marked as now; later slices
without a state read as planned.

## Architecture, C1 to C4

The architect draws each level in `docs/architecture.md` as a fenced `c4` block,
usually under its `## C1` to `## C4` heading. Prose around the blocks stays in
the file and is not drawn. Each block is one diagram; the renderer lays it out,
so no coordinates are written:

````
```c4
level C2                      # optional under a `## C2` heading
title Containers              # optional; defaults to the heading or the level's name
inside app                    # the box one level up that this diagram opens

person    parent "Parent" : sets the rules
container web "Web app" : routes and screens
store     db "Postgres"
external  models "Model provider"

parent -> web : HTTPS
web -> db : SQL
web -> models : every call, through one gateway
```
````

- A box is `<kind> <id> "<label>" : <description>`. Kinds: `person`, `system`,
  `container`, `component`, `code`, `store` (data), `external` (outside the
  system, drawn dashed). The description is optional and is cut at three lines.
- An arrow is `<id> -> <id> : <label>`; label every arrow, in a few words.
- Boxes flow from the people at the top down to what they depend on.
- A box another diagram is `inside` gets a + and opens that diagram: C1's
  system opens C2, a container opens its C3, a component its C4. One diagram
  shows at a time, with the levels as tabs above it.
- Keep each diagram to about eight boxes; split a bigger one by `inside`.

A line the renderer does not understand, or an arrow to a box that is not in
its diagram, is left out with a warning.
