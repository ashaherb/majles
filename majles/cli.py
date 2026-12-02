#!/usr/bin/env python3
"""
majles: create projects from the Majles template, and keep them in step with it.

Zero dependencies. Python 3.10+. Run it from anywhere (or as `python3 -m majles`):

    majles new <slug> [--tools claude,cursor,...] [--workspace]
                                           create <root>/<slug>; --workspace for ongoing
                                           workstreams instead of one product
    majles adopt [project] --modules M,... [--workspace] [--apply]
                                           bring an existing project under Majles
    majles enable <module> [project]        turn a module on (ui, i18n, content, ai, legal, beads)
    majles disable <module> [project]       turn a module off
    majles sync [project] [--apply] [--diff] [--take PATH ...]
    majles sync --all [--apply]             every project under <root>
    majles check [--for TOOL] [project]     notice if behind, lint finds anything, or the board
                                           is off; the SessionStart hook (--for codex, cursor,
                                           copilot or gemini prints that tool's hook format)
    majles check --prompt [project]         the prompt hook: after an automatic update, remind the
                                           session to restart (majles/autoupdate.py)
    majles autoupdate [on|off] [project]    show, or turn on or off, automatic updates
    majles board [project]                  check bd, Node and the board view, say what is
                                           missing, and turn the beads module on
    majles board --off [project]            record that the project goes without the board on
                                           purpose; the session notice then shows once a week
    majles detach <path> [project]          the project takes over a shared file
    majles lint [project] [--strict]        check research, ADRs, standing-text size, the main guard,
                                           where each limit came from and each document's TLDR and
                                           length, and screens against ui-defaults.md; --strict
                                           fails on an uncited limit or those too
    majles assumptions [project]            the limits the team assumed, by status, with their age
    majles placeholders [project]           placeholders left in the files the project owns
    majles research-find <words...>         find earlier research in every project
    majles migrate [project]               move a project made before the rename onto Majles
    majles doctor [project]                check this machine, and the project when run in one:
                                           each check says pass, warn or fail, with its fix
    majles done-check <slice-N|PR> [project] [--pr N] [--tests DIR] [--checked-by-hand ITEM]
                                           the evidence done.md asks for, each present or
                                           missing; exits 1 if any is missing or unchecked
                                           (majles/donecheck.py)
    majles second-opinion <PR|range> [project] [--tool NAME] [--yes]
                                           the critic's brief and the diff, to another vendor's
                                           tool; shows what it would send first (majles/secondopinion.py)
    majles tools [add|remove <name>] [project]
                                           the agent tools the project uses besides Claude Code;
                                           sync renders their files (majles/tools.py)
    majles usage [project] [--check] [--statusline]
                                           the plan usage the status line last recorded;
                                           --check exits 1 at the wrap-up threshold
    majles resume schedule|list|cancel|run [project]
                                           one job that resumes an autonomous run after the
                                           usage limit resets (majles/usage.py)

[project] defaults to the current directory. <root>, the directory that holds
your projects, is --root if given, else $MAJLES_ROOT, else the current
directory. A path given to `new` that contains a slash, or is absolute, is used
as is. The project's name, the slug or the path's last part, must be lowercase
letters and digits with single hyphens between words, such as my-idea.

majles/manifest.txt sorts every file into "shared" (Majles owns it; sync
keeps projects identical to it) or "once" (a template copied at
creation that the project owns from then on).

Each project records what it received in .majles.json: the Majles version it
last synced to, its modules, its kind (a product, or with --workspace a workspace of
ongoing workstreams), and a hash of every shared file as it was delivered. It also records, with the date, a decision to go without the board
(`board_declined`). A shared file whose hash no longer matches was edited in the
project. Sync reports it and leaves it alone rather than overwrite that work.

The template comes from one of two places. Run from a git checkout of Majles,
content comes from the checkout's committed HEAD, never from its working tree,
and the lock records that commit. Installed as a package (pip, pipx), content
comes from the template packaged with it, and the lock records the package
version. An installed package holds only its own version's files, which is
enough: sync needs the new files, and the hashes in the lock to see edits.

lint, assumptions, research-find and doctor read projects and change nothing. lint checks
the rules in .claude/rules/research.md and .claude/rules/assumptions.md that a
script can check, so they do not rest on prose alone.
"""

import argparse
import collections
import datetime
import difflib
import json
import os
import pathlib
import platform
import re
import shlex
import shutil
import subprocess
import sys
import textwrap

from . import __version__, autoupdate, doctor, donecheck, secondopinion, tools, uilint, usage, whatsnew
from .core import (BD_BAD_NOTE, BD_BAD_VERSION, DELETED_HERE, HOOK_COMMAND, HOOK_EVENTS, LEGACY_HOOK_MARKS,
                   LEGACY_LOCKS, LOCK, NODE_MAJOR, SELF, SETTINGS, MajlesError, as_source, check_lock_paths,
                   default_source, digest, enclosing_project, git_dir, has_lock, inside, install_lines,
                   lint_main_guard, load_lock, lock_path, merge_session_hook, node_major, recorded,
                   recorded_label, save_lock, session_hooks, shown, tool_output, write)

# Compatibility with projects made under the earlier names: "boilerplate", then "Majlis".
# The old lock and manifest names, and the old hooks, are in core.py.
RENAMED = {  # old dest -> new dest
    ".claude/rules/boilerplate.md": ".claude/rules/majles.md",
    ".claude/rules/majlis.md": ".claude/rules/majles.md",
}
# Modules Majles no longer ships, with the shared files each one installed. Sync keeps
# those files as the project's own (detached) and turns the module off; it never deletes them.
RETIRED = {"studio": (".claude/agents/studio.md", ".claude/rules/studio.md")}
DEFAULT_MODULES = ["core", "ui", "beads"]
# What a project is, recorded in the lock as "kind": one product built in slices, or a
# workspace that runs ongoing workstreams, only some of them built (DECISIONS.md, entry 40).
# A lock without "kind" is a product. The template CLAUDE.md and SETUP.md hold a block per
# kind between marker lines; `variant` keeps the project's own and drops the markers.
KINDS = ("product", "workspace")
VARIANT_FILES = ("CLAUDE.md", "SETUP.md")
VARIANT_MARK = re.compile(r"<!-- (/?)(PRODUCT|WORKSPACE) -->")
# Where adopt writes the template CLAUDE.md when the project already has its own. Setup
# merges the two (SETUP.md, "An adopted project") and deletes this file.
CLAUDE_BESIDE = "CLAUDE.majles.md"
# Project-owned files adopt keeps, and which template lines it reports their copy lacks.
COMPARED = {
    ".gitignore": lambda line: line and not line.startswith("#"),  # every pattern
    "README.md": lambda line: line.startswith("## ") and "{{" not in line,  # the sections
}
LACKS_NOUN = {".gitignore": "lines", "README.md": "sections"}  # what adopt calls the lines it lists
LACKS_SHOWN = 5  # adopt lists this many lacking lines per file; --diff lists them all
ROOT_ENV = "MAJLES_ROOT"
# A project's folder name: it becomes the repo name and a path people paste into a shell.
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
LEGACY_ROOT_ENV = "MAJLIS_ROOT"  # still read when the new one is not set


# ---------------------------------------------------------------- the ref the lock records
#
# Reading the ref, `recorded`, is in core.py: doctor reads it too.


def lock_ref(src, lock):
    """The project's recorded ref if `src` can read it, else None (it was synced from the other kind)."""
    kind, ref = recorded(lock)
    return ref if kind == src.kind else None


def set_ref(src, lock, ref):
    lock.pop("commit", None)
    lock.pop("version", None)
    lock[src.kind] = ref
    lock["source"] = src.describe()


def ref_for_modules(src, lock):
    """The ref enable and disable read the manifest at: the one the project is on."""
    ref = lock_ref(src, lock)
    if ref is None:
        raise MajlesError(f"this project was last synced from a Majles {recorded(lock)[0]}, and this Majles "
                          f"reads by {src.kind}. Run `{SELF} sync --apply` first.")
    return ref


# ---------------------------------------------------------------- project


def project_kind(lock):
    kind = lock.get("kind", KINDS[0])
    if kind not in KINDS:
        raise MajlesError(f"{LOCK} records the kind {kind!r}; expected one of: {', '.join(KINDS)}")
    return kind


def variant(dest, data, kind):
    """A once file as a project of this kind gets it: in CLAUDE.md and SETUP.md, the blocks
    marked for the other kind are dropped, and every marker line goes."""
    if dest not in VARIANT_FILES:
        return data
    out, keep = [], True
    for line in data.decode("utf-8").splitlines(keepends=True):
        mark = VARIANT_MARK.fullmatch(line.rstrip("\r\n"))
        if mark:
            keep = bool(mark.group(1)) or mark.group(2).lower() == kind
        elif keep:
            out.append(line)
    return "".join(out).encode("utf-8")


def projects_root(arg=None):
    """Where projects live: --root, then $MAJLES_ROOT, then the current directory."""
    chosen = arg or os.environ.get(ROOT_ENV) or os.environ.get(LEGACY_ROOT_ENV) or "."
    return pathlib.Path(chosen).expanduser().resolve()


def resolve_project(arg):
    return pathlib.Path(arg).expanduser().resolve() if arg else pathlib.Path.cwd()


# ---------------------------------------------------------------- commands


def check_slug(name):
    """Refuse a project name that is not a plain lowercase slug, before anything is written."""
    if not SLUG.fullmatch(name):
        raise MajlesError(
            f"{name!r} is not a valid project name: use lowercase letters and digits, "
            "with single hyphens between words, for example my-idea")


def shell_path(path):
    """A path that pastes safely into a shell, keeping a leading ~/ outside the quotes so it
    still expands."""
    text = shown(path)
    if text.startswith("~/"):
        return "~/" + shlex.quote(text[2:])
    return shlex.quote(text)


def cmd_new(bp, target, root=None, tool_names=None, kind="product"):
    project = pathlib.Path(target).expanduser()
    check_slug(project.name)  # a path's last part is the project's name, so it is checked too
    tool_names = tools.parse(tool_names or tools.DEFAULT_TOOLS)
    if "/" not in target and not project.is_absolute():
        project = (root or projects_root()) / target
    project = project.resolve()
    outer = enclosing_project(project)
    if outer is not None:
        raise MajlesError(
            f"{shown(project)} would be inside {shown(outer)}, which is already a Majles project. "
            "A project inside another one ends up in that project's git repo. Run this from "
            "the folder that holds your projects, or add --root <that folder>.")
    if project.exists() and any(project.iterdir()):
        raise MajlesError(f"{project} already exists and is not empty")
    source = as_source(bp)
    ref = source.current()
    lock = {"modules": list(DEFAULT_MODULES), "files": {}, "once": [], "detached": [],
            tools.TOOLS_KEY: tool_names, "kind": kind}
    project_kind(lock)
    set_ref(source, lock, ref)
    for module, how, src, dest in source.manifest(ref):
        if module not in DEFAULT_MODULES:
            continue
        data = source.read(ref, src)
        if how == "once":
            data = variant(dest, data, kind)
        write(project, dest, data)
        if how == "shared":
            lock["files"][dest] = digest(data)
        else:
            lock["once"].append(dest)
    lock["once"].sort()
    tools.render_new(source, ref, project, lock)
    save_lock(project, lock)
    print(f"Created {shown(project)} from Majles @{source.label(ref)}"
          + (", as a workspace." if kind == "workspace" else "."))
    for note in tools.notes(tool_names):
        print(f"  {note}")
    print(f"Next: cd {shell_path(project)} && claude, then say \"set up this project\".")
    return 0


def cmd_enable(bp, module, project):
    source = as_source(bp)
    lock = load_lock(project)
    if module in lock["modules"]:
        print(f"{module} is already on.")
        return 0
    ref = ref_for_modules(source, lock)
    entries = [e for e in source.manifest(ref) if e[0] == module]
    check_lock_paths(project, lock, entries)
    if not entries:
        raise MajlesError(f"no module '{module}' in the Majles version this project is on "
                      f"(@{source.label(ref)}). Sync first, or check the name.")
    clashes = [d for _, k, s, d in entries
               if k == "shared" and (project / d).exists()
               and (project / d).read_bytes() != source.read(ref, s)]
    if clashes:
        raise MajlesError("these files already exist with different content: " + ", ".join(clashes))
    for _, kind, src, dest in entries:
        data = source.read(ref, src)
        if kind == "shared":
            write(project, dest, data)
            lock["files"][dest] = digest(data)
            print(f"  added   {dest}")
        elif not (project / dest).exists():
            write(project, dest, data)
            lock["once"] = sorted(set(lock["once"]) | {dest})
            print(f"  added   {dest}  (template: fill it in; the project owns it)")
    lock["modules"].append(module)
    save_lock(project, lock)
    print(f"{module} is on.")
    return 0


def cmd_disable(bp, module, project):
    if module == "core":
        raise MajlesError("core cannot be turned off")
    lock = load_lock(project)
    if module not in lock["modules"]:
        print(f"{module} is already off.")
        return 0
    source = as_source(bp)
    entries = [e for e in source.manifest(ref_for_modules(source, lock)) if e[0] == module]
    check_lock_paths(project, lock, entries)
    edited = [d for _, k, _, d in entries if k == "shared" and d in lock["files"]
              and (project / d).exists() and digest((project / d).read_bytes()) != lock["files"][d]]
    if edited:
        raise MajlesError("edited in this project, so not removed: " + ", ".join(edited)
                      + ". Restore them or delete them by hand first.")
    for _, kind, _, dest in entries:
        if kind == "shared" and dest in lock["files"]:
            (project / dest).unlink(missing_ok=True)
            del lock["files"][dest]
            print(f"  removed {dest}")
        elif kind == "once" and (project / dest).exists():
            print(f"  kept    {dest}  (project-owned; delete by hand if unwanted)")
    lock["modules"].remove(module)
    save_lock(project, lock)
    print(f"{module} is off.")
    return 0


def cmd_adopt(bp, project, modules, apply, show_diff, kind="product"):
    """Bring a project that was not created with `new` under Majles.

    Every shared file is set to the Majles version: added where missing,
    replaced where it differs. The dry run lists each replacement, so anything
    project-specific in those files can be moved to a project-owned file first.
    Once files are never overwritten; a missing one is added as a template. A kept
    CLAUDE.md gets the template beside it, for setup to merge; a kept .gitignore
    or README.md is listed with the template lines it lacks; a kept settings.json
    gets the session-start hook added, its own entries untouched. The output ends
    with what is missing and what to do next."""
    if has_lock(project):
        raise MajlesError(f"{project} already has {lock_path(project).name}; use sync")
    if "core" not in modules:
        modules = ["core"] + modules
    source = as_source(bp)
    ref = source.current()
    entries = source.manifest(ref)
    unknown = sorted(set(modules) - {m for m, _, _, _ in entries})
    if unknown:
        raise MajlesError(f"unknown modules: {', '.join(unknown)}")
    lock = {"modules": modules, "files": {}, "once": [], "detached": [], "kind": kind}
    project_kind(lock)
    set_ref(source, lock, ref)
    print(f"{project.name}: adopting Majles @{source.label(ref)} with modules {', '.join(modules)}"
          + (", as a workspace" if kind == "workspace" else ""))
    plan, missing = [], []  # missing: (file, how many template lines it lacks, what they are)
    for module, how, src, dest in entries:
        if module not in modules:
            continue
        data, p = source.read(ref, src), project / dest
        if how == "once":
            data = variant(dest, data, kind)
            lock["once"].append(dest)
            if not p.exists():
                plan.append(("add-template", dest, data))
            elif dest == "CLAUDE.md" and p.read_bytes() != data:
                print(f"  keep    {dest}  (project-owned; the template goes beside it as "
                      f"{CLAUDE_BESIDE}, and setup merges the two)")
                plan.append(("add", CLAUDE_BESIDE, data))
            elif dest == SETTINGS:
                plan += adopt_settings(p.read_bytes(), data)
            else:
                lines = lacking(dest, p.read_bytes(), data)
                if not lines:
                    print(f"  keep    {dest}  (project-owned)")
                    continue
                noun = LACKS_NOUN[dest]
                print(f"  keep    {dest}  (project-owned; it lacks {len(lines)} of the template's {noun})")
                shown_lines = lines if show_diff else lines[:LACKS_SHOWN]
                for line in shown_lines:
                    print(f"          lacks: {line}")
                if len(lines) > len(shown_lines):
                    print(f"          and {len(lines) - len(shown_lines)} more (add --diff to list them all)")
                missing.append((dest, len(lines), noun))
            continue
        lock["files"][dest] = digest(data)
        if not p.exists():
            plan.append(("add", dest, data))
        elif p.read_bytes() != data:
            plan.append(("update", dest, data))
    for action, dest, data in plan:
        describe(project, action, dest, data, show_diff)
    repo = in_git_repo(project)
    if missing:
        print("  Missing from your own files: "
              + ", ".join(f"{n} {noun} in {dest}" for dest, n, noun in missing) + ".")
        print("  Setup adds the ones that apply, so you need not add them by hand.")
    if not repo:
        print("  This folder is not a git repo yet. Setup creates one (step 4 of SETUP.md), "
              "or run `git init -b main` here first.")
    if not apply:
        print("  (dry run: nothing written. Move anything project-specific out of the files\n"
              "   marked 'update' first, since they are replaced. Then add --apply.)")
        return 0
    for action, dest, data in plan:
        write(project, dest, data)
    lock["once"].sort()
    save_lock(project, lock)
    if repo:
        print(f"  adopted. Review with `git diff`, then: "
              f"git add -A && git commit -m \"adopt majles @{source.label(ref)}\"")
    else:
        print("  adopted.")
    print("  Next: in Claude, say \"set up this project from SETUP.md\".")
    return 0


def in_git_repo(path):
    """Whether `path` is inside a git work tree. False when git is not installed."""
    try:
        r = subprocess.run(["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"], capture_output=True)
    except OSError:
        return False
    return r.returncode == 0 and r.stdout.strip() == b"true"


def adopt_settings(ours, template):
    """What adopt does with a project's own .claude/settings.json: keep it, and add the
    template's session-start hook if it lacks one. Prints what happens; returns the plan
    entries (none, or one "merge" that writes the merged file)."""
    try:
        merged = merge_session_hook(ours, template)
    except ValueError as e:
        theirs = json.loads(template)
        snippet = json.dumps({"hooks": {event: session_hooks(theirs, event) for event in HOOK_EVENTS
                                        if session_hooks(theirs, event)}}, indent=2)
        print(f"  keep    {SETTINGS}  (project-owned; {e}, so the session-start hook that brings "
              "update notices was not added. Add this to it by hand:)")
        print("\n".join("          " + line for line in snippet.splitlines()))
        return []
    if merged is None:
        print(f"  keep    {SETTINGS}  (project-owned)")
        return []
    print(f"  merge   {SETTINGS}  (adds the hooks that bring update notices; "
          "your own settings stay)")
    return [("merge", SETTINGS, merged)]


def lacking(dest, ours, template):
    """The lines of the template `dest` that the project's own copy does not have, for the
    files in COMPARED: .gitignore patterns and README.md section headings. Others: none."""
    counts = COMPARED.get(dest)
    if counts is None:
        return []
    have = {line.strip() for line in ours.decode("utf-8", errors="replace").splitlines()}
    lines = (line.strip() for line in template.decode("utf-8", errors="replace").splitlines())
    return [line for line in lines if counts(line) and line not in have]


def plan_sync(bp, project, lock, commit, take=()):
    """Work out what a sync to `commit` (a commit or a version) would do. Returns (actions, conflicts).

    It reads files only at the target, and compares the project's files with the
    hashes recorded in the lock, so it works when the old version's files are gone."""
    source = as_source(bp)
    entries = [e for e in source.manifest(commit) if e[0] in lock["modules"]]
    check_lock_paths(project, lock, entries)
    project_is = project_kind(lock)  # product or workspace: which template blocks a re-added file keeps
    detached = set(lock.get("detached", []))
    actions, conflicts = [], []
    wanted = set()
    moved = {}  # new dest -> old dest, for shared files Majles renamed
    shared_dests = {d for _, k, _, d in entries if k == "shared"}
    for old, new in RENAMED.items():
        if old not in lock["files"] or old in detached or new in lock["files"] or new not in shared_dests:
            continue
        p = project / old
        if p.exists() and digest(p.read_bytes()) != lock["files"][old] and old not in take:
            conflicts.append((old, f"renamed to {new}, but edited here"))
            wanted |= {old, new}  # leave both alone until the conflict is resolved
        else:
            moved[new] = old
            wanted.add(old)
    for _, kind, src, dest in entries:
        if dest in detached or (dest in wanted and dest not in moved):
            continue
        if dest in moved:
            wanted.add(dest)
            actions.append(("move", dest, source.read(commit, src), moved[dest]))
            continue
        p = project / dest
        if kind == "once":
            # The setup guide is for a project being set up, so `new` and `adopt` bring it;
            # sync never adds it to a project that already exists.
            if dest == SETUP_GUIDE:
                continue
            if dest not in lock.get("once", []) and not p.exists():
                actions.append(("add-template", dest, variant(dest, source.read(commit, src), project_is)))
            continue
        wanted.add(dest)
        new = source.read(commit, src)
        recorded = lock["files"].get(dest)
        if not p.exists():
            if recorded is None or dest in take:
                actions.append(("add", dest, new))
            else:
                conflicts.append((dest, DELETED_HERE))
            continue
        current = digest(p.read_bytes())
        if current == digest(new):
            if recorded != current:
                actions.append(("track", dest, new))
            continue
        if (recorded is None or current != recorded) and dest not in take:
            why = "exists here but was never synced" if recorded is None else "edited in this project"
            conflicts.append((dest, why))
            continue
        actions.append(("update", dest, new))
    for module, files in RETIRED.items():
        if module in lock["modules"]:
            for dest in files:
                if dest in lock["files"] and dest not in detached and (project / dest).exists():
                    wanted.add(dest)
                    actions.append(("release", dest, None))
    for dest, recorded in lock["files"].items():
        if dest in wanted or dest in detached:
            continue
        p = project / dest
        if not p.exists():
            actions.append(("forget", dest, None))
        elif digest(p.read_bytes()) == recorded or dest in take:
            actions.append(("remove", dest, None))
        else:
            conflicts.append((dest, "removed from Majles, but edited here"))
    return [a if len(a) == 4 else (*a, None) for a in actions], conflicts


def describe(project, action, dest, data, show_diff, old=None):
    if action == "move":
        print(f"  move    {old} -> {dest}")
    elif action == "update":
        old = (project / dest).read_text(encoding="utf-8", errors="replace").splitlines()
        new = data.decode("utf-8", errors="replace").splitlines()
        diff = list(difflib.unified_diff(old, new, f"a/{dest}", f"b/{dest}", lineterm=""))
        plus = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
        minus = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))
        print(f"  update  {dest}  (+{plus} -{minus})")
        if show_diff:
            print("\n".join("          " + l for l in diff))
    elif action == "release":
        print(f"  keep    {dest}  (its module left Majles: the file is now the project's own)")
    elif action in ("add", "add-template", "remove"):
        label = {"add": "add", "add-template": "add", "remove": "remove"}[action]
        extra = "  (template: the project owns it)" if action == "add-template" else ""
        print(f"  {label:<7} {dest}{extra}")


def cmd_sync(bp, project, apply, show_diff, take):
    source = as_source(bp)
    lock = load_lock(project)
    commit = source.current()
    take = {t.strip("/") for t in take}
    actions, conflicts = plan_sync(source, project, lock, commit, take)
    rendered, rendered_conflicts = tools.plan(source, project, lock, commit, take)
    conflicts += rendered_conflicts
    visible = [a for a in actions + rendered if a[0] not in ("track", "forget")]
    print(f"{project.name}: @{recorded_label(lock)} -> majles @{source.label(commit)}")
    news = whatsnew.news(source, lock)  # what changed for this project, from the CHANGELOG
    hook, step = whatsnew.hook_offer(project, source, commit, actions)
    steps = [step] if step else []
    told = whatsnew.told(news, "What's new for your project", steps)
    if told:
        print("\n".join(told + (["  Files:"] if visible or conflicts or hook else [])))
    if not visible and not conflicts and not told and not hook:
        print("  up to date")
    for action, dest, data, old in actions + rendered:
        describe(project, action, dest, data, show_diff, old)
    if hook:
        print(f"  merge   {SETTINGS}  (adds the hooks that bring update notices; your own settings stay)")
    for dest, why in conflicts:
        if why == DELETED_HERE:  # a project may delete a shared file on purpose (#3)
            print(f"  CONFLICT {dest}: {why}. Keep it gone with `{SELF} detach {dest}`, "
                  f"or bring it back with `--take {dest}`.")
        else:
            print(f"  CONFLICT {dest}: {why}. Left untouched.")
    edited = [dest for dest, why in conflicts if why != DELETED_HERE]
    if edited:
        print(f"  Resolve each one: `--take {edited[0]}` replaces it with the Majles "
              f"version, or `majles detach {edited[0]}` keeps this project's version for good.")
    if not apply:
        if visible or hook or (news and news.sections):
            print("  (dry run: nothing written. Add --apply to write.)")
        return 1 if conflicts else 0
    if hook:
        write(project, SETTINGS, hook)
    for action, dest, data, old in actions:
        if action == "move":
            write(project, dest, data)
            (project / old).unlink(missing_ok=True)
            lock["files"].pop(old, None)
            lock["files"][dest] = digest(data)
        elif action in ("add", "update", "track"):
            if action != "track":
                write(project, dest, data)
            lock["files"][dest] = digest(data)
        elif action == "add-template":
            write(project, dest, data)
            lock["once"] = sorted(set(lock.get("once", [])) | {dest})
        elif action in ("remove", "forget"):
            (project / dest).unlink(missing_ok=True)
            lock["files"].pop(dest, None)
        elif action == "release":
            lock["files"].pop(dest, None)
            lock["detached"] = sorted(set(lock.get("detached", [])) | {dest})
    tools.apply(project, lock, rendered)
    lock["modules"] = [m for m in lock["modules"] if m not in RETIRED]
    if not conflicts:
        set_ref(source, lock, commit)
    save_lock(project, lock)
    if visible or not conflicts:
        state = "synced" if not conflicts else "partly synced; the recorded version stays until conflicts are resolved"
        print(f"  {state}. Review with `git diff`, then: "
              f"git add -A && git commit -m \"sync majles @{source.label(commit)}\"")
    for line in whatsnew.done(news, steps):
        print(line)
    return 1 if conflicts else 0


def cmd_sync_all(bp, apply, show_diff, root=None):
    bp = as_source(bp)
    root = root or projects_root()
    projects = sorted(p for p in root.iterdir()
                      if p.is_dir() and has_lock(p) and p.resolve() != bp.root.resolve())
    if not projects:
        print(f"No projects under {root} were created with Majles.")
        return 0
    status = 0
    for p in projects:
        status |= cmd_sync(bp, p, apply, show_diff, ())
        print()
    return status


def update_notice(bp, project):
    source = as_source(bp)
    lock = load_lock(project)
    commit = source.current()
    ref = lock_ref(source, lock)
    if commit == ref:
        return None
    if source.kind == "commit" and ref is not None and not source.has(ref):
        changed = ["(recorded commit not found in the Majles checkout)"]
    else:
        actions, conflicts = plan_sync(source, project, lock, commit)
        changed = [d for a, d, _, _ in actions if a not in ("track", "forget")] + [d for d, _ in conflicts]
    if not changed:
        return None
    n, news = len(changed), whatsnew.news(source, lock)
    releases = news.releases if news else 0
    files = f"{n} shared file{'s' if n != 1 else ''} changed"
    if releases:
        files = f"{releases} new version{'s' if releases != 1 else ''} since {news.since}, and {files}"
    else:
        files += " since this project last synced"
    return f"Majles update available: {files}. `{SELF} sync` shows what's new for you."


def lint_notice(project):
    n, w, d = len(lint(project)), len(trace(project)[1]), len(lint_writing(project)[0])
    u = len(lint_ui(project))
    if not n and not w and not d and not u:
        return None
    counts = [f"{n} finding{'s' if n != 1 else ''}"] if n else []
    counts += [f"{w} limit{'s' if w != 1 else ''} with no source"] if w else []
    counts += [f"{d} document{'s' if d != 1 else ''} off writing.md"] if d else []
    counts += [f"{u} screen line{'s' if u != 1 else ''} off ui-defaults.md"] if u else []
    return f"Lint: {', '.join(counts)}. Run: {SELF} lint"


CHECK_ADVICE = ("\nMention this to the developer once. Do not sync unless they ask (.claude/rules/majles.md). "
                "Bring open assumptions to them two at a time (.claude/rules/assumptions.md).")


def session_notices(bp, project, tool="claude"):
    """Every notice for the session start, one per line, or "" when there is nothing to say.
    A notice that fails is skipped, so a broken lint never hides the update notice. The
    automatic update runs first; when it changed the tool or the project, the update
    notice, worked out by the code that was replaced, is dropped."""
    try:
        bp = as_source(bp)
        if not has_lock(project) or project.resolve() == bp.root.resolve():
            return ""
    except Exception:
        return ""
    notices, updated = [], False
    try:
        if autoupdate.applies(bp):
            msg, updated = autoupdate.notice(bp, project, tool)
            notices += [msg] if msg else []
    except Exception:
        pass
    behind = () if updated else (lambda: update_notice(bp, project),)
    for notice in behind + (lambda: lint_notice(project),
                            lambda: migrate_notice(project), lambda: board_notice(project),
                            lambda: assumptions_notice(project)):
        try:
            msg = notice()
        except Exception:
            msg = None
        if msg:
            notices.append(msg)
    return "\n".join(notices)


def cmd_check(bp, project, tool="claude"):
    """For the SessionStart hook: say something only when there is something to do.
    Never fails loudly; a broken check must not break a session. `tool` picks the
    output format: Claude Code's, or the one another tool's hook reads
    (tools.HOOK_CONTEXT_KEY), which is `{}` when there is nothing to say."""
    try:
        msg = session_notices(bp, project, tool)
        if tool != "claude":
            print(json.dumps(tools.session_notice(tool, msg + CHECK_ADVICE if msg else "")))
        elif msg:
            print(json.dumps({
                "systemMessage": msg,
                "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": msg + CHECK_ADVICE},
            }))
    except Exception:
        pass
    return 0


def migrate_notice(project):
    if lock_path(project).name in LEGACY_LOCKS:
        return f"This project predates the rename to Majles. Run: {SELF} migrate"
    return None


def old_hook_commands(settings):
    """The SessionStart hook commands in `settings` that call the pre-rename script."""
    found = []
    for group in settings.get("hooks", {}).get("SessionStart", []):
        for hook in group.get("hooks", []):
            command = hook.get("command", "")
            if any(mark in command for mark in LEGACY_HOOK_MARKS) and " check " in command:
                found.append(command)
    return found


def cmd_migrate(project):
    """Move a project made under an earlier name onto Majles: the lock file and the hook.
    The renamed shared rule is moved by the next sync."""
    if not project.is_dir():
        raise MajlesError(f"{project} is not a directory")
    changed = False
    new_lock = project / LOCK
    old_locks = [project / old for old in LEGACY_LOCKS if (project / old).exists()]
    if old_locks and new_lock.exists():
        raise MajlesError(f"{project} has both {old_locks[0].name} and {LOCK}; keep one by hand")
    if len(old_locks) > 1:
        raise MajlesError(f"{project} has {' and '.join(p.name for p in old_locks)}; keep one by hand")
    if old_locks:
        old_lock = old_locks[0]
        lock = json.loads(old_lock.read_text(encoding="utf-8"))
        if "boilerplate" in lock:  # the oldest key for where the project came from
            lock["source"] = lock.pop("boilerplate")
        old_lock.rename(new_lock)
        save_lock(project, lock)
        print(f"  renamed {old_lock.name} -> {LOCK}")
        changed = True
    elif not new_lock.exists():
        raise MajlesError(f"{project} has no {LOCK}: it was not created with Majles")
    settings_path = project / ".claude" / "settings.json"
    if settings_path.exists():
        raw = settings_path.read_text(encoding="utf-8")
        try:
            commands = old_hook_commands(json.loads(raw))
        except (ValueError, AttributeError):
            commands = []
            print("  skipped .claude/settings.json: not valid JSON")
        for command in commands:
            raw = raw.replace(json.dumps(command), json.dumps(HOOK_COMMAND))  # keeps the file's layout
        if commands:
            settings_path.write_text(raw, encoding="utf-8")
            print("  updated the SessionStart hook in .claude/settings.json")
            changed = True
    if not changed:
        print(f"{project.name}: already on Majles")
        return 0
    print(f"{project.name}: migrated. Next: `{SELF} sync` (moves the renamed rule), "
          "then review with `git diff` and commit on a branch.")
    return 0


def cmd_detach(project, path):
    lock = load_lock(project)
    path = path.strip("/")
    owner = next((d for d in (lock["files"], lock.get(tools.GENERATED, {})) if path in d), None)
    if owner is None:
        raise MajlesError(f"{path} is not a shared or generated file in this project")
    del owner[path]
    lock["detached"] = sorted(set(lock.get("detached", [])) | {path})
    save_lock(project, lock)
    print(f"{path} now belongs to this project. Sync will skip it.")
    return 0


# ---------------------------------------------------------------- the board
#
# The board is the beads module: bd (the queue) and beads-ui (its local view, which runs
# on Node). It is one of Majles's core features, so it is never off quietly: setup asks
# before going on without it, `check` says so on every session while it is off, and
# `majles board` says what is missing and turns the module on (DECISIONS.md, entry 12).
# A project that says no on purpose (`majles board --off`, which setup runs) has the date
# in its lock, and then hears about it once a week instead (entry 13). The versions it
# checks and the lines that install each part are in core.py, which doctor shares.

BOARD_WHY = ("The board is one queue of work that every session and agent shares, with a page "
             "on this machine that shows who has what and what blocks what. Without it, "
             "sessions cannot see each other's work, and you have no one view of it.")
QUEUE_SETUP = (  # the same lines as SETUP.md step 4b; a test keeps the two equal
    "bd init -p <prefix> -q --skip-hooks --skip-agents --setup-exclude",
    "bd config set dolt.local-only true",
    "bd metrics off",
    'ex="$(git rev-parse --git-common-dir)/info/exclude"',
    "grep -vE '(RECOVERY|SESSION)\\*\\.md' \"$ex\" > \"$ex.tmp\" && mv \"$ex.tmp\" \"$ex\"",
)

BoardPart = collections.namedtuple("BoardPart", "label ok found install")

DECLINED = "board_declined"  # the lock key: the ISO date the project said no to the board
NOTICE_EVERY_DAYS = 7  # with a recorded no, the session notice shows at most this often
NOTICE_SHOWN = "majles-board-notice"  # in the git dir: the date the weekly notice last showed


def board_parts():
    """bd, Node and beads-ui as found on this machine's PATH."""
    bd = shutil.which("bd")
    bd_text = tool_output(bd, "version") if bd else None
    m = re.search(r"\d+\.\d+\.\d+", bd_text or "")
    bd_version = m.group(0) if m else None
    if not bd:
        bd_found, bd_ok = "not found", False
    elif bd_version == BD_BAD_VERSION:
        bd_found, bd_ok = BD_BAD_NOTE, False
    else:
        bd_found, bd_ok = bd_version or "found", True

    node = shutil.which("node")
    node_text = tool_output(node, "--version") if node else None
    major = node_major(node_text)
    if not node:
        node_found, node_ok = "not found", False
    elif major is not None and major < NODE_MAJOR:
        node_found, node_ok = f"{node_text}, too old", False
    else:
        node_found, node_ok = node_text or "found", True

    bdui = shutil.which("bdui")
    return [
        BoardPart("bd, the queue", bd_ok, bd_found, "bd"),
        BoardPart(f"Node {NODE_MAJOR} or later, which the board view runs on", node_ok, node_found, "node"),
        BoardPart("beads-ui (bdui), the board view", bool(bdui), "found" if bdui else "not found", "bdui"),
    ]


def queue_dir(project):
    """Where bd keeps the queue: `.beads/` in the main checkout, which every worktree shares."""
    try:
        r = subprocess.run(["git", "-C", str(project), "rev-parse", "--path-format=absolute",
                            "--git-common-dir"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            return pathlib.Path(r.stdout.strip()).parent / ".beads"
    except (OSError, subprocess.SubprocessError):
        pass
    return project / ".beads"


def weekly_due(project, declined, today):
    """With a recorded no: True when the notice has not shown for NOTICE_EVERY_DAYS days,
    counting from the no itself, and stamps today when it is. The stamp lives in the git
    directory: it is this machine's, changes weekly, and must never dirty the working tree.
    Without a git directory, or if the stamp cannot be read or written, the notice shows,
    since being too loud is the safe failure here."""
    since = datetime.date.fromisoformat(declined)
    folder = git_dir(project)
    stamp = folder / NOTICE_SHOWN if folder else None
    try:
        if stamp and stamp.is_file():
            since = max(since, datetime.date.fromisoformat(stamp.read_text(encoding="utf-8").strip()))
    except (OSError, ValueError):
        pass
    if (today - since).days < NOTICE_EVERY_DAYS:
        return False
    try:
        if stamp:
            stamp.write_text(today.isoformat() + "\n", encoding="utf-8")
    except OSError:
        pass
    return True


def board_notice(project, today=None):
    """One line for the SessionStart hook while the board is off, else None. Only looks at
    the lock and PATH, so it stays fast; `majles board` does the full check. Setup handles
    the board itself, so a project still being set up gets no notice. Off because something
    is missing, it shows on every session; off on purpose (a recorded no), once a week."""
    if (project / SETUP_GUIDE).exists():
        return None
    lock = load_lock(project)
    if "beads" not in lock.get("modules", []):
        off = f"The board is off: the beads module is disabled. Turn it on: {SELF} board"
    elif not shutil.which("bd"):
        off = f"The board is off: bd is not installed. Turn it on: {SELF} board"
    elif not shutil.which("bdui"):
        off = f"The board view is off: beads-ui is not installed. Turn it on: {SELF} board"
    else:
        return None
    declined = lock.get(DECLINED)
    if not declined:
        return off
    try:
        due = weekly_due(project, declined, today or datetime.date.today())
    except ValueError:  # a hand-edited date: be loud rather than silent
        return off
    if not due:
        return None
    return (f"The board is off on purpose (since {declined}). This shows once a week. "
            f"Turn it on any time: {SELF} board")


def cmd_board_off(project, today=None):
    """Record that the project goes without the board on purpose, with the date, in its
    lock. Removes nothing: `majles disable beads` turns the module off."""
    today = today or datetime.date.today()
    lock = load_lock(project)
    lock[DECLINED] = today.isoformat()
    save_lock(project, lock)
    print(f"Recorded in {LOCK}: the board is off on purpose, as of {today.isoformat()}.")
    print(f"Each session start says so once a week, not every session. Turn it on any time: {SELF} board")
    return 0


def cmd_board(bp, project, system=None):
    """Check bd, Node and beads-ui, say what is missing and how to install it, and turn the
    beads module on once bd is there, clearing a recorded no. Exit 0 only when the whole
    board works."""
    system = system or platform.system()
    lock = load_lock(project)
    parts = board_parts()
    if parts[0].ok and DECLINED in lock:
        del lock[DECLINED]
        save_lock(project, lock)
        print(f"Cleared the recorded no to the board in {LOCK}: while any part is still "
              "missing, each session start says so again.")
        print()
    print(textwrap.fill(BOARD_WHY, 88))
    print()
    for part in parts:
        print(f"  {'present' if part.ok else 'missing'}  {part.label}: {part.found}")
        if not part.ok:
            for line in install_lines(part.install, system):
                print(f"             {line}")
    print()
    bd_ok = parts[0].ok
    module_on = "beads" in lock.get("modules", [])
    if not module_on and bd_ok:
        cmd_enable(bp, "beads", project)
        print("Add `beads.md` to the rules list in CLAUDE.md.")
        module_on = True
    elif not module_on:
        print("The beads module stays off until bd is installed.")
    if module_on and bd_ok and not queue_dir(project).is_dir():
        print("The queue is not set up yet. Run, with a short issue prefix such as the project's initials:")
        for line in QUEUE_SETUP:
            print(f"  {line}")
        print("Never a bare `bd init`: it turns off the guard on main (.claude/rules/beads.md).")
    if all(p.ok for p in parts) and module_on:
        print("The board works. Start it with: bdui start --port <port>, "
              "then open http://127.0.0.1:<port> (the port is in README.md).")
        return 0
    if bd_ok and module_on:
        print("The queue works, but the board view is off until Node and beads-ui are present.")
    else:
        print("The board is off until bd is present.")
    print(f"Install what is missing, then run {SELF} board again.")
    return 1


# ---------------------------------------------------------------- research


DEPTHS = ("Shallow", "Medium", "Deep")
MAX_OPEN = 4
MAX_QUESTIONS = 4
STALE_DAYS = 90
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


def section(lines, heading):
    """The lines under `## heading`, up to the next `## `."""
    out, inside = [], False
    for line in lines:
        if line.startswith("## "):
            inside = line[3:].strip().lower() == heading.lower()
            continue
        if inside:
            out.append(line)
    return out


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
    out += found + (uncited + lint_writing(project)[0] + lint_ui(project) if strict else [])
    # Before setup, placeholders are expected; after it (no setup block in CLAUDE.md), one left is a slip.
    if setup_done(project):
        out += [f"{f}: placeholder left after setup" for f in placeholders(project)]
    return out


def lint_ui(project):
    """Warnings for the screens, with the ui module on (majles/uilint.py); findings under --strict."""
    try:
        modules = load_lock(project).get("modules", [])
    except (MajlesError, ValueError, OSError):
        return []
    return uilint.lint_ui(project, modules)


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
# docs/assumptions.md registers every limit the team assumed (.claude/rules/assumptions.md).
# lint traces each limit to the developer's words (d-N) or an assumption (A-N), check names
# the ones still open, and `majles assumptions` lists them all (DECISIONS.md, entry 15).

REGISTER = "docs/assumptions.md"
ENTRY = re.compile(r"^##\s+A-(\d+)\.?\s+(.*)$")
A_ID = re.compile(r"\bA-\d+\b")
D_ID = re.compile(r"\bd-\d+\b")
DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
STATUSES = ("assumed", "confirmed", "lifted")
ENTRY_FIELDS = ("Status", "Assumed by", "Why", "Costs the user", "Enforced in", "To lift")
# A limit forbids, requires, caps or allows one way only. Four words find most of them; the
# heuristic is kept this simple on purpose, and a false alarm is fixed by citing a source.
LIMIT = re.compile(r"\b(never|must|only|at most)\b", re.I)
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
    """The entries of docs/assumptions.md, oldest first: dicts with the id, the limit, the
    line the entry starts on, its status and its `Key: value` lines. [] with no register."""
    path = project / REGISTER
    if not path.is_file():
        return []
    entries, current = [], None
    for n, line in unfenced(read_lines(path)):
        m = ENTRY.match(line)
        if m:
            current = {"id": f"A-{m.group(1)}", "limit": m.group(2).strip(), "line": n, "lines": []}
            entries.append(current)
        elif line.startswith("#"):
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


def lint_register(entries):
    """What each entry of the register is missing."""
    out, seen = [], set()
    for e in entries:
        where = f"{REGISTER}:{e['line']}: {e['id']}"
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
    return out


def limit_files(project):
    """The rules the project wrote (not Majles's shared ones, which it can detach), the
    ADRs and the specs: where a limit is set in words."""
    shared = set(load_lock(project).get("files", {})) if has_lock(project) else set()
    rules = [p for p in sorted((project / ".claude" / "rules").glob("*.md"))
             if p.relative_to(project).as_posix() not in shared]
    adrs = sorted((project / "docs" / "adr").glob("[0-9][0-9][0-9][0-9]-*.md"))
    specs = [p for p in sorted((project / "docs" / "specs").glob("*.md")) if p.name != "README.md"]
    return rules + adrs + specs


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


def trace(project):
    """(findings, warnings): where the project's limits came from.

    A cited A-N that is not in the register, or was lifted, is a finding. A limit word in
    a paragraph that cites no d-N or A-N, and a marker with no A-N, are warnings, and
    findings under `lint --strict`. Limits are not traced while SETUP.md is still there,
    since setup is still writing the project's own files."""
    entries = register(project)
    found = lint_register(entries)
    status = {e["id"]: e["status"] for e in entries}
    warnings = []

    def cited(where, ids):
        for i in ids:
            if i not in status:
                found.append(f"{where}: cites {i}, which is not in {REGISTER}")
            elif status[i] == "lifted":
                found.append(f"{where}: cites {i}, which was lifted; remove the limit here")

    for path in limit_files(project):
        rel, lines = path.relative_to(project).as_posix(), read_lines(path)
        for n, line in unfenced(lines):
            cited(f"{rel}:{n}", A_ID.findall(line))
        if (project / SETUP_GUIDE).exists():
            continue
        for n, text in units(lines):
            word = LIMIT.search(text)
            if word and not A_ID.search(text) and not D_ID.search(text):
                warnings.append(f"{rel}:{n}: \"{word.group(0)}\" cites no d-N or A-N: {text[:70]}")
    for rel, n, text in markers(project):
        for m in MARKER.finditer(text):
            if m.group(1):
                cited(f"{rel}:{n}", [m.group(1)])
            else:
                warnings.append(f"{rel}:{n}: ASSUMPTION( with no id: write ASSUMPTION(A-N: why)")
    return found, warnings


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
    lines.append(f"List them: {SELF} assumptions")
    return "\n".join(lines)


def cmd_assumptions(project, today=None):
    if not project.is_dir():
        raise MajlesError(f"{project} is not a directory")
    entries = register(project)
    if not entries:
        print(f"{project.name}: nothing assumed yet ({REGISTER})")
        return 0
    today = today or datetime.date.today()
    heads = {"assumed": "Assumed, waiting for the developer", "confirmed": "Confirmed by the developer",
             "lifted": "Lifted"}
    for status in (*STATUSES, None):
        group = [e for e in entries if (e["status"] if e["status"] in STATUSES else None) == status]
        if status is None and not group:
            continue
        print(f"{heads.get(status, 'No valid status (see majles lint)')} ({len(group)})")
        for e in group:
            when = age(e, today) if status == "assumed" else (field(e["lines"], "Decided") or "not decided")
            print(f"  {e['id']}  {when}  {e['limit']}")
    return 0


SETUP_GUIDE = "SETUP.md"  # the setup procedure, shipped once; its examples are not placeholders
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


def cmd_lint(project, strict=False):
    if not project.is_dir():
        raise MajlesError(f"{project} is not a directory")
    findings = lint(project, strict)
    unwritten, info = lint_writing(project)
    warnings = [] if strict else trace(project)[1] + unwritten + lint_ui(project)
    for f in findings:
        print(f)
    for w in warnings:
        print(f"warning: {w}")
    for i in info:
        print(f"info: {i}")
    if not findings and not warnings:
        print(f"{project.name}: clean")
    return 1 if findings else 0


def cmd_research_find(words, root=None, today=None):
    """List earlier research whose request title or decision matches every word."""
    today = today or datetime.date.today()
    root = root or projects_root()
    words = [w.lower() for w in words]
    hits = []
    for task in root.glob("*/docs/research/*"):
        if not task.is_dir():
            continue
        title, text = "", []
        if (task / "request.md").exists():
            lines = read_lines(task / "request.md")
            title = next((l[2:].strip() for l in lines if l.startswith("# ")), "")
            title = re.sub(r"^Research request:\s*", "", title, flags=re.I)
            text.append(title)
        if (task / "decision.md").exists():
            lines = read_lines(task / "decision.md")
            text += section(lines, "The decision")
            if not title:
                title = next((re.sub(r"^Decision:\s*", "", l[2:].strip()) for l in lines
                              if l.startswith("# ")), "")
        haystack = " ".join(text).lower()
        if haystack and all(w in haystack for w in words):
            m = re.match(r"\d{4}-\d{2}-\d{2}", task.name)
            hits.append((m.group(0) if m else "????-??-??", task, title or task.name))
    if not hits:
        print("No earlier research matches.")
        return 1
    home = str(pathlib.Path.home())
    for date, task, title in sorted(hits, key=lambda h: (h[0], str(h[1])), reverse=True):
        try:
            stale = (today - datetime.date.fromisoformat(date)).days > STALE_DAYS
        except ValueError:
            stale = True
        path = str(task).replace(home, "~", 1) + "/"
        print(f"{date}  {path}  {title}{'  stale' if stale else ''}")
    return 0


PROJECT_HELP = "the project folder (default: the current folder)"


def build_parser():
    """The command line: every command and flag, each with one line of help."""
    ap = argparse.ArgumentParser(prog="majles", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"majles {__version__}")
    ap.add_argument("--root", help="the directory that holds your projects "
                    f"(default: ${ROOT_ENV}, else the current directory)")
    sub = ap.add_subparsers(dest="cmd", required=True, title="commands", metavar="<command>")

    def command(name, text, project=True):
        p = sub.add_parser(name, help=text, description=text)
        if project:
            p.add_argument("project", nargs="?", help=PROJECT_HELP)
        return p

    def apply_and_diff(p):
        p.add_argument("--apply", action="store_true", help="write the changes (without it, only show them)")
        p.add_argument("--diff", action="store_true", help="also show each change line by line")

    p = command("new", "create a new project from the template", project=False)
    p.add_argument("slug", help="the project's name, such as my-idea, or a path ending in it")
    p.add_argument("--tools", default="claude", metavar="NAMES",
                   help=f"the agent tools it is worked on in, separated by commas: {', '.join(tools.ADAPTERS)} "
                        "(default: claude)")
    workspace_help = "a workspace that runs ongoing workstreams, only some of them built, instead of one product"
    p.add_argument("--workspace", action="store_true", help=workspace_help)
    p = command("adopt", "bring an existing project under Majles")
    p.add_argument("--modules", default=",".join(DEFAULT_MODULES),
                   help=f"the modules to turn on, separated by commas (default: {','.join(DEFAULT_MODULES)})")
    p.add_argument("--workspace", action="store_true", help=workspace_help)
    apply_and_diff(p)
    for name, text in (("enable", "turn a module on"), ("disable", "turn a module off")):
        p = command(name, text, project=False)
        p.add_argument("module", help="the module's name: ui, i18n, content, ai, legal or beads")
        p.add_argument("project", nargs="?", help=PROJECT_HELP)
    p = command("sync", "bring a project's shared files up to date with the template")
    apply_and_diff(p)
    p.add_argument("--all", action="store_true", help="sync every project in the folder that holds your projects")
    p.add_argument("--take", action="append", default=[], metavar="PATH",
                   help="replace this file with the template's version even if it was edited here "
                        "(repeat for more files)")
    p = command("check", "say if the project has updates or lint findings; the session-start hook runs this")
    p.add_argument("--for", dest="tool", default="claude", choices=["claude", *tools.HOOK_CONTEXT_KEY],
                   help="print the notice in this tool's hook format (default: claude)")
    p.add_argument("--prompt", action="store_true",
                   help="for the prompt hook: after an automatic update, remind the session to restart")
    p = command("autoupdate", "show, or turn on or off, automatic updates for this project", project=False)
    p.add_argument("words", nargs="*", metavar="[on|off] [project]",
                   help="nothing to show the choice; on or off to record it; then the project folder "
                        "(default: the current folder)")
    p = command("board", "check what the work board needs, say what is missing, and turn it on")
    p.add_argument("--off", action="store_true", help="record that this project goes without the board on purpose")
    p = command("detach", "make a shared file this project's own, so sync leaves it alone", project=False)
    p.add_argument("path", help="the shared file, such as .claude/rules/git.md")
    p.add_argument("project", nargs="?", help=PROJECT_HELP)
    p = command("lint", "check the project's rules, research, decisions and limits")
    p.add_argument("--strict", action="store_true", help="fail on a limit or marker with no source")
    command("assumptions", "list the limits the team assumed, by status, with their age")
    command("placeholders", "list the placeholders still to fill in the files the project owns")
    p = command("research-find", "find earlier research in every project", project=False)
    p.add_argument("words", nargs="+", help="words that must all appear in the research")
    command("migrate", "move a project made before the rename onto Majles")
    command("doctor", "check this machine and the project for what Majles needs; each problem comes with its fix")
    p = command("done-check", "check the evidence that a slice or pull request is done; exit 1 if any is missing",
                project=False)
    p.add_argument("target", help="the slice, such as slice-1, or a pull request number")
    p.add_argument("project", nargs="?", help=PROJECT_HELP)
    p.add_argument("--pr", type=int, help="the slice's last pull request (default: the current branch's)")
    p.add_argument("--tests", metavar="DIR", help="the tester's folder (default: the one that holds try-it.md)")
    p.add_argument("--checked-by-hand", action="append", default=[], metavar="ITEM",
                   help="an item it can't check here that the developer checked: "
                        + ", ".join(donecheck.KEYS.values()) + ", or all (repeat for more)")
    p = command("second-opinion", "send the critic's brief and a diff to another vendor's tool, after your yes",
                project=False)
    p.add_argument("target", help="a pull request number, or a git range such as main..my-branch")
    p.add_argument("project", nargs="?", help=PROJECT_HELP)
    p.add_argument("--tool", choices=list(secondopinion.TOOLS),
                   help="the tool to send it to (default: the first installed of " + ", ".join(secondopinion.TOOLS) + ")")
    p.add_argument("--yes", action="store_true", help="the developer said yes to sending what the preview shows")
    p = command("tools", "show the agent tools the project uses besides Claude Code, or add or remove one",
                project=False)
    p.add_argument("words", nargs="*", metavar="[add|remove <name>] [project]",
                   help="nothing to show the list; add or remove and a tool's name to change it; "
                        "then the project folder (default: the current folder)")
    p = command("usage", "show the plan usage the status line last recorded, and its age")
    p.add_argument("--check", action="store_true", help="exit 1 when a window is at the wrap-up threshold")
    p.add_argument("--statusline", action="store_true",
                   help="add the status line that records usage, if the project has none")
    p = command("resume", "resume an autonomous run after the usage limit resets", project=False)
    acts = p.add_subparsers(dest="action", required=True, metavar="<action>",
                            help="schedule, list, cancel or run")
    for name, text in (("schedule", "arm one job for the reset time plus 5 minutes"),
                       ("list", "show the job scheduled here"), ("cancel", "remove the job and its lock"),
                       ("run", "what the job runs; checks, then resumes the session once")):
        a = acts.add_parser(name, help=text, description=text)
        a.add_argument("project", nargs="?", help=PROJECT_HELP)
        if name == "schedule":
            a.add_argument("--session", help="the session to resume (default: the one the status line recorded)")
            a.add_argument("--at", help="the reset: the limit message, a time such as 3:40am, ISO 8601 or Unix "
                                        "seconds (default: the recorded reset)")
            a.add_argument("--permission-mode", choices=usage.MODES,
                           help="no wider than the run's own (default: the run's own, else default)")
    for p in sub.choices.values():  # --root is accepted after the command too
        p.add_argument("--root", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    return ap


def command_names():
    """Every command this majles has: doctor checks that the majles on the PATH lists them all."""
    sub = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    return set(sub.choices)


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    root = projects_root(a.root)
    if a.cmd == "check" and a.prompt:  # every prompt: cheap and offline, so no template is read
        return autoupdate.cmd_prompt(resolve_project(a.project))
    try:
        BP = default_source() if a.cmd not in ("detach", "lint", "placeholders", "research-find", "migrate",
                                                 "assumptions", "doctor", "usage", "resume", "done-check",
                                                 "second-opinion") else None
        if a.cmd == "new":
            return cmd_new(BP, a.slug, root, a.tools, KINDS[a.workspace])
        if a.cmd == "adopt":
            mods = [m.strip() for m in a.modules.split(",") if m.strip()]
            return cmd_adopt(BP, resolve_project(a.project), mods, a.apply, a.diff, KINDS[a.workspace])
        if a.cmd == "enable":
            return cmd_enable(BP, a.module, resolve_project(a.project))
        if a.cmd == "disable":
            return cmd_disable(BP, a.module, resolve_project(a.project))
        if a.cmd == "sync":
            if a.all:
                return cmd_sync_all(BP, a.apply, a.diff, root)
            return cmd_sync(BP, resolve_project(a.project), a.apply, a.diff, a.take)
        if a.cmd == "check":
            return cmd_check(BP, resolve_project(a.project), a.tool)
        if a.cmd == "autoupdate":
            words = list(a.words)
            state = words.pop(0) if words and words[0] in ("on", "off") else None
            if len(words) > 1:
                ap.error(f"autoupdate: too many arguments: {' '.join(words)}")
            return autoupdate.cmd_autoupdate(BP, resolve_project(words[0] if words else None), state)
        if a.cmd == "board":
            if a.off:
                return cmd_board_off(resolve_project(a.project))
            return cmd_board(BP, resolve_project(a.project))
        if a.cmd == "detach":
            return cmd_detach(resolve_project(a.project), a.path)
        if a.cmd == "lint":
            return cmd_lint(resolve_project(a.project), a.strict)
        if a.cmd == "assumptions":
            return cmd_assumptions(resolve_project(a.project))
        if a.cmd == "placeholders":
            return cmd_placeholders(resolve_project(a.project))
        if a.cmd == "research-find":
            return cmd_research_find(a.words, root)
        if a.cmd == "migrate":
            return cmd_migrate(resolve_project(a.project))
        if a.cmd == "doctor":
            return doctor.cmd_doctor(None, resolve_project(a.project), command_names())
        if a.cmd == "done-check":
            return donecheck.cmd_done_check(resolve_project(a.project), a.target, a.pr, a.tests,
                                            a.checked_by_hand)
        if a.cmd == "second-opinion":
            return secondopinion.cmd_second_opinion(resolve_project(a.project), a.target, a.tool, a.yes)
        if a.cmd == "tools":
            words = list(a.words)
            action = words.pop(0) if words and words[0] in ("add", "remove") else None
            name = words.pop(0) if action and words else None
            if len(words) > 1:
                ap.error(f"tools: too many arguments: {' '.join(words)}")
            return tools.cmd_tools(BP, resolve_project(words[0] if words else None), action, name)
        if a.cmd == "usage":
            return usage.cmd_usage(resolve_project(a.project), a.check, a.statusline)
        if a.cmd == "resume":
            project = resolve_project(a.project)
            if a.action == "schedule":
                return usage.cmd_resume_schedule(project, a.session, a.at, a.permission_mode)
            return {"list": usage.cmd_resume_list, "cancel": usage.cmd_resume_cancel,
                    "run": usage.cmd_resume_run}[a.action](project)
    except MajlesError as e:
        print(f"majles: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
