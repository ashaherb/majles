"""Usage limits: see them, wrap up before them, and resume after they reset.

Where to start: `cmd_usage` (what `majles usage` prints; DECISIONS.md, entry 35), then
`cmd_resume_schedule` and `cmd_resume_run`, the two halves of a resume (DECISIONS.md, entry 36).

The status line script (`tools/statusline.py`) writes the plan's usage to
`.majles/usage.json` as a session runs. Autonomous mode checks it before each item and
wraps up near the limit (`.claude/skills/autonomous/SKILL.md`). Then `majles resume
schedule` arms one operating system job for the reset time plus a margin. The job runs
`majles resume run`, which checks it may, removes itself, and runs
`claude -p --resume <session> "/autonomous continue <time left>"` in the project.

Invariants, each guarded by a test in test_usage.py:
- The job never widens permissions: the mode is the one the run recorded, or narrower,
  and `bypassPermissions` is refused.
- The job resumes only a session whose transcript belongs to this project.
- It does nothing when the run ended, is parked, or its deadline passed, when another
  resume holds the lock, or when a session here has recorded usage since the reset.
- Tests never install or run a job: every scheduler call goes through an injected `run`.
"""

import datetime
import hashlib
import json
import os
import pathlib
import platform
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import zoneinfo

from . import core

USAGE = ".majles/usage.json"
STATE = ".majles/autonomy.json"
RECORD = ".majles/resume.json"
LOCK = ".majles/resume.lock"
LOG = ".majles/resume.log"
SCRIPT = ".majles/resume"  # plus .sh or .cmd: what the job runs
MARGIN = datetime.timedelta(minutes=5)  # after the reset, so the first request is not refused
DEFAULT_THRESHOLD = 90  # percent of a window; the state file's `usage_threshold` overrides it
WINDOWS = {"five_hour": "5-hour", "seven_day": "7-day"}
# Permission modes a job may use, narrowest first. `bypassPermissions` is never one.
MODES = ("plan", "dontAsk", "default", "acceptEdits", "auto")
SESSION_ID = re.compile(r"[0-9A-Za-z-]{8,64}")
STATUSLINE = {"type": "command", "command": 'python3 "${CLAUDE_PROJECT_DIR:-.}/tools/statusline.py"'}
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
RESET_TEXT = re.compile(r"\s*(?:(mon|tue|wed|thu|fri|sat|sun)\w*\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?"
                        r"(?:\s*\(([^)]+)\))?", re.I)


# ---------------------------------------------------------------- reading


def read_json(project, rel):
    """A JSON object from the project, or None when it is missing or unreadable."""
    try:
        data = json.loads((project / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def stamp(value):
    """An aware datetime from ISO 8601 text, or None."""
    try:
        moment = datetime.datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.astimezone()


def windows(usage):
    """{window: (share, reset)} for each well-formed window in the usage file."""
    found = {}
    for key in WINDOWS:
        w = (usage or {}).get(key)
        try:
            share, at = w["used_percentage"], datetime.datetime.fromtimestamp(w["resets_at"], datetime.timezone.utc)
        except (TypeError, KeyError, ValueError, OverflowError, OSError):
            continue
        if isinstance(share, (int, float)):
            found[key] = (share, at)
    return found


def threshold(state):
    value = (state or {}).get("usage_threshold", DEFAULT_THRESHOLD)
    return value if isinstance(value, (int, float)) and 0 < value <= 100 else DEFAULT_THRESHOLD


def over(usage, limit, now):
    """(window, share, reset) for the window at or over `limit` that resets last, or None.
    A window whose reset has passed no longer counts."""
    hits = [(key, share, at) for key, (share, at) in windows(usage).items() if share >= limit and at > now]
    return max(hits, key=lambda hit: hit[2]) if hits else None


def parse_reset(text, now):
    """The next moment the limit text names, as an aware datetime. Takes Claude Code's
    `You've hit your 5-hour limit · resets 3:40am (Asia/Riyadh)`, the weekly form
    `resets Mon 12:00am`, or just the time. Without a timezone, the local one."""
    at = text.lower().rfind("resets")
    m = RESET_TEXT.match(text[at + len("resets"):] if at >= 0 else text)
    if not m or not (m.group(3) or m.group(4)):
        raise ValueError(f"no reset time in {text!r}")
    day, hour, minute, half, zone = m.groups()
    hour, minute = int(hour), int(minute or 0)
    if half:
        if not 1 <= hour <= 12:
            raise ValueError(f"no such hour: {hour}{half}")
        hour = hour % 12 + (12 if half.lower() == "pm" else 0)
    if hour > 23 or minute > 59:
        raise ValueError(f"no such time: {hour}:{minute:02d}")
    try:
        tz = zoneinfo.ZoneInfo(zone.strip()) if zone else now.tzinfo
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"unknown timezone {zone!r}") from None
    local = now.astimezone(tz)
    when = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if day:
        when += datetime.timedelta(days=(DAYS.index(day.lower()[:3]) - when.weekday()) % 7)
    while when <= local:
        when += datetime.timedelta(days=7 if day else 1)
    return when


def parse_when(text, now):
    """A reset time from Unix seconds, ISO 8601, or the limit text."""
    text = text.strip()
    if text.isdigit():
        return datetime.datetime.fromtimestamp(int(text), datetime.timezone.utc)
    return stamp(text) or parse_reset(text, now)


def left(deadline, now):
    """The time from now to the deadline, as `/autonomous continue` reads it: 2h30m."""
    hours, minutes = divmod(max(1, int((deadline - now).total_seconds() // 60)), 60)
    return f"{hours}h{minutes}m" if hours and minutes else f"{hours}h" if hours else f"{minutes}m"


def ago(moment, now):
    minutes = int((now - moment).total_seconds() // 60)
    return "just now" if minutes < 1 else f"{minutes} min ago" if minutes < 120 else f"{minutes // 60} h ago"


# ---------------------------------------------------------------- majles usage


def add_statusline(project):
    """Set the Majles status line in the project's settings, only when it has none."""
    path = project / core.SETTINGS
    try:
        settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        raise core.MajlesError(f"{core.SETTINGS} is not valid JSON; add the status line by hand") from None
    if not isinstance(settings, dict):
        raise core.MajlesError(f"{core.SETTINGS} is not a JSON object")
    if settings.get("statusLine"):
        print(f"Your {core.SETTINGS} already has a status line; it stays. To record usage too, "
              f"pipe the same input to: {STATUSLINE['command']}")
        return 0
    settings["statusLine"] = STATUSLINE
    core.write(project, core.SETTINGS, (json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode())
    print(f"Added the status line to {core.SETTINGS}. It shows in the next session.")
    return 0


def cmd_usage(project, check=False, statusline=False, now=None):
    """Print the last recorded usage and its age. With `check`, exit 1 when a window is at
    or over the run's threshold: autonomous mode's cue to wrap up."""
    if statusline:
        return add_statusline(project)
    now = now or datetime.datetime.now().astimezone()
    usage, limit = read_json(project, USAGE), threshold(read_json(project, STATE))
    if not usage:
        print("No usage recorded yet. The status line records it on claude.ai plans, after a "
              "session's first reply." + ("" if (read_json(project, core.SETTINGS) or {}).get("statusLine")
                                          else " Add it with: majles usage --statusline"))
        return 0
    for key, (share, at) in windows(usage).items():
        when = "has reset since" if at <= now else f"resets {at.astimezone(now.tzinfo):%a %H:%M}"
        print(f"{WINDOWS[key]} window: {share:g}% used, {when}")
    updated = stamp(usage.get("updated"))
    print(f"Recorded {ago(updated, now) if updated else 'at an unknown time'}, "
          f"by session {usage.get('session_id') or 'unknown'}.")
    hit = over(usage, limit, now)
    if hit:
        print(f"At or over the {limit:g}% threshold: wrap up, then `majles resume schedule`.")
    return 1 if check and hit else 0


# ---------------------------------------------------------------- the operating system job


def system_run(argv, input=None):
    """Run one scheduler command: (exit code, output, errors)."""
    try:
        r = subprocess.run(argv, input=input, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)
    return r.returncode, r.stdout, r.stderr


def scheduler(system):
    if system == "Darwin":
        return "launchd"
    if system == "Windows":
        return "schtasks"
    return "at" if shutil.which("at") else "cron"


def job_name(project):
    return "majles-resume-" + hashlib.sha256(str(project).encode()).hexdigest()[:10]


def script_text(kind, project, python, env_path, package):
    """The script the job runs: it calls `majles resume run` with the environment it needs."""
    log = project / LOG
    if kind == "schtasks":
        return (f'@echo off\r\ncd /d "{project}"\r\nset "PYTHONPATH={package}"\r\n'
                f'"{python}" -m majles resume run "{project}" >> "{log}" 2>&1\r\n')
    q = shlex.quote
    return (f"#!/bin/sh\n# Runs once after the usage limit resets. `majles resume cancel` removes it.\n"
            f"cd {q(str(project))} || exit 1\nexport PATH={q(env_path)}\nexport PYTHONPATH={q(package)}\n"
            f"exec {q(python)} -m majles resume run {q(str(project))} >> {q(str(log))} 2>&1\n")


def plist_text(name, script, when, log):
    """A launchd agent that runs `script` once, at the local time `when`."""
    return plistlib.dumps({
        "Label": f"app.{name}", "ProgramArguments": ["/bin/sh", str(script)],
        "StartCalendarInterval": {"Month": when.month, "Day": when.day, "Hour": when.hour, "Minute": when.minute},
        "StandardOutPath": str(log), "StandardErrorPath": str(log)}).decode()


def cron_line(name, script, when):
    return f"{when.minute} {when.hour} {when.day} {when.month} * /bin/sh {shlex.quote(str(script))} # {name}"


def install(job, when, run, home):
    """Arm the job for the local time `when`. Returns what removing it needs to know."""
    kind, name, script = job["kind"], job["name"], job["script"]
    if kind == "launchd":
        plist = home / "Library/LaunchAgents" / f"app.{name}.plist"
        plist.parent.mkdir(parents=True, exist_ok=True)
        plist.write_text(plist_text(name, script, when, job["log"]), encoding="utf-8")
        code, _, err = run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist)])
        job["plist"] = str(plist)
    elif kind == "at":
        code, out, err = run(["at", "-t", when.strftime("%Y%m%d%H%M")], input=f"/bin/sh {shlex.quote(script)}\n")
        found = re.search(r"job (\d+)", out + err)
        job["at_id"] = found.group(1) if found else None
    elif kind == "cron":
        _, current, _ = run(["crontab", "-l"])
        lines = [line for line in current.splitlines() if line.strip()]
        code, _, err = run(["crontab", "-"], input="\n".join(lines + [cron_line(name, script, when)]) + "\n")
    else:  # schtasks. Unverified: /SD may want the machine's own date format, not MM/DD/YYYY.
        code, _, err = run(["schtasks", "/Create", "/TN", name, "/SC", "ONCE", "/SD", when.strftime("%m/%d/%Y"),
                            "/ST", when.strftime("%H:%M"), "/TR", f'"{script}"', "/F"])
    if code != 0:
        raise core.MajlesError(f"{kind} refused the job: {err.strip() or 'no reason given'}")
    return job


def remove(job, run, inside=False):
    """Remove the job. From inside a launchd job, only its file: unloading it would stop
    the run in progress, and a stray load does nothing once the record is gone."""
    kind = job.get("kind")
    if kind == "launchd":
        if not inside:
            run(["launchctl", "bootout", f"gui/{os.getuid()}/app.{job['name']}"])
        pathlib.Path(job["plist"]).unlink(missing_ok=True)
    elif kind == "at" and job.get("at_id") and not inside:
        run(["atrm", job["at_id"]])
    elif kind == "cron":
        _, current, _ = run(["crontab", "-l"])
        kept = [line for line in current.splitlines() if line.strip() and not line.endswith(f"# {job['name']}")]
        run(["crontab", "-"], input="\n".join(kept) + "\n" if kept else "")
    elif kind == "schtasks" and not inside:
        run(["schtasks", "/Delete", "/TN", job["name"], "/F"])


# ---------------------------------------------------------------- majles resume


def log(project, message, now):
    (project / LOG).parent.mkdir(exist_ok=True)
    with open(project / LOG, "a", encoding="utf-8") as f:
        f.write(f"{now.isoformat(timespec='seconds')} {message}\n")


def claude_home():
    return pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or pathlib.Path.home() / ".claude")


def in_project(project, session, claude_dir):
    """Whether the session's transcript is in this project's folder. The folder name is
    the project's path with every character but letters and digits made a hyphen, as
    Claude Code names it (seen, not documented)."""
    folder = re.sub(r"[^A-Za-z0-9]", "-", str(project.resolve()))
    return bool(SESSION_ID.fullmatch(session or "")) and (claude_dir / "projects" / folder / f"{session}.jsonl").is_file()


def refusal(project, state, mode, session, claude_dir, now):
    """Why a resume must not happen now, or None when it may."""
    if not state:
        return f"no autonomous run here ({STATE})"
    if state.get("ended"):
        return "the run ended"
    if state.get("parked"):
        return f"the run is parked: {state['parked']}"
    deadline = stamp(state.get("deadline"))
    if not deadline or deadline <= now:
        return "the run's deadline has passed" if deadline else "the run has no deadline"
    if mode not in MODES:
        return f"permission mode {mode!r} is not one a job may use: {', '.join(MODES)}"
    recorded = state.get("permission_mode")
    if recorded in MODES and MODES.index(mode) > MODES.index(recorded):
        return f"permission mode {mode} is wider than the run's own, {recorded}"
    if not in_project(project, session, claude_dir):
        return f"session {session!r} is not one of this project's sessions"
    return None


def cmd_resume_schedule(project, session=None, at=None, mode=None, now=None, system=None, run=system_run,
                        claude_dir=None, home=None):
    now = now or datetime.datetime.now().astimezone()
    state, usage = read_json(project, STATE), read_json(project, USAGE) or {}
    if read_json(project, RECORD):
        raise core.MajlesError("a resume is already scheduled here; `majles resume cancel` removes it")
    session = session or usage.get("session_id")
    if not session:
        raise core.MajlesError(f"no session id: pass --session, or let the status line record it in {USAGE}")
    mode = mode or (state or {}).get("permission_mode") or "default"
    why = refusal(project, state, mode, session, claude_dir or claude_home(), now)
    if why:
        raise core.MajlesError(f"no resume scheduled: {why}")
    if at:
        try:
            reset = parse_when(at, now)
        except (ValueError, OverflowError) as e:
            raise core.MajlesError(f"--at: {e}") from None
    else:
        hit = over(usage, threshold(state), now)
        reset = hit[2] if hit else windows(usage).get("five_hour", (0, None))[1]
        if not reset or reset <= now:
            raise core.MajlesError(f"no reset time recorded in {USAGE}; pass --at with the limit message")
    when = (reset + MARGIN).astimezone(now.tzinfo)
    if when <= now:
        raise core.MajlesError(f"the reset time {when:%Y-%m-%d %H:%M} has passed")
    if when >= stamp(state["deadline"]):
        raise core.MajlesError(f"the reset ({when:%a %H:%M}) comes after the run's deadline; nothing to resume")
    claude = shutil.which("claude")
    if not claude:
        raise core.MajlesError("the claude command was not found on PATH")
    kind = scheduler(system or platform.system())
    script = project / (SCRIPT + (".cmd" if kind == "schtasks" else ".sh"))
    package = str(pathlib.Path(__file__).resolve().parent.parent)
    script.parent.mkdir(exist_ok=True)
    script.write_text(script_text(kind, project, sys.executable, os.environ.get("PATH", ""), package), encoding="utf-8")
    job = {"kind": kind, "name": job_name(project), "script": str(script), "log": str(project / LOG)}
    job = install(job, when.astimezone().replace(tzinfo=None), run, home or pathlib.Path.home())
    record = {"session": session, "at": when.isoformat(timespec="minutes"), "reset": reset.isoformat(),
              "permission_mode": mode, "claude": claude, "created": now.isoformat(timespec="seconds"), "job": job}
    (project / RECORD).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    log(project, f"scheduled: {kind} at {record['at']}, session {session}, mode {mode}", now)
    print(f"Resume scheduled for {when:%a %H:%M} ({kind}): session {session}, permission mode {mode}.\n"
          "The computer must be awake then. `majles resume cancel` removes it.")
    return 0


def cmd_resume_list(project):
    record = read_json(project, RECORD)
    if not record:
        print("No resume is scheduled here.")
        return 0
    print(f"{record['at']}  session {record['session']}  mode {record['permission_mode']}  "
          f"({record['job']['kind']}, {record['job']['name']})")
    return 0


def cmd_resume_cancel(project, run=system_run, now=None):
    now = now or datetime.datetime.now().astimezone()
    record = read_json(project, RECORD)
    if record:
        remove(record["job"], run)
    for rel in (RECORD, LOCK, SCRIPT + ".sh", SCRIPT + ".cmd"):
        (project / rel).unlink(missing_ok=True)
    log(project, "cancelled" if record else "cancel: nothing was scheduled", now)
    print("Resume cancelled." if record else "No resume was scheduled; the lock is cleared.")
    return 0


def take_lock(project, now):
    """Create the lock, or return False when a live resume holds it."""
    path = project / LOCK
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            pid = int(path.read_text().split()[0])
            if os.name == "nt":  # os.kill would end the process on Windows, not test it
                return False
            os.kill(pid, 0)
            return False
        except ProcessLookupError:
            path.unlink(missing_ok=True)  # its run died; take it over
            return take_lock(project, now)
        except (OSError, ValueError, IndexError):
            return False
    with os.fdopen(fd, "w") as f:
        f.write(f"{os.getpid()} {now.isoformat(timespec='seconds')}\n")
    return True


def cmd_resume_run(project, now=None, run=system_run, claude_dir=None, launch=subprocess.run):
    """What the job runs: check, remove the job, then resume the session once."""
    now = now or datetime.datetime.now().astimezone()
    record = read_json(project, RECORD)
    if not record:
        log(project, "run: nothing scheduled; did nothing", now)
        return 0
    remove(record["job"], run, inside=True)
    if not take_lock(project, now):
        (project / RECORD).unlink(missing_ok=True)
        log(project, "run: another resume holds the lock; did nothing", now)
        return 0
    try:
        (project / RECORD).unlink(missing_ok=True)  # a new limit in this run may schedule the next one
        state, usage = read_json(project, STATE), read_json(project, USAGE) or {}
        why = refusal(project, state, record["permission_mode"], record["session"], claude_dir or claude_home(), now)
        seen = stamp(usage.get("updated"))
        if not why and seen and seen >= stamp(record["reset"]):
            why = "a session here has recorded usage since the reset, so it is already running"
        if why:
            log(project, f"run: did nothing: {why}", now)
            return 0
        argv = [record["claude"], "-p", "--resume", record["session"], "--permission-mode",
                record["permission_mode"], f"/autonomous continue {left(stamp(state['deadline']), now)}"]
        log(project, "run: " + " ".join(shlex.quote(a) for a in argv), now)
        try:
            code = launch(argv, cwd=project).returncode
        except OSError as e:
            code = f"not started: {e}"
        log(project, f"run: claude exited {code}", datetime.datetime.now().astimezone())
        return 0
    finally:
        (project / LOCK).unlink(missing_ok=True)
        if not (project / RECORD).exists():  # else the run scheduled the next one, script and all
            for rel in (SCRIPT + ".sh", SCRIPT + ".cmd"):
                (project / rel).unlink(missing_ok=True)
