"""Majles in a work repo: `majles work on|off|status|path|hook|setup`.

Where to start: `cmd_work`, the front door, then `identify`, which turns any folder in a
git repo into the repo's key (DECISIONS.md, entry 49). A repo is switched on from outside
it: its state lives in `~/.majles/repos/<key>/` (or `$MAJLES_HOME/repos/<key>/`), and the
Claude Code plugin in `plugin/` runs `majles work hook session-start` when a session
starts. If the repo is on, the hook prints the plugin's `work/rules.md` as the session's
context, with one line naming the repo's notes folder. Its other hook, `pre-bash`, is the git
guard in guard.py, on in every repo while the plugin is enabled.

The key comes from the `origin` remote, reduced to its path (`owner/repo`), so an HTTPS
clone, an SSH clone through a host alias and every worktree share one folder. With no
remote it comes from the root commit and the main checkout's folder name.

Invariants, each guarded by a test in test_work.py:
- Nothing is ever written inside the repo: every command leaves `git status` clean.
- The hook never fails a session: on any problem it prints nothing and exits 0.
- A Majles project (a lock at its root) is never switched on; it has the full rules.
- The plugin's version is the package's.
- Setup changes the user's Claude Code settings only by adding the notes folder's two
  permission rules, after a backup, and never touches a settings file it cannot parse.
"""

import datetime
import hashlib
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
from importlib import metadata

from . import core, guard

HOME_ENV = "MAJLES_HOME"  # replaces ~/.majles; the tests point it at a temporary folder
REPO_FILE = "repo.json"
LAST_HOOK = "last-hook.json"
RULES = "work/rules.md"  # under the plugin's root, which Claude Code exports to its hooks
PLUGIN = "majles@majles"  # the plugin, then the marketplace it comes from
INSTALLED = "plugins/installed_plugins.json"  # Claude Code's record of installed plugins
SETTINGS = "settings.json"  # the user's Claude Code settings, in its config folder
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I)


def state_root(env=None):
    env = os.environ if env is None else env
    base = env.get(HOME_ENV) or pathlib.Path.home() / ".majles"
    return pathlib.Path(base) / "repos"


# ---------------------------------------------------------------- which repo this is


def git_out(cwd, *args):
    """git's stdout, stripped, or None if it fails. Never raises. GIT_* variables a hook
    may have set are dropped, so the repo is found from `cwd` alone."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=env, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def normalize_remote(url):
    """A remote URL reduced to its path, lowercased: `owner/repo`. The scheme, the user,
    the host (an SSH alias included), `.git` and slashes at the ends go. None if empty."""
    url = (url or "").strip().rstrip("/")
    url = url[:-4] if url.lower().endswith(".git") else url
    if SCHEME.match(url):
        rest = SCHEME.sub("", url)
        path = rest.split("/", 1)[1] if "/" in rest else ""
    elif re.match(r"^[^/]*:", url):  # scp form, user@host:owner/repo
        path = url.split(":", 1)[1]
    else:  # a local path
        path = url
    path = path.strip("/").lower()
    return path or None


def short_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


class Repo:
    """A git repo as work mode sees it: where it is checked out, its key and what the key came from."""

    def __init__(self, root, key, remote, root_commit):
        self.root, self.key, self.remote, self.root_commit = root, key, remote, root_commit


def identify(path):
    """The repo holding `path`, from any folder or worktree in it. Raises MajlesError
    outside git, or in a repo with no commit and no remote."""
    top = git_out(path, "rev-parse", "--show-toplevel")
    if not top:
        raise core.MajlesError(f"{core.shown(path)} is not in a git repo. Run this inside the repo you work in.")
    root = pathlib.Path(top)
    remote = normalize_remote(git_out(root, "remote", "get-url", "origin"))
    if remote:
        return Repo(root, f"{remote.rsplit('/', 1)[-1]}-{short_hash(remote)}", remote, None)
    first = (git_out(root, "rev-list", "--max-parents=0", "HEAD") or "").splitlines()
    if not first:
        raise core.MajlesError(f"{core.shown(root)} has no remote and no commit yet, so it has nothing to be "
                               "known by. Make the first commit, then run this again.")
    return Repo(root, f"{main_folder_name(root)}-{short_hash(first[0])}", None, first[0])


def main_folder_name(root):
    """The main checkout's folder name, the same from every worktree."""
    common = git_out(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        return root.name
    common = pathlib.Path(common)
    return common.parent.name if common.name == ".git" else common.name.removesuffix(".git")


def is_majles_project(repo):
    return core.has_lock(repo.root)


# ---------------------------------------------------------------- state outside the repo


def read_json(path):
    """A JSON object from `path`, or None if it is missing or unreadable."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def is_on(folder):
    state = read_json(folder / REPO_FILE)
    return bool(state and state.get("on"))


# ---------------------------------------------------------------- the commands


def cmd_on(path, home):
    repo = identify(path)
    if is_majles_project(repo):
        raise core.MajlesError(f"{core.shown(repo.root)} is a Majles project: it already has the full rules. "
                               "Work mode is for repos made without Majles.")
    folder = home / repo.key
    state = read_json(folder / REPO_FILE) or {"created": now()}
    was_on = state.get("on")
    roots = state.get("roots") or []
    if str(repo.root) not in roots:
        roots.append(str(repo.root))
    state.update(on=True, remote=repo.remote, root_commit=repo.root_commit, roots=roots, changed=now())
    write_json(folder / REPO_FILE, state)
    print(f"Work mode is {'still ' if was_on else ''}on for {repo.remote or repo.root.name}.")
    print(f"Its notes folder is {core.shown(folder)}. Nothing was written in the repo.")
    print("Next: start a Claude Code session here. Without the plugin, run `majles work setup` first; "
          "`majles work status` shows both.")
    return 0


def cmd_off(path, home):
    repo = identify(path)
    folder = home / repo.key
    state = read_json(folder / REPO_FILE)
    if not state or not state.get("on"):
        print(f"Work mode is already off for {repo.remote or repo.root.name}.")
        return 0
    state.update(on=False, changed=now())
    write_json(folder / REPO_FILE, state)
    print(f"Work mode is off for {repo.remote or repo.root.name}. New sessions here get no Majles rules.")
    print(f"Its notes are kept in {core.shown(folder)}. To delete them, remove that folder by hand.")
    return 0


def cmd_path(path, home):
    try:
        repo = identify(path)
    except core.MajlesError:
        return 1
    folder = home / repo.key
    if not is_on(folder):
        return 1
    print(folder)
    return 0


def cmd_status(path, home, env=None):
    try:
        repo = identify(path)
    except core.MajlesError as e:
        print(f"Work mode: not available here. {e}")
        print(f"Plugin: {plugin_status(env)}")
        return 0
    folder = home / repo.key
    state = read_json(folder / REPO_FILE)
    if is_majles_project(repo):
        mode = "off: this is a Majles project, with the full rules"
    elif state is None:
        mode = "off (never switched on; run `majles work on`)"
    else:
        mode = "on" if state.get("on") else "off"
    print(f"Work mode: {mode}")
    print(f"Repo: {repo.remote or 'no remote, known by its first commit'}")
    print(f"Key: {repo.key}")
    print(f"Folder: {core.shown(folder)}{'' if folder.is_dir() else ' (not created)'}")
    last = read_json(folder / LAST_HOOK)
    print(f"Last session start: {last.get('at')} ({last.get('source')})" if last else "Last session start: never")
    print(f"Plugin: {plugin_status(env)}")
    return 0


def claude_config(env=None):
    """Claude Code's config folder: $CLAUDE_CONFIG_DIR, else ~/.claude."""
    env = os.environ if env is None else env
    return pathlib.Path(env["CLAUDE_CONFIG_DIR"]) if env.get("CLAUDE_CONFIG_DIR") else pathlib.Path.home() / ".claude"


def plugin_status(env=None):
    """Whether Claude Code records a majles plugin as installed, in words."""
    record = claude_config(env) / INSTALLED
    if not record.exists():
        return "not installed (run `majles work setup`)"
    data = read_json(record)
    if data is None:
        return f"unknown: {core.shown(record)} could not be read"
    plugins = data.get("plugins") if isinstance(data.get("plugins"), dict) else data
    names = sorted(name for name in plugins if name.startswith("majles@"))
    return f"installed ({', '.join(names)})" if names else "not installed (run `majles work setup`)"


def cmd_hook(stdin, home, env=None):
    """The SessionStart hook. Prints the rules as context when the repo is on; otherwise,
    and on any problem at all, prints nothing. Always returns 0."""
    env = os.environ if env is None else env
    try:
        event = json.loads(stdin.read() or "null")
        if not isinstance(event, dict):
            return 0
        repo = identify(pathlib.Path(event.get("cwd") or os.getcwd()))
        folder = home / repo.key
        if is_majles_project(repo) or not is_on(folder) or not env.get("CLAUDE_PLUGIN_ROOT"):
            return 0
        rules = (pathlib.Path(env["CLAUDE_PLUGIN_ROOT"]) / RULES).read_text(encoding="utf-8").strip()
        context = f"{rules}\n\nThis repo's notes folder (`majles work path`): {folder}"
        output = json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                    "additionalContext": context}})
    except Exception:  # noqa: BLE001  a hook that fails must not fail the session
        return 0
    try:
        write_json(folder / LAST_HOOK, {"at": now(), "source": event.get("source"),
                                        "session_id": event.get("session_id"), "root": str(repo.root)})
    except Exception:  # noqa: BLE001  status shows it stale; the rules still reach the session
        pass
    print(output)
    return 0


def marketplace_source():
    """Where `setup` adds the marketplace from by default: the package's repository, as
    `owner/repo` for GitHub. Read from the package's own metadata, so it is written once."""
    url = None
    pyproject = core.BP_ROOT / "pyproject.toml"  # a checkout
    if pyproject.is_file():
        m = re.search(r'^Repository\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"), re.M)
        url = m and m.group(1)
    if not url:
        try:
            for line in metadata.metadata("majles").get_all("Project-URL") or ():
                label, _, value = line.partition(",")
                if label.strip() == "Repository":
                    url = value.strip()
        except Exception:  # noqa: BLE001  no metadata: the caller asks for --from
            url = None
    if not url:
        raise core.MajlesError("could not tell where this Majles came from. Run with --from <a Majles checkout>.")
    m = re.fullmatch(r"https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?", url)
    return m.group(1) if m else url


def setup_commands(source):
    return [["claude", "plugin", "marketplace", "add", source],
            ["claude", "plugin", "install", PLUGIN, "--scope", "user"]]


def notes_rules(env=None):
    """The two permission rules that let a session read and write the notes folders
    without a prompt. `~/` is the home folder in a rule, and `//` the filesystem's root."""
    env = os.environ if env is None else env
    repos = state_root(env)
    try:
        where = "~/" + repos.relative_to(pathlib.Path.home()).as_posix()
    except ValueError:
        where = "/" + repos.as_posix()
    return [f"Read({where}/**)", f"Edit({where}/**)"]


def json_indent(text):
    """The indent a JSON file uses, read from its first indented line; 2 if none."""
    m = re.search(r'^([ \t]+)"', text, re.M)
    return m.group(1) if m else 2


def allow_notes(env=None, dry_run=False):
    """Add `notes_rules` to `permissions.allow` in the user's Claude Code settings, those
    missing only, keeping every other key. Writes `settings.json.bak` first. Returns 0, or 1
    when the file cannot be read as settings, in which case nothing is changed."""
    path = claude_config(env) / SETTINGS
    text = path.read_text(encoding="utf-8") if path.exists() else None
    try:
        data = json.loads(text) if text is not None and text.strip() else {}
    except ValueError:
        data = None
    permissions = data.get("permissions", {}) if isinstance(data, dict) else None
    allow = permissions.get("allow", []) if isinstance(permissions, dict) else None
    if not isinstance(allow, list):
        print(f"{core.shown(path)} is not valid settings JSON, so it was left as it is. To skip the "
              "permission prompt for the notes folder, add these to permissions.allow by hand: "
              + ", ".join(notes_rules(env)))
        return 1
    missing = [rule for rule in notes_rules(env) if rule not in allow]
    if not missing:
        print(f"{core.shown(path)} already allows the notes folder.")
        return 0
    if dry_run:
        print(f"Would add to permissions.allow in {core.shown(path)}: {', '.join(missing)}")
        return 0
    data.setdefault("permissions", permissions)["allow"] = allow + missing
    out = json.dumps(data, indent=json_indent(text or ""), ensure_ascii=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if text is not None:
        shutil.copy2(path, path.with_name(SETTINGS + ".bak"))
    temp = path.with_name(SETTINGS + ".majles-tmp")
    temp.write_text(out, encoding="utf-8")
    if text is not None:
        shutil.copymode(path, temp)
    os.replace(temp, path)
    print(f"Added to permissions.allow in {core.shown(path)}: {', '.join(missing)}")
    if text is not None:
        print(f"The file as it was is in {core.shown(path.with_name(SETTINGS + '.bak'))}.")
    return 0


def cmd_setup(source=None, dry_run=False, which=shutil.which, run=subprocess.run, allow=True, env=None):
    """Add the marketplace and install the plugin for this user, printing each command first;
    then allow the notes folder in the user's settings, unless `allow` is False."""
    if source:
        local = pathlib.Path(source).expanduser().resolve()
        if not (local / ".claude-plugin" / "marketplace.json").is_file():
            raise core.MajlesError(f"{core.shown(local)} is not a Majles checkout: it has no "
                                   ".claude-plugin/marketplace.json.")
        source = str(local)
    else:
        source = marketplace_source()
    if not dry_run and not which("claude"):
        print("The claude command was not found. Install Claude Code, then run `majles work setup` again.")
        return 1
    for cmd in setup_commands(source):
        print(f"$ {shlex.join(cmd)}")
        if dry_run:
            continue
        sys.stdout.flush()
        code = run(cmd).returncode
        if code:
            print(f"That command failed (exit {code}); nothing after it was run.")
            return code
    code = allow_notes(env, dry_run) if allow else 0
    if dry_run:
        print("Dry run: nothing was run or changed.")
    else:
        print("Done. Next: in a repo you work in, run `majles work on`, then start a session there.")
    return code


def cmd_work(action, path=None, event=None, source=None, dry_run=False, allow=True):
    """The front door: one `majles work` action, with the state root from the environment."""
    home = state_root()
    if action == "hook":
        if event == "pre-bash":
            return guard.cmd_hook(sys.stdin)
        return cmd_hook(sys.stdin, home) if event == "session-start" else 0
    if action == "setup":
        return cmd_setup(source, dry_run, allow=allow)
    where = pathlib.Path(path or ".").resolve()
    return {"on": cmd_on, "off": cmd_off, "path": cmd_path, "status": cmd_status}[action](where, home)
