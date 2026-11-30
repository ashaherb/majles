"""Automatic updates: a session hears when a new Majles is out, and gets it when the
developer said yes (DECISIONS.md, entry 39).

At session start `majles check` compares the installed version with the latest on PyPI,
asked at most every 6 hours and cached in the user's cache folder. Offline, or on any
error, it says nothing. What it says turns on `autoupdate` in the project's lock:

- not chosen: the session asks the developer to turn automatic updates on (default yes);
- off: a new version is out, with the one command that installs it;
- on: upgrade the tool with the installer that installed it, run the new version's
  `majles sync --apply` in a subprocess, and write `.majles/restart-needed.json`. Until a
  new session starts, the prompt hook (`majles check --prompt`) asks the assistant to end
  each reply with a line saying so. Any failure falls back to the off notice, with why.

The network and the installer are reached only through `fetch` and `run`, which the
tests replace.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
import urllib.request

from . import whatsnew

PYPI = "https://pypi.org/pypi/majles/json"
FETCH_TIMEOUT = 2  # seconds; a session start never waits longer for PyPI
CACHE_FOR = 6 * 3600  # seconds an answer from PyPI is reused
CACHE_FILE = "latest.json"
RESTART = ".majles/restart-needed.json"
CLAUDE_DEFAULT_TIMEOUT = 60  # Claude Code's limit for a command hook that sets none (unverified)
MARGIN = 5  # seconds kept free before the hook's limit
SYNC_RESERVE = 15  # seconds kept for the sync after an upgrade
MIN_UPGRADE = 15  # an upgrade given fewer seconds than this is not started
UPGRADE = {"uv": ("uv", "tool", "upgrade", "majles"), "pipx": ("pipx", "upgrade", "majles")}
PIP_UPGRADE = "python3 -m pip install --upgrade majles"
NEWS_SHOWN = 3  # what's-new leads in the reminder line
DETECT = "detect"
# The UserPromptSubmit hook in .claude/settings.json (a test keeps the two equal). Quiet
# when majles is missing or older than this command; it never fails a prompt.
PROMPT_HOOK_COMMAND = (
    'if command -v majles >/dev/null 2>&1; then majles check --prompt "$CLAUDE_PROJECT_DIR" 2>/dev/null; '
    'elif python3 -c "import majles" >/dev/null 2>&1; then '
    'python3 -m majles check --prompt "$CLAUDE_PROJECT_DIR" 2>/dev/null; fi; exit 0')


# ---------------------------------------------------------------- the latest release


def cache_dir():
    """The user's cache folder for Majles, by the platform's convention."""
    home = pathlib.Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Caches" / "majles"
    if os.name == "nt":
        return pathlib.Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "majles" / "Cache"
    return pathlib.Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache") / "majles"


def fetch_pypi(url=PYPI, timeout=FETCH_TIMEOUT):
    """The latest version PyPI lists for majles, or None. Never raises."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            version = json.load(r)["info"]["version"]
        return version if whatsnew.release_key(version) else None
    except Exception:
        return None


def latest(fetch=None, cache=None, now=None):
    """The latest release, from the cache while it is under 6 hours old, else from PyPI.
    None offline. A failed fetch is not cached, so the next session asks again."""
    path = (cache or cache_dir()) / CACHE_FILE
    now = time.time() if now is None else now
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if 0 <= now - saved["checked"] < CACHE_FOR and whatsnew.release_key(saved["version"]):
            return saved["version"]
    except Exception:
        pass
    version = (fetch or fetch_pypi)()
    if version:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"checked": now, "version": version}), encoding="utf-8")
        except OSError:
            pass
    return version


def is_newer(a, b):
    """True when release a is later than release b; False when either is not a release."""
    ka, kb = whatsnew.release_key(a), whatsnew.release_key(b)
    return ka is not None and kb is not None and ka > kb


# ---------------------------------------------------------------- the installed tool


def applies(source):
    """Whether this run is the installed package, the only Majles automatic updates touch.
    A git checkout, or a template folder elsewhere, is never upgraded from PyPI."""
    from . import cli  # imported here: cli imports this module

    return source.kind == "version" and source.root.resolve() == cli.PACKAGED.resolve()


def install_kind():
    """uv or pipx, read from where this package lives, else None (pip, or a checkout)."""
    from . import cli

    return cli.install_kind(pathlib.Path(__file__))


def update_command(kind):
    return " ".join(UPGRADE[kind]) if kind in UPGRADE else PIP_UPGRADE


def new_majles():
    """The upgraded majles: this environment's Python, isolated so the current folder cannot
    shadow the package. uv and pipx upgrade a tool in its own environment, in place."""
    return [sys.executable, "-I", "-m", "majles"]


def run_command(cmd, timeout):
    """(exit code, output) of a command, or (None, why) when it could not run in time."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, f"it took longer than {timeout:.0f} seconds"
    except OSError as e:
        return None, str(e)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def hook_timeout(project, tool):
    """The seconds the session-start hook may run: Claude Code's from the project's settings,
    another tool's from the hook Majles renders for it."""
    from . import cli, tools

    if tool != "claude":
        return tools.HOOK_TIMEOUT
    try:
        groups = cli.session_hooks(json.loads((project / cli.SETTINGS).read_text(encoding="utf-8")))
        for hook in (h for g in groups for h in g.get("hooks", [])):
            if cli.HOOK_MARK in str(hook.get("command", "")):
                limit = hook.get("timeout", CLAUDE_DEFAULT_TIMEOUT)
                return limit if isinstance(limit, (int, float)) else CLAUDE_DEFAULT_TIMEOUT
    except Exception:
        pass
    return CLAUDE_DEFAULT_TIMEOUT


# ---------------------------------------------------------------- the restart reminder


def read_restart(project):
    try:
        data = json.loads((project / RESTART).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and isinstance(data.get("version"), str) else None
    except Exception:
        return None


def clear_restart(project, running):
    """At session start: a session running the updated version (or later) has loaded it."""
    data = read_restart(project)
    if data is None or not is_newer(data["version"], running):
        (project / RESTART).unlink(missing_ok=True)


def reminder(data):
    """The one line each reply ends with until a new session starts."""
    leads = [str(n).rstrip(".") for n in data.get("news", []) if str(n).strip()]
    what = "; ".join(leads[:NEWS_SHOWN])
    if len(leads) > NEWS_SHOWN:
        what += f"; and {len(leads) - NEWS_SHOWN} more"
    load = f"Start a new session to load: {what}." if what else "Start a new session to load it."
    return f"Majles was updated to {data['version']}. {load}"


def prompt_context(project):
    """For the prompt hook: the instruction to end the reply with the reminder, or None."""
    data = read_restart(project)
    if data is None:
        return None
    return f"End your reply with this line, as written: {reminder(data)}"


def cmd_prompt(project):
    """`majles check --prompt`: cheap and offline. Never fails a prompt."""
    try:
        context = prompt_context(project)
        if context:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                     "additionalContext": context}}))
    except Exception:
        pass
    return 0


# ---------------------------------------------------------------- the session notice


def ask(newest, installed):
    return (f"Majles {newest} is out (you have {installed}). Ask the developer, in these words: "
            f"\"Majles {newest} is out (you have {installed}). Turn on automatic updates? (default: yes)\" "
            "Then run `majles autoupdate on`, or `majles autoupdate off` if they say no.")


def off(newest, installed, kind):
    return (f"Majles {newest} is out (you have {installed}). Update the tool: `{update_command(kind)}`; "
            "then `majles sync` shows what's new for your project.")


def news_leads(source, version, lock):
    """The condensed what's-new lines between the project's recorded version and `version`,
    read from the upgraded package's CHANGELOG."""
    from . import cli

    found = whatsnew.news(cli.PackageSource(source.root, version), lock)
    return [e.lead for s in (found.sections if found else []) for e in s.entries]


def update(source, project, lock, newest, tool, fetch_kind, run):
    """Upgrade the tool when `newest` is set, then sync the project with the new binary.
    Returns (the session notice, whether the tool or the project changed)."""
    installed = source.current()
    deadline = time.monotonic() + hook_timeout(project, tool) - MARGIN
    version = installed

    def fallback(why):
        return off(newest or installed, installed, fetch_kind) + f" Automatic update did not run: {why}.", False

    if newest:
        if fetch_kind not in UPGRADE:
            return fallback("it needs Majles installed with uv or pipx")
        cap = deadline - time.monotonic() - SYNC_RESERVE
        if cap < MIN_UPGRADE:
            return fallback(f"the session-start hook allows {hook_timeout(project, tool)} seconds, too few to "
                            "install it; for Claude Code, `majles autoupdate on` raises the limit")
        cmd = UPGRADE[fetch_kind]
        if not shutil.which(cmd[0]):
            return fallback(f"{cmd[0]} is not on the PATH")
        code, out = run(list(cmd), cap)
        if code != 0:
            return fallback(f"`{' '.join(cmd)}` failed: {last_line(out)}")
        code, out = run(new_majles() + ["--version"], max(1, deadline - time.monotonic()))
        version = out.split()[-1] if code == 0 and out.split() else None
        if not version or not is_newer(version, installed):
            return fallback(f"after the upgrade, majles is still {version or 'not found'}")
    remaining = deadline - time.monotonic()
    if remaining < 1:
        return f"Majles was updated to {version}. Run `majles sync --apply` to bring this project up to date.", True
    leads = news_leads(source, version, lock)
    code, out = run(new_majles() + ["sync", "--apply", str(project)], remaining)
    if code not in (0, 1):  # 1: synced, with conflicts left alone
        return (f"Majles was updated to {version}, but `majles sync --apply` failed: {last_line(out)}. "
                "Run it yourself to see why."), True
    data = {"version": version, "from": installed if newest else lock.get("version"), "news": leads}
    path = project / RESTART
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    conflicts = " Sync left files you edited alone: `majles sync` lists them." if code == 1 else ""
    return (f"Majles updated itself to {version} and synced this project; review with `git diff` and "
            f"commit.{conflicts} Tell the developer: {reminder(data)}"), True


def last_line(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else "no output"


def notice(source, project, tool="claude", fetch=None, run=None, cache=None, kind=DETECT):
    """(notice or None, whether the tool or project changed) for the session start. The
    caller drops its own update notice when they changed: it was worked out by the old code."""
    from . import cli

    installed = source.current()
    clear_restart(project, installed)
    lock = cli.load_lock(project)
    choice = lock.get("autoupdate")
    newest = latest(fetch, cache)
    newest = newest if is_newer(newest, installed) else None
    recorded = lock.get("version")
    behind = isinstance(recorded, str) and is_newer(installed, recorded)
    kind = install_kind() if kind == DETECT else kind
    if choice is True and (newest or behind):
        return update(source, project, lock, newest, tool, kind, run or run_command)
    if not newest:
        return None, False
    return (ask(newest, installed) if choice is None else off(newest, installed, kind)), False


# ---------------------------------------------------------------- the command


def cmd_autoupdate(source, project, state=None):
    """`majles autoupdate [on|off]`: show the project's choice, or record it. Turning it on
    also merges the hooks it needs into the project's own settings."""
    from . import cli

    lock = cli.load_lock(project)
    if state is None:
        choice = lock.get("autoupdate")
        said = {True: "on", False: "off"}.get(choice, "not chosen yet; the next session after a new release asks")
        print(f"Automatic updates: {said}")
        return 0
    lock["autoupdate"] = state == "on"
    cli.save_lock(project, lock)
    if state == "off":
        print("Automatic updates are off. Each session start says when a new Majles is out, with the "
              "command that installs it.")
        return 0
    print("Automatic updates are on. Each session start installs a new Majles release and syncs this "
          "project; each reply then asks for a new session, until one starts.")
    merged, step = whatsnew.hook_offer(project, source, source.current(), [])
    if merged:
        cli.write(project, cli.SETTINGS, merged)
        print(f"  merged Majles's hooks into {cli.SETTINGS}; they take effect in the next session")
    if step:
        print(f"  Your step: {step}")
    return 0
