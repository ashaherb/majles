"""Tests for `majles done-check`.   python3 -m unittest majles/test_donecheck.py

No test calls GitHub: `git` and `gh` answer from `Fake`."""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import cli, core, donecheck  # noqa: E402
from majles.test_cli import quiet  # noqa: E402
from majles.test_trycheck import SHOTS, TRY as TRY_FILE  # noqa: E402

REMOTE = "git@github.com-mine:someone/app.git\n"
GREEN = [{"name": "gate", "status": "COMPLETED", "conclusion": "SUCCESS"},
         {"context": "e2e", "state": "SUCCESS"}]
NOTE = "Behaviour: a booked slot is never given twice.\n```diff\n-if taken:\n+if False:\n```\n" \
       "Failing run: 1 failed. Passing run: 12 passed.\n"
TRY = "# Try it\n\n## Slice 1\n\n1. Open the app. You should see: the list.\n\nTried: 2026-12-01\n\n## Slice 2\n\n1. x\n"


class Fake:
    """Stands in for `git` and `gh`: records each call, answers from `replies` by tool name."""

    def __init__(self, **replies):
        self.calls, self.replies = [], replies

    def __call__(self, argv, cwd=None, timeout=None):
        self.calls.append(argv)
        code, out, err = self.replies.get(argv[0], (0, "", ""))
        return subprocess.CompletedProcess(argv, code, out, err)


def pr_view(checks, number=7):
    return 0, json.dumps({"number": number, "headRefOid": "3f2a1c9ab", "statusCheckRollup": checks}), ""


def has_gh(name):
    return f"/usr/bin/{name}" if name == "gh" else None


class DoneCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = pathlib.Path(self.tmp.name)
        self.tests = self.project / "web" / "e2e"
        self.tests.mkdir(parents=True)
        self.write("must-not-break.md", NOTE)
        self.write("try-it.md", TRY)
        self.write("live-check.md", "Address: https://app.example\nCommit 3f2a1c9: passed.\n")
        self.write("v0.spec.ts", "test('v0 opens', () => {})\n")
        self.tries = self.project / "docs" / "status" / "tries"
        (self.tries / "slice-1").mkdir(parents=True)
        for name in SHOTS:
            (self.tries / "slice-1" / name).write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.tries / "slice-1.md").write_text(TRY_FILE, encoding="utf-8")
        self.github = Fake(git=(0, REMOTE, ""), gh=pr_view(GREEN))

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        (self.tests / name).write_text(text, encoding="utf-8")

    def items(self, slice_no=1, pr=7, run=None, which=has_gh, tests=None):
        found = donecheck.evidence(self.project, slice_no, pr, tests, run or self.github, which)
        return {item.what: item for item in found}

    def status(self, what, **kw):
        return self.items(**kw)[what].status

    def test_every_item_present_passes_and_exits_0(self):
        items = self.items()
        self.assertEqual([i.status for i in items.values()], [donecheck.PRESENT] * 6, items)
        self.assertEqual(self.github.calls[-1][:4], ["gh", "pr", "view", "7"])
        code, out = quiet(donecheck.cmd_done_check, self.project, "slice-1", 7, None, (), self.github, has_gh)
        self.assertEqual(code, 0, out)
        self.assertIn("#7 at 3f2a1c9, 2 checks green", out)

    def test_a_pull_request_alone_needs_the_gate_and_the_v0_check(self):
        self.assertEqual(list(self.items(slice_no=None)), [donecheck.GATE, donecheck.V0])
        self.assertNotIn(donecheck.LIVE, self.items(slice_no=2))
        self.assertEqual(list(self.items())[2:4], [donecheck.TRY, donecheck.TRY_FILE])

    def test_a_slice_needs_its_try_file_whole(self):
        self.assertIn("no docs/status/tries/slice-2.md", self.items(slice_no=2)[donecheck.TRY_FILE].detail)
        (self.tries / "slice-1" / "home-desktop-ar.png").unlink()
        item = self.items()[donecheck.TRY_FILE]
        self.assertEqual(item.status, donecheck.MISSING)
        self.assertIn("lacks screens; run majles try-check slice-1", item.detail)
        code, out = quiet(donecheck.cmd_done_check, self.project, "slice-1", 7, None, ["try-file"], self.github,
                          has_gh)
        self.assertEqual(code, 1, out)  # a missing file can't be vouched for
        self.assertIn("missing           try-file:", out)

    def test_slice_1_needs_the_best_part_liked_or_waived_when_its_plan_names_one(self):
        plan = self.project / "CLAUDE.md"
        plan.write_text("### Slice N. <name>\n\nBest part: the template\n\n### Slice 1. Book\n\nExit test: x\n",
                        encoding="utf-8")
        self.assertNotIn(donecheck.BEST, self.items())  # a plan drafted before the rule
        plan.write_text("### Slice 1. Book\n\nBest part: the week at a glance\n\n### Slice 2. Pay\n", encoding="utf-8")
        self.assertNotIn(donecheck.BEST, self.items(slice_no=2))
        page, words = self.tries / "best-part.md", self.project / "docs" / "direction.md"
        self.assertIn("no docs/status/tries/best-part.md", self.items()[donecheck.BEST].detail)
        page.write_text(TRY_FILE, encoding="utf-8")
        self.assertIn("no `Liked: d-N`", self.items()[donecheck.BEST].detail)
        page.write_text(TRY_FILE + "\nLiked: d-3\n", encoding="utf-8")
        self.assertIn("does not open with", self.items()[donecheck.BEST].detail)
        words.write_text("## d-3. 2026-12-26: the week view\n", encoding="utf-8")
        self.assertEqual(self.items()[donecheck.BEST], (donecheck.BEST, donecheck.PRESENT, "liked, d-3"))
        for no in ("no, d-3", "not yet (d-3)"):
            page.write_text(TRY_FILE + f"\nLiked: {no}\n", encoding="utf-8")
            self.assertEqual(self.status(donecheck.BEST), donecheck.MISSING, no)
        page.write_text("Liked: d-3\n", encoding="utf-8")  # liked, with no try behind it
        self.assertEqual(self.status(donecheck.BEST), donecheck.MISSING)
        page.write_text("Waived: d-3, go wider first\n", encoding="utf-8")
        self.assertEqual(self.items()[donecheck.BEST].detail, "waived, d-3")
        self.assertEqual(list(self.items())[4], donecheck.BEST)

    def test_the_gate_is_missing_when_a_check_failed_ran_none_or_is_running(self):
        for checks, word in ((GREEN[:1] + [{"name": "lint", "status": "COMPLETED", "conclusion": "FAILURE"}], "lint"),
                             ([], "no checks ran"),
                             ([{"name": "gate", "status": "IN_PROGRESS", "conclusion": ""}], "still running")):
            item = self.items(run=Fake(git=(0, REMOTE, ""), gh=pr_view(checks)))[donecheck.GATE]
            self.assertEqual(item.status, donecheck.MISSING, checks)
            self.assertIn(word, item.detail)

    def test_a_slice_with_no_pull_request_on_its_branch_is_missing_the_gate(self):
        run = Fake(git=(0, REMOTE, ""), gh=(1, "", "no pull requests found for branch \"main\"\n"))
        item = self.items(pr=None, run=run)[donecheck.GATE]
        self.assertEqual((item.status, run.calls[-1][:4]), (donecheck.MISSING, ["gh", "pr", "view", "--json"]))
        self.assertIn("--pr N", item.detail)

    def test_off_github_or_without_gh_the_gate_cant_be_checked_and_counts_as_missing(self):
        local = Fake(git=(0, "/srv/git/app.git\n", ""))
        self.assertEqual(self.status(donecheck.GATE, run=local), donecheck.UNKNOWN)
        self.assertEqual(self.status(donecheck.GATE, which=lambda name: None), donecheck.UNKNOWN)
        self.assertEqual(self.status(donecheck.GATE, run=Fake(git=(0, REMOTE, ""), gh=(1, "", "timeout"))),
                         donecheck.UNKNOWN)
        self.assertFalse([c for c in local.calls if c[0] == "gh"])
        code, out = quiet(donecheck.cmd_done_check, self.project, "slice-1", None, None, (), local, has_gh)
        self.assertEqual(code, 1, out)
        self.assertIn("can't check here", out)
        self.assertIn("to check it by hand: open the pull request's checks", out)
        self.assertIn("--checked-by-hand gate", out)

    def test_the_developer_can_vouch_for_an_item_it_cant_check_but_not_for_a_missing_one(self):
        local = Fake(git=(0, "/srv/git/app.git\n", ""))
        for vouch in (["gate"], ["all"]):
            code, out = quiet(donecheck.cmd_done_check, self.project, "slice-1", None, None, vouch, local, has_gh)
            self.assertEqual(code, 0, out)
            self.assertIn("checked by hand   gate", out)
        (self.tests / "live-check.md").unlink()
        code, out = quiet(donecheck.cmd_done_check, self.project, "slice-1", None, None, ["all"], local, has_gh)
        self.assertEqual(code, 1, out)
        self.assertIn("missing           live-check", out)
        with self.assertRaises(core.MajlesError):
            donecheck.cmd_done_check(self.project, "slice-1", None, None, ["gates"], local, has_gh)

    def test_the_planted_bug_note_missing_or_incomplete(self):
        self.write("must-not-break.md", "Behaviour: a booked slot is never given twice. It passed.\n")
        item = self.items()[donecheck.PLANTED]
        self.assertEqual(item.status, donecheck.MISSING)
        self.assertIn("the planted diff and the failing run", item.detail)
        (self.tests / "must-not-break.md").unlink()
        self.assertEqual(self.status(donecheck.PLANTED), donecheck.MISSING)

    def test_the_try_it_needs_the_slices_section_and_a_tried_or_parked_line(self):
        self.assertEqual(self.status(donecheck.TRY, slice_no=2), donecheck.MISSING)  # slice 2 has no Tried
        self.write("try-it.md", TRY + "Parked: waits on the developer's phone\n")
        self.assertEqual(self.status(donecheck.TRY, slice_no=2), donecheck.PRESENT)
        self.assertIn("no section for slice 3", self.items(slice_no=3)[donecheck.TRY].detail)
        (self.tests / "try-it.md").unlink()
        self.assertEqual(self.status(donecheck.TRY), donecheck.MISSING)

    def test_the_live_check_needs_the_file_and_an_address(self):
        self.write("live-check.md", "Not deployed yet.\n")
        self.assertEqual(self.status(donecheck.LIVE), donecheck.MISSING)
        (self.tests / "live-check.md").unlink()
        self.assertEqual(self.status(donecheck.LIVE), donecheck.MISSING)

    def test_the_v0_check_needs_a_test_named_for_v0(self):
        (self.tests / "v0.spec.ts").unlink()
        self.write("v01-notes.md", "not it")
        self.assertEqual(self.status(donecheck.V0), donecheck.MISSING)
        self.write("test_v0_check.py", "")
        self.assertEqual(self.status(donecheck.V0), donecheck.PRESENT)

    def test_with_no_tester_folder_every_file_item_is_missing_and_it_exits_1(self):
        for name in ("must-not-break.md", "try-it.md"):
            (self.tests / name).unlink()
        items = self.items()
        self.assertEqual([i.status for w, i in items.items() if w not in (donecheck.GATE, donecheck.TRY_FILE)],
                         [donecheck.MISSING] * 4)
        self.assertIn("--tests DIR", items[donecheck.V0].detail)
        self.assertEqual(self.status(donecheck.V0, tests="web/e2e"), donecheck.PRESENT)
        code, out = quiet(donecheck.cmd_done_check, self.project, "slice-1", 7, None, (), self.github, has_gh)
        self.assertEqual(code, 1, out)
        self.assertIn("Not done: 4 items missing", out)

    def test_targets(self):
        self.assertEqual(donecheck.parse_target("slice-2"), (2, None))
        self.assertEqual(donecheck.parse_target("s1"), (1, None))
        self.assertEqual(donecheck.parse_target("#57"), (None, 57))
        self.assertEqual(donecheck.parse_target("https://github.com/o/r/pull/9"), (None, 9))
        with self.assertRaises(core.MajlesError):
            donecheck.parse_target("main")

    def test_the_command_line_reaches_it(self):
        code, out = quiet(cli.main, ["done-check", "slice-1", str(self.project), "--checked-by-hand", "nope"])
        self.assertEqual(code, 2)
        self.assertIn("no item called nope", out)
        code, out = quiet(cli.main, ["done-check", "nonsense", str(self.project)])
        self.assertEqual(code, 2)
        self.assertIn("neither a slice", out)


if __name__ == "__main__":
    unittest.main()
