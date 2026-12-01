"""The screen checks `majles lint` runs with the ui module on: `lint_ui(project, modules)`.

Where to start: `lint_ui`, then `check_line`. Each check finds one thing
`.claude/rules/ui-defaults.md` names (DECISIONS.md, entries 43 and 44):

- an inert control: a link to "#", an empty click handler, a "coming soon" button or link;
- a colour hard-coded outside the token files, once the project has a token file
  (`is_token_file`);
- left or right in layout, in CSS and in Tailwind classes, with the start or end
  equivalent to use instead; only with the i18n module on, whose rule asks for start and end;
- three of its habits: a side bar on a rounded card (`side_stripes`, which also reads
  {...} blocks), a glow, and letter-spacing pulled tight (`habits`). With the i18n module
  on, any letter-spacing below zero counts, since it breaks Arabic joins.

A line is skipped when it, or the line above, holds `majles-allow` (a comment saying
why), for a drawing that must not mirror (`.claude/rules/i18n.md`). Also skipped, so the
warnings stay real (DECISIONS.md, entry 47): a line that is wholly a comment (`comment_lines`);
files under a top-level `design/` folder, the designer's sketches, which are not screens
(yet a token file there still counts); a colour computed in a template literal,
`rgb(${r} ...)`; and a read of `style.paddingLeft`, which measures a box and lays out nothing.

Invariants, each guarded by a test in test_uilint.py:
- It reads files and changes nothing.
- Without the ui module, it finds nothing; without i18n, nothing about direction.
- Dependencies, build output, tests and design/ sketches are never read.
- Each finding is a warning; `lint --strict` makes it a failure.
"""

import os
import re
import subprocess

RULE = ".claude/rules/ui-defaults.md"
ALLOW = "majles-allow"
STYLE = {".css", ".scss", ".sass", ".less"}
MARKUP = {".html", ".htm", ".vue", ".svelte", ".astro"}  # may hold a <style> block
SCRIPT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
SCANNED = STYLE | MARKUP | SCRIPT
SKIP_DIRS = {"node_modules", "dist", "build", "out", ".next", ".nuxt", ".svelte-kit", ".output",
             ".astro", "coverage", "vendor", ".git", ".claude", "docs", "test", "tests",
             "__tests__", "e2e", "playwright-report"}
TEST_FILE = re.compile(r"(^test_|[._-](test|spec)\.)")
# The designer's top-level folder holds sketches, not screens. It is not in SKIP_DIRS, which
# would also hide a token file there and so turn the colour check off.
SKETCHES = "design"
MAX_BYTES = 500_000  # a larger file is generated or minified, not written by hand

INERT = (
    (re.compile(r"""\bhref\s*=\s*\{?\s*(["'])(#|javascript:\s*void\(0\);?)?\1"""),
     "a link that goes nowhere"),
    (re.compile(r"""(?:\bon[cC]lick|@click|\bon:click)\s*=\s*(?:(["'])\s*\1|\{\s*(?:\(\s*\)\s*=>\s*"""
                r"""(?:\{\s*\}|null|undefined)|function\s*\(\s*\)\s*\{\s*\}|null|undefined)?\s*\})"""),
     "a click handler that does nothing"),
    (re.compile(r"<(?:button|link|a)(?=[\s>])[^\n]*coming soon", re.I), 'a "coming soon" control'),
)
COLOUR = re.compile(r"(?<![\w&/#])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![\w-])"
                    r"|\b(?:rgba?|hsla?)\(\s*(?!var\(|\$\{)")  # ${...}: computed at run time
LOGICAL = {"left": "inline-start", "right": "inline-end"}
DIRECTION = (  # (pattern, the file kinds it applies to, the replacement for what it matched)
    (re.compile(r"(?<![\w-])(margin|padding|border)-(left|right)\b"), SCANNED,
     lambda m: f"{m[1]}-{LOGICAL[m[2]]}"),
    # camelCase: a key or an assignment lays out; a read such as style.paddingLeft measures
    (re.compile(r"\b(margin|padding|border)(Left|Right)\b(?=[\"']?\s*(?::|[-+]?=(?!=)))"), SCRIPT | MARKUP,
     lambda m: m[1] + {"Left": "InlineStart", "Right": "InlineEnd"}[m[2]]),
    (re.compile(r"(?<![\w-])(text-align|float)\s*:\s*(left|right)\b"), SCANNED,
     lambda m: f"{m[1]}: {'start' if m[2] == 'left' else 'end'}"
     if m[1] == "text-align" else f"float: {LOGICAL[m[2]]}"),
    (re.compile(r"(?<![\w.-])(left|right)\s*:(?!:)"), STYLE | {".html", ".htm"},  # elsewhere, often a JS key
     lambda m: f"inset-{LOGICAL[m[1]]}:"),
    (re.compile(r"(?<![\w-])-?(ml|mr|pl|pr|left|right)-(\d+(?:\.\d+)?|px|auto|full|\d+/\d+|\[[^\]\s]+\])"
                r"(?![\w/-])"), MARKUP | SCRIPT | STYLE,
     lambda m: {"ml": "ms", "mr": "me", "pl": "ps", "pr": "pe", "left": "start", "right": "end"}[m[1]]
     + "-" + m[2]),
    (re.compile(r"(?<![\w-])text-(left|right)(?![\w-])"), MARKUP | SCRIPT | STYLE,
     lambda m: "text-start" if m[1] == "left" else "text-end"),
)

# A side bar on a rounded card: a border of 3px or more on one side, and a corner radius,
# on one line or in one {...} block.
SIDE_CSS = re.compile(r"border-?(?:left|right|inline-?start|inline-?end)(?:-?width)?\s*:\s*[\"']?"
                      r"(\d+(?:\.\d+)?)px", re.I)
SIDE_TW = re.compile(r"(?<![\w-])border-[lrse]-(?:(\d+)|\[(\d+(?:\.\d+)?)px\])(?![\w-])")
RADIUS = re.compile(r"border-?radius\s*:(?!\s*[\"']?0(?:px)?(?:[\s;,\"'}]|$))|(?<![\w-])rounded(?!-none)"
                    r"(?:-[\w\[\].]+)?(?![\w-])", re.I)
BLOCK = re.compile(r"\{[^{}]*\}")
STRIPE = "a coloured bar down one side of a rounded card"

# A glow: a shadow with no offset, a blur of 8px or more and a colour that is not black or grey;
# a coloured Tailwind shadow; or a radial gradient fading to transparent.
SHADOW = re.compile(r"box-?shadow\s*:\s*([^;}\n]+)", re.I)
GLOW_LAYER = re.compile(r"^0(?:px)?\s+0(?:px)?\s+(\d*\.?\d+)(px|rem|em)\s+(.+)$")
NEUTRAL = re.compile(r"^(?:#0{3,8}|black|transparent|currentcolor|rgba?\(\s*0[\s,]+0[\s,]+0\b"
                     r"|hsla?\(\s*0(?:deg)?[\s,]+0%[\s,]+\d+%|var\((?![^)]*(?:glow|accent|brand|primary)))", re.I)
HUES = ("red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia"
        "|pink|rose")
GLOW_TW = re.compile(rf"(?<![\w-])(?:shadow-(?:{HUES})-\d{{2,3}}(?:/\d+)?|(?:drop-)?shadow-\[0_0_[^\]]+\])"
                     r"(?![\w-])")
HALO = re.compile(r"radial-gradient\([^;]*?(?:transparent|,\s*#[0-9a-fA-F]{6}00\b|0\)\s*\d*%?\s*\))")

# Letter-spacing below zero: tight in Latin past -0.04em (or -1px); any at all breaks joined
# scripts such as Arabic, so with the i18n module on, any is too much.
SPACING = re.compile(r"letter-?spacing\s*:\s*[\"']?(-\s*\d*\.?\d+)\s*(em|rem|px)?", re.I)
TRACKING = re.compile(r"(?<![\w-])tracking-(tighter|tight|\[(-\d*\.?\d+)(em|rem|px)\])(?![\w-])")


def lint_ui(project, modules):
    """Warnings, one string each, for the screens of a project with the ui module on."""
    if "ui" not in modules:
        return []
    every = source_files(project)
    tokens = any(is_token_file(f) and not skipped(f, any_kind=True) for f in every)
    out = []
    files = [f for f in every if not skipped(f) and f.split("/")[0] != SKETCHES]
    direction = "i18n" in modules
    for rel in files:
        path = project / rel
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        colours = tokens and not is_token_file(rel)
        comments = comment_lines(lines, ext(rel))
        stripes = side_stripes(["" if n in comments else line for n, line in enumerate(lines, 1)])
        for n, line in enumerate(lines, 1):
            if n in comments or ALLOW in line or (n > 1 and ALLOW in lines[n - 2]):
                continue
            found = check_line(line, ext(rel), colours, direction)
            if n in stripes:
                found.insert(0, f"{STRIPE}: drop it unless the screen's contract asks for it ({RULE})")
            out += [f"{rel}:{n}: {m}" for m in found]
    return out


def comment_lines(lines, kind):
    """The line numbers that hold only comments: a line starting with // (not in plain CSS,
    where it is no comment), and the lines of a /* */ or <!-- --> block that starts a line.
    A block opened after code, as in `"src/**/*.css"`, is not followed, so a glob or a
    trailing comment never hides the lines below it; `* {` in CSS is a selector, not a comment."""
    found, closing = set(), None
    for n, line in enumerate(lines, 1):
        rest, code = line.strip(), False
        while rest and not code:
            if closing:
                end = rest.find(closing)
                rest, closing = ("", closing) if end < 0 else (rest[end + len(closing):].lstrip(), None)
            elif rest.startswith("/*"):
                rest, closing = rest[2:], "*/"
            elif rest.startswith("<!--") and kind in MARKUP:
                rest, closing = rest[4:], "-->"
            elif rest.startswith("//") and kind != ".css":
                rest = ""
            else:
                code = True
        if line.strip() and not code:
            found.add(n)
    return found


def side_stripes(lines):
    """The line numbers where a side bar of 3px or more sits on a rounded element: in one
    line's classes or style, or in one {...} block of CSS or a style object."""
    def wide(match):
        return float(next(g for g in match.groups() if g)) >= 3

    def bar(text):
        return next((m for m in [*SIDE_CSS.finditer(text), *SIDE_TW.finditer(text)] if wide(m)), None)

    found = {n for n, line in enumerate(lines, 1) if bar(line) and RADIUS.search(line)}
    text = "\n".join(lines)
    for block in BLOCK.finditer(text):
        m = bar(block.group(0))
        if m and RADIUS.search(block.group(0)):
            found.add(text.count("\n", 0, block.start() + m.start()) + 1)
    return found


def habits(line, direction):
    """Glows and tight letter-spacing on one line, as messages."""
    out = []
    for m in SHADOW.finditer(line):
        for layer in (part.strip().strip("\"'` ").strip() for part in re.split(r",(?![^(]*\))", m[1])):
            g = GLOW_LAYER.match(layer)
            if g and "inset" not in layer and float(g[1]) * (1 if g[2] == "px" else 16) >= 8 \
                    and not NEUTRAL.match(g[3].strip()):
                out.append(f"box-shadow: {layer} is a glow")
    out += [f"{m.group(0)} is a glow" for m in GLOW_TW.finditer(line)]
    if HALO.search(line):
        out.append("a radial gradient fading to transparent is a glow")
    out = [f"{o}: drop it unless the screen's contract asks for it ({RULE})" for o in out]
    for m in SPACING.finditer(line):
        out += tight(m.group(0).strip(), float(m[1].replace(" ", "")), (m[2] or "px").lower(), direction)
    for m in TRACKING.finditer(line):
        value, unit = {"tighter": (-0.05, "em"), "tight": (-0.025, "em")}.get(m[1], (None, None))
        if value is None:
            value, unit = float(m[2]), m[3]
        out += tight(m.group(0), value, unit, direction)
    return out


def tight(what, value, unit, direction):
    """A message when letter-spacing is too tight: any below zero with the i18n module on."""
    if value >= 0:
        return []
    if direction:
        return [f"{what} is negative letter-spacing, which breaks the joins of Arabic and other "
                f"joined scripts: use 0 ({RULE})"]
    if (unit == "px" and value <= -1) or (unit != "px" and value <= -0.04):
        return [f"{what} pulls the letters too tight: keep letter-spacing near zero ({RULE})"]
    return []


def check_line(line, kind, colours, direction=True):
    """What one line breaks, as messages. `kind` is the file's extension; `colours` says
    whether a hard-coded colour counts here (the project has tokens, and this is no token file);
    `direction` whether left and right do (the i18n module is on)."""
    out = [f"{what}: build it or leave it out ({RULE})" for pattern, what in INERT if pattern.search(line)]
    out += habits(line, direction)
    if colours:
        out += [f"{m.group(0).strip()}{'...)' if m.group(0).endswith('(') else ''} is a hard-coded colour: "
                "use a design token (design/README.md)" for m in COLOUR.finditer(line)]
    for pattern, kinds, logical in DIRECTION if direction else ():
        if kind in kinds:
            out += [f"{m.group(0).strip()} is physical: use {logical(m)}, which follows the "
                    f"language's direction (.claude/rules/i18n.md)" for m in pattern.finditer(line)]
    return out


def source_files(project):
    """Paths relative to the project: the files git tracks or would track, else every file."""
    try:
        r = subprocess.run(["git", "-C", str(project), "ls-files", "-z", "--cached", "--others",
                            "--exclude-standard"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            return sorted(set(p for p in r.stdout.split("\0") if p and (project / p).is_file()))
    except (OSError, subprocess.SubprocessError):
        pass
    found = []
    for root, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        found += [os.path.relpath(os.path.join(root, n), project).replace(os.sep, "/") for n in names]
    return sorted(found)


def ext(rel):
    return os.path.splitext(rel)[1].lower()


def skipped(rel, any_kind=False):
    parts = rel.split("/")
    return ((not any_kind and ext(rel) not in SCANNED) or any(p in SKIP_DIRS for p in parts[:-1])
            or bool(TEST_FILE.search(parts[-1])) or ".min." in parts[-1])


def is_token_file(rel):
    """A token file is named tokens or design-tokens (`design/tokens.css`, `tokens.json`), or
    sits in a folder named tokens. A name such as authToken.ts is not one."""
    *folders, name = rel.lower().split("/")
    return "tokens" in folders or name.split(".")[0] in ("tokens", "design-tokens", "design_tokens")
