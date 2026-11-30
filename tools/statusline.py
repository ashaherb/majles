#!/usr/bin/env python3
"""The status line: show plan usage as you work, and record it for Majles.

Claude Code runs this after each reply, with the session as JSON on stdin
(https://code.claude.com/docs/en/statusline.md). It prints one short line, such as
`5h 62% · resets 15:40 · 7d 41%`, and writes the latest values to `.majles/usage.json`
in the project, where `majles usage` and autonomous mode read them.

The usage fields come only on claude.ai plans, and only after the session's first
reply. Without them it prints nothing and writes nothing. It never breaks the status
line: on any error it prints nothing. Standard library only.
"""

import datetime
import json
import os
import pathlib
import sys

USAGE = pathlib.Path(".majles") / "usage.json"
WINDOWS = (("five_hour", "5h"), ("seven_day", "7d"))


def windows(data):
    """The usage windows in the input that carry both a share and a reset time."""
    limits = data.get("rate_limits") or {}
    found = {}
    for key, _ in WINDOWS:
        window = limits.get(key) or {}
        share, resets = window.get("used_percentage"), window.get("resets_at")
        if isinstance(share, (int, float)) and isinstance(resets, (int, float)):
            found[key] = {"used_percentage": share, "resets_at": int(resets)}
    return found


def line(found, tz=None):
    """The status line text: each window's share, and when the 5-hour one resets."""
    parts = []
    for key, label in WINDOWS:
        if key in found:
            parts.append(f"{label} {round(found[key]['used_percentage'])}%")
            if key == "five_hour":
                at = datetime.datetime.fromtimestamp(found[key]["resets_at"], tz)
                parts.append(f"resets {at:%H:%M}")
    return " · ".join(parts)


def record(data, found, now):
    """Write the latest values, with the time and the session, to the project's usage file."""
    project = pathlib.Path((data.get("workspace") or {}).get("project_dir") or data.get("cwd") or ".")
    path = project / USAGE
    path.parent.mkdir(exist_ok=True)
    values = {"updated": now.isoformat(timespec="seconds"), "session_id": data.get("session_id"), **found}
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)  # whole file or nothing: a reader never sees half of it
    return path


def main(stdin=sys.stdin, stdout=sys.stdout, now=None, tz=None):
    try:
        data = json.load(stdin)
        found = windows(data) if isinstance(data, dict) else {}
        if found:
            record(data, found, now or datetime.datetime.now().astimezone())
        stdout.write(line(found, tz))
    except (OSError, ValueError, TypeError, AttributeError, OverflowError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
