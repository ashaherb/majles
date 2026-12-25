"""The checks `majles lint` runs on proof: was the pass mark set before the result, and do
the screen tests see a screen?

Where to start: `lint_bars`, for the eval results in `evals/evidence/` (the ai module's
layout, `evals/README.md`), then `lint_markup`, for tests that render markup with no layout.
`lint.py` calls both; this module imports only `uilint`.

`lint_bars` reads each dated entry of an evidence file as one result, and its `Bars: <path>`
line (its own, or one above the first entry that covers them all). It compares commits, never
dates: the bars must exist in a parent of the commit that added the entry's heading, and that
commit must leave them as they were. Entries are never edited, so `git blame` on the heading
names that commit.

A squash merge makes one commit of a branch, which erases that order for good. So on a branch
the bars must already be on the default branch, where it can still be fixed; a result that has
landed there is only warned about, since nobody can repair its history.

Invariants, each guarded by a test in test_evidence.py:
- Bars committed with the result, after it, or changed by its commit are a finding (`Bars`).
- On a branch, bars that are not yet on the default branch are a finding; a result already on
  the default branch is at most a warning (`Landed`).
- Bars changed later, for a later run, or renamed later are fine (`Bars`).
- A result with no `Bars:` line is a warning, a finding only under `--strict` (`Bars`).
- What git cannot tell is skipped, never failed: no git, an uncommitted result, or a commit
  whose parents a shallow clone left out (`Unknown`).
- An entry recorded before `evals/README.md` asked for `Bars:` is info only (`Unknown`).
- A markup test is a warning only with the ui module on and no browser test at all, and
  dependencies, builds and hidden folders are never read (`Markup`).
- It reads and changes nothing (`Bars`).
"""

import json
import os
import re
import subprocess

from . import uilint

# ---------------------------------------------------------------- bars before runs

FORMAT = "evals/README.md"
RESULTS = "evals/evidence"
ENTRY = re.compile(r"^##\s+\d{4}-\d{2}-\d{2}\b")
BARS = re.compile(r"^\s*(?:[-*]\s+)?\**Bars\**:\**\s*(.*)$")
QUOTED = re.compile(r"`([^`]+)`|\]\(([^)\s]+)\)")  # `a/path` or [text](a/path)
PATHLIKE = re.compile(r"/|\.\w+$")
UNCOMMITTED = "0" * 40


def git(project, *args):
    """What git prints, or None when it fails or is not there."""
    try:
        r = subprocess.run(["git", "-C", str(project), "-c", "core.quotePath=false", *args],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def blamed(project, rel):
    """[(commit, line)] for each line of a file; [] when git does not track it."""
    out, commit = [], None
    text = git(project, "-c", "blame.ignoreRevsFile=", "blame", "--line-porcelain", "--", rel)
    for line in (text or "").split("\n"):
        if line.startswith("\t"):
            out.append((commit, line[1:].rstrip("\r")))
        elif re.match(r"[0-9a-f]{40,64} \d+ \d+", line):
            commit = line.split()[0]
    return out


def results(lines):
    """[(line number, commit, its Bars values)] for each result in a blamed evidence file. A
    file with no dated entry is one result, unless it holds nothing but headings."""
    top, entries, current, fence = [], [], None, False
    for n, (commit, line) in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            fence = not fence
        if fence:
            continue
        if ENTRY.match(line):
            current = (n, commit, [])
            entries.append(current)
        m = BARS.match(line)
        if m:
            (current[2] if current else top).append(m.group(1))
    if not entries and any(l.strip() and not l.startswith("#") for _, l in lines):
        entries = [(1, lines[0][0], [])]
    return [(n, commit, bars or top) for n, commit, bars in entries]


def bar_paths(value):
    """The files a `Bars:` value names: each quoted or linked path, else its first word."""
    quoted = [a or b for a, b in QUOTED.findall(value)]
    words = quoted or [w.rstrip(".,;") for w in value.split()[:1]]
    return [w.split("#")[0].removeprefix("./") for w in words if PATHLIKE.search(w.split("#")[0])]


def names_of(project, path):
    """The path, and every name git knows the file had before."""
    log = git(project, "log", "--follow", "--relative", "--format=", "--name-only", "--", path)
    return list(dict.fromkeys([path, *filter(None, (log or "").splitlines())]))


def version(project, commit, names):
    """The object id of the first of these names that a commit holds, or None."""
    for name in names:
        found = git(project, "rev-parse", "--verify", "--quiet", f"{commit}:./{name}")
        if found:
            return found.strip()
    return None


def landing(project):
    """(the commit where this branch left the default branch, the commits that have landed), or
    (None, empty) when there is no default branch to compare with: none on origin, and no
    local main or master besides the branch we are on."""
    here = (git(project, "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    origin = (git(project, "rev-parse", "--abbrev-ref", "origin/HEAD") or "").strip()
    for ref in (origin, "origin/main", "origin/master", *(b for b in ("main", "master") if b != here)):
        base = ref and git(project, "merge-base", "HEAD", ref)
        if base:
            return base.strip(), set((git(project, "rev-list", ref) or "").split())
    return None, set()


def judge(project, commit, parents, path, branch=False):
    """Why these bars do not count for a result this commit added, or None."""
    names = names_of(project, path)
    before = {version(project, p, names) for p in parents} - {None}
    if not before:
        return f"its bars, {path}, " + ("are not on the default branch yet" if branch
                                        else "were not committed in an earlier commit")
    if version(project, commit, names) not in before:
        return (f"this branch changed its bars, {path}, before the result" if branch
                else f"the commit that added it also changed its bars, {path}")
    return None


def lint_bars(project):
    """(findings, warnings, info) for the eval results. Nothing without git, or until the
    project's evals/README.md asks for the `Bars:` line."""
    files = sorted(p for p in (project / RESULTS).rglob("*.md") if p.name != "README.md")
    asked = git(project, "log", "--format=%H", "-G^Bars: ", "--", FORMAT) if files else None
    if not asked:
        return [], [], []
    rule = asked.split()[-1]
    held = {rule, *(git(project, "rev-list", "--ancestry-path", f"{rule}..HEAD") or "").split()}
    base, landed = landing(project)
    shallow = (git(project, "rev-parse", "--is-shallow-repository") or "").strip() == "true"
    findings, warnings, old = [], [], 0
    for path in files:
        rel = path.relative_to(project).as_posix()
        for n, commit, bars in results(blamed(project, rel)):
            if commit.startswith(UNCOMMITTED):
                continue
            shown = git(project, "rev-parse", f"{commit}^@")
            if shown is None or (shallow and not shown.split()):
                continue  # its history is not here
            if commit not in held:
                old += 1
                continue
            paths = [p for value in bars for p in bar_paths(value)]
            if not paths:
                warnings.append(f"{rel}:{n}: this result has no `Bars: <path>` line naming the bars "
                                f"it was judged by ({FORMAT})")
            if commit in landed:
                warnings += [f"{rel}:{n}: {why}, or a squash merge erased the order. It has merged, so it "
                             "stays; merge the next run's bars in an earlier pull request"
                             for why in filter(None, (judge(project, commit, shown.split(), p) for p in paths))]
                continue
            against = [base] if base else shown.split()
            for why in filter(None, (judge(project, commit, against, p, bool(base)) for p in paths)):
                fix = "Merge the bars in an earlier pull request" if base else "Commit the bars first"
                findings.append(f"{rel}:{n}: {why}. {fix}, then run again ({FORMAT})")
    info = [f"{old} eval result{'s' if old != 1 else ''} recorded before {FORMAT} asked for a `Bars:` "
            "line; not held to it"] if old else []
    return findings, warnings, info


# ---------------------------------------------------------------- markup is not a screen

NAMED = 5  # the warning names this many files, then counts the rest
TEST_DIRS = {"test", "tests", "__tests__", "e2e"}
BUILT = uilint.SKIP_DIRS - TEST_DIRS - {"docs"}
MARKUP = re.compile(r"\brenderToStaticMarkup\s*\(")
TO_STRING = re.compile(r"\brenderToString\s*\(")  # KaTeX has one too, so the import must agree
SERVER = re.compile(r"""["'](?:react-dom/server[\w.]*|(?:@vue|vue)/server-renderer|solid-js/web|"""
                    r"""preact-render-to-string)["']""")
BROWSERS = r"(?:playwright|cypress|webdriverio|wdio|selenium|puppeteer)"
DEPENDENCY = re.compile(rf"^@?{BROWSERS}(?:$|[-/])|^@[\w-]+/{BROWSERS}(?:$|-)|^@vitest/browser")
IMPORT = re.compile(rf"""^\s*(?:from|import|using|require)\b[^\n]*\b{BROWSERS}|"""
                    rf"""\b(?:from|require\(|import\()\s*["']@?{BROWSERS}\b|\bcy\.visit\(""", re.M | re.I)
CODE = uilint.SCRIPT | {".py", ".rb", ".java", ".kt", ".cs", ".go"}
PYTHON = re.compile(rf"^[^#\n]*\b(?:pytest-)?{BROWSERS}\b", re.M | re.I)
PYTHON_FILE = re.compile(r"^(?:.*requirements.*\.txt|pyproject\.toml|Pipfile)$")


def readable(project):
    """The project's files, tests included: what git tracks or would track, else every file;
    never one under dependencies, a build or a hidden folder."""
    listed = git(project, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if listed is not None:
        files = {f for f in listed.split("\0") if f and (project / f).is_file()}
        return sorted(f for f in files if not any(map(closed, f.split("/")[:-1])))
    files = []
    for root, dirs, names in os.walk(project):
        dirs[:] = [d for d in dirs if not closed(d)]
        files += [os.path.relpath(os.path.join(root, n), project).replace(os.sep, "/") for n in names]
    return sorted(files)


def closed(folder):
    return folder in BUILT or folder.startswith(".")


def text_of(path):
    try:
        if path.stat().st_size > uilint.MAX_BYTES:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def renders_markup(path):
    """Whether a test file calls a render that has no layout, outside its comments."""
    lines = text_of(path).splitlines()
    comments = uilint.comment_lines(lines, path.suffix.lower())
    text = "\n".join(line for n, line in enumerate(lines, 1) if n not in comments)
    return bool(MARKUP.search(text) or (TO_STRING.search(text) and SERVER.search(text)))


def runs_browser(path):
    """Whether a file depends on, or imports, a tool that drives a real browser."""
    if path.name == "package.json":
        try:
            package = json.loads(text_of(path))
            return any(DEPENDENCY.search(name) for key in ("dependencies", "devDependencies")
                       for name in package.get(key) or {})
        except (ValueError, AttributeError):
            return False
    if PYTHON_FILE.match(path.name):
        return bool(PYTHON.search(text_of(path)))
    return path.suffix.lower() in CODE and bool(IMPORT.search(text_of(path)))


def lint_markup(project, modules):
    """One warning, naming the tests that render markup, when no browser test exists."""
    if "ui" not in modules:
        return []
    files = readable(project)
    tests = [f for f in files if uilint.ext(f) in uilint.SCRIPT
             and (uilint.TEST_FILE.search(f.split("/")[-1]) or TEST_DIRS & set(f.split("/")[:-1]))]
    markup = [f for f in tests if renders_markup(project / f)]
    if not markup or any(runs_browser(project / f) for f in files):
        return []
    more = f" and {len(markup) - NAMED} more" if len(markup) > NAMED else ""
    return [f"{', '.join(markup[:NAMED])}{more}: renders markup with no layout, and the project has no "
            "browser test, so nothing shows the screen works. Add one end-to-end test in a real "
            "browser (.claude/rules/done.md)"]
