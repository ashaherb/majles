"""Refuse "ready to try" without a written try: `majles try-check <slice-N|best-part> [project]`.

Where to start: `cmd_try_check`, then `parts`, which reads `docs/status/tries/slice-N.md` (or
`best-part.md`, for slice 1's best part, `.claude/rules/best-part.md`) and
lists each part its format asks for (`docs/status/README.md`, "The try file"), present or missing.

The main session runs it before it tells the developer a build is ready to try
(`.claude/rules/done.md`, level 3), and `majles done-check slice-N` runs it as one item.
Language codes come from the file's own `Languages:` line, never from `CLAUDE.md`.

Invariants, each guarded by a test in test_trycheck.py:
- It changes nothing: it reads the try file and looks at the screenshots, and writes nowhere.
- Every code on `Languages:` needs a phone and a desktop screenshot whose file name holds
  `-<code>` and the size word, unless the file says `Screens: none, <why>`.
- A screenshot the file lists must exist and be non-empty, needed for a language or not.
- The blind try says who was played, the goal, yes or no, and each place it got stuck as `fixed`
  or `reported`; a `no` names at least one place. Only `Screens: none` may skip it, with a reason.
- With the art director in the project, the screens need its reviews: each file named on `Art
  review:` says `Verdict: Approved` and `Stage: built` beside an example the developer gave, or the
  line cites their words. Every such line counts.
- Any part missing, the file itself included, exits 1.
"""

import pathlib
import re

from . import core, donecheck

PRESENT, MISSING, Item = donecheck.PRESENT, donecheck.MISSING, donecheck.Item
FORMAT = "docs/status/README.md"
FILE = "the try file"
BY, LANGUAGES, SCREENS = "who used it", "the language codes tried", "a phone and a desktop screenshot per language"
BLIND = "the blind try by a fresh first-user agent"
ART = "the art director approved the built screens"
COMPLAINTS = "each of the developer's complaints, held or failed"
FELT, TRIP = "how it felt", "what a user would trip over"
KEYS = {FILE: "file", BY: "by", LANGUAGES: "languages", SCREENS: "screens", BLIND: "blind-try",
        ART: "art-review",
        COMPLAINTS: "complaints", FELT: "how-it-felt", TRIP: "trip-over"}
SIZES = ("phone", "desktop")

LINE = r"^[ \t]*(?:[-*][ \t]*)?\**{}\**:\**[ \t]*(.*)$"  # `By: x`, `- By: x`, `**By:** x`
BEST_PART = "best-part"  # a target beside the slice numbers
ART_DIRECTOR = ".claude/agents/art-director.md"
ART_LINE = re.compile(LINE.format("Art review"), re.I | re.M)
VERDICT_LINE = re.compile(LINE.format("Verdict"), re.I | re.M)
STAGE_LINE = re.compile(LINE.format("Stage"), re.I | re.M)
BESIDE_LINE = re.compile(LINE.format("Beside"), re.I | re.M)
DOUBT_LINE = re.compile(LINE.format("Doubt"), re.I | re.M)
KEY_LINE = re.compile(r"^[ \t]*(?:[-*][ \t]*)?\**[A-Z][\w ']{1,30}\**:")  # another `Key: value` line
REVIEWS = "art-direction/reviews"
# `d-5`, `[d-5](…)`, `docs/direction.md#d-5`: the developer's words, cited first
D_N = re.compile(r"[\s\[(`]*(?:(?:docs/)?direction\.md#)?d-(\d+)\b", re.I)
BY_LINE = re.compile(LINE.format("By"), re.I | re.M)
LANGUAGES_LINE = re.compile(LINE.format("Languages"), re.I | re.M)
NO_SCREENS = re.compile(LINE.format("Screens"), re.I | re.M)
PLAYED_LINE = re.compile(LINE.format("Played"), re.I)
FINISHED_LINE = re.compile(LINE.format("Finished without help"), re.I)
STUCK_LINE = re.compile(LINE.format("Stuck"), re.I)
NO_BLIND = re.compile(LINE.format("Blind try"), re.I | re.M)
PLAYED = re.compile(r"(\S.*?)[\s,;.]*\bgoal\**:\**\s*(\S.*)", re.I)
YES_NO = re.compile(r"(yes|no)\b(?!\s*[|/])", re.I)
NOWHERE = re.compile(r"nowhere(?:\s*[-.,;(].*)?", re.I)
PLACE = re.compile(r"(\S.*):\s*\**(?:fixed|reported)\b(?!\s*[|/]).*", re.I)
UNFILLED = re.compile(r"<[^<>]+>")  # a placeholder copied from the format
NONE_WHY = re.compile(r"none\b[\s,;:.-]*(.*)", re.I)
CODE = re.compile(r"[a-z]{2,3}(?:-[a-z0-9]{2,8})*", re.I)
HEADING = re.compile(r"^(#+)\s+(.*?)\s*#*\s*$")
IMAGE = r"[^\s()<>\"'`]+\.(?:png|jpe?g|webp|gif|avif)"
LINKED = re.compile(r"\]\(\s*<?([^)>]+?)>?\s*\)")  # a Markdown link or image target, spaces allowed
BARE = re.compile(rf"({IMAGE})", re.I)
VERDICT = re.compile(r"\b(holds?|held|fails?|failed)\b", re.I)


def parse_slice(text):
    """The slice's number, or BEST_PART."""
    if re.fullmatch(r"best[-_ ]part", text.strip(), re.I):
        return BEST_PART
    m = re.fullmatch(r"(?:slice[-_ ]?|s)(\d+)", text.strip(), re.I)
    if not m:
        raise core.MajlesError(f"try-check: {text!r} is not a slice; name one such as slice-1, "
                               f"or {BEST_PART}")
    return int(m.group(1))


def name(slice_no):
    return BEST_PART if slice_no == BEST_PART else f"slice-{slice_no}"


def try_file(project, slice_no):
    return project / "docs" / "status" / "tries" / f"{name(slice_no)}.md"


def said(project, text):
    """The `d-N` the text opens with, when docs/direction.md has that entry, else None. It must
    come first, so `Liked: not yet (d-5)` cites nothing."""
    m = D_N.match(text or "")
    page = project / "docs" / "direction.md"
    if not m or not page.is_file():
        return None
    words = page.read_text(encoding="utf-8", errors="replace")
    return f"d-{m.group(1)}" if re.search(rf"^#+\s*d-{m.group(1)}\b", words, re.M | re.I) else None


def section(text, title):
    """The lines under the `## <title>` heading (any level, case and apostrophe aside), up to
    the next heading as high; None when there is no such heading."""
    want, out, level = squash(title), None, 0
    for line in text.splitlines():
        m = HEADING.match(line)
        if out is not None and m and len(m.group(1)) <= level:
            break
        if out is not None:
            out.append(line)
        elif m and squash(m.group(2)) == want:
            out, level = [], len(m.group(1))
    return None if out is None else out


def squash(heading):
    return re.sub(r"[\s'\u2019]+", " ", heading).strip().lower()


def written(lines):
    """The lines that say something: not blank, not an HTML comment."""
    return [line.strip() for line in lines or () if line.strip() and not line.strip().startswith("<!--")]


def line_value(pattern, text):
    m = pattern.search(text)
    return m.group(1).strip() if m else None


def none_why(pattern, text):
    """The reason on a `<Key>: none, <why>` line, "" when it gives none; None when it isn't one."""
    m = NONE_WHY.match(line_value(pattern, text) or "")
    return m.group(1).strip() if m else None


# ---------------------------------------------------------------- the parts


def by(text):
    who = line_value(BY_LINE, text)
    if not who:
        return Item(BY, MISSING, "no `By:` line naming the session or the agent that used it")
    return Item(BY, PRESENT, who)


def languages(text):
    """(the item, the codes it names)."""
    value = line_value(LANGUAGES_LINE, text)
    codes = [c for c in re.split(r"[\s,;/]+", value or "") if c]
    if not codes:
        return Item(LANGUAGES, MISSING, "no `Languages:` line with the codes tried, such as `en, ar`"), []
    odd = [c for c in codes if not CODE.fullmatch(c)]
    if odd:
        return Item(LANGUAGES, MISSING, f"not a language code: {', '.join(odd)}"), []
    return Item(LANGUAGES, PRESENT, ", ".join(codes)), [c.lower() for c in codes]


def listed(lines):
    """Every image path in the section: Markdown link and image targets, then bare paths."""
    text = "\n".join(lines)
    paths = [t for t in LINKED.findall(text) if re.search(rf"^{IMAGE}$", t, re.I)]
    paths += BARE.findall(LINKED.sub(" ", text))
    return list(dict.fromkeys(p.strip() for p in paths))


def shows(name, code, size):
    """Whether a file name holds `-<code>` and the size word, each standing alone."""
    stem = name.lower().rsplit(".", 1)[0]
    return (re.search(rf"-{re.escape(code)}(?=$|[-_.])", stem) is not None
            and re.search(rf"(?<![a-z]){size}(?![a-z])", stem) is not None)


def screens(text, codes, where):
    """The screenshots, checked against the codes; `where` is the try file's folder."""
    why = none_why(NO_SCREENS, text)
    if why is not None:
        if not why:
            return Item(SCREENS, MISSING, "`Screens: none` needs its reason: `Screens: none, <why>`")
        return Item(SCREENS, PRESENT, f"none: {why}")
    lines = section(text, "Screens")
    if lines is None:
        return Item(SCREENS, MISSING, "no `## Screens` section, and no `Screens: none, <why>` line")
    paths = listed(lines)
    if not paths:
        return Item(SCREENS, MISSING, "`## Screens` lists no image paths")
    broken = [p for p in paths if not (where / p).is_file() or (where / p).stat().st_size == 0]
    lacks = [f"no {size} screenshot for {code}" for code in codes for size in SIZES
             if not any(shows(pathlib.PurePath(p).name, code, size) for p in paths)]
    if not codes:
        lacks.append("no language codes to check them against")
    lacks += [f"{p} is missing or empty" for p in broken]
    if lacks:
        return Item(SCREENS, MISSING, "; ".join(lacks))
    return Item(SCREENS, PRESENT, f"{len(paths)} screenshot{'s' if len(paths) != 1 else ''}, "
                                  f"phone and desktop in {', '.join(codes)}")


def entries(lines):
    """The section's bullets and `Key:` lines, each joined with the lines it wraps onto."""
    out = []
    for line in written(lines):
        starts = re.match(r"[-*]\s", line) or any(p.match(line) for p in (PLAYED_LINE, FINISHED_LINE, STUCK_LINE))
        if starts or not out:
            out.append(line)
        else:
            out[-1] += " " + line
    return out


def blind_try(text):
    lines = section(text, "Blind try")
    if lines is None:
        why = none_why(NO_BLIND, text)
        if why is None:
            return Item(BLIND, MISSING, "no `## Blind try` section, from a fresh first-user agent's report")
        if none_why(NO_SCREENS, text) is None and not re.match(r"no driver\b.*\w", why, re.I):
            return Item(BLIND, MISSING, "`Blind try: none` is only for a product with `Screens: none, <why>`, or "
                                        "`none, no driver: <what is missing>` when nothing here can open the app")
        if not why:
            return Item(BLIND, MISSING, "`Blind try: none` needs its reason: `Blind try: none, <why>`")
        return Item(BLIND, PRESENT, f"none: {why}")

    def values(pattern):
        return [m.group(1).strip() for m in map(pattern.match, entries(lines)) if m]

    lacks = []
    played = PLAYED.fullmatch((values(PLAYED_LINE) or [""])[0])
    if not played or UNFILLED.search(played.group(0)):
        lacks.append("no `Played: <the person>, goal: <the goal>` line filled in")
    finished = YES_NO.match((values(FINISHED_LINE) or [""])[0])
    if not finished:
        lacks.append("no `Finished without help:` line that says yes or no")
    stuck = values(STUCK_LINE)
    places = [s for s in stuck if s and not NOWHERE.fullmatch(s)]
    if not any(stuck):
        lacks.append("no `Stuck:` line; write `Stuck: nowhere` if so")
    elif re.search(r"\bno\b", (values(FINISHED_LINE) or [""])[0], re.I) and not places:
        lacks.append("it did not finish, so a `Stuck:` line must name where")
    lacks += [f"not said to be fixed or reported: {s[:60]}" for s in places
              if not PLACE.fullmatch(s) or UNFILLED.search(s)]
    if lacks:
        return Item(BLIND, MISSING, "; ".join(lacks))
    return Item(BLIND, PRESENT, f"finished without help: {finished.group(1).lower()}, stuck in {len(places)} "
                                f"place{'s' if len(places) != 1 else ''}")


def has_art_director(project):
    """Whether Majles's own art director is here. A project with its own version (detached, or
    never taken in sync) keeps its own review format, which this does not read."""
    try:
        lock = core.load_lock(project)
    except (core.MajlesError, ValueError):
        return False
    return ART_DIRECTOR in lock.get("files", {}) and ART_DIRECTOR not in lock.get("detached", [])


def art_lines(text):
    """The value of every `Art review:` line, each joined with the lines it wraps onto."""
    out, open_ = [], False
    for line in text.splitlines():
        m = ART_LINE.match(line)
        if m:
            out.append(m.group(1).strip())
        elif open_ and line.strip() and not HEADING.match(line) and not KEY_LINE.match(line):
            out[-1] += " " + line.strip()
        else:
            open_ = False
            continue
        open_ = True
    return [value for value in out if value]


def review_lacks(project, path):
    """Why this file is not an approved review of a built screen, or None when it is."""
    page = (project / path).resolve()
    if not page.is_relative_to((project / REVIEWS).resolve()):
        return f"{path} is not in {REVIEWS}/"
    if not page.is_file():
        return f"no {path}"
    review = page.read_text(encoding="utf-8", errors="replace")
    verdicts = [v.strip(" .") for v in VERDICT_LINE.findall(review)]
    if [v.lower() for v in verdicts] != ["approved"]:
        return f"{path} says `{', '.join(verdicts) or 'no verdict'}`, not Approved"
    if (line_value(STAGE_LINE, review) or "").strip(" .").lower() != "built":
        return f"{path} reviews the design, not the built screen"
    beside = line_value(BESIDE_LINE, review) or ""
    if not beside or UNFILLED.search(beside) or re.match(r"(?:none|nothing|n/a)\b", beside, re.I):
        return f"{path} names no example on `Beside:`"
    if re.search(r"\bproposed\b", beside, re.I):
        return f"{path} was judged beside a proposed example: ask the developer for theirs (art-direction/bar.md)"
    return None


def doubts(project, paths):
    """What these approved reviews leave for the developer to answer."""
    out = []
    for path in paths:
        review = (project / path).read_text(encoding="utf-8", errors="replace")
        out += [d.strip() for d in DOUBT_LINE.findall(review) if not re.match(r"(?:none|nothing|n/a)?[\s.]*$", d, re.I)]
    return out


def art_review(project, text):
    values = art_lines(text)
    if not values:
        return Item(ART, MISSING, "no `Art review:` line naming the art director's reviews of these screens")
    lacks, found, approved = [], [], []
    for value in values:
        if NONE_WHY.match(value):
            entry = said(project, NONE_WHY.match(value).group(1))
            if entry:
                found.append(f"the developer's words, {entry}")
            else:
                lacks.append("`Art review: none` needs the developer's words: `Art review: none, d-N`, an entry in "
                             "docs/direction.md")
            continue
        paths = [p.strip(" `<>") for p in value.split(",") if p.strip(" `<>")]
        lacks += [why for why in (review_lacks(project, p) for p in paths) if why]
        found += paths
        approved += paths
    if lacks:
        return Item(ART, MISSING, "; ".join(lacks))
    asks = doubts(project, approved)
    return Item(ART, PRESENT, ", ".join(found) + "".join(f"; ask the developer: {d}" for d in asks))


def complaints(text):
    lines = section(text, "Against the developer's complaints")
    if lines is None:
        return Item(COMPLAINTS, MISSING, "no `## Against the developer's complaints` section")
    judged = [line for line in written(lines) if VERDICT.search(line)]
    if not judged:
        return Item(COMPLAINTS, MISSING, "no line names a complaint from docs/direction.md and says it holds "
                                         "or fails")
    return Item(COMPLAINTS, PRESENT, f"{len(judged)} complaint{'s' if len(judged) != 1 else ''} checked")


def said_under(text, title, what):
    lines = section(text, title)
    if lines is None:
        return Item(what, MISSING, f"no `## {title}` section")
    if not written(lines):
        return Item(what, MISSING, f"`## {title}` is empty" + ("; write `nothing found` if so" if what == TRIP else ""))
    return Item(what, PRESENT, written(lines)[0][:60])


def parts(project, slice_no):
    """Each part of the slice's try file, present or missing. With no file, that one item."""
    page = try_file(project, slice_no)
    shown = donecheck.rel(page, project)
    if not page.is_file():
        return [Item(FILE, MISSING, f"no {shown}; its format is in {FORMAT}")]
    text = page.read_text(encoding="utf-8", errors="replace")
    langs, codes = languages(text)
    art = has_art_director(project) and none_why(NO_SCREENS, text) is None
    return [Item(FILE, PRESENT, shown), by(text), langs, screens(text, codes, page.parent),
            *([art_review(project, text)] if art else []), blind_try(text), complaints(text),
            said_under(text, "How it felt", FELT), said_under(text, "Would trip over", TRIP)]


def summary(project, slice_no):
    """(PRESENT or MISSING, a detail): the whole try file as one item, for done-check."""
    items = parts(project, slice_no)
    shown = donecheck.rel(try_file(project, slice_no), project)
    lacking = [KEYS[i.what] for i in items if i.status != PRESENT]
    if not lacking:
        return PRESENT, shown
    if lacking == ["file"]:
        return MISSING, items[0].detail
    return MISSING, f"{shown} lacks {', '.join(lacking)}; run majles try-check {name(slice_no)}"


def cmd_try_check(project, target):
    slice_no = parse_slice(target)
    items = parts(project, slice_no)
    print(f"Try check: {name(slice_no)}")
    for item in items:
        print(f"  {item.status:<17} {KEYS[item.what]}: {item.what}: {item.detail}")
    missing = sum(i.status != PRESENT for i in items)
    if missing:
        print(f"Not ready: {missing} part{'s' if missing != 1 else ''} missing. Do not tell the developer the "
              f"build is ready to try until each is present (.claude/rules/done.md; the format is in {FORMAT}).")
        return 1
    print("Every part is there. Name the try file when you tell the developer the build is ready.")
    return 0
