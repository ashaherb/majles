"""Tests for usage limits and the resume job.   python3 -m unittest majles/test_usage.py

No test installs or runs a real job: every scheduler call goes to `Fake`, and `claude`
is a recorded call that never starts."""

import datetime
import json
import os
import pathlib
import plistlib
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import core, usage  # noqa: E402
from majles.test_cli import quiet  # noqa: E402

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 11, 30, 12, 0, tzinfo=UTC)  # a Monday
SESSION = "6352bfe6-5142-4acc-8375-2d32aca7b5de"


def at(hours=0, minutes=0):
    return NOW + datetime.timedelta(hours=hours, minutes=minutes)


class Fake:
    """Stands in for the scheduler commands: records each call, answers from `replies`."""

    def __init__(self, **replies):
        self.calls, self.replies = [], replies

    def __call__(self, argv, input=None):
        self.calls.append((argv, input))
        return self.replies.get(argv[0], (0, "", ""))


class ParseReset(unittest.TestCase):
    def test_the_real_limit_text_with_its_timezone(self):
        text = "You've hit your 5-hour limit · resets 3:40am (Asia/Riyadh) · out of usage credits"
        early = datetime.datetime(2026, 11, 30, 0, 0, tzinfo=UTC)  # 3:00am in Riyadh
        self.assertEqual(usage.parse_reset(text, early).astimezone(UTC), early.replace(minute=40))
        late = datetime.datetime(2026, 11, 30, 1, 0, tzinfo=UTC)  # 4:00am: the next day's 3:40
        self.assertEqual(usage.parse_reset(text, late).astimezone(UTC), datetime.datetime(2026, 12, 1, 0, 40, tzinfo=UTC))

    def test_weekly_form_and_plain_times(self):
        weekly = usage.parse_reset("You've hit your weekly limit · resets Mon 12:00am", NOW)
        self.assertEqual(weekly, datetime.datetime(2026, 12, 7, 0, 0, tzinfo=UTC))  # Monday noon now: next Monday
        self.assertEqual(usage.parse_reset("resets Wed 12:30pm", NOW), datetime.datetime(2026, 12, 2, 12, 30, tzinfo=UTC))
        self.assertEqual(usage.parse_reset("resets 3:45pm", NOW), at(3, 45))
        self.assertEqual(usage.parse_reset("15:40", NOW), at(3, 40))
        self.assertEqual(usage.parse_reset("11am", NOW), at(23))

    def test_text_it_cannot_read_is_refused(self):
        for text in ("no time here", "resets 13pm", "resets 3:40am (Mars/Base)", "resets 25:00"):
            with self.assertRaises(ValueError, msg=text):
                usage.parse_reset(text, NOW)

    def test_when_from_unix_seconds_or_iso(self):
        self.assertEqual(usage.parse_when(str(int(at(2).timestamp())), NOW), at(2))
        self.assertEqual(usage.parse_when("2026-11-30T15:00:00+00:00", NOW), at(3))

    def test_time_left_reads_as_autonomous_continue_takes_it(self):
        self.assertEqual(usage.left(at(2, 30), NOW), "2h30m")
        self.assertEqual(usage.left(at(3), NOW), "3h")
        self.assertEqual(usage.left(at(0, 45), NOW), "45m")


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name).resolve()
        self.project, self.claude_dir, self.home = self.root / "proj", self.root / "claude", self.root / "home"
        (self.project / ".majles").mkdir(parents=True)
        folder = self.claude_dir / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.project))
        folder.mkdir(parents=True)
        (folder / f"{SESSION}.jsonl").write_text("{}\n")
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

    def schedule(self, system="Linux", run=None, **kw):
        run = run or Fake(at=(0, "", "job 12 at Mon Nov 30 13:05:00 2026"))
        with mock.patch.object(usage.shutil, "which", lambda name: f"/usr/bin/{name}"):
            code, out = quiet(lambda: usage.cmd_resume_schedule(
                self.project, now=NOW, system=system, run=run, claude_dir=self.claude_dir, home=self.home, **kw))
        return code, out, run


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
        settings = self.project / core.SETTINGS
        self.assertEqual(json.loads(settings.read_text())["statusLine"], usage.STATUSLINE)
        settings.write_text(json.dumps({"statusLine": {"type": "command", "command": "mine.sh"}}))
        code, out = quiet(usage.add_statusline, self.project)
        self.assertEqual(json.loads(settings.read_text())["statusLine"]["command"], "mine.sh")
        self.assertIn("already has a status line", out)


class JobText(Project):
    def test_launchd_plist_runs_the_script_once_at_that_time(self):
        when = datetime.datetime(2026, 12, 1, 3, 45)
        plist = plistlib.loads(usage.plist_text("majles-resume-x", "/p/.majles/resume.sh", when, "/p/log").encode())
        self.assertEqual(plist["StartCalendarInterval"], {"Month": 12, "Day": 1, "Hour": 3, "Minute": 45})
        self.assertEqual(plist["ProgramArguments"], ["/bin/sh", "/p/.majles/resume.sh"])
        self.assertNotIn("RunAtLoad", plist)

    def test_cron_line_and_scripts(self):
        when = datetime.datetime(2026, 12, 1, 3, 45)
        self.assertEqual(usage.cron_line("majles-resume-x", "/p/r.sh", when), "45 3 1 12 * /bin/sh /p/r.sh # majles-resume-x")
        for kind in ("cron", "schtasks"):
            text = usage.script_text(kind, self.project, "/py", "/bin", "/pkg")
            self.assertIn("-m majles resume run", text)
            self.assertNotIn("dangerously", text)

    def test_install_and_remove_through_the_injected_scheduler(self):
        when = datetime.datetime(2026, 12, 1, 3, 45)
        run = Fake(crontab=(0, "0 1 * * * backup.sh\n", ""))
        job = usage.install({"kind": "cron", "name": "majles-resume-x", "script": "/p/r.sh"}, when, run, self.home)
        self.assertEqual(run.calls[-1][1], "0 1 * * * backup.sh\n45 3 1 12 * /bin/sh /p/r.sh # majles-resume-x\n")
        run.replies["crontab"] = (0, run.calls[-1][1], "")
        usage.remove(job, run)
        self.assertEqual(run.calls[-1][1], "0 1 * * * backup.sh\n")  # only our line goes
        run = Fake()
        job = usage.install({"kind": "schtasks", "name": "n", "script": "C:\\p\\r.cmd"}, when, run, self.home)
        self.assertEqual(run.calls[0][0][:8], ["schtasks", "/Create", "/TN", "n", "/SC", "ONCE", "/SD", "12/01/2026"])
        with self.assertRaises(core.MajlesError):
            usage.install({"kind": "at", "name": "n", "script": "/r.sh"}, when, Fake(at=(1, "", "no")), self.home)

    @unittest.skipUnless(hasattr(os, "getuid"), "launchd is macOS")
    def test_launchd_job_removes_only_its_file_from_inside(self):
        when = datetime.datetime(2026, 12, 1, 3, 45)
        job = usage.install({"kind": "launchd", "name": "n", "script": "/r.sh", "log": "/l"}, when, Fake(), self.home)
        self.assertTrue(pathlib.Path(job["plist"]).is_file())
        run = Fake()
        usage.remove(job, run, inside=True)
        self.assertEqual(run.calls, [])  # bootout would stop the run in progress
        self.assertFalse(pathlib.Path(job["plist"]).exists())


class Schedule(Project):
    def test_schedules_the_recorded_reset_plus_five_minutes(self):
        code, out, run = self.schedule()
        self.assertEqual(code, 0, out)
        record = json.loads((self.project / usage.RECORD).read_text())
        self.assertEqual(usage.stamp(record["at"]), at(1, 5))
        self.assertEqual((record["session"], record["permission_mode"], record["job"]["at_id"]), (SESSION, "default", "12"))
        self.assertEqual(run.calls[0][0][:2], ["at", "-t"])
        self.assertIn("scheduled", (self.project / usage.LOG).read_text())

    def test_takes_the_limit_text_and_refuses_a_second_job(self):
        code, out, _ = self.schedule(at="You've hit your 5-hour limit · resets 1:30pm (UTC)")
        self.assertEqual(json.loads((self.project / usage.RECORD).read_text())["at"], "2026-11-30T13:35+00:00")
        with self.assertRaisesRegex(core.MajlesError, "already scheduled"):
            self.schedule()

    def test_refusals(self):
        cases = [({"permission_mode": "bypassPermissions"}, {}, "not one a job may use"),
                 ({"permission_mode": "auto"}, {"permission_mode": "acceptEdits"}, "wider than the run's own"),
                 ({"session": "0000aaaa-other"}, {}, "not one of this project's sessions"),
                 ({}, {"ended": NOW.isoformat()}, "the run ended"),
                 ({}, {"parked": "a deploy"}, "parked"),
                 ({}, {"deadline": at(0, 30).isoformat()}, "after the run's deadline"),
                 ({}, {"deadline": at(-1).isoformat()}, "deadline has passed")]
        for args, state, why in cases:
            self.state(**{"deadline": at(4).isoformat(), **state})
            mode = args.pop("permission_mode", None)
            with self.assertRaisesRegex(core.MajlesError, why, msg=why):
                self.schedule(mode=mode, **args)
            self.assertFalse((self.project / usage.RECORD).exists())


class Run(Project):
    def setUp(self):
        super().setUp()
        self.state(deadline=at(4).isoformat(), permission_mode="acceptEdits")
        self.schedule()
        self.launched = []

    def run_job(self, now=None):
        launch = lambda argv, cwd: self.launched.append(argv) or mock.Mock(returncode=0)  # noqa: E731
        return usage.cmd_resume_run(self.project, now or at(1, 5), Fake(), self.claude_dir, launch)

    def test_resumes_the_session_once_with_the_runs_own_mode(self):
        self.assertEqual(self.run_job(), 0)
        self.assertEqual(self.launched, [["/usr/bin/claude", "-p", "--resume", SESSION, "--permission-mode",
                                          "acceptEdits", "/autonomous continue 2h55m"]])
        for rel in (usage.RECORD, usage.LOCK, usage.SCRIPT + ".sh"):
            self.assertFalse((self.project / rel).exists(), rel)
        self.assertIn("claude exited 0", (self.project / usage.LOG).read_text())
        self.run_job()
        self.assertEqual(len(self.launched), 1)  # the record is gone: a stray second firing does nothing

    def test_does_nothing_when_the_run_ended_or_the_deadline_passed(self):
        self.state(deadline=at(4).isoformat(), ended=at(1).isoformat())
        self.run_job()
        self.assertEqual(self.launched, [])
        self.assertIn("did nothing: the run ended", (self.project / usage.LOG).read_text())

    def test_does_nothing_when_another_resume_holds_the_lock(self):
        (self.project / usage.LOCK).write_text(f"{os.getpid()} now\n")  # a live process
        self.run_job()
        self.assertEqual(self.launched, [])
        self.assertTrue((self.project / usage.LOCK).exists())

    def test_does_nothing_when_a_session_here_is_already_running(self):
        self.usage(five=3, reset=at(6), updated=at(1, 2))  # recorded after the reset
        self.run_job()
        self.assertEqual(self.launched, [])
