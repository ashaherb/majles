"""Flag a lowered quality bar in a diff: `majles bar [base] [--staged | --worktree]`.

Where to start: `RULES`, the one table of what counts, then `cmd_bar`, which reads the diff
(`read_diff`), splits it into hunks (`parse`) and checks each one (`check`).

An added line lowers the bar when it adds a suppression (`noqa`, `@ts-ignore`), skips or
focuses a test, loosens CI or a script (`|| true`, `continue-on-error: true`), or lowers a
threshold: a coverage or lint number that went down, or a maximum that went up, between the
removed and the added line of the same key. A removed line that matched, and a threshold
raised, are good news, listed apart. It works in any git repo, of any stack.

The default diff is the branch's commits since its merge base with `origin/HEAD`, else
`main` or `master`. `--staged` checks the index; `--worktree` every uncommitted change,
untracked files included.

Invariants, each guarded by a test in test_bar.py:
- It changes nothing: it reads files and asks `git`, and writes nowhere.
- A line that only moved or was edited keeps its match: a token both removed and added in
  one hunk is neither flagged nor counted as good news.
- Binary files, lockfiles, prose (Markdown, text) and vendored folders are never read.
- Exit 1 when anything is flagged, 0 otherwise; `--warn` always exits 0.

To extend it, add a row to `RULES`. A row's test goes in test_bar.py's `Kinds`.
"""

import collections
import json
import pathlib
import re

from . import core

CI, THRESHOLD, TESTS, SUPPRESSION = "ci", "threshold", "tests", "suppression"
# Worst first: each heading, in the order the report shows them.
KINDS = {CI: "Loosens CI or scripts", THRESHOLD: "Lowers a threshold",
         TESTS: "Skips or focuses tests", SUPPRESSION: "Adds a suppression"}
GOOD = {CI: "removes a loosened step", THRESHOLD: "tightens a threshold",
        TESTS: "removes a skip or focus", SUPPRESSION: "removes a suppression"}

# Which files a row reads, by file name. None reads every file.
CONFIG = re.compile(r"^\.[\w.-]*rc(\.\w+)?$|conf|\.(toml|cfg|ini|jsonc?|json5|ya?ml)$|^(makefile|justfile)$", re.I)
COVERAGE_CONFIG = re.compile(r"^(jest|vitest|vite|karma|nyc)\.config\.|^\.(nyc|c8)rc|^package\.json$", re.I)

# kind, what it is, the pattern; for a threshold, the pattern names `key` and `num`, and
# `goes` says which way lowers the bar: "down" for a minimum, "up" for a maximum.
Rule = collections.namedtuple("Rule", "kind what pattern files goes", defaults=(None, None))
RULES = [
    Rule(CI, "continue-on-error: true", r"continue-on-error:\s*true\b"),
    Rule(CI, "|| true", r"\|\|\s*true\b"),
    Rule(CI, "--no-verify", r"--no-verify\b"),
    Rule(CI, "allow_failure: true", r"allow_failure:\s*true\b"),
    Rule(CI, "set +e", r"\bset\s+(?:\+e\b|\+o\s+errexit\b)"),
    Rule(THRESHOLD, "fail_under", r"(?P<key>\bfail[_-]under)[^\d\n]{0,6}?(?P<num>\d+(?:\.\d+)?)", goes="down"),
    Rule(THRESHOLD, "minimum_coverage", r"(?P<key>\bminimum_coverage)[^\d\n]{0,12}?(?P<num>\d+(?:\.\d+)?)",
         goes="down"),
    Rule(THRESHOLD, "max-warnings", r"(?P<key>\bmax[-_]?warnings)[^\d\n]{0,6}?(?P<num>\d+)", goes="up"),
    Rule(THRESHOLD, "coverageThreshold", r"(?P<key>\b(?:branches|functions|lines|statements))\b[\"']?\s*:\s*"
         r"(?P<num>\d+(?:\.\d+)?)", COVERAGE_CONFIG, "down"),
    Rule(THRESHOLD, "threshold", r"(?P<key>\bthresholds?)\b[\"']?\s*[:=]\s*[\"']?(?P<num>\d+(?:\.\d+)?)",
         CONFIG, "down"),
    Rule(TESTS, "pytest skip or xfail mark", r"\bpytest\.mark\.(?:skipif|skip|xfail)\b"),
    Rule(TESTS, "unittest.skip", r"\bunittest\.skip\w*"),
    Rule(TESTS, ".skip(", r"\b(?:it|test|describe|context|suite|specify|pytest|this)\.skip\("),
    Rule(TESTS, "xit( or xdescribe(", r"\bx(?:it|describe)\("),
    Rule(TESTS, ".only(", r"\b(?:it|test|describe|context|suite|specify)\.only\("),
    Rule(TESTS, "@Disabled or @Ignore", r"@(?:Disabled|Ignore)\b"),
    Rule(TESTS, "t.Skip(", r"\b[tb]\.Skip(?:Now|f)?\("),
    Rule(SUPPRESSION, "noqa", r"\b(?i:noqa)\b"),
    Rule(SUPPRESSION, "type: ignore", r"\btype:\s*ignore\b"),
    Rule(SUPPRESSION, "pyright: ignore", r"\bpyright:\s*ignore\b"),
    Rule(SUPPRESSION, "pylint: disable", r"\bpylint:\s*disable\b"),
    Rule(SUPPRESSION, "@ts-ignore", r"@ts-(?:ignore|expect-error|nocheck)\b"),
    Rule(SUPPRESSION, "eslint-disable", r"\beslint-disable"),
    Rule(SUPPRESSION, "biome-ignore", r"\bbiome-ignore"),
    Rule(SUPPRESSION, "nolint", r"\bnolint\b"),
    Rule(SUPPRESSION, "@SuppressWarnings", r"@SuppressWarnings\b"),
    Rule(SUPPRESSION, "#[allow(", r"#!?\[allow\("),
    Rule(SUPPRESSION, "rubocop:disable", r"\brubocop:disable\b"),
    Rule(SUPPRESSION, "istanbul or c8 ignore", r"\b(?:istanbul|c8)\s+ignore\b"),
    Rule(SUPPRESSION, "pragma: no cover", r"\bpragma:\s*no\s+cover\b"),
]
COMPILED = [(rule, re.compile(rule.pattern)) for rule in RULES]

LOCKFILES = {"package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb",
             "poetry.lock", "pipfile.lock", "uv.lock", "pdm.lock", "cargo.lock", "gemfile.lock", "composer.lock",
             "go.sum", "mix.lock", "pubspec.lock", "podfile.lock", "packages.lock.json", "flake.lock"}
VENDORED = {"vendor", "vendored", "third_party", "third-party", "node_modules", "bower_components", ".venv", "venv",
            "site-packages", "Pods"}
BASES = ("origin/HEAD", "main", "master", "origin/main", "origin/master")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
PROSE = (".md", ".mdx", ".markdown", ".rst", ".txt", ".adoc")  # text about a suppression is not one
UNTRACKED_LIMIT = 1_000_000  # bytes; a bigger untracked file is generated, not written

Hunk = collections.namedtuple("Hunk", "path removed added")  # removed, added: [(line number, text)]
Found = collections.namedtuple("Found", "kind what path line text side detail")  # side: added or removed


def default_run(argv, cwd=None):
    return core.run_tool(*argv, cwd=cwd, timeout=60)


def skipped(path):
    """True for a lockfile, a minified file, prose, or a file in a vendored folder."""
    parts = pathlib.PurePosixPath(path).parts
    name = parts[-1].lower() if parts else ""
    return (name in LOCKFILES or name.endswith((".lock", ".min.js", ".min.css", *PROSE))
            or any(part in VENDORED for part in parts[:-1]))


# ---------------------------------------------------------------- reading the diff


def git(repo, run, *args):
    """git's stdout, or raise MajlesError with git's own first line."""
    r = run(["git", "-c", "core.quotePath=false", *args], cwd=repo)
    if r is None:
        raise core.MajlesError("bar: git is not installed")
    if r.returncode != 0:
        said = ((r.stderr or "").strip().splitlines() or ["git failed"])[0]
        raise core.MajlesError(f"bar: git {args[0]}: {said}")
    return r.stdout


def find_base(repo, run, base=None):
    """(the merge base's sha, the ref it came from), from `base` or the first of BASES here."""
    refs = [base] if base else BASES
    for ref in refs:
        r = run(["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], cwd=repo)
        if r is not None and r.returncode == 0:
            return git(repo, run, "merge-base", "HEAD", ref).strip(), ref
    if base:
        raise core.MajlesError(f"bar: {base!r} is not a commit in this repo")
    raise core.MajlesError("bar: no origin/HEAD, main or master here to compare with; name the base, "
                           "such as `majles bar develop`, or use --staged or --worktree")


def read_diff(repo, base=None, staged=False, worktree=False, run=default_run):
    """(what was compared, the diff's text, untracked files as {path: text})."""
    if base and (staged or worktree):
        raise core.MajlesError("bar: name a base, or use --staged or --worktree, not both")
    if staged and worktree:
        raise core.MajlesError("bar: use --staged or --worktree, not both")
    if git(repo, run, "rev-parse", "--is-inside-work-tree").strip() != "true":
        raise core.MajlesError("bar: not inside a git work tree")
    flags = ["diff", "--no-color", "--no-ext-diff", "--no-textconv", "-U0", "--src-prefix=a/", "--dst-prefix=b/"]
    if staged:
        return "staged changes", git(repo, run, *flags, "--cached"), {}
    if worktree:
        listed = git(repo, run, "ls-files", "--others", "--exclude-standard", "-z").split("\0")
        return ("uncommitted changes, untracked files included", git(repo, run, *flags, "HEAD"),
                untracked(repo, [p for p in listed if p]))
    sha, ref = find_base(repo, run, base)
    head = git(repo, run, "rev-parse", "HEAD").strip()
    said = f"commits since the merge base with {ref} ({sha[:7]})"
    if sha == head:
        said += "; there are none, so for uncommitted changes add --worktree"
    return said, git(repo, run, *flags, sha, "HEAD"), {}


def untracked(repo, paths):
    """{path: text} for each untracked text file worth reading."""
    found = {}
    for path in paths:
        file = pathlib.Path(repo) / path
        if skipped(path) or not file.is_file() or file.stat().st_size > UNTRACKED_LIMIT:
            continue
        data = file.read_bytes()
        if b"\0" not in data[:8000]:
            found[path] = data.decode("utf-8", errors="replace")
    return found


def strip_path(text):
    """`b/src/a.py` or `"b/a b.py"` to the path, or None for /dev/null."""
    text = text.strip()
    if text.startswith('"') and text.endswith('"'):
        text = text[1:-1]
    return None if text == "/dev/null" else text[2:]


def parse(diff, extra=None):
    """Every hunk in a `-U0` diff, plus each file in `extra` as one hunk of added lines.
    Lines are counted from the hunk header, so an added line that starts with `+++` is read
    as content, not as a header."""
    hunks, old_path, path, hunk, left = [], None, None, None, (0, 0)
    for line in diff.splitlines():
        if left != (0, 0):  # inside a hunk: its lines, counted, kept unless the file is skipped
            removed, added = left
            if line.startswith("-") and removed:
                left = (removed - 1, added)
                if hunk:
                    hunk.removed.append((start_old + len(hunk.removed), line[1:]))
            elif line.startswith("+") and added:
                left = (removed, added - 1)
                if hunk:
                    hunk.added.append((start_new + len(hunk.added), line[1:]))
            continue
        if line.startswith("diff --git "):
            old_path = path = None
        elif line.startswith("--- "):
            old_path = strip_path(line[4:])
        elif line.startswith("+++ "):
            path = strip_path(line[4:]) or old_path
        elif (m := HUNK.match(line)) and path:
            start_old, start_new = int(m.group(1)), int(m.group(3))
            left = (int(m.group(2) or 1), int(m.group(4) or 1))
            hunk = None if skipped(path) else Hunk(path, [], [])
            hunks += [hunk] if hunk else []
    for name, text in (extra or {}).items():
        hunks.append(Hunk(name, [], list(enumerate(text.splitlines(), 1))))
    return hunks


# ---------------------------------------------------------------- the check


def applies(rule, path):
    return rule.files is None or bool(rule.files.search(pathlib.PurePosixPath(path).name))


def check(hunk):
    """(what lowers the bar, what raises it) in one hunk."""
    flagged, raised = [], []
    for rule, pattern in COMPILED:
        if not applies(rule, hunk.path):
            continue
        if rule.goes:
            thresholds(hunk, rule, pattern, flagged, raised)
            continue
        gone = collections.Counter(m.group(0) for _, text in hunk.removed for m in pattern.finditer(text))
        for no, text in hunk.added:
            for m in pattern.finditer(text):
                if gone[m.group(0)]:
                    gone[m.group(0)] -= 1  # it was there before: moved or edited, not added
                else:
                    flagged.append(Found(rule.kind, rule.what, hunk.path, no, text, "added", ""))
        kept = collections.Counter(m.group(0) for _, text in hunk.added for m in pattern.finditer(text))
        for no, text in hunk.removed:
            for m in pattern.finditer(text):
                if kept[m.group(0)]:
                    kept[m.group(0)] -= 1
                else:
                    raised.append(Found(rule.kind, rule.what, hunk.path, no, text, "removed", ""))
    return flagged, raised


def thresholds(hunk, rule, pattern, flagged, raised):
    """Pair each key's removed and added numbers in order, and compare them."""
    def key(m):
        return m.group("key").lower().replace("_", "-")

    before = collections.defaultdict(collections.deque)
    for _, text in hunk.removed:
        for m in pattern.finditer(text):
            before[key(m)].append(m.group("num"))
    for no, text in hunk.added:
        for m in pattern.finditer(text):
            if not before[key(m)]:
                continue
            old, new = before[key(m)].popleft(), m.group("num")
            if float(old) == float(new):
                continue
            lower = float(new) < float(old) if rule.goes == "down" else float(new) > float(old)
            found = Found(rule.kind, rule.what, hunk.path, no, text, "added", f"{m.group('key')} {old} to {new}")
            (flagged if lower else raised).append(found)


def findings(hunks):
    flagged, raised = [], []
    for hunk in hunks:
        more, better = check(hunk)
        flagged += more
        raised += better
    order = list(KINDS)
    flagged.sort(key=lambda f: (order.index(f.kind), f.path, f.line))
    raised.sort(key=lambda f: (order.index(f.kind), f.path, f.line))
    return flagged, raised


# ---------------------------------------------------------------- the report


def shown(text, width=140):
    text = text.strip()
    return text if len(text) <= width else text[:width - 3] + "..."


def where(found):
    return f"{found.path}:{found.line}" if found.side == "added" else f"{found.path}, was line {found.line}"


def report(compared, flagged, raised):
    print(f"majles bar: {compared}")
    for kind, heading in KINDS.items():
        items = [f for f in flagged if f.kind == kind]
        if items:
            print(f"\n{heading} ({len(items)})")
        for f in items:
            print(f"  {where(f)}  {f.detail or f.what}: {shown(f.text)}")
    if raised:
        print(f"\nRaises the bar, good news ({len(raised)})")
        for f in raised:
            print(f"  {where(f)}  {GOOD[f.kind]}, {f.detail or f.what}: {shown(f.text)}")
    lines = len({(f.path, f.line) for f in flagged})
    if flagged:
        said = "1 added line lowers" if lines == 1 else f"{lines} added lines lower"
        print(f"\n{said} the bar. Justify each where the change is reviewed, or take it out.")
    else:
        print("\nNothing in this diff lowers the bar.")


def as_json(compared, flagged, raised):
    def item(f):
        return {"kind": f.kind, "what": f.what, "path": f.path, "line": f.line, "side": f.side,
                "text": f.text, "detail": f.detail}
    return json.dumps({"compared": compared, "flagged": [item(f) for f in flagged],
                       "raised": [item(f) for f in raised]}, indent=2)


def cmd_bar(repo, base=None, staged=False, worktree=False, warn=False, as_json_out=False, run=default_run):
    compared, diff, extra = read_diff(repo, base, staged, worktree, run)
    flagged, raised = findings(parse(diff, extra))
    if as_json_out:
        print(as_json(compared, flagged, raised))
    else:
        report(compared, flagged, raised)
    return 1 if flagged and not warn else 0
