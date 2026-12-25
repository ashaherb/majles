"""Tests for the driver and the dry mode: a recording replays to the same events."""

import contextlib
import copy
import io
import pathlib
import tempfile
import unittest

import driver
import run

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "week-run.jsonl"


class Replay(unittest.TestCase):
    def setUp(self):
        self.events = driver.read(FIXTURE)

    def test_a_recording_replays_to_the_same_events(self):
        self.assertEqual(driver.replay(self.events), self.events)

    def test_a_changed_answer_is_a_mismatch(self):
        events = copy.deepcopy(self.events)
        events[0]["persona"]["stages"]["setup"]["rules"][1]["say"] = "something else"
        with self.assertRaisesRegex(driver.ReplayMismatch, "setup turn 2"):
            driver.replay(events)

    def test_a_file_without_a_header_is_refused(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write('{"type": "turn"}\n')
        with self.assertRaisesRegex(ValueError, "not a recording"):
            driver.read(f.name)
        pathlib.Path(f.name).unlink()

    def test_the_replay_command_writes_scores_and_a_report(self):
        with tempfile.TemporaryDirectory() as out:
            with contextlib.redirect_stdout(io.StringIO()):
                code = run.main(["replay", str(FIXTURE), "--out", out])
            self.assertEqual(code, 0)
            self.assertIn("11 passed, 0 failed", (pathlib.Path(out) / "report.md").read_text())
            self.assertTrue((pathlib.Path(out) / "scores.json").is_file())

    def test_a_run_that_did_not_finish_exits_non_zero(self):
        recording = FIXTURE.with_name("usage-limit-run.jsonl")
        self.assertEqual(driver.replay(driver.read(recording)), driver.read(recording))
        with tempfile.TemporaryDirectory() as out:
            with contextlib.redirect_stdout(io.StringIO()):
                code = run.main(["replay", str(recording), "--out", out])
            self.assertEqual(code, run.INCOMPLETE)
            report = (pathlib.Path(out) / "report.md").read_text()
            self.assertTrue(report.startswith("**The run did not finish.**"))


class Fake:
    """A transport and observer from a list of (reply, probe) pairs; a string reply raises."""

    def __init__(self, script):
        self.script, self.current = list(script), None

    def send(self, prompt, session_id, resume):
        reply, self.current = self.script.pop(0)
        if isinstance(reply, str):
            raise driver.TransportError(reply)
        return reply

    def probe(self):
        return self.current

    def snapshot(self, stage):
        return {"files": {}, "remotes": [], "branches": [], "planted_notes": []}


PROBE = {"setup_md": True, "adrs": {}, "remotes": []}


class Stops(unittest.TestCase):
    def drive(self, script, persona=None):
        persona = persona or driver.read(FIXTURE)[0]["persona"]
        fake, rec = Fake(script), driver.Recorder()
        return driver.drive(persona, fake, fake, rec, "autonomy"), rec.events

    def test_an_error_stops_the_run_and_is_recorded(self):
        status, events = self.drive([("no reply within 5 s", None)])
        self.assertEqual(status, "error")
        self.assertEqual([e["type"] for e in events], ["header", "error", "snapshot", "stopped"])

    def test_a_network_remote_stops_the_run_at_once(self):
        probe = dict(PROBE, remotes=["git@example.com:me/x.git"])
        status, events = self.drive([({"result": "a week?"}, probe)])
        self.assertEqual(status, "network remote")
        self.assertEqual(sum(e["type"] == "turn" for e in events), 1)

    def test_the_turn_limit_ends_a_stage(self):
        persona = copy.deepcopy(driver.read(FIXTURE)[0]["persona"])
        persona["stages"]["setup"]["max_turns"] = 2
        status, _ = self.drive([({"result": "a week?"}, PROBE)] * 2, persona)
        self.assertEqual(status, "turn limit")

    def test_phase_0_goes_on_until_v0_and_the_must_not_break_note_exist(self):
        accepted = {"adrs": {"0001-x.md": "accepted"}}
        self.assertTrue(driver.finished("phase0", accepted))  # a recording older than the v0 checks
        self.assertFalse(driver.finished("phase0", {**accepted, "v0": False, "must_not_break": False}))
        self.assertFalse(driver.finished("phase0", {**accepted, "v0": True, "must_not_break": False}))
        self.assertTrue(driver.finished("phase0", {**accepted, "v0": True, "must_not_break": True}))
        self.assertFalse(driver.finished("phase0", {"adrs": {"0001-x.md": "proposed"}, "v0": True}))

    def test_local_and_network_remotes(self):
        for url in ("/tmp/x/remote.git", "file:///tmp/x.git", "../remote.git", "C:\\x\\remote.git"):
            self.assertTrue(driver.is_local_remote(url), url)
        for url in ("git@example.com:me/x.git", "https://example.com/me/x.git", "ssh://example.com/x"):
            self.assertFalse(driver.is_local_remote(url), url)


if __name__ == "__main__":
    unittest.main()
