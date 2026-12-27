"""`majles lint`, `majles assumptions` and `majles placeholders`: check a project against
the rules a script can check, so they do not rest on prose alone.

Where to start: `cmd_lint`, which prints what `lint` finds, then the warnings `trace`,
`lint_writing`, `lint_ui` and `evidence` give, and exits 1 only on a finding. `lint` reads, in order:
open research requests and their decisions (`lint_request`, `.claude/rules/research.md`),
the ADRs, the standing text's size (`lint_standing`, `.claude/rules/tokens.md`), the guard
on main (`lint_main_guard`, in `core`), where each limit came from (`trace`,
`.claude/rules/assumptions.md`), the eval results' bars (`evidence.lint_bars`), and
placeholders left after setup. `--strict` turns the
warnings into findings. `lint_notice` and `assumptions_notice` are the lines the
session-start hook adds; `cli.py` calls them. This module imports `core`, `uilint` and
`evidence`, never `cli`. It reads the project and changes nothing.

Invariants, each guarded by a test in test_cli.py:
- A new project is clean (`Lint`, `Assumptions`).
- A limit with no source, a document off writing.md and a screen line off ui-defaults.md
  are warnings, and findings only under `--strict` (`Assumptions`, `Writing`).
- A cited A-N that is missing from the register or lifted fails, even during setup
  (`Assumptions`).
- A document first committed before writing.md reached the project is info only (`Writing`).
- A placeholder is a finding only once setup is done (`Placeholders`).
- A lint that breaks never hides the update notice, and `check` still exits 0 (`CheckLint`).
"""

import collections
import datetime
import re
import subprocess

from . import evidence, uilint
from .core import SELF, SETUP_GUIDE, MajlesError, has_lock, inside, lint_main_guard, load_lock

# ---------------------------------------------------------------- research


DEPTHS = ("Shallow", "Medium", "Deep")
MAX_OPEN = 4
MAX_QUESTIONS = 4
MAX_ADRS_PER_SLICE = 5
MAX_CLAUDE_BYTES = 16_000
MAX_RULE_BYTES = 5_000
NEEDED_BY_SINCE = "2026-10-23"  # ADRs dated before slices existed are not asked for `Needed by:`
QUESTION = re.compile(r"^###\s+(Q\d+)\b(.*)$")
DEPTH_WORD = re.compile(r"\b(Shallow|Medium|Deep)\b", re.I)


def read_lines(path):
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def field(lines, key):
    """The value of a `Key: value` line, allowing **bold** around the key; None if absent."""
    pattern = re.compile(rf"^\**{re.escape(key)}\**:\**\s*(.*)$", re.I)
    for line in lines:
        m = pattern.match(line.strip())
        if m:
            return m.group(1).strip()
    return None


def lint_request(lines):
    """What an open request.md breaks in the research rules."""
    out = []
    first = next((i for i, l in enumerate(lines) if l.startswith("## ")), len(lines))
    header = lines[:first]
    depth = field(header, "Depth")
    named = {d.capitalize() for d in DEPTH_WORD.findall(depth or "")}
    if depth is None:
        out.append("no `Depth:` line in the header")
    elif len(named) != 1:
        out.append(f"`Depth: {depth}` must name exactly one of Shallow, Medium, Deep")
    if not field(header, "Blocks"):
        out.append("no `Blocks:` line in the header: name the next step that waits for this")

    questions, current = [], None
    for line in lines[first:]:
        m = QUESTION.match(line)
        if m:
            current = {"id": m.group(1), "depths": DEPTH_WORD.findall(m.group(2)), "body": []}
            questions.append(current)
        elif line.startswith("#"):
            current = None
        elif current is not None:
            current["body"].append(line)
    if not questions:
        out.append("no questions: write each as `### Q1. <the question>`")
    if len(questions) > MAX_QUESTIONS:
        out.append(f"{len(questions)} questions; at most {MAX_QUESTIONS} per request")
    for q in questions:
        named |= {d.capitalize() for d in q["depths"]}
        if not field(q["body"], "Changes"):
            out.append(f"{q['id']} has no `Changes:` line: the decision it feeds, and the answer that flips it")
    if len(named) > 1:
        out.append(f"mixed depths ({', '.join(d for d in DEPTHS if d in named)}): "
                   "split into one request per depth")
    return out


def lint(project, strict=False):
    """Findings, one string each, for the rules a script can check. With strict, a limit
    or marker that names no source is a finding too, not only a warning.

    A research task is open while it has request.md and no findings.md. Only open
    requests are held to the request format: completed tasks are checked only for
    their decision.md, so research done before these rules is not flagged."""
    out = []
    research = project / "docs" / "research"
    open_requests = []
    for task in sorted(p for p in research.glob("*") if p.is_dir()):
        rel = task.relative_to(project).as_posix()
        if (task / "findings.md").exists():
            if not (task / "decision.md").exists():
                out.append(f"{rel}/: has findings.md but no decision.md")
            continue
        if (task / "request.md").exists():
            open_requests.append(rel)
            out += [f"{rel}/request.md: {m}" for m in lint_request(read_lines(task / "request.md"))]
    if len(open_requests) > MAX_OPEN:
        out.append(f"docs/research/: {len(open_requests)} open requests; at most {MAX_OPEN} "
                   "without the developer's yes")

    accepted = False
    per_slice = collections.Counter()
    for adr in sorted((project / "docs" / "adr").glob("[0-9][0-9][0-9][0-9]-*.md")):
        rel, lines = adr.relative_to(project).as_posix(), read_lines(adr)
        status = field(lines, "Status")
        if status is None:
            out.append(f"{rel}: no `Status:` line")
        elif status.lower().startswith("accepted"):
            accepted = True
            if (field(lines, "Date") or "") >= NEEDED_BY_SINCE and field(lines, "Needed by") is None:
                out.append(f"{rel}: accepted with no `Needed by: slice N` line")
        if field(lines, "Research") is None:
            out.append(f"{rel}: no `Research:` line")

        needed = (field(lines, "Needed by") or "").lower()
        if status and status.lower().startswith("accepted") and needed.startswith("slice"):
            per_slice[needed.split()[1].rstrip(".,;") if len(needed.split()) > 1 else "?"] += 1
    for n, count in sorted(per_slice.items()):
        if count > MAX_ADRS_PER_SLICE:
            out.append(f"docs/adr/: {count} accepted ADRs needed by slice {n}; expect a handful. "
                       "What a user gets belongs in a spec, not an ADR (.claude/rules/decisions.md)")

    claude = project / "CLAUDE.md"
    if accepted and claude.exists() and any(l.strip() == "## Phase 0 brief" for l in read_lines(claude)):
        out.append("CLAUDE.md: still has the Phase 0 brief, but docs/adr/ holds an accepted ADR. "
                   "The status may be stale.")
    out += lint_standing(project)
    out += lint_main_guard(project)
    found, uncited = trace(project)
    unproven, no_bars, _ = evidence.lint_bars(project)
    out += found + unproven
    out += uncited + lint_waiting(project) + lint_writing(project)[0] + lint_ui(project) + no_bars if strict else []
    # Before setup, placeholders are expected; after it (no setup block in CLAUDE.md), one left is a slip.
    if setup_done(project):
        out += [f"{f}: placeholder left after setup" for f in placeholders(project)]
    return out


def lint_ui(project):
    """Warnings for the screens and their tests, with the ui module on (majles/uilint.py,
    majles/evidence.py); findings under --strict."""
    try:
        modules = load_lock(project).get("modules", [])
    except (MajlesError, ValueError, OSError):
        return []
    return uilint.lint_ui(project, modules) + evidence.lint_markup(project, modules)


def lint_standing(project):
    """CLAUDE.md and the rules go with every call of every agent (.claude/rules/tokens.md)."""
    out = []
    claude = project / "CLAUDE.md"
    if claude.exists() and claude.stat().st_size > MAX_CLAUDE_BYTES:
        out.append(f"CLAUDE.md: {claude.stat().st_size // 1000} KB; keep it under {MAX_CLAUDE_BYTES // 1000} KB. "
                   "Move later slices, history and detail to docs/ (.claude/rules/tokens.md)")
    for rule in sorted((project / ".claude" / "rules").glob("*.md")):
        if rule.stat().st_size > MAX_RULE_BYTES:
            out.append(f".claude/rules/{rule.name}: {rule.stat().st_size // 1000} KB; a rule over "
                       f"{MAX_RULE_BYTES // 1000} KB belongs in docs/ (.claude/rules/tokens.md)")
    return out


# ---------------------------------------------------------------- writing
#
# .claude/rules/writing.md: each document opens with a TLDR block and stays within a word
# budget (DECISIONS.md, entry 32). Off until a project has the rule, so an old project
# linted by a newer majles sees nothing; a document first committed before the rule was
# is grandfathered, reported once as info.

WRITING_RULE = ".claude/rules/writing.md"
BLOCK_LINES = 15
BLOCK_LABELS = (re.compile(r"\*\*TLDR[.:]?\*\*"), re.compile(r"\*\*Your call[.:]?\*\*"),
                re.compile(r"\*\*Next[.:]?\*\*"))
FINDINGS_WORDS = {"Shallow": 500, "Medium": 900, "Deep": 1500}
WORD = re.compile(r"\S*[^\W_]\S*")  # a token with a letter or digit in it, so `|---|` is no word


def written_documents(project):
    """(path, what it is, word budget) for each document writing.md budgets. READMEs and
    the research backlog are formats and lists, not documents, so they are left out."""
    docs = project / "docs"

    def every(folder, pattern="*.md"):
        return [p for p in sorted((docs / folder).glob(pattern)) if p.name != "README.md"]

    out = [(p, "an ADR", 350) for p in every("adr")]
    out += [(p, "a spec", 600) for p in every("specs")]
    for task in sorted(p for p in (docs / "research").glob("*") if p.is_dir()):
        request = task / "request.md"
        depth = field(read_lines(request), "Depth") if request.is_file() else None
        depth = (DEPTH_WORD.findall(depth or "") or ["Deep"])[0].capitalize()
        out += [(task / "request.md", "a research request", 250),
                (task / "findings.md", f"{depth} findings", FINDINGS_WORDS[depth]),
                (task / "decision.md", "a research decision", 200)]
    out += [(p, "a review", 400) for p in every("reviews") + every("security", "[0-9]*.md")]
    out += [(p, "an engineering spec", 600) for p in every("engineering")]
    return [d for d in out if d[0].is_file()]


def first_added(project, paths):
    """{path: the time of the commit that first added it}, from one `git log`. {} without git."""
    try:
        r = subprocess.run(["git", "-C", str(project), "-c", "core.quotePath=false", "log",
                            "--no-renames", "--diff-filter=A",
                            "--format=%x00%ct", "--name-only", "--", *paths],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return {}
    added = {}
    for chunk in r.stdout.split("\x00")[1:]:  # newest first, so the oldest add is kept last
        when, *names = chunk.strip().splitlines()
        added.update((n, int(when)) for n in names if n)
    return added


def words_after_block(lines):
    """Words after the TLDR block (or in the whole file without one), outside code fences."""
    end = 0
    for i, line in enumerate(lines[:BLOCK_LINES]):
        if BLOCK_LABELS[2].search(line):
            end = i + 1
            while end < len(lines) and lines[end].strip() and not lines[end].startswith("#"):
                end += 1  # the rest of the Next line's paragraph
            break
    return sum(len(WORD.findall(text)) for _, text in unfenced(lines[end:]))


def lint_writing(project):
    """(warnings, info): what breaks writing.md. A warning is a finding under `lint --strict`."""
    if not (project / WRITING_RULE).is_file():
        return [], []
    docs = written_documents(project)
    added = first_added(project, ["docs", WRITING_RULE])
    since = added.get(WRITING_RULE, float("inf"))  # not committed yet: everything committed is older
    warnings, old = [], 0
    for path, kind, budget in docs:
        rel, lines = path.relative_to(project).as_posix(), read_lines(path)
        found = []
        if not all(any(label.search(l) for l in lines[:BLOCK_LINES]) for label in BLOCK_LABELS):
            found.append(f"{rel}: no TLDR block in its first {BLOCK_LINES} lines "
                         "(**TLDR.**, **Your call:**, **Next:**; .claude/rules/writing.md)")
        n = words_after_block(lines)
        if n > budget:
            found.append(f"{rel}: {n} words after the TLDR block, over the {budget} for {kind}. "
                         "Cut it, or split it in two (.claude/rules/writing.md)")
        if found and added.get(rel, since) < since:
            old += 1
        else:
            warnings += found
    info = [f"{old} document{'s' if old != 1 else ''} written before {WRITING_RULE} reached this "
            "project miss its TLDR block or word budget; they are not held to it"] if old else []
    return warnings, info


# ---------------------------------------------------------------- assumptions
#
# docs/assumptions.md registers each limit the team put on the user without asking
# (.claude/rules/assumptions.md). lint resolves every cited A-N, and holds the rules a project
# writes and its ADRs to a source: the developer's words (d-N), an assumption (A-N) or the
# team's call.
# check names the ones still open, and `majles assumptions` lists, settles and tidies them
# (DECISIONS.md, entries 15 and 59).

REGISTER = "docs/assumptions.md"
SETTLED = "docs/assumptions-settled.md"  # entries nobody waits on, moved here by --tidy
SETTLED_HEAD = """# Settled assumptions

Moved here by `majles assumptions --tidy`, oldest first: confirmed or lifted by the
developer, or found to be the team's call. Their ids still resolve, and are never used
again. The open ones are in `docs/assumptions.md`.
"""
ENTRY = re.compile(r"^##\s+A-(\d+)\.?\s+(.*)$")
SECTION = re.compile(r"^##?\s+\S")  # what ends an entry; a ### inside one belongs to it
TRIES = "docs/status/tries"
OURS = re.compile(r"(?:team's call, \d{4}-\d{2}-\d{2}: \S|(d-\d+), tried in ([\w-]+), \d{4}-\d{2}-\d{2})", re.I)
A_ID = re.compile(r"\bA-\d+\b")
D_ID = re.compile(r"\bd-\d+\b")
DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
STATUSES = ("assumed", "confirmed", "lifted", "ours")  # ours: the team's call, not the developer's to answer
MAX_WAITING = 10  # more than the developer can answer, and the ones that matter get lost
ENTRY_FIELDS = ("Status", "Assumed by", "Why", "Costs the user", "Enforced in", "To lift")
# A limit forbids, requires, caps or allows one way only. Four words find most of them; the
# heuristic is kept this simple on purpose, and a false alarm is fixed by citing a source.
LIMIT = re.compile(r"\b(never|must|only|at most)\b", re.I)
TEAMS_CALL = re.compile(r"\(team's call\b", re.I)
MARKER = re.compile(r"ASSUMPTION\((A-\d+\b)?")
NOTICE_NAMES = 5  # the session notice names this many open assumptions, then counts the rest


def unfenced(lines):
    """(line number, line) for every line, with the inside of fenced code blanked out."""
    fence = False
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            fence = not fence
            yield n, ""
        else:
            yield n, "" if fence else line


def register(project):
    """The entries of docs/assumptions.md, then the settled ones, oldest first: dicts with the
    id, the limit, the file and line the entry starts on, its status and its `Key: value`
    lines. [] with no register."""
    entries = []
    for rel in (REGISTER, SETTLED):
        path, current = project / rel, None
        for n, line in unfenced(read_lines(path)) if path.is_file() else ():
            m = ENTRY.match(line)
            if m:
                current = {"id": f"A-{m.group(1)}", "limit": m.group(2).strip(), "file": rel, "line": n,
                           "lines": []}
                entries.append(current)
            elif SECTION.match(line):
                current = None
            elif current is not None:
                current["lines"].append(line)
    for e in entries:
        e["status"] = (field(e["lines"], "Status") or "").lower()
    return entries


def assumed_on(entry):
    m = DAY.search(field(entry["lines"], "Assumed by") or "")
    try:
        return datetime.date.fromisoformat(m.group(0)) if m else None
    except ValueError:
        return None


def age(entry, today):
    since = assumed_on(entry)
    if since is None:
        return "age unknown"
    days = (today - since).days
    return f"{days} day{'s' if days != 1 else ''}"


def let_stand_lacks(project, number, slice_name, words):
    """Why this does not show that the developer saw the assumption in a try and let it
    stand, or None: the try file names it under `## We assumed`, and docs/direction.md holds
    what they said after the try."""
    path, named, inside_it = project / TRIES / f"{slice_name}.md", set(), False
    for _, line in unfenced(read_lines(path)) if path.is_file() else ():
        if SECTION.match(line):
            inside_it = line.lstrip("# ").strip().lower() == "we assumed"
        elif inside_it:
            named.update(A_ID.findall(line))
    if number not in named:
        return f"{TRIES}/{slice_name}.md does not name {number} under `## We assumed`"
    direction = project / "docs" / "direction.md"
    if not direction.is_file() or not any(re.match(rf"##\s+{re.escape(words)}\b", line)
                                          for _, line in unfenced(read_lines(direction))):
        return f"docs/direction.md has no {words}"
    return None


def lint_register(project, entries):
    """What each entry of the register is missing."""
    out, seen = [], set()
    for e in entries:
        where = f"{e['file']}:{e['line']}: {e['id']}"
        if e["id"] in seen:
            out.append(f"{where} is used twice; give the later entry the next free number")
        seen.add(e["id"])
        out += [f"{where} has no `{key}:` line" for key in ENTRY_FIELDS if field(e["lines"], key) is None]
        if e["status"] and e["status"] not in STATUSES:
            out.append(f"{where}: `Status: {e['status']}` must be one of {', '.join(STATUSES)}")
        if field(e["lines"], "Assumed by") is not None and assumed_on(e) is None:
            out.append(f"{where}: `Assumed by:` needs the date, as YYYY-MM-DD")
        if e["status"] in ("confirmed", "lifted") and not D_ID.search(field(e["lines"], "Decided") or ""):
            out.append(f"{where} is {e['status']} with no `Decided: d-N` citing the developer's words")
        if e["status"] == "ours":
            m = OURS.match(field(e["lines"], "Decided") or "")
            if not m:
                out.append(f"{where} is ours with no `Decided: team's call, YYYY-MM-DD: why` or "
                           "`Decided: d-N, tried in slice-N, YYYY-MM-DD`")
            elif m.group(1):
                lacks = let_stand_lacks(project, e["id"], m.group(2), m.group(1).lower())
                out += [f"{where} says the developer let it stand in a try, but {lacks}"] if lacks else []
    return out


def limit_files(project):
    """(the rules the project wrote, not Majles's shared ones, which it can detach, and the
    ADRs; the specs): where a limit is set in words."""
    shared = set(load_lock(project).get("files", {})) if has_lock(project) else set()
    rules = [p for p in sorted((project / ".claude" / "rules").glob("*.md"))
             if p.relative_to(project).as_posix() not in shared]
    adrs = sorted((project / "docs" / "adr").glob("[0-9][0-9][0-9][0-9]-*.md"))
    specs = [p for p in sorted((project / "docs" / "specs").glob("*.md")) if p.name != "README.md"]
    return rules + adrs, specs


def units(lines):
    """(line number, text) for each paragraph, list item and table row outside code. A
    heading or a `**Why:**` paragraph explains a limit rather than sets one, so is left out."""
    found, start, buf = [], 0, []
    for n, line in [*unfenced(lines), (0, "")]:
        s = line.strip()
        if not s or s.startswith(("#", "|")) or re.match(r"([-*+]|\d+\.)\s", s):
            if buf and not buf[0].startswith("**Why:**"):
                found.append((start, " ".join(buf)))
            buf = []
            if not s or s.startswith("#"):
                continue
        if not buf:
            start = n
        buf.append(s)
    return found


def markers(project):
    """(path, line number, line) for each `ASSUMPTION(` in files git tracks or would track.
    Markdown and .claude/ only describe the marker, so they are left out."""
    if not (project / ".git").exists():
        return []
    try:
        r = subprocess.run(["git", "-C", str(project), "grep", "-n", "-I", "-F", "--untracked",
                            "ASSUMPTION(", "--", ".", ":(exclude)*.md", ":(exclude).claude"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    found = []
    for line in r.stdout.splitlines():
        path, n, text = line.split(":", 2)
        found.append((path, int(n), text))
    return found


def lifted_note(lines):
    """The text of an ADR's `## Lifted` sections. An accepted ADR is never edited, so a limit
    it holds is lifted by a note added at its end."""
    kept, inside = [], False
    for _, line in unfenced(lines):
        if re.match(r"##?\s", line):
            inside = re.match(r"##\s+Lifted\b", line) is not None
        elif inside:
            kept.append(line)
    return "\n".join(kept)


def trace(project):
    """(findings, warnings): where the project's limits came from.

    A cited A-N that is not in the register, or was lifted, is a finding, except in an ADR
    whose `## Lifted` note names it or the developer's words that lifted it. In a rule the
    project wrote, which reads as the developer's, and in an ADR, which can rule out a whole
    kind of tool, a limit word in a paragraph that names no d-N, A-N or team's call is a
    warning; so is a marker with no A-N. They are findings under `lint --strict`. A spec is
    full of small rules that are the team's, so there only the ids are checked. Limits are not traced while SETUP.md is still there,
    since setup is still writing the project's own files."""
    entries = register(project)
    found = lint_register(project, entries)
    status = {e["id"]: e["status"] for e in entries}
    decided = {e["id"]: set(D_ID.findall(field(e["lines"], "Decided") or "")) for e in entries}
    warnings = []

    def cited(where, ids, adr=False, note=""):
        for i in ids:
            if i not in status:
                found.append(f"{where}: cites {i}, which is not in {REGISTER}")
            elif status[i] == "lifted" and adr:
                if i not in A_ID.findall(note) and not decided[i] & set(D_ID.findall(note)):
                    found.append(f"{where}: cites {i}, which was lifted; add a `## Lifted` note at the end "
                                 "that cites the developer's words (docs/adr/README.md)")
            elif status[i] == "lifted":
                found.append(f"{where}: cites {i}, which was lifted; remove the limit here")

    held, specs = limit_files(project)
    for path in held + specs:
        rel, lines = path.relative_to(project).as_posix(), read_lines(path)
        adr = rel.startswith("docs/adr/")
        note = lifted_note(lines) if adr else ""
        for n, line in unfenced(lines):
            cited(f"{rel}:{n}", A_ID.findall(line), adr, note)
        if path in specs or (project / SETUP_GUIDE).exists():
            continue
        for n, text in units(lines):
            word = LIMIT.search(text)
            if word and not any(source.search(text) for source in (A_ID, D_ID, TEAMS_CALL)):
                warnings.append(f"{rel}:{n}: \"{word.group(0)}\" names no d-N, A-N or (team's call): {text[:70]}")
    for rel, n, text in markers(project):
        for m in MARKER.finditer(text):
            if m.group(1):
                cited(f"{rel}:{n}", [m.group(1)])
            else:
                warnings.append(f"{rel}:{n}: ASSUMPTION( with no id: write ASSUMPTION(A-N: why)")
    return found, warnings


def lint_waiting(project):
    """A warning when more assumptions wait than the developer can answer."""
    n = sum(e["status"] == "assumed" for e in register(project))
    return [f"{REGISTER}: {n} wait for the developer, at most {MAX_WAITING}: close the team's own with "
            f"`{SELF} assumptions --ours A-N ... --why ...` (.claude/rules/assumptions.md)"] if n > MAX_WAITING else []


def assumptions_notice(project, today=None):
    """For the SessionStart hook: the assumptions nobody has confirmed or lifted yet."""
    waiting = [e for e in register(project) if e["status"] == "assumed"]
    if not waiting:
        return None
    today = today or datetime.date.today()
    n = len(waiting)
    lines = [f"{n} assumption{'s' if n != 1 else ''} the developer has not confirmed or lifted "
             f"({REGISTER}):"]
    lines += [f"  {e['id']}, {age(e, today)}: {e['limit']}" for e in waiting[:NOTICE_NAMES]]
    if n > NOTICE_NAMES:
        lines.append(f"  and {n - NOTICE_NAMES} more")
    if n > MAX_WAITING:
        lines.append(f"At most {MAX_WAITING} should wait. Before asking the developer about any, sort them by the test in "
                     f".claude/rules/assumptions.md and close the team's own: {SELF} assumptions --ours A-N ... --why '...'")
    lines.append(f"List them: {SELF} assumptions")
    return "\n".join(lines)


def register_lines(project, rel=REGISTER):
    """The file as lines with their endings, ready to rewrite. Refuses one with a code fence
    left open, or with a whole entry inside a fence, since where its entries end is then a guess."""
    path = project / rel
    if not path.is_file():
        raise MajlesError(f"no {rel}")
    with path.open(encoding="utf-8", newline="") as f:
        lines = f.read().splitlines(keepends=True)
    fence = swallowed = False
    for line in lines:
        if line.lstrip().startswith("```"):
            fence, swallowed = not fence, False
        elif fence and ENTRY.match(line.rstrip("\r\n")):
            swallowed = True
        elif swallowed and field([line], "Status") is not None:
            break
    else:
        swallowed = False
    if fence or swallowed:
        raise MajlesError(f"{rel} has a code fence (```) that is never closed, or holds a whole numbered entry: "
                          "fix it first; nothing was changed")
    return lines


def write_lines(path, text):
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(text)


def mark_ours(project, ids, why=None, tried=None, said=None, today=None):
    """Closes open entries as the team's call, with the reason and the day, or as ones the
    developer saw in a try and let stand. All of them, or none when one can't be."""
    if said and not D_ID.fullmatch(said.lower()):
        raise MajlesError(f"--said takes an entry of docs/direction.md, such as d-12, not {said}")
    ids = list(dict.fromkeys(i.upper().strip(",") for i in ids))
    lines, entries = register_lines(project), register(project)
    if bool(why) == bool(tried) or bool(tried) != bool(said):
        raise MajlesError('say why with --why "...", or give the try that showed them and what the developer said '
                          "after it, with --tried slice-N --said d-N")
    status = collections.defaultdict(list)
    for e in entries:
        status[e["id"]].append(e["status"] if e["file"] == REGISTER else "settled")
    twice = [i for i in ids if len(status[i]) > 1]
    if twice:
        raise MajlesError(f"used by more than one entry, so nothing was changed: {', '.join(twice)}")
    wrong = [i for i in ids if status[i] != ["assumed"]]
    if wrong:
        raise MajlesError(f"not waiting in {REGISTER}, so nothing was changed: {', '.join(wrong)}")
    decided_already = [e["id"] for e in entries if e["id"] in ids and D_ID.search(field(e["lines"], "Decided") or "")]
    if decided_already:
        raise MajlesError(f"already decided by the developer's words, so nothing was changed: {', '.join(decided_already)}")
    lacks = [why_not for i in ids if tried and (why_not := let_stand_lacks(project, i, tried, said.lower()))]
    if lacks:
        raise MajlesError(f"nothing was changed: {'; '.join(lacks)}")
    day = (today or datetime.date.today()).isoformat()
    decided = f"{said.lower()}, tried in {tried}, {day}" if tried else f"team's call, {day}: {' '.join(why.split())}"
    shown = [line for _, line in unfenced(lines)]
    for e in entries:
        if e["id"] in ids:
            n = next(n for n in range(e["line"], len(shown)) if field([shown[n]], "Status") is not None)
            for blank in range(e["line"], e["line"] + len(e["lines"])):  # left unfilled from the format
                if field([shown[blank]], "Decided") is not None:
                    lines[blank] = ""
            end = lines[n][len(lines[n].rstrip("\r\n")):] or "\n"
            lines[n] = f"Status: ours{end}Decided: {decided}{end}"
    write_lines(project / REGISTER, "".join(lines))
    print(f"Closed as the team's call: {', '.join(ids)}")


def tidy(project):
    """Moves every settled entry out of docs/assumptions.md, word for word."""
    lines, settled = register_lines(project), project / SETTLED
    done = {e["line"] for e in register(project) if e["file"] == REGISTER and e["status"] in STATUSES[1:]}
    if not done:
        print(f"Nothing settled to move out of {REGISTER}")
        return
    keep, moved, moving = [], [], False
    for n, line in unfenced([line.rstrip("\r\n") for line in lines]):
        if SECTION.match(line):
            moving = n in done
        (moved if moving else keep).append(lines[n - 1])
    before = "".join(register_lines(project, SETTLED)) if settled.is_file() else SETTLED_HEAD
    write_lines(settled, before.rstrip("\r\n") + "\n\n" + "".join(moved).strip("\r\n") + "\n")
    write_lines(project / REGISTER, "".join(keep).rstrip("\r\n") + "\n")
    print(f"Moved {len(done)} settled entr{'ies' if len(done) != 1 else 'y'} to {SETTLED}")


def cmd_assumptions(project, today=None, ours=(), why=None, tried=None, said=None, tidied=False, everything=False):
    if not project.is_dir():
        raise MajlesError(f"{project} is not a directory")
    if ours:
        mark_ours(project, ours, why, tried, said, today)
    if tidied:
        tidy(project)
    if ours or tidied:
        return 0
    entries = register(project)
    if not entries:
        print(f"{project.name}: nothing assumed yet ({REGISTER})")
        return 0
    today = today or datetime.date.today()
    heads = {"assumed": "Assumed, waiting for the developer", "confirmed": "Confirmed by the developer",
             "lifted": "Lifted", "ours": "The team's call"}
    for status in (*STATUSES, None):
        group = [e for e in entries if (e["status"] if e["status"] in STATUSES else None) == status]
        if status is None and not group:
            continue
        if status == "ours" and not group:
            continue
        hidden = status == "ours" and not everything  # nobody waits on these, and there can be hundreds
        print(f"{heads.get(status, 'No valid status (see majles lint)')} ({len(group)})"
              + (f": list them with {SELF} assumptions --all" if hidden else ""))
        if hidden:
            continue
        for e in group:
            when = age(e, today) if status == "assumed" else (field(e["lines"], "Decided") or "not decided")
            print(f"  {e['id']}  {when}  {e['limit']}")
    print(f"Next free number: A-{1 + max(int(e['id'][2:]) for e in entries)}")
    return 0


# ---------------------------------------------------------------- placeholders


PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")


def placeholders(project):
    """`path:line: {{NAME}}` for every placeholder left in a file the project owns.

    Only the files Majles installed as the project's own (the lock's "once" list) are
    read, never footage, generated files or anything else in the repo. A path `inside`
    refuses is skipped here; sync reports it."""
    lock = load_lock(project) if has_lock(project) else {"once": ["CLAUDE.md", "README.md"]}
    out = []
    for rel in sorted(set(lock.get("once", [])) - {SETUP_GUIDE}):
        try:
            f = inside(project, rel)
        except MajlesError:
            continue
        if not f.is_file():
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            out += [f"{rel}:{n}: {{{{{name}}}}}" for name in PLACEHOLDER.findall(line)]
    return out


def setup_done(project):
    """Setup is done once the SETUP.md it installed is gone. Projects made before SETUP.md
    shipped never received it, so they are not checked."""
    if not has_lock(project):
        return False
    return SETUP_GUIDE in load_lock(project).get("once", []) and not (project / SETUP_GUIDE).exists()


def cmd_placeholders(project):
    if not project.is_dir():
        raise MajlesError(f"{project} is not a directory")
    found = placeholders(project)
    for f in found:
        print(f)
    if not found:
        print(f"{project.name}: no placeholders left")
    return 1 if found else 0


# ---------------------------------------------------------------- the session notice and the command


def lint_notice(project):
    n, w, d = len(lint(project)), len(trace(project)[1]), len(lint_writing(project)[0])
    u, b = len(lint_ui(project)), len(evidence.lint_bars(project)[1])
    if not any((n, w, d, u, b)):
        return None
    counts = [f"{n} finding{'s' if n != 1 else ''}"] if n else []
    counts += [f"{w} limit{'s' if w != 1 else ''} with no source"] if w else []
    counts += [f"{d} document{'s' if d != 1 else ''} off writing.md"] if d else []
    counts += [f"{u} screen line{'s' if u != 1 else ''} off ui-defaults.md"] if u else []
    counts += [f"{b} eval result{'s' if b != 1 else ''} with no bars"] if b else []
    return f"Lint: {', '.join(counts)}. Run: {SELF} lint"


def cmd_lint(project, strict=False):
    if not project.is_dir():
        raise MajlesError(f"{project} is not a directory")
    findings = lint(project, strict)
    unwritten, info = lint_writing(project)
    _, no_bars, old = evidence.lint_bars(project)
    warnings = [] if strict else trace(project)[1] + lint_waiting(project) + unwritten + lint_ui(project) + no_bars
    for f in findings:
        print(f)
    for w in warnings:
        print(f"warning: {w}")
    for i in info + old:
        print(f"info: {i}")
    if not findings and not warnings:
        print(f"{project.name}: clean")
    return 1 if findings else 0
