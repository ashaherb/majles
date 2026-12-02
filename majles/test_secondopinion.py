"""Tests for `majles second-opinion`.   python3 -m unittest majles/test_secondopinion.py

No test starts a real tool or calls a model: `git`, `gh` and every reviewer answer from `Fake`."""

import datetime
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import core, secondopinion  # noqa: E402
from majles.test_cli import quiet  # noqa: E402

DIFF = "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
REPLY = ("Some preamble.\n\n> **TLDR.** Not ready: the slot can be booked twice.\n> **Your call:** nothing.\n"
         "> **Next:** the builder fixes it.\n\n## Blocking\n\n1. Double booking.\n")
TODAY = datetime.date(2026, 12, 1)


class Fake:
    """Stands in for every command: records each call, answers from `replies` by its name."""

    def __init__(self, **replies):
        self.calls, self.replies, self.where = [], replies, []

    def __call__(self, argv, cwd=None, timeout=None):
        self.calls.append(argv)
        self.where.append((argv[0], pathlib.Path(cwd), sorted(pathlib.Path(cwd).iterdir())))
        code, out, err = self.replies.get(argv[0], (0, "", ""))
        return subprocess.CompletedProcess(argv, code, out, err)

    def sent(self):
        return [c for c in self.calls if c[0] not in ("git", "gh")]


def having(*names):
    return lambda exe: f"/usr/bin/{exe}" if exe in names else None


class SecondOpinion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = pathlib.Path(self.tmp.name)
        (self.project / ".claude/agents").mkdir(parents=True)
        (self.project / secondopinion.CRITIC).write_text("---\nname: critic\n---\n\nYou review.\n", encoding="utf-8")
        self.run = Fake(git=(0, DIFF, ""), codex=(0, REPLY, ""), gemini=(0, "Looks fine.\n", ""))

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, *args, run=None, which=having("codex", "gemini"), **kw):
        return quiet(lambda: secondopinion.cmd_second_opinion(
            self.project, *args, run=run or self.run, which=which, today=TODAY, **kw))

    def saved(self):
        return sorted((self.project / "docs/reviews").glob("second-opinion-*.md"))

    def test_detects_the_installed_tools_in_order(self):
        self.assertEqual(secondopinion.installed(having("agent", "copilot", "gemini")), ["gemini", "copilot", "cursor"])
        self.assertEqual(secondopinion.installed(having()), [])
        code, out = self.go("main..feature", which=having("gemini", "agent"), ask=False)
        self.assertIn("Would send to gemini", out)

    def test_with_no_tool_installed_it_says_which_it_looks_for(self):
        with self.assertRaises(core.MajlesError) as e:
            secondopinion.cmd_second_opinion(self.project, "main..f", run=self.run, which=having(), ask=False)
        self.assertIn("codex (`codex`)", str(e.exception))
        with self.assertRaises(core.MajlesError):
            secondopinion.cmd_second_opinion(self.project, "main..f", "copilot", run=self.run,
                                             which=having("codex"), ask=False)

    def test_without_a_yes_it_previews_and_sends_nothing(self):
        code, out = self.go("main..feature", ask=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.run.sent(), [])
        self.assertEqual(self.run.calls, [["git", "diff", "main..feature"]])
        self.assertIn("Would send to codex", out)
        self.assertIn("bytes, about", out)
        self.assertIn("own codex subscription", out)
        self.assertIn("--tool codex --yes", out)
        text = (self.project / secondopinion.PREVIEW).read_text(encoding="utf-8")
        self.assertIn("You review.", text)
        self.assertIn("+x = 2", text)
        self.assertNotIn("name: critic", text)
        self.assertEqual(self.saved(), [])

    def test_a_no_at_the_prompt_sends_nothing_and_a_yes_sends_after_the_preview(self):
        asked = []
        code, out = self.go("main..feature", ask=lambda q: asked.append(q) or "n")
        self.assertEqual((code, self.run.sent(), len(asked)), (0, [], 1))
        code, out = self.go("main..feature", ask=lambda q: "y")
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("Would send"), out.index("Saved"))
        self.assertEqual(self.run.sent()[0][:4], ["codex", "exec", "--sandbox", "read-only"])

    def test_the_saved_file_opens_with_the_reply_s_tldr_block(self):
        code, out = self.go("main..feature", yes=True)
        self.assertEqual(code, 0, out)
        [path] = self.saved()
        self.assertEqual(path.name, "second-opinion-2026-12-01.md")
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "# Second opinion on main..feature")
        self.assertEqual(lines[2], "Date: 2026-12-01")
        self.assertTrue(lines[3].startswith("Reviewed: main..feature (`git diff main..feature`), by codex"))
        self.assertEqual(lines[5], "> **TLDR.** Not ready: the slot can be booked twice.")
        self.assertEqual(lines[7], "> **Next:** the builder fixes it.")
        self.assertIn("Some preamble.", lines)
        self.assertEqual(sum("**TLDR.**" in line for line in lines), 1)

    def test_the_tool_runs_in_an_empty_temporary_folder_never_the_project(self):
        code, out = self.go("main..feature", yes=True)
        self.assertEqual(code, 0, out)
        (name, folder, held) = self.run.where[-1]
        self.assertEqual((name, held), ("codex", []))
        self.assertNotEqual(folder.resolve(), self.project.resolve())
        self.assertNotIn(self.project.resolve(), folder.resolve().parents)
        self.assertFalse(folder.exists())  # removed once the tool is done
        self.assertEqual(self.run.where[0][:2], ("git", self.project))  # the diff is read in the project

    def test_a_reply_with_no_block_gets_one_and_a_second_review_a_new_file(self):
        self.go("main..feature", yes=True)
        code, out = self.go("main..feature", "gemini", yes=True)
        self.assertEqual(code, 0, out)
        second = self.project / "docs/reviews/second-opinion-2026-12-01-2.md"
        self.assertEqual(len(self.saved()), 2)
        text = second.read_text(encoding="utf-8")
        self.assertIn("> **TLDR.** gemini reviewed main..feature", text)
        self.assertIn("> **Your call:**", text)
        self.assertIn("Looks fine.", text)
        self.assertEqual(self.run.sent()[-1][:2], ["gemini", "-p"])

    def test_a_failed_or_empty_reply_saves_nothing(self):
        for reply in ((1, "", "quota exceeded\n"), (0, "  \n", "")):
            code, out = self.go("main..feature", yes=True, run=Fake(git=(0, DIFF, ""), codex=reply))
            self.assertEqual(code, 1, out)
            self.assertIn("Nothing saved", out)
        self.assertEqual(self.saved(), [])

    def test_too_big_is_refused_before_sending(self):
        big = DIFF + "+" + "y" * secondopinion.MAX_BYTES + "\n"
        run = Fake(git=(0, big, ""), codex=(0, REPLY, ""))
        code, out = self.go("main..feature", yes=True, run=run)
        self.assertEqual((code, run.sent()), (1, []))
        self.assertIn("Too big", out)

    def test_a_pull_request_needs_github_and_gh(self):
        run = Fake(git=(0, "git@github.com:o/app.git\n", ""), gh=(0, DIFF, ""), codex=(0, REPLY, ""))
        code, out = self.go("12", ask=False, run=run, which=having("codex", "gh"))
        self.assertEqual(code, 0, out)
        self.assertIn(["gh", "pr", "diff", "12"], run.calls)
        with self.assertRaises(core.MajlesError) as e:
            secondopinion.cmd_second_opinion(self.project, "12", run=Fake(git=(0, "/srv/app.git\n", "")),
                                             which=having("codex", "gh"), ask=False)
        self.assertIn("git range", str(e.exception))

    def test_an_empty_diff_or_an_option_as_range_is_refused(self):
        for target, run in (("main..main", Fake(git=(0, "", ""))), ("--output=x", self.run)):
            with self.assertRaises(core.MajlesError):
                secondopinion.cmd_second_opinion(self.project, target, run=run, which=having("codex"), ask=False)

    def test_the_prompt_fences_a_diff_that_holds_backticks(self):
        text = secondopinion.prompt("brief", "r", "+```py\n+x\n+```\n")
        self.assertIn("````diff\n", text)


if __name__ == "__main__":
    unittest.main()
