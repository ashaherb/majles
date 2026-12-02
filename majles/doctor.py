"""`majles doctor`: check this machine, and the project when run in one.

Where to start: `cmd_doctor`, which runs each check under `guarded` and prints them in
sections, then the checks it calls (`doctor_python`, `doctor_majles`, `doctor_claude`,
`doctor_git`, `doctor_github`, `doctor_board` and, in a project, `doctor_project`).

Each check returns `Finding`s: one plain line, pass, warn, fail, skip or info, and for each
problem the command that fixes it (DECISIONS.md, entry 28). It never names an account or an
address of its own: it compares what the project records (git-account.md, the remote, the
git config) with what gh and git report. Only `gh auth status` may use the network. In a
project whose code is not on GitHub, the GitHub checks print info instead (entry 31).
`cli.py` calls `cmd_doctor` with the commands its parser has; this module imports `core`,
never `cli`.

Invariants, each guarded by a test in test_doctor.py:
- Only a fail exits 1; warnings alone exit 0 (`Exit`).
- A check that breaks becomes a warning, and the other checks still run (`Exit`).
- A majles on the PATH that says this version but lacks a command fails as a stale build
  (`TheTool`).
- Off GitHub, a missing gh or a second account is info, never a fail or a warning
  (`OffGitHub`).
- The board is checked only while the beads module is on (`TheBoard`).
"""

import collections
import json
import os
import pathlib
import platform
import re
import shutil
import sys

from . import __version__
from .core import (BD_BAD_NOTE, BD_BAD_VERSION, BD_VERSION, HOOK_MARK, LEGACY_HOOK_MARKS, LEGACY_LOCKS,
                   NODE_MAJOR, SELF, SETTINGS, MajlesError, as_source, default_source, enclosing_project,
                   has_lock, install_kind, install_lines, lint_main_guard, load_lock, lock_path, node_major,
                   recorded, recorded_label, run_tool, session_hooks, shown, tool_output)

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


def version_of(text):
    """The first x.y or x.y.z in a tool's output, as a tuple of ints, or None."""
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(g or 0) for g in m.groups()) if m else None


def dotted(version):
    return ".".join(map(str, version))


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


def doctor_majles(commands, running=None):
    """Which majles is first on the PATH, whether it is this one, and whether a stale build
    or a second install hides behind the same version. `commands` are this majles's own."""
    installs = path_installs()
    if not installs:
        return [Finding("warn", f"No {SELF} command on your PATH, so a new terminal will not find it, "
                                "and the session-start hook falls back to python3 -m majles.",
                        [f"pipx install {SELF}", f"or: uv tool install {SELF}"])]
    first = installs[0]
    kind = install_kind(first)
    fix = [REINSTALL[kind] + FROM_CHECKOUT] if kind else ["reinstall majles the way you installed it, with --force"]
    ours = set(commands)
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


def cmd_doctor(bp, project, commands, system=None, running=None, python=None):
    """Check the machine, and the project when run in one. Exit 1 only on a fail. `commands` are
    the ones this majles has, which the majles on the PATH must also list."""
    system = system or platform.system()
    if not has_lock(project):
        project = enclosing_project(project) or project
    in_project = has_lock(project)
    accounts = guarded(gh_accounts) if shutil.which("gh") else None
    if accounts and not all(isinstance(a, Account) for a in accounts):
        accounts = None
    host = recorded_host(project) if in_project else None
    sections = [("The tool", guarded(doctor_python, python) + guarded(doctor_majles, commands, running)),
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
