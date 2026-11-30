"""Tests for usage limits.   python3 -m unittest majles/test_usage.py"""

import datetime
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import cli, usage  # noqa: E402
from majles.test_cli import quiet  # noqa: E402

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 11, 30, 12, 0, tzinfo=UTC)  # a Monday
SESSION = "6352bfe6-5142-4acc-8375-2d32aca7b5de"


def at(hours=0, minutes=0):
    return NOW + datetime.timedelta(hours=hours, minutes=minutes)


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = pathlib.Path(tmp.name).resolve()
        (self.project / ".majles").mkdir()
        self.state(deadline=at(4).isoformat())
        self.usage(five=95, reset=at(1))

    def put(self, rel, data):
        (self.project / rel).write_text(json.dumps(data))

    def state(self, **fields):
        self.put(usage.STATE, {"started": NOW.isoformat(), "goal": "", **fields})

    def usage(self, five, reset, updated=NOW):
        self.put(usage.USAGE, {"updated": updated.isoformat(), "session_id": SESSION,
                               "five_hour": {"used_percentage": five, "resets_at": int(reset.timestamp())},
                               "seven_day": {"used_percentage": 40, "resets_at": int(at(72).timestamp())}})


class Usage(Project):
    def test_check_exits_1_at_the_threshold_and_0_below_it(self):
        code, out = quiet(usage.cmd_usage, self.project, True, False, NOW)
        self.assertEqual(code, 1)
        self.assertIn("5-hour window: 95% used", out)
        self.assertIn("At or over the 90% threshold", out)
        self.state(deadline=at(4).isoformat(), usage_threshold=97)
        self.assertEqual(quiet(usage.cmd_usage, self.project, True, False, NOW)[0], 0)

    def test_a_window_that_has_reset_no_longer_counts(self):
        self.usage(five=99, reset=at(-1))
        code, out = quiet(usage.cmd_usage, self.project, True, False, NOW)
        self.assertEqual(code, 0)
        self.assertIn("has reset since", out)

    def test_the_later_reset_wins_when_both_windows_are_over(self):
        data = {"five_hour": {"used_percentage": 95, "resets_at": int(at(1).timestamp())},
                "seven_day": {"used_percentage": 100, "resets_at": int(at(30).timestamp())}}
        self.assertEqual(usage.over(data, 90, NOW), ("seven_day", 100, at(30)))

    def test_statusline_is_added_only_where_there_is_none(self):
        quiet(usage.add_statusline, self.project)
        settings = self.project / cli.SETTINGS
        self.assertEqual(json.loads(settings.read_text())["statusLine"], usage.STATUSLINE)
        settings.write_text(json.dumps({"statusLine": {"type": "command", "command": "mine.sh"}}))
        code, out = quiet(usage.add_statusline, self.project)
        self.assertEqual(json.loads(settings.read_text())["statusLine"]["command"], "mine.sh")
        self.assertIn("already has a status line", out)
