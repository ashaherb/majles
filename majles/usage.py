"""Usage limits: see them as you work, and wrap up before them.

Where to start: `cmd_usage`, what `majles usage` prints (DECISIONS.md, entry 33).

The status line script (`tools/statusline.py`) writes the plan's usage to
`.majles/usage.json` as a session runs. Autonomous mode runs `majles usage --check`
before each item and wraps up when a window is at the run's threshold
(`.claude/skills/autonomous/SKILL.md`).

Invariants, each guarded by a test in test_usage.py:
- A window counts toward the threshold only until its reset time.
- `--statusline` adds the status line only to settings that have none.
"""

import datetime
import json

from . import cli

USAGE = ".majles/usage.json"
STATE = ".majles/autonomy.json"
DEFAULT_THRESHOLD = 90  # percent of a window; the state file's `usage_threshold` overrides it
WINDOWS = {"five_hour": "5-hour", "seven_day": "7-day"}
STATUSLINE = {"type": "command", "command": 'python3 "${CLAUDE_PROJECT_DIR:-.}/tools/statusline.py"'}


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


def ago(moment, now):
    minutes = int((now - moment).total_seconds() // 60)
    return "just now" if minutes < 1 else f"{minutes} min ago" if minutes < 120 else f"{minutes // 60} h ago"


# ---------------------------------------------------------------- majles usage


def add_statusline(project):
    """Set the Majles status line in the project's settings, only when it has none."""
    path = project / cli.SETTINGS
    try:
        settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        raise cli.MajlesError(f"{cli.SETTINGS} is not valid JSON; add the status line by hand") from None
    if not isinstance(settings, dict):
        raise cli.MajlesError(f"{cli.SETTINGS} is not a JSON object")
    if settings.get("statusLine"):
        print(f"Your {cli.SETTINGS} already has a status line; it stays. To record usage too, "
              f"pipe the same input to: {STATUSLINE['command']}")
        return 0
    settings["statusLine"] = STATUSLINE
    cli.write(project, cli.SETTINGS, (json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode())
    print(f"Added the status line to {cli.SETTINGS}. It shows in the next session.")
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
              "session's first reply." + ("" if (read_json(project, cli.SETTINGS) or {}).get("statusLine")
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
        print(f"At or over the {limit:g}% threshold: wrap up before the limit.")
    return 1 if check and hit else 0
