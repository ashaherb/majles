"""The screen checks `majles lint` runs with the ui module on: `lint_ui(project, modules)`.

Where to start: `lint_ui`, then `check_line`. Each check finds one thing
`.claude/rules/ui-defaults.md` calls a defect (DECISIONS.md, entry 43):

- an inert control: a link to "#", an empty click handler, a "coming soon" button or link;
- a colour hard-coded outside the token files, once the project has a token file
  (`is_token_file`);
- left or right in layout, in CSS and in Tailwind classes, with the start or end
  equivalent to use instead; only with the i18n module on, whose rule asks for start and end.

A line is skipped when it, or the line above, holds `majles-allow` (a comment saying
why), for a drawing that must not mirror (`.claude/rules/i18n.md`).

Invariants, each guarded by a test in test_uilint.py:
- It reads files and changes nothing.
- Without the ui module, it finds nothing; without i18n, nothing about direction.
- Dependencies, build output and tests are never read.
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
                    r"|\b(?:rgba?|hsla?)\(\s*(?!var\()")
LOGICAL = {"left": "inline-start", "right": "inline-end"}
DIRECTION = (  # (pattern, the file kinds it applies to, the replacement for what it matched)
    (re.compile(r"(?<![\w-])(margin|padding|border)-(left|right)\b"), SCANNED,
     lambda m: f"{m[1]}-{LOGICAL[m[2]]}"),
    (re.compile(r"\b(margin|padding|border)(Left|Right)\b"), SCRIPT | MARKUP,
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


def lint_ui(project, modules):
    """Warnings, one string each, for the screens of a project with the ui module on."""
    if "ui" not in modules:
        return []
    every = source_files(project)
    tokens = any(is_token_file(f) and not skipped(f, any_kind=True) for f in every)
    out = []
    files = [f for f in every if not skipped(f)]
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
        for n, line in enumerate(lines, 1):
            if ALLOW in line or (n > 1 and ALLOW in lines[n - 2]):
                continue
            out += [f"{rel}:{n}: {m}" for m in check_line(line, ext(rel), colours, direction)]
    return out


def check_line(line, kind, colours, direction=True):
    """What one line breaks, as messages. `kind` is the file's extension; `colours` says
    whether a hard-coded colour counts here (the project has tokens, and this is no token file);
    `direction` whether left and right do (the i18n module is on)."""
    out = [f"{what}: build it or leave it out ({RULE})" for pattern, what in INERT if pattern.search(line)]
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
