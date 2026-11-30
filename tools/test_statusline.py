"""Tests for statusline.py.   python3 -m unittest tools/test_statusline.py"""

import datetime
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import statusline as sl  # noqa: E402

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
RESET = int(datetime.datetime(2026, 11, 30, 15, 40, tzinfo=UTC).timestamp())


class StatusLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = pathlib.Path(self.tmp.name)

    def run_with(self, data):
        out = io.StringIO()
        self.assertEqual(sl.main(io.StringIO(json.dumps(data)), out, NOW, UTC), 0)
        return out.getvalue()

    def test_prints_the_line_and_records_the_values(self):
        data = {"session_id": "abc-123", "workspace": {"project_dir": str(self.project)},
                "rate_limits": {"five_hour": {"used_percentage": 62.4, "resets_at": RESET},
                                "seven_day": {"used_percentage": 41, "resets_at": RESET + 86400}}}
        self.assertEqual(self.run_with(data), "5h 62% · resets 15:40 · 7d 41%")
        saved = json.loads((self.project / ".majles/usage.json").read_text())
        self.assertEqual(saved["session_id"], "abc-123")
        self.assertEqual(saved["five_hour"], {"used_percentage": 62.4, "resets_at": RESET})
        self.assertEqual(saved["updated"], "2026-11-30T12:00:00+00:00")

    def test_without_usage_fields_it_prints_and_writes_nothing(self):
        # An API key session, or before the first reply: no rate_limits at all.
        self.assertEqual(self.run_with({"workspace": {"project_dir": str(self.project)}}), "")
        self.assertFalse((self.project / ".majles").exists())

    def test_bad_input_never_breaks_the_status_line(self):
        out = io.StringIO()
        self.assertEqual(sl.main(io.StringIO("not json"), out, NOW, UTC), 0)
        self.assertEqual(out.getvalue(), "")
