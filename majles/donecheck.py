"""Refuse an unproven "done": `majles done-check <slice-N | PR>`.

Where to start: `cmd_done_check`, then `evidence`, which lists the items `.claude/rules/done.md`
asks for and whether each is present (DECISIONS.md, entry 42).

The main session runs it before it tells the developer a slice is done or closes its card.
Evidence in files is read from the tester's folder: the one `--tests` names, else the one
folder that holds `try-it.md` or `must-not-break.md`. A slice's try file is read by `trycheck`.
Evidence on GitHub is read with `gh`,
when it is installed and the project's `origin` is on GitHub; otherwise that item says it
can't be checked here.

Invariants, each guarded by a test in test_donecheck.py:
- It changes nothing: it reads files and asks `git` and `gh`, and writes nowhere.
- A missing item exits 1, and so does one it can't check here, unless the developer
  vouches for it with `--checked-by-hand <item>`. Only those items can be vouched for: a
  missing file or a red check stays missing.
- Tests never call GitHub: every `git` and `gh` call goes through an injected `run`.
"""

import collections
import json
import os
import pathlib
import re
import shutil

from . import core

PRESENT, MISSING, UNKNOWN, BY_HAND = "present", "missing", "can't check here", "checked by hand"
Item = collections.namedtuple("Item", "what status detail")
GATE = "the gate passed on the pull request's last commit"
PLANTED = "the must-not-break test was shown failing on a planted bug"
TRY = "the try-it checklist exists, and the developer tried it or parked it"
TRY_FILE = "the try file holds screens at both sizes in every language"
BEST = "the developer liked the best part, or chose to go wider"
LIVE = "the live check passed after the first deploy"
V0 = "the v0 check is in the suite"
KEYS = {GATE: "gate", PLANTED: "planted-bug", TRY: "try-it", TRY_FILE: "try-file", BEST: "best-part",
        LIVE: "live-check", V0: "v0-check"}
# How a person checks an item this command can't check here.
HOW = {GATE: "open the pull request's checks on GitHub, or find the merge's `Gate:` line (git.md)"}

TRY_IT, MUST_NOT_BREAK, LIVE_CHECK = "try-it.md", "must-not-break.md", "live-check.md"
SKIP = {"node_modules", "dist", "build", "target", "venv", "__pycache__"}  # and every hidden folder
GITHUB = re.compile(r"github\.com[\w.-]*[:/]")  # also an SSH host alias such as github.com-mine
PASSED = {"SUCCESS", "NEUTRAL", "SKIPPED"}
V0_NAME = re.compile(r"(?<![a-z0-9])v0(?![0-9])")
TRIED = re.compile(r"^\s*[-*]?\s*(Tried|Parked):\s*\S", re.I | re.M)
BEST_PART = re.compile(r"^\s*[-*]?\s*\**Best part\**:\**[ \t]*\S", re.I | re.M)
LIKED = re.compile(r"^\s*[-*]?\s*\**(Liked|Waived)\**:\**[ \t]*(.*)$", re.I | re.M)
ADDRESS = re.compile(r"https?://\S+|\b\d{1,3}(?:\.\d{1,3}){3}\b")


def parse_target(text):
    """(slice number, PR number): one of them from `slice-2`, `s2`, `57`, `#57` or a PR URL."""
    text = text.strip()
    m = re.fullmatch(r"(?:slice[-_ ]?|s)(\d+)", text, re.I)
    if m:
        return int(m.group(1)), None
    m = re.fullmatch(r"#?(\d+)", text) or re.search(r"/pull/(\d+)/?$", text)
    if m:
        return None, int(m.group(1))
    raise core.MajlesError(f"done-check: {text!r} is neither a slice (slice-1) nor a pull request number")


# ---------------------------------------------------------------- GitHub


def default_run(argv, cwd=None):
    return core.run_tool(*argv, cwd=cwd, timeout=30)


def on_github(project, run, which):
    """(True, "") when `gh` can read this project's pull requests, else (False, why not)."""
    r = run(["git", "remote", "get-url", "origin"], cwd=project)
    if r is None or r.returncode != 0 or not GITHUB.search(r.stdout):
        return False, "the project has no GitHub remote, so the gate is the local one (git.md)"
    if not which("gh"):
        return False, "gh is not installed; open the pull request's checks on GitHub"
    return True, ""


def names(checks):
    return ", ".join(c.get("name") or c.get("context") or "?" for c in checks)


def gate(project, pr, run, which):
    what = GATE
    ok, why = on_github(project, run, which)
    if not ok:
        return Item(what, UNKNOWN, why)
    r = run(["gh", "pr", "view", *([str(pr)] if pr else []), "--json", "number,headRefOid,statusCheckRollup"],
            cwd=project)
    if r is None or r.returncode != 0:
        said = ((r.stderr or "").strip().splitlines() or ["gh did not answer"])[0] if r else "gh did not run"
        if not pr and "no pull requests found" in said.lower():
            return Item(what, MISSING, "this branch has no pull request; name the slice's last one with --pr N")
        return Item(what, UNKNOWN, f"gh could not read it: {said}")
    try:
        view = json.loads(r.stdout)
    except ValueError:
        return Item(what, UNKNOWN, "gh's answer did not parse")
    name, sha = f"#{view.get('number', pr)}", (view.get("headRefOid") or "")[:7]
    checks = view.get("statusCheckRollup") or []
    if not checks:
        return Item(what, MISSING, f"no checks ran on {name} at {sha}: mark it ready so CI runs (git.md)")
    waiting = [c for c in checks if (c.get("status") or "COMPLETED") != "COMPLETED" or c.get("state") == "PENDING"]
    failed = [c for c in checks if c not in waiting and (c.get("conclusion") or c.get("state")) not in PASSED]
    if failed:
        return Item(what, MISSING, f"{name} at {sha} failed: {names(failed)}")
    if waiting:
        return Item(what, MISSING, f"{name} at {sha} is still running: {names(waiting)}")
    return Item(what, PRESENT, f"{name} at {sha}, {len(checks)} check{'s' if len(checks) != 1 else ''} green")


# ---------------------------------------------------------------- the tester's folder


def find(project, names):
    """Every file under the project called one of `names`, skipping hidden and build folders."""
    hits = []
    for folder, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP)
        hits += [pathlib.Path(folder) / f for f in files if f in names]
    return hits


def tester_folder(project, named=None):
    """(the tester's folder or None, why it is None)."""
    if named:
        folder = (project / named).resolve()
        return (folder, "") if folder.is_dir() else (None, f"--tests {named} is not a folder")
    folders = sorted({p.parent for p in find(project, {TRY_IT, MUST_NOT_BREAK})})
    if len(folders) == 1:
        return folders[0], ""
    if not folders:
        return None, f"no {TRY_IT} or {MUST_NOT_BREAK} in the project; name the tester's folder with --tests DIR"
    shown = ", ".join(str(f.relative_to(project)) for f in folders)
    return None, f"several folders hold them ({shown}); name the tester's with --tests DIR"


def planted_bug(folder, project):
    what = PLANTED
    note = folder / MUST_NOT_BREAK
    if not note.is_file():
        return Item(what, MISSING, f"no {rel(note, project)}: the tester's note on the planted bug")
    text = note.read_text(encoding="utf-8", errors="replace")
    lacks = [part for part, there in (
        ("the planted diff", re.search(r"^```diff|^@@ |^\+\+\+ ", text, re.M)),
        ("the failing run", re.search(r"\bfail", text, re.I)),
        ("the passing run", re.search(r"\bpass", text, re.I))) if not there]
    if lacks:
        return Item(what, MISSING, f"{rel(note, project)} lacks {' and '.join(lacks)}")
    return Item(what, PRESENT, rel(note, project))


def section(text, slice_no):
    """The lines under the heading that names `slice N`, up to the next heading as high."""
    lines, out, level = text.splitlines(), None, 0
    for line in lines:
        m = re.match(r"(#+)\s", line)
        if out is not None and m and len(m.group(1)) <= level:
            break
        if out is not None:
            out.append(line)
        elif m and re.search(rf"\bslice\s*{slice_no}\b", line, re.I):
            out, level = [], len(m.group(1))
    return None if out is None else "\n".join(out)


def tried(folder, project, slice_no):
    what = TRY
    page = folder / TRY_IT
    if not page.is_file():
        return Item(what, MISSING, f"no {rel(page, project)}")
    part = section(page.read_text(encoding="utf-8", errors="replace"), slice_no)
    if part is None:
        return Item(what, MISSING, f"{rel(page, project)} has no section for slice {slice_no}")
    if not TRIED.search(part):
        return Item(what, MISSING, f"slice {slice_no}'s section has no `Tried: <date>` or `Parked: <why>` line")
    return Item(what, PRESENT, rel(page, project))


def live(folder, project):
    what = LIVE
    page = folder / LIVE_CHECK
    if not page.is_file():
        return Item(what, MISSING, f"no {rel(page, project)}")
    if not ADDRESS.search(page.read_text(encoding="utf-8", errors="replace")):
        return Item(what, MISSING, f"{rel(page, project)} names no address")
    return Item(what, PRESENT, rel(page, project))


def v0_check(folder, project):
    what = V0
    hits = [p for p in sorted(folder.rglob("*")) if p.is_file() and V0_NAME.search(p.name.lower())
            and not any(part.startswith(".") or part in SKIP for part in p.relative_to(folder).parts)]
    if not hits:
        return Item(what, MISSING, f"no test with v0 in its name in {rel(folder, project)}")
    return Item(what, PRESENT, rel(hits[0], project))


def try_file(project, slice_no):
    """The session's own try, written before the developer hears a build is ready (done.md, level 3)."""
    from . import trycheck  # here, not at the top: trycheck reads Item and the statuses from this module

    status, detail = trycheck.summary(project, slice_no)
    return Item(TRY_FILE, status, detail)


def best_part(project):
    """Slice 1's best part (.claude/rules/best-part.md), or None when its plan names none: a
    project whose plan was drafted before the rule has nothing to show."""
    from . import trycheck

    plans = [p for p in (project / "CLAUDE.md", project / "docs" / "phases.md") if p.is_file()]
    entries = [section(p.read_text(encoding="utf-8", errors="replace"), 1) or "" for p in plans]
    if not any(BEST_PART.search(entry) for entry in entries):
        return None
    page = trycheck.try_file(project, trycheck.BEST_PART)
    shown = rel(page, project)
    if not page.is_file():
        return Item(BEST, MISSING, f"no {shown}, its try file")
    m = LIKED.search(page.read_text(encoding="utf-8", errors="replace"))
    if not m:
        return Item(BEST, MISSING, f"{shown} has no `Liked: d-N` or `Waived: d-N` line")
    entry = trycheck.said(project, m.group(2))
    if not entry:
        return Item(BEST, MISSING, f"{shown}'s `{m.group(1)}:` line does not open with an entry in docs/direction.md, as `d-N`")
    if m.group(1).lower() == "liked":
        status, detail = trycheck.summary(project, trycheck.BEST_PART)
        if status != PRESENT:
            return Item(BEST, MISSING, detail)
    return Item(BEST, PRESENT, f"{m.group(1).lower()}, {entry}")


def rel(path, project):
    try:
        return str(path.relative_to(project))
    except ValueError:
        return str(path)


# ---------------------------------------------------------------- the check


def evidence(project, slice_no=None, pr=None, tests=None, run=default_run, which=shutil.which):
    """Each item done.md asks for. A pull request alone needs the gate and the v0 check; a
    slice needs the planted bug, the try-it and the try file too, and slice 1 the live check and,
    when its plan names one, the best part."""
    checks = [(V0, v0_check)]
    if slice_no is not None:
        checks = [(PLANTED, planted_bug), (TRY, lambda f, p: tried(f, p, slice_no))]
        checks += [(LIVE, live)] if slice_no == 1 else []
        checks += [(V0, v0_check)]
    folder, why = tester_folder(project, tests)
    items = [gate(project, pr, run, which)]
    items += [check(folder, project) if folder else Item(what, MISSING, why) for what, check in checks]
    if slice_no is not None:  # after the try-it; the try file lives in docs/status, not the tester's folder
        items.insert(3, try_file(project, slice_no))
    best = best_part(project) if slice_no == 1 else None
    if best:
        items.insert(4, best)
    return items


def vouched(items, by_hand):
    """The items with each one the developer checked by hand marked so; only an item this
    command can't check here can be vouched for."""
    by_hand = set(by_hand or ())
    unknown = sorted(by_hand - set(KEYS.values()) - {"all"})
    if unknown:
        raise core.MajlesError(f"done-check: no item called {', '.join(unknown)}; "
                              f"the items are {', '.join(KEYS.values())}, or all")
    return [i._replace(status=BY_HAND) if i.status == UNKNOWN and ({"all", KEYS[i.what]} & by_hand) else i
            for i in items]


def cmd_done_check(project, target, pr=None, tests=None, by_hand=(), run=default_run, which=shutil.which):
    slice_no, pr_named = parse_target(target)
    pr = pr or pr_named
    items = vouched(evidence(project, slice_no, pr, tests, run, which), by_hand)
    head = f"slice {slice_no}" if slice_no is not None else f"pull request #{pr}"
    print(f"Done check: {head}")
    for item in items:
        print(f"  {item.status:<17} {KEYS[item.what]}: {item.what}: {item.detail}")
        if item.status == UNKNOWN:
            print(f"{'':<20}to check it by hand: {HOW.get(item.what, 'read its evidence yourself')}; then "
                  f"--checked-by-hand {KEYS[item.what]}")
    missing = sum(i.status in (MISSING, UNKNOWN) for i in items)
    if missing:
        print(f"Not done: {missing} item{'s' if missing != 1 else ''} missing or unchecked. Do not tell the "
              "developer it is done, or close its card, until each is present (.claude/rules/done.md).")
        return 1
    hand = sum(i.status == BY_HAND for i in items)
    print("Every item has its evidence" + (f", {hand} checked by hand." if hand else "."))
    return 0
