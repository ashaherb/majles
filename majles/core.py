"""The shared core: what the command line and every feature module build on.

Where to start: `default_source`, which finds the template (a git checkout of Majles, read
at a commit, or the template packaged with an installed Majles), then `load_lock` and
`inside`, which read a project's lock and check every path in it before anything is
touched. `cli.py` is the command line on top of this; the feature modules (`autoupdate`,
`doctor`, `donecheck`, `lint`, `secondopinion`, `tools`, `usage`, `whatsnew`, `work`) import from
here, never from `cli`, so no module imports the command line back. A name both `cli` and a feature
module use, such as `recorded`, `shown` or the board's versions, lives here for that reason.

Invariants, each guarded by a test:
- This module imports nothing from the package but `__version__`, and no module but
  `cli.py` and `__main__.py` imports `cli` (test_layout.py).
- A checkout is read at its committed HEAD, never its working tree, and every file reads
  the same bytes as `git show` (test_cli.py, `New` and `TemplateReads`).
- `inside` refuses a path from the lock or a manifest that could reach outside the
  project or into `.git`, before anything is read or written (test_cli.py, `LockSafety`).
- `HOOK_COMMAND` is the session-start hook in the template's `.claude/settings.json`
  (test_cli.py, `SessionHook`).
"""

import hashlib
import json
import os
import pathlib
import re
import subprocess

from . import __version__

BP_ROOT = pathlib.Path(__file__).resolve().parent.parent  # the checkout, when run from one
PACKAGED = pathlib.Path(__file__).resolve().parent / "template"  # the template, in a built wheel
MANIFEST = "majles/manifest.txt"
LOCK = ".majles.json"
# Compatibility with projects made under the earlier names: "boilerplate", then "Majlis".
LEGACY_MANIFESTS = ("majlis/manifest.txt", "boilerplate/manifest.txt")  # where the manifest sat at older commits
LEGACY_LOCKS = (".majlis.json", ".boilerplate.json")  # newest first
# The old SessionStart hooks: the boilerplate script by its path, then the `majlis` command.
LEGACY_HOOK_MARKS = ("/boilerplate/", "majlis check")
# The conflict for a shared or generated file the project deleted. Sync names the way to keep
# it gone (`majles detach`, which works on a deleted file) and the way back (`--take`) (#3).
DELETED_HERE = "deleted in this project"
SETUP_GUIDE = "SETUP.md"  # the setup procedure, shipped once; its examples are not placeholders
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
SELF = "majles"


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


# ---------------------------------------------------------------- project files and the lock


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


def save_lock(project, lock):
    lock_path(project).write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")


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


def check_lock_paths(project, lock, entries=()):
    """Refuse the whole command if any path in the lock or in these manifest entries could
    reach outside the project. Run before anything is read or written."""
    paths = [*lock.get("files", {}), *lock.get("once", []), *lock.get("detached", [])]
    paths += [dest for _, _, _, dest in entries]
    for rel in paths:
        inside(project, rel)


def write(project, dest, data):
    p = project / dest
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    if dest.startswith(".githooks/"):
        p.chmod(0o755)  # git silently skips a hook that is not executable


def enclosing_project(path):
    """The nearest folder above `path` that is a Majles project (it has a lock file), or None."""
    for folder in path.parents:
        if has_lock(folder):
            return folder
    return None


def shown(path):
    """A path as a person reads it: under the home folder it starts with ~, so a printed
    path never spells out the user's name (and recordings of the tool stay neutral)."""
    path = pathlib.Path(path)
    try:
        return "~/" + path.resolve().relative_to(pathlib.Path.home().resolve()).as_posix()
    except ValueError:
        return str(path)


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


# ---------------------------------------------------------------- the ref the lock records

# The refs a lock may record (DECISIONS.md, entry 25). A commit is what `head` wrote: a hex
# object id. A version is a release number. Nothing else reaches git, and nothing that
# starts with "-", so a tampered lock cannot pass git an option. Both patterns are linear
# (no nested quantifiers), and the length is capped before matching, so a long value in a
# tampered lock cannot hang the session-start hook.
REF_MAX = 64
COMMIT_REF = re.compile(r"[0-9a-f]{7,64}")
VERSION_REF = re.compile(r"[0-9][0-9A-Za-z.+!-]{0,63}")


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


def recorded_label(lock):
    kind, ref = recorded(lock)
    return (ref or "?")[:7] if kind == "commit" else ref


# ---------------------------------------------------------------- the hooks in .claude/settings.json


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


# ---------------------------------------------------------------- tools on this machine


def run_tool(*cmd, cwd=None, timeout=10):
    """The finished process for a tool, or None if it cannot be run. Never raises."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    except (OSError, subprocess.SubprocessError):
        return None


def install_kind(path):
    """Which tool installed a majles executable, read from where it really lives: uv, pipx, or None."""
    real = pathlib.Path(path).resolve().as_posix()
    if "/uv/tools/" in real:
        return "uv"
    if "/pipx/" in real:
        return "pipx"
    return None


def tool_output(*cmd):
    """The first line a tool prints, or None if it cannot be run. Never raises."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    lines = (r.stdout or r.stderr).strip().splitlines()
    return lines[0].strip() if r.returncode == 0 and lines else None


# ---------------------------------------------------------------- the board's parts
#
# The versions `majles board` and `majles doctor` check bd and Node against, and the lines
# that install each part (the board itself is in cli.py, DECISIONS.md, entry 12).

BD_VERSION = "1.3.4"  # the tested release SETUP.md pins; never 1.2.1
BD_BAD_VERSION = "1.2.1"  # published by accident; it migrates the database so other versions refuse it
BD_BAD_NOTE = (f"{BD_BAD_VERSION}, a release published by accident that breaks the queue for "
               "other versions: uninstall it")
NODE_MAJOR = 22  # beads-ui, and bd from npm, need Node 22 or later
NODE_DOWNLOAD = "https://nodejs.org/en/download"  # the official page; nothing is piped into a shell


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
