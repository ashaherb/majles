"""Tests for gate_step.py.   python3 -m unittest tools/test_gate_step.py"""

import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import gate_step as g  # noqa: E402

TOOL = str(pathlib.Path(g.__file__).resolve())
PY = sys.executable


class GateStep(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name).resolve()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("commit", "-qm", "x", "--allow-empty")
        self.log = self.tmp / "log"

    def git(self, *args, cwd=None):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       cwd=cwd or self.repo, env=g.clean_env(), check=True, capture_output=True)

    def start(self, *args, cwd=None, env=None, signals=None):
        def handle():  # a suite run in the background inherits an ignored SIGINT
            for name in ("SIGINT", "SIGTERM", "SIGHUP"):
                signal.signal(getattr(signal, name), signals or signal.SIG_DFL)
        return subprocess.Popen([PY, TOOL, *args], cwd=cwd or self.repo, env=env, text=True,
                                preexec_fn=handle if g.fcntl else None,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def step(self, *args, **more):
        p = self.start(*args, **more)
        out, err = p.communicate(timeout=60)
        return p.returncode, out + err

    def note(self, seconds=0):
        """A step that writes when it starts and ends."""
        code = (f"import time; f=open({str(self.log)!r},'a'); f.write('start\\n'); f.flush(); "
                f"time.sleep({seconds}); f.write('end\\n')")
        return ["--", PY, "-c", code]

    def runs(self):
        return self.log.read_text().split().count("start") if self.log.exists() else 0

    def wait_for_start(self):
        deadline = time.monotonic() + 30
        while not self.runs():
            self.assertLess(time.monotonic(), deadline, "the step never started")
            time.sleep(0.05)

    def test_a_pass_is_quiet_and_a_failure_shows_its_output(self):
        self.assertEqual(self.step("30", "--", PY, "-c", "print('hello')"), (0, ""))
        code, out = self.step("30", "--", PY, "-c", "print('broken here'); raise SystemExit(3)")
        self.assertEqual(code, 3)
        self.assertIn("broken here", out)

    def test_a_missing_command_says_so(self):
        code, out = self.step("30", "--", "no-such-command-here")
        self.assertEqual(code, 127)
        self.assertIn("could not start no-such-command-here", out)

    @unittest.skipUnless(g.fcntl, "Unix only")
    def test_nothing_the_step_started_outlives_it(self):
        child = f"import time; time.sleep(3); open({str(self.log)!r},'a').write('alive')"
        spawn = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}]); time.sleep(%s)"
        code, out = self.step("1", "--", PY, "-c", spawn % 9)
        self.assertEqual(code, g.TIMED_OUT)
        self.assertIn("stopped after 1s", out)
        self.assertEqual(self.step("30", "--", PY, "-c", spawn % 0), (0, ""))
        time.sleep(3)
        self.assertFalse(self.log.exists(), "a child outlived its step")

    @unittest.skipUnless(g.fcntl, "Unix only")
    def test_a_cancelled_check_stops_its_step(self):
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            self.log.unlink(missing_ok=True)
            p = self.start("--alone", "30", *self.note(2))
            self.wait_for_start()
            p.send_signal(sig)
            p.communicate(timeout=30)
            self.assertEqual(p.returncode, 128 + sig)
            time.sleep(2)
            self.assertEqual(self.log.read_text().split(), ["start"], f"the step outlived {sig!r}")

    @unittest.skipUnless(g.fcntl, "Unix only")
    def test_a_signal_its_caller_ignores_does_not_cancel_it(self):
        p = self.start("--alone", "30", *self.note(1), signals=signal.SIG_IGN)
        self.wait_for_start()
        p.send_signal(signal.SIGHUP)
        p.communicate(timeout=30)
        self.assertEqual((p.returncode, self.log.read_text().split()), (0, ["start", "end"]))

    @unittest.skipUnless(g.fcntl, "Unix only")
    def test_a_step_that_ignores_the_request_is_killed(self):
        # Also when cancelled twice, and when it runs inside another step.
        stubborn = ["--", PY, "-c", "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                    f"f=open({str(self.log)!r},'a'); f.write('start\\n'); f.flush(); time.sleep(6); "
                    "f.write('end\\n')"]
        p = self.start("30", *stubborn)
        self.wait_for_start()
        for _ in range(2):
            p.send_signal(signal.SIGTERM)
            time.sleep(0.5)
        p.communicate(timeout=30)
        self.assertEqual(p.returncode, 128 + signal.SIGTERM)
        self.assertEqual(self.step("2", "--", PY, TOOL, "30", *stubborn)[0], g.TIMED_OUT)
        time.sleep(4)
        self.assertEqual(self.log.read_text().split(), ["start", "start"])

    def test_gits_hook_variables_do_not_reach_the_step(self):
        env = {**os.environ, "GIT_DIR": str(self.repo / ".git")}
        code, out = self.step("30", "--", PY, "-c", "import os; raise SystemExit('GIT_DIR' in os.environ)", env=env)
        self.assertEqual((code, out), (0, ""))

    @unittest.skipUnless(g.fcntl, "Unix only")
    def test_two_worktrees_take_turns(self):
        other = self.tmp / "other"
        self.git("worktree", "add", "-q", str(other), "-b", "other")
        both = [self.start("--alone", "30", *self.note(1), cwd=c) for c in (self.repo, other)]
        said = "".join(p.communicate(timeout=60)[1] for p in both)
        self.assertEqual([p.returncode for p in both], [0, 0])
        self.assertEqual(self.log.read_text().split(), ["start", "end", "start", "end"])
        self.assertIn("waiting for another check", said)

    @unittest.skipUnless(g.fcntl, "Unix only")
    def test_a_step_whose_runner_was_killed_still_holds_its_turn(self):
        first = self.start("--alone", "60", *self.note(3))
        self.wait_for_start()
        first.kill()
        first.communicate()
        code, out = self.step("--alone", "--wait", "0.2", "30", *self.note())
        self.assertEqual(code, g.NO_LOCK)
        self.assertIn("waited 0.2s", out)
        self.assertEqual(self.step("--alone", "--wait", "20", "30", *self.note())[0], 0)
        self.assertEqual(self.log.read_text().split(), ["start", "end", "start", "end"])

    @unittest.skipUnless(g.fcntl, "Unix only")
    def test_a_daemon_the_step_left_does_not_keep_the_lock(self):
        spawn = ("import subprocess; subprocess.Popen(['sleep','8'], start_new_session=True, close_fds=False)")
        self.assertEqual(self.step("--alone", "30", "--", PY, "-c", spawn)[0], 0)
        self.assertEqual(self.step("--alone", "--wait", "0.2", "30", *self.note())[0], 0)

    @unittest.skipUnless(g.fcntl, "Unix only")
    def test_one_inside_another_does_not_wait_for_itself(self):
        code, _ = self.step("--alone", "20", "--", PY, TOOL, "--alone", "--wait", "5", "10", *self.note())
        self.assertEqual((code, self.runs()), (0, 1))

    def test_every_check_runs_even_on_the_same_tree(self):
        for _ in range(2):
            self.assertEqual(self.step("--alone", "30", *self.note())[0], 0)
        self.assertEqual(self.runs(), 2)


if __name__ == "__main__":
    unittest.main()
