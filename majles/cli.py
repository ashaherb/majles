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
import hashlib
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

from . import __version__, autoupdate, donecheck, secondopinion, tools, uilint, usage, whatsnew

BP_ROOT = pathlib.Path(__file__).resolve().parent.parent  # the checkout, when run from one
PACKAGED = pathlib.Path(__file__).resolve().parent / "template"  # the template, in a built wheel
MANIFEST = "majles/manifest.txt"
LOCK = ".majles.json"
# Compatibility with projects made under the earlier names: "boilerplate", then "Majlis".
LEGACY_MANIFESTS = ("majlis/manifest.txt", "boilerplate/manifest.txt")  # where the manifest sat at older commits
LEGACY_LOCKS = (".majlis.json", ".boilerplate.json")  # newest first
# The old SessionStart hooks: the boilerplate script by its path, then the `majlis` command.
LEGACY_HOOK_MARKS = ("/boilerplate/", "majlis check")
RENAMED = {  # old dest -> new dest
    ".claude/rules/boilerplate.md": ".claude/rules/majles.md",
    ".claude/rules/majlis.md": ".claude/rules/majles.md",
}
# Modules Majles no longer ships, with the shared files each one installed. Sync keeps
# those files as the project's own (detached) and turns the module off; it never deletes them.
RETIRED = {"studio": (".claude/agents/studio.md", ".claude/rules/studio.md")}
# The conflict for a shared or generated file the project deleted. Sync names the way to keep
# it gone (`majles detach`, which works on a deleted file) and the way back (`--take`) (#3).
DELETED_HERE = "deleted in this project"
SETTINGS = ".claude/settings.json"
HOOK_MARK = "majles check"  # a hook containing this is Majles's
# The events Majles hooks in .claude/settings.json: the session notice, and the reminder to
# start a new session after an automatic update (autoupdate.PROMPT_HOOK_COMMAND).
HOOK_EVENTS = ("SessionStart", "UserPromptSubmit")
# The SessionStart hook in .claude/settings.json (a test keeps the two equal). It runs the
# `majles` command, else `python3 -m majles` (majles on PYTHONPATH only, as from a clone),
# else says in one line why update notices are off. It always exits 0: a hook must never
# break a session.
HOOK_NOT_FOUND = ("Majles update notices are off: the majles command was not found. "
                  "To turn them on, install it: pipx install majles")
HOOK_COMMAND = (
    'if command -v majles >/dev/null 2>&1; then majles check "$CLAUDE_PROJECT_DIR" 2>/dev/null; '
    'elif python3 -c "import majles" >/dev/null 2>&1; then python3 -m majles check "$CLAUDE_PROJECT_DIR" 2>/dev/null; '
    "else echo '" + json.dumps({"systemMessage": HOOK_NOT_FOUND}) + "'; fi; exit 0")
DEFAULT_MODULES = ["core", "ui", "beads"]
# What a project is, recorded in the lock as "kind": one product built in slices, or a
# workspace that runs ongoing workstreams, only some of them built (DECISIONS.md, entry 40).
# A lock without "kind" is a product. The template CLAUDE.md and SETUP.md hold a block per
# kind between marker lines; `variant` keeps the project's own and drops the markers.
KINDS = ("product", "workspace")
VARIANT_FILES = ("CLAUDE.md", "SETUP.md")
VARIANT_MARK = re.compile(r"<!-- (/?)(PRODUCT|WORKSPACE) -->")
SELF = "majles"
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
# The refs a lock may record (DECISIONS.md, entry 25). A commit is what `head` wrote: a hex
# object id. A version is a release number. Nothing else reaches git, and nothing that
# starts with "-", so a tampered lock cannot pass git an option. Both patterns are linear
# (no nested quantifiers), and the length is capped before matching, so a long value in a
# tampered lock cannot hang the session-start hook.
REF_MAX = 64
COMMIT_REF = re.compile(r"[0-9a-f]{7,64}")
VERSION_REF = re.compile(r"[0-9][0-9A-Za-z.+!-]{0,63}")


class MajlesError(Exception):
    """A problem the user must fix; printed without a traceback."""


# ---------------------------------------------------------------- the Majles checkout


def git(bp, *args):
    r = subprocess.run(["git", "-C", str(bp), *args], capture_output=True)
    if r.returncode:
        raise MajlesError(f"git {' '.join(args)} failed in {bp}: {r.stderr.decode().strip()}")
    return r.stdout


def head(bp):
    return git(bp, "rev-parse", "HEAD").decode().strip()


# `--end-of-options`, not `--`: for these commands `--` would make the revision a path.
def read_at(bp, commit, path):
    return git(bp, "show", "--end-of-options", f"{commit}:{path}")


def has_commit(bp, commit):
    return subprocess.run(
        ["git", "-C", str(bp), "cat-file", "-e", "--end-of-options", f"{commit}^{{commit}}"],
        capture_output=True,
    ).returncode == 0


def parse_manifest(text):
    """Return a list of (module, kind, src, dest)."""
    entries, module = [], None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            module = line[1:-1].strip()
            continue
        kind, _, rest = line.partition(" ")
        if kind not in ("shared", "once") or not rest.strip() or module is None:
            raise MajlesError(f"{MANIFEST}:{n}: expected 'shared|once <path>' under a [module]")
        src, arrow, dest = rest.strip().partition("->")
        src, dest = src.strip(), (dest.strip() if arrow else src.strip())
        entries.append((module, kind, src, dest))
    return entries


def manifest_at(bp, commit):
    return GitSource(bp).manifest(commit)


# A full object id, SHA-1 or SHA-256. Only these name one commit for good, so only these are cached.
FULL_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def blobs_at(bp, commit):
    """Every file at a commit, {path: bytes}, read with two git processes instead of one per file.

    `cat-file --batch` returns each blob exactly as committed, as `git show` does. `git archive`
    would be one process, but it applies `core.autocrlf` and `export-*` attributes, including
    ones in `.git/info/attributes`, so its bytes can differ from `git show` on some machines.
    """
    listing = git(bp, "ls-tree", "-r", "-z", "--full-tree", "--end-of-options", commit)
    paths = {}  # object id -> the paths that hold it
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        meta, _, path = entry.partition(b"\t")
        _mode, kind, oid = meta.split(b" ")
        if kind == b"blob":  # a submodule is a commit, and `git show` cannot read it as a file
            paths.setdefault(oid, []).append(os.fsdecode(path))
    r = subprocess.run(["git", "-C", str(bp), "cat-file", "--batch"],
                       input=b"".join(oid + b"\n" for oid in paths), capture_output=True)
    if r.returncode:
        raise MajlesError(f"git cat-file --batch failed in {bp}: {r.stderr.decode().strip()}")
    out, at, files = r.stdout, 0, {}
    for oid, held in paths.items():
        header_end = out.index(b"\n", at)
        got, kind, size = out[at:header_end].split(b" ")
        if got != oid or kind != b"blob":
            raise MajlesError(f"git cat-file --batch in {bp}: expected blob {oid.decode()}")
        start = header_end + 1
        data = out[start:start + int(size)]
        for path in held:
            files[path] = data
        at = start + int(size) + 1  # each blob ends with a newline of its own
    return files


class GitSource:
    """The template at commits of a Majles git checkout. The lock records a commit."""

    kind = "commit"

    def __init__(self, root):
        self.root = pathlib.Path(root)
        # The files of each full commit id read so far. One instance serves one command, so a
        # long-lived process never holds a stale tree, and a commit's files never change.
        self._trees = {}

    def current(self):
        return head(self.root)

    def _tree(self, ref):
        """All files at `ref` when it is a full commit id, read once; else None."""
        if not FULL_ID.fullmatch(ref):
            return None
        if ref not in self._trees:
            try:
                self._trees[ref] = blobs_at(self.root, ref)
            except (MajlesError, ValueError):
                self._trees[ref] = None  # `read_at` then reads each file, and words any error as before
        return self._trees[ref]

    def read(self, ref, path):
        tree = self._tree(ref)
        if tree is not None and path in tree:
            return tree[path]
        return read_at(self.root, ref, path)

    def manifest(self, ref):
        for path in (MANIFEST, *LEGACY_MANIFESTS):
            try:
                return parse_manifest(self.read(ref, path).decode())
            except MajlesError:
                continue  # a commit from before a rename keeps its manifest elsewhere
        raise MajlesError(f"no manifest at {ref}")

    def has(self, ref):
        return has_commit(self.root, ref)

    def label(self, ref):
        return ref[:7]

    def describe(self):
        return str(self.root).replace(str(pathlib.Path.home()), "~")


class PackageSource:
    """The template packaged with an installed Majles. It holds one version only,
    so it can read files at that version and no other. The lock records the version."""

    kind = "version"

    def __init__(self, root, version=__version__):
        self.root, self.version = pathlib.Path(root), version

    def current(self):
        return self.version

    def read(self, ref, path):
        if ref != self.version:
            raise MajlesError(f"this project is on Majles {ref}, and the installed Majles is {self.version}. "
                              f"Run `{SELF} sync --apply` first, or install majles=={ref}.")
        return inside(self.root, path, "the Majles template").read_bytes()

    def manifest(self, ref):
        return parse_manifest(self.read(ref, MANIFEST).decode())

    def has(self, ref):
        return ref == self.version

    def label(self, ref):
        return ref

    def describe(self):
        return "majles package"


def as_source(bp):
    """A source from a path: a git checkout is read by commit, anything else as a packaged template."""
    if isinstance(bp, (GitSource, PackageSource)):
        return bp
    bp = pathlib.Path(bp)
    return GitSource(bp) if (bp / ".git").exists() else PackageSource(bp)


def default_source():
    """The checkout this module runs from, else the template packaged with it."""
    if (BP_ROOT / ".git").exists() and (BP_ROOT / MANIFEST).is_file():
        return GitSource(BP_ROOT)
    if (PACKAGED / MANIFEST).is_file():
        return PackageSource(PACKAGED)
    if (BP_ROOT / MANIFEST).is_file():  # a source tree without git, such as an unpacked sdist
        return PackageSource(BP_ROOT)
    raise MajlesError(f"no template found: neither a git checkout at {BP_ROOT} nor a packaged one at {PACKAGED}")


def recorded(lock):
    """(kind, ref) of what the project last synced to: a version, or a commit. A ref of any
    other shape is refused here, before it can reach git (DECISIONS.md, entry 25)."""
    if "version" in lock:
        kind, ref, shape = "version", lock["version"], VERSION_REF
    else:
        kind, ref, shape = "commit", lock.get("commit"), COMMIT_REF
    if ref is not None and not (isinstance(ref, str) and len(ref) <= REF_MAX and shape.fullmatch(ref)):
        raise MajlesError(f"{LOCK} records {kind} {ref!r}, which is not a valid Majles {kind} "
                          f"(expected {'a hex commit id' if kind == 'commit' else 'a release number'}). "
                          "Nothing was changed. Check the lock in git history and restore it.")
    return kind, ref


def lock_ref(src, lock):
    """The project's recorded ref if `src` can read it, else None (it was synced from the other kind)."""
    kind, ref = recorded(lock)
    return ref if kind == src.kind else None


def recorded_label(lock):
    kind, ref = recorded(lock)
    return (ref or "?")[:7] if kind == "commit" else ref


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


def digest(data):
    return hashlib.sha256(data).hexdigest()


def lock_path(project):
    """The project's lock file: .majles.json, or the pre-rename name while it is not migrated."""
    if not (project / LOCK).exists():
        for old in LEGACY_LOCKS:
            if (project / old).exists():
                return project / old
    return project / LOCK


def has_lock(project):
    return lock_path(project).exists()


def load_lock(project):
    path = lock_path(project)
    if not path.exists():
        raise MajlesError(f"{project} has no {LOCK}: it was not created with Majles")
    return json.loads(path.read_text(encoding="utf-8"))


def inside(root, rel, where="the project"):
    """`root / rel` for a path read from the lock or a manifest, or a MajlesError if it is
    unsafe: empty, absolute, with a `.`, `..` or empty part, into `.git` (any case, as written
    or once resolved), through a symlink loop or a file, onto a folder, or resolving, symlinks
    followed, outside `root`. Checked before any read, write or unlink, so a tampered lock
    cannot touch files elsewhere, and a sync never fails halfway through (DECISIONS.md, entry 25)."""
    def refuse(why):
        return MajlesError(f"refused the path {rel!r} from {LOCK} or the manifest: {why}. "
                           f"Nothing was changed. Fix or remove that entry.")
    if not isinstance(rel, str) or not rel.strip():
        raise refuse("it names no file")
    if os.path.isabs(rel) or pathlib.PurePath(rel).anchor:
        raise refuse(f"it is absolute, so it can point outside {where}")
    parts = rel.replace("\\", "/").split("/")
    if ".." in parts:
        raise refuse(f"it uses '..', so it can point outside {where}")
    if "." in parts or "" in parts:
        raise refuse("it has a '.' or an empty part, so it does not name one file plainly")
    if any(part.lower() == ".git" for part in parts):
        raise refuse("it is inside .git, which Majles never writes")
    base = pathlib.Path(root).resolve()
    candidate = base / rel
    try:
        target = candidate.resolve(strict=True)
    except FileNotFoundError:
        target = candidate.resolve()  # not there yet (or a dangling link): nothing to loop
    except (OSError, ValueError, RuntimeError) as e:  # a symlink loop, a file used as a folder, a NUL
        raise refuse(f"it cannot be resolved ({e.__class__.__name__})") from None
    if target == base:
        raise refuse(f"it names {where} itself, not a file in it")
    if base not in target.parents:
        raise refuse(f"a symlink on its way leads outside {where}, to {target}")
    if any(part.lower() == ".git" for part in target.relative_to(base).parts) or in_git_dir(root, target):
        raise refuse("a symlink on its way leads into .git, which Majles never writes")
    if target.is_dir():
        raise refuse("it is a folder, not a file")
    return pathlib.Path(root) / rel


def in_git_dir(root, target):
    """True when `target` (resolved) is inside the git directory of the repo at `root`,
    wherever that directory is (a worktree's `.git` file points elsewhere)."""
    try:
        found = git_dir(pathlib.Path(root))
    except (OSError, ValueError, UnicodeDecodeError):
        return False
    if found is None:
        return False
    found = found.resolve()
    return target == found or found in target.parents


def check_lock_paths(project, lock, entries=()):
    """Refuse the whole command if any path in the lock or in these manifest entries could
    reach outside the project. Run before anything is read or written."""
    paths = [*lock.get("files", {}), *lock.get("once", []), *lock.get("detached", [])]
    paths += [dest for _, _, _, dest in entries]
    for rel in paths:
        inside(project, rel)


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


def save_lock(project, lock):
    lock_path(project).write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write(project, dest, data):
    p = project / dest
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    if dest.startswith(".githooks/"):
        p.chmod(0o755)  # git silently skips a hook that is not executable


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


def enclosing_project(path):
    """The nearest folder above `path` that is a Majles project (it has a lock file), or None."""
    for folder in path.parents:
        if has_lock(folder):
            return folder
    return None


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


def session_hooks(settings, event="SessionStart"):
    """The hook groups for `event` in parsed settings. ValueError if they are not shaped
    the way Claude Code reads them, so nothing is merged into a file we do not understand."""
    if not isinstance(settings, dict):
        raise ValueError("it is not a JSON object")
    hooks = settings.get("hooks", {})
    groups = hooks.get(event, []) if isinstance(hooks, dict) else None
    if not isinstance(groups, list) or not all(
            isinstance(g, dict) and isinstance(g.get("hooks", []), list)
            and all(isinstance(h, dict) for h in g.get("hooks", [])) for g in groups):
        raise ValueError("its hooks are not in the usual shape")
    return groups


def majles_hooks(groups):
    return [h for g in groups for h in g.get("hooks", []) if HOOK_MARK in str(h.get("command", ""))]


def merge_session_hook(ours, template):
    """The project's settings.json (bytes) with each of the template's Majles hooks
    (HOOK_EVENTS) added where it has none, and a Majles hook's `timeout` raised to the
    template's where it is lower; every other entry kept. None when nothing changes.
    ValueError when the file cannot be merged safely: not valid JSON, or hooks in a shape
    we do not know."""
    try:
        settings = json.loads(ours.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("it is not valid JSON") from None
    theirs, changed = json.loads(template), False
    for event in HOOK_EVENTS:
        groups, wanted = session_hooks(settings, event), session_hooks(theirs, event)
        have = majles_hooks(groups)
        if wanted and not have:
            settings.setdefault("hooks", {}).setdefault(event, []).extend(wanted)
            changed = True
            continue
        limits = [h["timeout"] for h in majles_hooks(wanted) if isinstance(h.get("timeout"), (int, float))]
        for hook in have:  # a time limit set lower than Majles needs, such as 10 seconds before autoupdate
            if limits and isinstance(hook.get("timeout"), (int, float)) and hook["timeout"] < max(limits):
                hook["timeout"] = max(limits)
                changed = True
    return (json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode("utf-8") if changed else None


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
# in its lock, and then hears about it once a week instead (entry 13).

BD_VERSION = "1.3.4"  # the tested release SETUP.md pins; never 1.2.1
BD_BAD_VERSION = "1.2.1"  # published by accident; it migrates the database so other versions refuse it
BD_BAD_NOTE = (f"{BD_BAD_VERSION}, a release published by accident that breaks the queue for "
               "other versions: uninstall it")
NODE_MAJOR = 22  # beads-ui, and bd from npm, need Node 22 or later
NODE_DOWNLOAD = "https://nodejs.org/en/download"  # the official page; nothing is piped into a shell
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


def tool_output(*cmd):
    """The first line a tool prints, or None if it cannot be run. Never raises."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    lines = (r.stdout or r.stderr).strip().splitlines()
    return lines[0].strip() if r.returncode == 0 and lines else None


def node_major(text):
    m = re.match(r"v?(\d+)\.", text or "")
    return int(m.group(1)) if m else None


def install_lines(part, system):
    """The commands that install one part of the board, on macOS or Linux."""
    mac = system == "Darwin"
    if part == "bd":
        npm = f"npm i -g @beads/bd@{BD_VERSION}"
        binary = (f"or the release binary, checked against its checksums.txt: "
                  f"https://github.com/gastownhall/beads/releases/tag/v{BD_VERSION}")
        if mac:
            return ["brew install beads", f"or, with Node {NODE_MAJOR} or later: {npm}", binary]
        return [f"{npm}   (needs Node {NODE_MAJOR} or later)", "or, with Homebrew: brew install beads", binary]
    if part == "node":
        download = f"or the official download: {NODE_DOWNLOAD}"
        if mac:
            return ["brew install node", download]
        return [f"your distribution's package manager, if its Node is {NODE_MAJOR} or later "
                "(check with: node --version)", download]
    return ["npm i -g beads-ui",
            "on a permission error, never sudo: npm i -g --prefix ~/.local beads-ui"]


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


def git_dir(project):
    """The repository's shared git directory, read from the files alone (no subprocess, so
    the hook stays fast). Worktrees resolve to the main checkout's. None outside git."""
    dot = project / ".git"
    if dot.is_dir():
        return dot
    if not dot.is_file():
        return None
    m = re.match(r"gitdir:\s*(.+)", dot.read_text(encoding="utf-8").strip())
    if not m:
        return None
    own = (project / m.group(1).strip()).resolve()
    common = own / "commondir"
    if common.is_file():
        return (own / common.read_text(encoding="utf-8").strip()).resolve()
    return own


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


# ---------------------------------------------------------------- doctor
#
# `majles doctor` checks this machine, and the project when run in one (DECISIONS.md,
# entry 28). Each check prints one plain line, pass, warn or fail, and each problem the
# command that fixes it. Only a fail exits non-zero. It never names an account or an
# address of its own: it compares what the project records (git-account.md, the remote,
# the git config) with what gh and git report. Only `gh auth status` may use the network.
# In a project whose code is not on GitHub, the GitHub checks print info instead (entry 31).

PYTHON_MIN = (3, 10)
GIT_MIN = (2, 24)  # sync passes git `--end-of-options` (entry 25)
CLAUDE_INSTALL = "https://docs.claude.com/en/docs/claude-code"
GIT_INSTALL = "https://git-scm.com/downloads"
GH_INSTALL = "https://cli.github.com"
PYTHON_INSTALL = "https://www.python.org/downloads/"
GIT_ACCOUNT = ".claude/rules/git-account.md"  # where setup records the project's account
GH_HOST = "github.com"
OFF_GITHUB = {"other": "this project's code is on a host other than GitHub",  # recorded_host's values
              "local": "this project's code lives on this computer only"}
REINSTALL = {"uv": "uv tool install --force --reinstall --no-cache majles",
             "pipx": "pipx install --force majles"}
UNINSTALL = {"uv": "uv tool uninstall majles", "pipx": "pipx uninstall majles"}
FROM_CHECKOUT = "   (installed from a checkout: its path in place of the last word)"
NOREPLY = re.compile(r"(?:\d+\+)?([^@\s]+)@users\.noreply\.github\.com", re.I)

Finding = collections.namedtuple("Finding", "status text fix", defaults=((),))
Account = collections.namedtuple("Account", "host login active ok")


def run_tool(*cmd, cwd=None, timeout=10):
    """The finished process for a tool, or None if it cannot be run. Never raises."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    except (OSError, subprocess.SubprocessError):
        return None


def version_of(text):
    """The first x.y or x.y.z in a tool's output, as a tuple of ints, or None."""
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(g or 0) for g in m.groups()) if m else None


def dotted(version):
    return ".".join(map(str, version))


def command_names():
    """Every command this majles has."""
    sub = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    return set(sub.choices)


def listed_commands(help_text):
    """The commands another majles lists in its --help: a {a,b} group, or one per line."""
    names = set()
    for group in re.findall(r"\{([a-z,-]+)\}", help_text):
        names.update(group.split(","))
    names.update(re.findall(r"^\s{2,}([a-z][a-z-]*)(?=\s|$)", help_text, re.M))
    return names


def path_installs(name=SELF):
    """Every `name` executable on the PATH, in PATH order, one per real file."""
    seen, found = set(), []
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        exe = pathlib.Path(folder or ".") / name
        if folder and exe.is_file() and os.access(exe, os.X_OK):
            real = exe.resolve()
            if real not in seen:
                seen.add(real)
                found.append(exe)
    return found


def install_kind(path):
    """Which tool installed a majles executable, read from where it really lives: uv, pipx, or None."""
    real = pathlib.Path(path).resolve().as_posix()
    if "/uv/tools/" in real:
        return "uv"
    if "/pipx/" in real:
        return "pipx"
    return None


def managers_holding():
    """The install tools that hold a majles, from their own lists. Local only, no network."""
    held = []
    for kind, cmd in (("uv", ("uv", "tool", "list")), ("pipx", ("pipx", "list", "--short"))):
        if shutil.which(cmd[0]):
            r = run_tool(*cmd)
            if r and r.returncode == 0 and re.search(rf"^{SELF}\b", r.stdout, re.M):
                held.append(kind)
    return held


def doctor_python(version=None):
    v = tuple(version or sys.version_info)[:3]
    if v[:2] < PYTHON_MIN:
        return [Finding("fail", f"Python {dotted(v)} is too old: Majles needs {dotted(PYTHON_MIN)} or later.",
                        [f"install a newer Python: {PYTHON_INSTALL}"])]
    return [Finding("pass", f"Python {dotted(v)}")]


def doctor_majles(running=None):
    """Which majles is first on the PATH, whether it is this one, and whether a stale build
    or a second install hides behind the same version."""
    installs = path_installs()
    if not installs:
        return [Finding("warn", f"No {SELF} command on your PATH, so a new terminal will not find it, "
                                "and the session-start hook falls back to python3 -m majles.",
                        [f"pipx install {SELF}", f"or: uv tool install {SELF}"])]
    first = installs[0]
    kind = install_kind(first)
    fix = [REINSTALL[kind] + FROM_CHECKOUT] if kind else ["reinstall majles the way you installed it, with --force"]
    ours = command_names()
    running = pathlib.Path(running or sys.argv[0]).resolve()
    if first.resolve() == running:
        version, commands = __version__, ours
    else:
        said = tool_output(str(first), "--version")
        version = said.split()[-1] if said else None
        r = run_tool(str(first), "--help")
        commands = listed_commands(r.stdout) if r and r.returncode == 0 else set()
    where, lacking = shown(first), sorted(ours - commands)
    found = []
    if version is None:
        found.append(Finding("fail", f"The {SELF} first on your PATH ({where}) does not run.", fix))
    elif lacking and version == __version__:
        found.append(Finding("fail", f"The {SELF} on your PATH ({where}) says {version} but lacks "
                                     f"{', '.join(lacking)}: a stale build of the same version.", fix))
    elif version != __version__:
        found.append(Finding("warn", f"The {SELF} on your PATH ({where}) is {version}, and the one running "
                                     f"this check is {__version__}.", fix))
    else:
        found.append(Finding("pass", f"{SELF} {version}, first on your PATH at {where}"))
    held = managers_holding()
    if len(installs) > 1:
        others = ", ".join(shown(p) for p in installs[1:])
        found.append(Finding("warn", f"{len(installs)} different {SELF} commands are on your PATH. The first "
                                     f"one wins; the others ({others}) can take over if the PATH changes.",
                             [f"remove the ones you do not use: {others}"]))
    elif len(held) > 1:
        names = " and ".join(held)
        found.append(Finding("warn", f"Both {names} hold a {SELF}, and only one is on your PATH. The other can "
                                     "take its place after an upgrade or a reinstall.",
                             [UNINSTALL[k] for k in held if k != kind] or [UNINSTALL[held[-1]]]))
    else:
        found.append(Finding("pass", f"No second {SELF} install hides behind it"))
    return found


def doctor_claude():
    if not shutil.which("claude"):
        return [Finding("fail", "Claude Code is not installed: there is no claude command.",
                        [f"install it: {CLAUDE_INSTALL}"])]
    v = version_of(tool_output("claude", "--version"))
    if v is None:
        return [Finding("fail", "Claude Code is installed, but claude --version does not run.",
                        [f"reinstall it: {CLAUDE_INSTALL}"])]
    return [Finding("pass", f"Claude Code {dotted(v)}")]


def doctor_git(system):
    install = ["brew install git", "or: xcode-select --install"] if system == "Darwin" else [
        f"your distribution's package manager, or {GIT_INSTALL}"]
    if not shutil.which("git"):
        return [Finding("fail", "git is not installed.", install)]
    v = version_of(tool_output("git", "--version"))
    if v is None:
        return [Finding("warn", "git is installed, but its version could not be read.", ["git --version"])]
    if v[:2] < GIT_MIN:
        return [Finding("fail", f"git {dotted(v)} is too old: sync needs {dotted(GIT_MIN)} or later.", install)]
    return [Finding("pass", f"git {dotted(v)}")]


def gh_accounts():
    """Every account gh is signed in to, or None if gh cannot say. Reads `gh auth status
    --json hosts`, and the plain text where a gh is too old for --json."""
    r = run_tool("gh", "auth", "status", "--json", "hosts")
    if r is None:
        return None
    try:
        hosts = json.loads(r.stdout)["hosts"]
        return [Account(host, a["login"], bool(a.get("active")), a.get("state", "success") == "success")
                for host, accounts in hosts.items() for a in accounts]
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    r = run_tool("gh", "auth", "status")
    if r is None:
        return None
    found, actives = [], []
    for line in (r.stdout + r.stderr).splitlines():
        m = re.search(r"(Logged in to|Failed to log in to) (\S+) (?:account|as) (\S+)", line)
        if m:
            found.append(Account(m.group(2), m.group(3), False, m.group(1) == "Logged in to"))
        elif found and re.search(r"Active account: true", line):
            actives.append(len(found) - 1)
    if not actives:  # a gh from before several accounts: one per host, and it is the one in use
        return [a._replace(active=True) for a in found]
    return [a._replace(active=i in actives) for i, a in enumerate(found)]


def active_login(accounts, host=GH_HOST):
    for a in accounts or ():
        if a.active and a.host == host:
            return a.login
    return None


def doctor_github(accounts, system, host=None):
    """gh and its sign-in. While the project records that its code is not on GitHub (`host` is
    "other" or "local"), a missing or doubtful gh is only info (DECISIONS.md, entry 31)."""
    found = github_findings(accounts, system)
    if host not in OFF_GITHUB:
        return found
    if not shutil.which("gh") or not accounts:
        return [Finding("info", f"The GitHub CLI (gh): not needed, {OFF_GITHUB[host]}")]
    return [f._replace(status="info", text=f"{f.text} Not needed here: {OFF_GITHUB[host]}.", fix=())
            if f.status in ("warn", "fail") else f for f in found]


def github_findings(accounts, system):
    if not shutil.which("gh"):
        install = ["brew install gh", f"or: {GH_INSTALL}"] if system == "Darwin" else [GH_INSTALL]
        return [Finding("fail", "The GitHub CLI (gh) is not installed: setup uses it to create the "
                                "project's private repo.", install)]
    if accounts is None:
        return [Finding("warn", "gh is installed, but it did not say who is signed in.", ["gh auth status"])]
    if not accounts:
        return [Finding("fail", "gh is not signed in to GitHub.", ["gh auth login"])]
    found = []
    for a in accounts:
        if not a.ok:
            found.append(Finding("fail" if a.active else "warn",
                                 f"gh's sign-in for {a.login} on {a.host} no longer works.",
                                 [f"gh auth login -h {a.host}"]))
    active = active_login(accounts) or next((a.login for a in accounts if a.active), None)
    if active:
        found.append(Finding("pass", f"gh is signed in; a gh command writes as {active}, the active account"))
    if len(accounts) > 1:
        names = ", ".join(a.login + (" (active)" if a.active else "") for a in accounts)
        found.append(Finding("warn", f"{len(accounts)} GitHub accounts are signed in to gh: {names}. Setup "
                                     "asks which one owns the project; check it is the one you mean.",
                             ["gh auth switch --user <account>   (to change the active one)"]))
    return found


def recorded_account(project):
    """What the project's git-account.md records: the remote, the commit email and the account
    a writing gh command runs as. Each is None while unrecorded or still a placeholder."""
    try:
        text = (project / GIT_ACCOUNT).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = ""

    def pick(pattern):
        m = re.search(pattern, text)
        return m.group(1).strip() if m and "{{" not in m.group(1) else None

    writes_as = pick(r"runs as:\s*`([^`]+)`")
    if writes_as:
        m = re.search(r"--user[ =]([A-Za-z0-9-]+)", writes_as)
        writes_as = m.group(1) if m else (writes_as if re.fullmatch(r"[A-Za-z0-9-]+", writes_as) else None)
    return {"remote": pick(r"The remote is `([^`]+)`"),
            "email": pick(r"`git config user\.email` is `([^`]+)`"),
            "gh": writes_as}


def recorded_host(project):
    """Where git-account.md says the code lives: "github", "other" (a host the developer named),
    "local" (this computer only), or None while unrecorded or a placeholder. None is read as
    GitHub, as every project set up before the choice existed (DECISIONS.md, entry 31)."""
    try:
        text = (project / GIT_ACCOUNT).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    m = re.search(r"The code lives on:\s*`([^`]+)`", text)
    if not m or "{{" in m.group(1):
        return None
    value = m.group(1).strip().lower()
    if value.startswith("github"):
        return "github"
    return "local" if value.startswith("this computer") else "other"


def remote_parts(url):
    """(host, owner) of a remote URL in scp, ssh or https form, or (None, None)."""
    m = (re.match(r"^[\w.-]+@([^:/]+):/?([^/]+)/", url)
         or re.match(r"^(?:ssh|https?|git)://(?:[^@/]+@)?([^/:]+)(?::\d+)?/([^/]+)/", url))
    return (m.group(1), m.group(2)) if m else (None, None)


def git_value(project, *args):
    r = run_tool("git", "-C", str(project), *args)
    return r.stdout.strip() if r and r.returncode == 0 and r.stdout.strip() else None


def doctor_identity(project, accounts):
    """The remote and the commit email, against the record and the account gh writes as."""
    record = recorded_account(project)
    code_host = recorded_host(project)
    on_github = code_host not in OFF_GITHUB
    found = []
    url = git_value(project, "remote", "get-url", "origin")
    host, owner = remote_parts(url) if url else (None, None)
    gh_host = host if any(a.host == host for a in accounts or ()) else GH_HOST
    logins = {a.login.lower() for a in accounts or ()}
    writes_as = record["gh"] or active_login(accounts, gh_host)
    if not url:
        found.append(Finding("skip", "The remote: not checked, this repo has no origin remote yet"))
    else:
        if record["remote"] and record["remote"] != url:
            found.append(Finding("warn", f"The origin remote is {url}, and {GIT_ACCOUNT} records "
                                         f"{record['remote']}.",
                                 [f"git remote set-url origin {record['remote']}   (if the record is right)"]))
        if not on_github:
            found.append(Finding("info", f"The remote's owner: not compared with gh, {OFF_GITHUB[code_host]}"))
        elif record["gh"] and accounts is not None and record["gh"].lower() not in logins:
            found.append(Finding("warn", f"{GIT_ACCOUNT} says gh writes as {record['gh']}, and gh is not "
                                         "signed in to that account.", ["gh auth login"]))
        if on_github and owner and writes_as and owner.lower() != writes_as.lower():
            fix = ([f"gh auth switch --user {owner}"] if owner.lower() in logins
                   else ["gh auth login   (as the remote's owner)"])
            found.append(Finding("warn", f"The remote's owner is {owner}, and gh writes as {writes_as}: a gh "
                                         "command here (a pull request, a merge) acts as the wrong account. "
                                         f"If {owner} is an organisation {writes_as} belongs to, this is fine.",
                                 fix))
        elif on_github and owner and writes_as:
            found.append(Finding("pass", f"The remote's owner, {owner}, is the account gh writes as"))
    email = git_value(project, "config", "user.email")
    local = git_value(project, "config", "--local", "user.email")
    noreply = NOREPLY.fullmatch(email or "")
    set_it = f"git config user.email {record['email'] or '<address>'}"
    if not email:
        found.append(Finding("fail", "No commit email is set, so a commit here fails.", [set_it]))
    elif record["email"] and email.lower() != record["email"].lower():
        found.append(Finding("warn", f"Commits here are made as {email}, and {GIT_ACCOUNT} records "
                                     f"{record['email']}.", [set_it]))
    elif on_github and noreply and owner and noreply.group(1).lower() != owner.lower():
        found.append(Finding("warn", f"Commits here are made as {email}, which belongs to "
                                     f"{noreply.group(1)}, and the remote's owner is {owner}.", [set_it]))
    elif on_github and not record["email"] and not local and len(accounts or ()) > 1:
        found.append(Finding("warn", f"Commits here are made as {email}, from your global git config, and "
                                     "more than one GitHub account is signed in: check it is this project's.",
                             [set_it]))
    else:
        where = "set in this repo" if local else "from your global git config"
        found.append(Finding("pass", f"Commits here are made as {email} ({where})"))
    return found


def doctor_board(project, lock, system):
    """bd, its version, Node and beads-ui: checks only while the beads module is on."""
    if lock is None:
        return [Finding("skip", "Not checked: this is not a Majles project")]
    if "beads" not in lock.get("modules", []):
        return [Finding("skip", f"Not checked: the beads module is off. Turn it on: {SELF} board")]
    found = []
    bd = shutil.which("bd")
    said = tool_output(bd, "version") if bd else None
    m = re.search(r"\d+\.\d+\.\d+", said or "")
    pinned = f"npm i -g @beads/bd@{BD_VERSION}"
    if not bd:
        found.append(Finding("fail", "bd, the work queue, is not installed, so the board is off.",
                             [install_lines("bd", system)[0], f"then: {SELF} board"]))
    elif m and m.group(0) == BD_BAD_VERSION:
        found.append(Finding("fail", f"bd is {BD_BAD_NOTE}.", [pinned]))
    elif not m:
        found.append(Finding("warn", "bd is installed, but its version could not be read.", ["bd version"]))
    elif m.group(0) != BD_VERSION:
        found.append(Finding("warn", f"bd is {m.group(0)}; Majles is tested with {BD_VERSION}.", [pinned]))
    else:
        found.append(Finding("pass", f"bd {BD_VERSION}, the tested version"))
    node = shutil.which("node")
    said = tool_output(node, "--version") if node else None
    major = node_major(said)
    if not node or major is None or major < NODE_MAJOR:
        state = "is not installed" if not node else f"is {said or 'unreadable'}"
        found.append(Finding("warn", f"Node {state}; the board view needs {NODE_MAJOR} or later.",
                             [install_lines("node", system)[0]]))
    else:
        found.append(Finding("pass", f"Node {said}"))
    if shutil.which("bdui"):
        found.append(Finding("pass", "beads-ui (bdui), the board view"))
    else:
        found.append(Finding("warn", "beads-ui (bdui), the board view, is not installed.",
                             [install_lines("bdui", system)[0]]))
    return found


def newer(a, b):
    """True when release number a is later than b, comparing their numeric parts."""
    def parts(v):
        return [int(n) for n in re.findall(r"\d+", v)]
    return parts(a) > parts(b)


def doctor_project(bp, project, accounts):
    """The lock and its version, the session-start hook, the guard on main and the identity."""
    found = []
    try:
        lock = load_lock(project)
        kind, ref = recorded(lock)
    except (MajlesError, ValueError, OSError) as e:
        return [Finding("fail", f"The lock file {lock_path(project).name} does not read: {e}",
                        [f"git restore {lock_path(project).name}   (back to its last commit)"])], None
    if lock_path(project).name in LEGACY_LOCKS:
        found.append(Finding("warn", "This project predates the rename to Majles.", [f"{SELF} migrate"]))
    try:
        source = as_source(bp) if bp else default_source()
        current, label = source.current(), source.label(source.current())
    except (MajlesError, OSError) as e:  # OSError: a checkout read with no git installed
        found.append(Finding("skip", f"The template version: not checked, {e}"))
    else:
        mine = recorded_label(lock)
        if kind != source.kind:
            found.append(Finding("warn", f"The project was last synced from a Majles {kind}, and this "
                                         f"{SELF} reads by {source.kind}.", [f"{SELF} sync"]))
        elif ref == current:
            found.append(Finding("pass", f"The project is on Majles {label}, the same as this {SELF}"))
        elif kind == "version" and ref and newer(ref, current):
            found.append(Finding("warn", f"The project is on Majles {mine}, newer than this {SELF} ({label}).",
                                 [f"pipx upgrade {SELF}", f"or: uv tool upgrade {SELF}"]))
        else:
            found.append(Finding("warn", f"The project is on Majles {mine}, and this {SELF} is {label}: run "
                                         f"{SELF} sync to see what's new.", [f"{SELF} sync"]))
    found += doctor_settings(project)
    if not shutil.which("git"):
        found.append(Finding("skip", "The guard on main and the identity: not checked, git is not installed"))
    elif git_value(project, "rev-parse", "--is-inside-work-tree") != "true":
        found.append(Finding("skip", "The guard on main and the identity: not checked, this folder is not "
                                     "a git repo yet (setup makes one)"))
    else:
        if not (project / ".githooks" / "pre-push").exists():
            found.append(Finding("skip", "The guard on main: not checked, this project has no .githooks/pre-push"))
        elif lint_main_guard(project):
            found.append(Finding("fail", "The guard on main is off: core.hooksPath is not .githooks, so "
                                         "nothing stops a push to main.", ["git config core.hooksPath .githooks"]))
        else:
            found.append(Finding("pass", "The guard on main is on: core.hooksPath is .githooks"))
        found += doctor_identity(project, accounts)
    return found, lock


def doctor_settings(project):
    path = project / SETTINGS
    if not path.is_file():
        return [Finding("warn", f"There is no {SETTINGS}, so the session-start hook that brings update "
                                "notices is missing.",
                        [f"copy the SessionStart hook from the template's {SETTINGS} into yours"])]
    try:
        groups = session_hooks(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, UnicodeDecodeError) as e:
        return [Finding("fail", f"{SETTINGS} does not read ({e}), so Claude Code ignores it.",
                        [f"python3 -m json.tool {SETTINGS}   (shows where it breaks)"])]
    commands = [h.get("command", "") for g in groups for h in g.get("hooks", [])]
    if any(HOOK_MARK in str(c) for c in commands):
        return [Finding("pass", "The session-start hook runs majles check")]
    if any(mark in str(c) for c in commands for mark in LEGACY_HOOK_MARKS):
        return [Finding("warn", "The session-start hook still calls Majles by its old name.", [f"{SELF} migrate"])]
    return [Finding("warn", "The session-start hook is missing, so sessions get no update notices.",
                    [f"copy the SessionStart hook from the template's {SETTINGS} into yours"])]


def guarded(check, *args):
    """A check's findings; one that breaks becomes a warning, so the others still run."""
    try:
        return check(*args)
    except Exception as e:  # a doctor must not crash on the machine it is diagnosing
        return [Finding("warn", f"This check could not run: {e}")]


def cmd_doctor(bp, project, system=None, running=None, python=None):
    """Check the machine, and the project when run in one. Exit 1 only on a fail."""
    system = system or platform.system()
    if not has_lock(project):
        project = enclosing_project(project) or project
    in_project = has_lock(project)
    accounts = guarded(gh_accounts) if shutil.which("gh") else None
    if accounts and not all(isinstance(a, Account) for a in accounts):
        accounts = None
    host = recorded_host(project) if in_project else None
    sections = [("The tool", guarded(doctor_python, python) + guarded(doctor_majles, running)),
                ("Claude Code", guarded(doctor_claude)),
                ("git and GitHub", guarded(doctor_git, system) + guarded(doctor_github, accounts, system, host))]
    lock = None
    if in_project:
        try:
            here, lock = doctor_project(bp, project, accounts)
        except Exception as e:
            here = [Finding("warn", f"This check could not run: {e}")]
        sections.append((f"This project ({shown(project)})", here))
    sections.insert(3, ("The board", guarded(doctor_board, project, lock, system)))
    counts = collections.Counter(f.status for _, found in sections for f in found)
    if counts["fail"]:
        print(f"{counts['fail']} problem{'s' if counts['fail'] != 1 else ''} to fix, and "
              f"{counts['warn']} warning{'s' if counts['warn'] != 1 else ''}. Each comes with its fix.")
    elif counts["warn"]:
        print(f"Nothing is broken; {counts['warn']} warning{'s' if counts['warn'] != 1 else ''} to look at.")
    else:
        print(f"Everything {SELF} needs is in place.")
    if not in_project:
        print("Not in a Majles project, so the project checks are skipped. Run it in one for them.")
    for heading, found in sections:
        print()
        print(heading)
        for f in found:
            print(f"  {f.status}  {f.text}")
            for i, line in enumerate(f.fix):
                print(f"        {'fix:' if i == 0 else '    '} {line}")
    return 1 if counts["fail"] else 0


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


def lint_main_guard(project):
    """The main-branch guard is a local hook; it does nothing until the clone points git at it."""
    if not (project / ".githooks" / "pre-push").exists() or not (project / ".git").exists():
        return []
    r = subprocess.run(["git", "-C", str(project), "config", "core.hooksPath"], capture_output=True)
    configured = r.stdout.decode().strip()
    if configured and (project / configured).resolve() == (project / ".githooks").resolve():
        return []  # relative, or this clone's own .githooks by absolute path
    return [".githooks/pre-push is off in this clone, so nothing stops a push to main. "
            "Run: git config core.hooksPath .githooks (.claude/rules/git.md)"]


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


def shown(path):
    """A path as a person reads it: under the home folder it starts with ~, so a printed
    path never spells out the user's name (and recordings of the tool stay neutral)."""
    path = pathlib.Path(path)
    try:
        return "~/" + path.resolve().relative_to(pathlib.Path.home().resolve()).as_posix()
    except ValueError:
        return str(path)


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
            return cmd_doctor(None, resolve_project(a.project))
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
