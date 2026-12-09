"""`majles worktrees`: every worktree of a repo, how big it is, and whether it can go.

Where to start: `cmd_worktrees`, then `survey`, which reads each worktree from `git worktree
list --porcelain` and asks git, `du` and, when the repo is on GitHub, `gh` about it.

Worktrees pile up: each agent that works in isolation leaves one, often with its own
dependencies, and nothing says which are finished. This lists them with the facts that
decide it, and removes one only when it is safe.

Invariants, each guarded by a test in test_worktrees.py:
- Without `--remove`, it changes nothing: it only reads.
- `--remove` removes one worktree, and only one that is clean and merged (into the default
  branch, or through a merged pull request at the same commit). It never removes the main
  checkout or the one you are in, never deletes a branch and never forces git. Without
  `--yes` it says what it would do and does nothing.
- Tests never call GitHub: every `gh` call goes through an injected `run`.
"""

import collections
import json
import pathlib
import shutil

from . import core, donecheck

PROTECTED = ("main", "master")
Worktree = collections.namedtuple("Worktree", "path branch head main locked prunable")


def default_run(argv, cwd=None):
    return core.run_tool(*argv, cwd=cwd, timeout=120)


def git(run, cwd, *args):
    """git's stdout, stripped, or None if it fails."""
    r = run(["git", *args], cwd=cwd)
    return r.stdout.strip() if r is not None and r.returncode == 0 else None


def parse_porcelain(text):
    """The worktrees in `git worktree list --porcelain` output, the main checkout first."""
    found = []
    for block in text.strip().split("\n\n"):
        fields = {}
        for line in block.splitlines():
            key, _, value = line.partition(" ")
            fields[key] = value
        if "worktree" not in fields:
            continue
        branch = fields.get("branch", "").removeprefix("refs/heads/") or None
        found.append(Worktree(pathlib.Path(fields["worktree"]), branch, fields.get("HEAD"), not found,
                              "locked" in fields, "prunable" in fields))
    return found


def list_worktrees(path, run):
    out = git(run, path, "worktree", "list", "--porcelain")
    if out is None:
        raise core.MajlesError(f"{core.shown(path)} is not in a git repo. Run this inside the repo.")
    return parse_porcelain(out)


def default_branch(root, run):
    """The branch merged work lands on: origin's HEAD, else a local main or master. None if neither."""
    ref = git(run, root, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD")
    if ref:
        return ref
    for name in PROTECTED:
        if git(run, root, "rev-parse", "--verify", "-q", f"refs/heads/{name}") is not None:
            return name
    return None


def is_ancestor(root, commit, target, run):
    r = run(["git", "merge-base", "--is-ancestor", commit, target], cwd=root)
    return r is not None and r.returncode == 0


def size_kb(path, run):
    r = run(["du", "-sk", str(path)])
    try:
        return int(r.stdout.split()[0])
    except (AttributeError, IndexError, ValueError):
        return None


def human(kb):
    if kb is None:
        return "size unknown"
    if kb >= 1024 * 1024:
        return f"{kb / 1024 / 1024:.1f} GB"
    return f"{kb / 1024:.1f} MB" if kb >= 1024 else f"{kb} KB"


def pull_request(root, branch, run):
    """(number, state, head commit) of the branch's newest pull request, or None."""
    r = run(["gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "1",
             "--json", "number,state,headRefOid"], cwd=root)
    try:
        prs = json.loads(r.stdout)
        return prs[0]["number"], prs[0]["state"], prs[0].get("headRefOid")
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None


Facts = collections.namedtuple("Facts", "tree kb date dirty merged pr")


def survey(path, run=default_run, which=shutil.which):
    """(the worktrees with their facts, the default branch)."""
    trees = list_worktrees(path, run)
    root = trees[0].path
    target = default_branch(root, run)
    github, _ = donecheck.on_github(root, run, which)
    facts = []
    for tree in trees:
        if tree.prunable or not tree.path.is_dir():
            facts.append(Facts(tree, None, None, None, False, None))
            continue
        status = git(run, tree.path, "status", "--porcelain")
        merged = bool(target and tree.head and is_ancestor(root, tree.head, target, run))
        pr = pull_request(root, tree.branch, run) if github and tree.branch and not tree.main else None
        if pr and pr[1] == "MERGED" and pr[2] == tree.head:
            merged = True  # a squash merge leaves no ancestor, so the pull request says it
        facts.append(Facts(tree, size_kb(tree.path, run), git(run, tree.path, "log", "-1", "--format=%cs"),
                           None if status is None else bool(status), merged, pr))
    return facts, target


def removable(f):
    """Why the worktree in `f` cannot be removed, or None if it can."""
    if f.tree.main:
        return "it is the main checkout"
    if f.tree.prunable or f.dirty is None:
        return "its folder is gone or unreadable; `git worktree prune` clears the record"
    if f.dirty:
        return "it has uncommitted or untracked changes"
    if not f.merged:
        return "its commit is not merged into the default branch, and no merged pull request has it"
    if f.tree.locked:
        return "it is locked (`git worktree unlock` first, if that is right)"
    return None


def describe(f):
    tree = f.tree
    head = f"{core.shown(tree.path)} ({tree.branch or 'detached'})" + ("  main checkout" if tree.main else "")
    if f.dirty is None:
        return [head, "  folder missing: `git worktree prune` clears the record"]
    parts = [human(f.kb), f"last commit {f.date or 'unknown'}", "dirty" if f.dirty else "clean"]
    if not tree.main:
        parts.append("merged" if f.merged else "not merged")
    if f.pr:
        parts.append(f"PR #{f.pr[0]} {f.pr[1].lower()}")
    if not tree.main and removable(f) is None:
        parts.append("can be removed")
    return [head, "  " + ", ".join(parts)]


def cmd_worktrees(path, remove=None, yes=False, run=default_run, which=shutil.which, cwd=None):
    facts, target = survey(path, run, which)
    if remove:
        return remove_one(facts, pathlib.Path(remove), yes, run, cwd or pathlib.Path.cwd())
    print(f"Worktrees of {core.shown(facts[0].tree.path)}, merged meaning into "
          f"{target or 'no default branch found'}:")
    for f in facts:
        print("\n".join(describe(f)))
    total = sum(f.kb or 0 for f in facts)
    ready = [f for f in facts if removable(f) is None]
    dirty = sum(1 for f in facts if f.dirty)
    print(f"\n{len(facts)} worktrees, {human(total)} on disk, {dirty} dirty, {len(ready)} can be removed.")
    if ready:
        print("Remove one with: majles worktrees --remove <path> --yes")
    return 0


def remove_one(facts, path, yes, run, cwd):
    wanted = path.expanduser().resolve()
    match = next((f for f in facts if f.tree.path.resolve() == wanted), None)
    if match is None:
        raise core.MajlesError(f"{core.shown(wanted)} is not a worktree of this repo. "
                               "`majles worktrees` lists them.")
    why = removable(match)
    here = pathlib.Path(cwd).resolve()
    if why is None and (here == wanted or wanted in here.parents):
        why = "you are inside it; run this from another checkout"
    if why:
        raise core.MajlesError(f"{core.shown(wanted)} was not removed: {why}.")
    command = ["git", "worktree", "remove", str(match.tree.path)]
    if not yes:
        print(f"Would run: git worktree remove {core.shown(match.tree.path)}")
        print(f"Its branch {match.tree.branch or '(detached)'} would be kept. Add --yes to do it.")
        return 0
    r = run(command, cwd=facts[0].tree.path)
    if r is None or r.returncode != 0:
        detail = (r.stderr or r.stdout).strip() if r is not None else "git could not be run"
        raise core.MajlesError(f"git refused to remove {core.shown(wanted)}: {detail}")
    print(f"Removed {core.shown(wanted)}. Its branch {match.tree.branch or '(detached)'} is kept.")
    return 0
