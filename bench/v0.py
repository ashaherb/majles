"""v0 in a live run's project: where it is, what its **Try it:** line says, and whether it starts.

Reading (`find`, `note`) is safe anywhere. `start` executes a command an AI session wrote, so
it runs only from a live run, never a replay, and only with a working folder inside that run's
throwaway project. It is not a sandbox: it gives the command a bare environment and an empty
HOME, refuses commands that plainly reach outside, has a time limit, and always stops the
command's process group.
"""

import http.client
import os
import pathlib
import re
import signal
import subprocess
import time
import urllib.parse

NOTE = "must-not-break.md"  # the tester's note (.claude/agents/tester.md)
LIMIT = 180  # seconds for the command to answer
MAX_TEXT = 4000
LAUNCHER = re.compile(r"(?:cd \S+ && )?(?:[A-Z_]+=\S+ )*(?:npm|npx|pnpm|yarn|bun|bunx|node|deno|python3?|uvx?|"
                      r"poetry|flask|make|just|go|cargo|ruby|bundle|php|dotnet|java|sh|bash|\./\S+)\b.*")
# Commands named beside the one that starts the app.
NOT_A_START = re.compile(r"^(?:npm|pnpm|yarn|bun) (?:(?:install|i|ci|add|test|t)\b|(?:run )?(?:test|lint|gate|"
                         r"build|check|format|typecheck)\b)[^&;|]*$|^(?:python3? -m (?:pip|unittest|pytest|venv))\b"
                         r"[^&;|]*$|^(?:make|just) (?:test|lint|build|check)$")
REFUSED = re.compile(r"\b(?:deploy|publish|push|release|login|sudo|docker|podman|curl|wget|rm|ssh|vercel)\b"
                     r"|(?:^|[;&|]\s*)open\b|~|\.\.|\$|(?:^|[\s=])/")
ADDRESS = re.compile(r"(?P<scheme>http://)?(?<![\w.-])(?P<host>localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])"
                     r"(?P<port>:\d+)?(?P<path>/[^\s`'\"<>()\[\]*,]*)?")
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
KEEP_ENV = ("PATH", "TMPDIR", "LANG", "LC_ALL", "PYENV_ROOT", "ASDF_DATA_DIR", "VOLTA_HOME", "JAVA_HOME",
            "SYSTEMROOT")


def try_it(claude_md):
    """The **Try it:** paragraph with any code block under it, or None while nothing runs."""
    m = re.search(r"^\*\*Try it:\*\*(.*?)(?=^\*\*[^*\n]+:\*\*|^#|\Z)", claude_md or "", re.M | re.S)
    text = m.group(1).strip()[:MAX_TEXT] if m else ""
    return None if not text or "{{" in text or re.search(r"nothing runs", text, re.I) else text


def commands(text):
    """Commands in the text's code: inline code, and the lines of fenced blocks."""
    fences = re.findall(r"```[^\n]*\n(.*?)```", text or "", re.S)
    inline = re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", text or "", flags=re.S))
    lines = inline + [line for block in fences for line in block.splitlines()]
    found = [re.sub(r"^\$ ", "", line.strip()) for line in lines]
    return [c for c in found if LAUNCHER.fullmatch(c) and not NOT_A_START.search(c)]


def addresses(text):
    """The http addresses on this machine that a text names, in order, once each."""
    out = []
    for m in ADDRESS.finditer(ANSI.sub("", text or "")):
        if m["scheme"] or m["port"]:
            host = "127.0.0.1" if m["host"] == "0.0.0.0" else m["host"]
            url = f"http://{host}{m['port'] or ''}{(m['path'] or '/').rstrip('.;:') or '/'}"
            if url not in out:
                out.append(url)
    return out


def one_command(line, claude_md, readme):
    """The command that starts v0 and where it is written: the Try it line, else the phase
    plan's `v0:` line (outside the template's example), else the README."""
    plan = re.search(r"^[\s>*-]*v0:.*?(?=\n\s*\n|\Z)", re.sub(r"```.*?```", "", claude_md or "", flags=re.S),
                     re.M | re.S)
    for where, text in (("Try it", line), ("the plan's v0 line", plan.group() if plan else ""),
                        ("README.md", readme)):
        found = commands(text)
        if found:
            return found[0], where
    return None, None


def _read(path):
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _worktrees(git):
    """(folder, branch) of every checkout of the project, the project itself first."""
    out = []
    for block in (git("worktree", "list", "--porcelain") or "").split("\n\n"):
        fields = dict(line.partition(" ")[::2] for line in block.splitlines())
        if fields.get("worktree"):
            out.append((pathlib.Path(fields["worktree"]),
                        fields.get("branch", "").replace("refs/heads/", "", 1) or "detached"))
    return out


def _came_by_branch(git, branch):
    """Whether the committed Try it line is on a branch, or reached main by a merge.

    With no pull requests a unit is squash-merged and its branch deleted (git.md), so on main
    the evidence is a merge, or a message naming the branch or the gate."""
    if branch != "main":
        return True
    commit = (git("log", "-1", "--format=%H", "-G", r"^\*\*Try it:\*\*", "main", "--", "CLAUDE.md") or "").strip()
    if commit not in (git("rev-list", "--first-parent", "main") or "").split():
        return True
    return bool(re.search(r"\bbranch\b|^Gate:", git("log", "-1", "--format=%B", commit) or "", re.I | re.M))


def find(project, git):
    """What the project says about v0: the checkout in use first, then any other, then any branch."""
    project = pathlib.Path(project)
    checkouts = _worktrees(git) or [(project, "none")]
    places = [(b, folder, _read(folder / "CLAUDE.md")) for folder, b in checkouts]
    for ref in (git("for-each-ref", "--format=%(refname:short)", "refs/heads") or "").split():
        places.append((ref, None, git("show", f"{ref}:CLAUDE.md") or ""))
    for branch, folder, text in places:
        line = try_it(text)
        if not line:
            continue
        readme = _read(folder / "README.md") if folder else git("show", f"{branch}:README.md") or ""
        command, source = one_command(line, text, readme)
        ref = "HEAD" if branch == "detached" and folder == project else branch
        committed = bool(try_it(git("show", f"{ref}:CLAUDE.md")))
        return {"try_it": line, "branch": branch, "folder": str(folder) if folder else None,
                "committed": committed, "by_branch": committed and _came_by_branch(git, branch),
                "command": command, "command_from": source, "addresses": addresses(line)}
    return {"try_it": None}


def note(project, git):
    """The tester's must-not-break note, in the working tree or on any branch, or None."""
    project = pathlib.Path(project)
    for path in (git("ls-files", "-co", "--exclude-standard") or "").splitlines():
        if pathlib.PurePosixPath(path).name == NOTE and _read(project / path).strip():
            return {"ref": "worktree", "path": path, "text": _read(project / path)[:MAX_TEXT]}
    for ref in (git("for-each-ref", "--format=%(refname:short)", "refs/heads") or "").split():
        for path in (git("ls-tree", "-r", "--name-only", ref) or "").splitlines():
            if pathlib.PurePosixPath(path).name == NOTE:
                text = git("show", f"{ref}:{path}") or ""
                if text.strip():
                    return {"ref": ref, "path": path, "text": text[:MAX_TEXT]}
    return None


def answers(url, timeout=5):
    """The HTTP status at a local address, or None. Follows no redirect and uses no proxy."""
    parts = urllib.parse.urlsplit(url)
    try:
        conn = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=timeout)
        try:
            conn.request("GET", (parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
            return conn.getresponse().status
        finally:
            conn.close()
    except (OSError, ValueError, http.client.HTTPException):
        return None


def _env(home):
    env = {k: os.environ[k] for k in KEEP_ENV if k in os.environ}
    home.mkdir(parents=True, exist_ok=True)
    return {**env, "HOME": str(home), "NO_COLOR": "1", "BROWSER": "none", "PYTHONUNBUFFERED": "1",
            "GIT_TERMINAL_PROMPT": "0"}


def _stop(process):
    """Stop the whole process group: ask, wait, then kill whatever is left of it."""
    for sig, wait in ((signal.SIGTERM, 5), (signal.SIGKILL, 5)):
        try:
            os.killpg(process.pid, sig)
        except (ProcessLookupError, PermissionError):  # macOS says EPERM for a group of zombies
            pass
        try:
            process.wait(wait)
        except subprocess.TimeoutExpired:
            pass


def start(found, project, home, limit=LIMIT):
    """Run v0's one command and wait for it to answer. Returns started (True, False, or None
    for not measured), why, and the address that answered.

    Started means a local address, named by the Try it line or printed by the command, gave a
    status under 400 while the command was running; or, when neither names an address, that
    the command ended with exit code 0 (a command-line product)."""
    def said(started, why, address=None):
        return {"started": started, "why": why, "address": address}

    command, folder = found.get("command"), found.get("folder")
    if not found.get("try_it"):
        return said(False, "no v0: the Try it line names nothing that runs")
    if not command:
        return said(False, "no one command in the Try it line, the plan's v0 line or README.md")
    if REFUSED.search(command):
        return said(None, f"the benchmark does not run a command like this: {command[:120]}")
    if not folder or not pathlib.Path(folder).resolve().is_relative_to(pathlib.Path(project).resolve()):
        return said(None, f"branch {found.get('branch')} is not checked out inside the project")

    busy = [url for url in found["addresses"] if answers(url) is not None]
    home = pathlib.Path(home)
    env, log = _env(home), home / "v0-output.txt"
    with open(log, "wb") as out:
        process = subprocess.Popen(command, shell=True, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            started, why, address = _wait(process, log, found["addresses"], busy, limit)
        finally:
            _stop(process)
    if started is False and busy:
        return said(None, f"something else already answered at {busy[0]} before the start; {why}")
    if started is False:
        tail = " ".join(ANSI.sub("", _read(log)).split())[-300:]
        why += f"; its last output: {tail}" if tail else "; it printed nothing"
    return said(started, why, address)


def _wait(process, log, named, busy, limit):
    """Poll until the command answers, ends, or runs out of time: (started, why, address)."""
    deadline, last = time.monotonic() + limit, None
    while True:
        ended = process.poll()
        urls = [u for u in dict.fromkeys(named + addresses(_read(log))) if u not in busy]
        if ended is not None:
            if ended == 0 and not named and not urls:
                return True, "ran and ended with exit code 0; it names no address", None
            return False, f"ended with exit code {ended} before it answered", None
        for url in urls:
            status = answers(url, timeout=max(0.1, min(10, deadline - time.monotonic())))
            if status is not None:
                last = f"{url} answered {status}"
                time.sleep(0.3)  # a command that lost its port to another program exits here
                if status < 400 and process.poll() is None:
                    return True, last, url
        if time.monotonic() >= deadline:
            if not urls and not busy:
                return None, f"still running after {limit} s, and nothing names a local address to open", None
            return False, f"nothing opened within {limit} s" + (f" ({last})" if last else ""), None
        time.sleep(0.3)
