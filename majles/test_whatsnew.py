"""Tests for what sync tells a project.   python3 -m unittest discover -s majles -p 'test_*.py'"""

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import cli as bp  # noqa: E402
from majles import core  # noqa: E402
from majles import whatsnew  # noqa: E402
from majles.test_cli import MANIFEST, Base, quiet  # noqa: E402

V1 = """# Changelog

## 0.1.0: the first, 1 November 2026

- **The first release.** It does things.
"""

V2_ENTRIES = """## Unreleased

- **Something not out yet.** Detail.

## 0.2.0: the second, 2 November 2026

- **Rules got sharper.** Sync changes `rules/a.md`.
- **A new line for your plan,** which sync cannot add, since the file is yours.
  Your step: add a `Ships when:` line to each slice
  in your `CLAUDE.md`.

"""

HOOKED = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "majles check"}]}]}}


class Parsing(unittest.TestCase):
    TEXT = V2_ENTRIES + V1.split("\n", 2)[2] + """
## 0.0.9rc1: a pre-release

- **Old.** Old.

### How sync knows

Prose, not an entry.

## Notes

- **Not a release.** Skipped.
"""

    def test_the_slice_between_two_versions_is_newest_first_and_excludes_the_old(self):
        sections = whatsnew.parse(self.TEXT)
        self.assertEqual([s.version for s in sections], [None, "0.2.0", "0.1.0", "0.0.9rc1"])
        self.assertEqual([s.version for s in whatsnew.between(sections, "0.1.0", "0.2.0", False)], ["0.2.0"])
        self.assertEqual([s.version for s in whatsnew.between(sections, "0.0.9rc1", "0.2.0", True)],
                         [None, "0.2.0", "0.1.0"])
        self.assertEqual(whatsnew.between(sections, "0.2.0", "0.2.0", False), [])

    def test_a_pre_release_comes_before_its_release(self):
        self.assertLess(whatsnew.release_key("0.1.0rc2"), whatsnew.release_key("0.1.0"))
        self.assertLess(whatsnew.release_key("0.1"), whatsnew.release_key("0.1.1"))
        self.assertIsNone(whatsnew.release_key("next"))

    def test_an_entry_is_condensed_to_its_bold_lead_sentence(self):
        self.assertEqual(whatsnew.lead_of("**A whole sentence.** More."), "A whole sentence.")
        self.assertEqual(whatsnew.lead_of("**Setup pins Beads to 1.3.4**, and checks it. More."),
                         "Setup pins Beads to 1.3.4, and checks it.")
        self.assertEqual(whatsnew.lead_of("**Adopt sums up what it lacks:** a count. More."),
                         "Adopt sums up what it lacks.")
        self.assertEqual(whatsnew.lead_of("No bold at all. More."), "No bold at all.")

    def test_your_step_lines_are_collected_exactly_and_end_with_the_entry(self):
        entry = whatsnew.parse(self.TEXT)[1].entries[1]
        self.assertEqual(entry.lead, "A new line for your plan, which sync cannot add, since the file is yours.")
        self.assertEqual(entry.steps, ["add a `Ships when:` line to each slice in your `CLAUDE.md`."])
        lines = whatsnew.told(whatsnew.News("0.1.0", whatsnew.parse(self.TEXT)[1:2]), "What's new")
        self.assertEqual(lines[-2:], ["  Steps only you can do:",
                                      "    - add a `Ships when:` line to each slice in your `CLAUDE.md`."])
        self.assertNotIn("Ships when", "\n".join(lines[:-2]))


class Sync(Base):
    """A project synced at 0.1.0, from a checkout whose HEAD then moves to 0.2.0."""

    def setUp(self):
        super().setUp()
        self.put("majles/__init__.py", '__version__ = "0.1.0"\n', commit=False)
        self.put("CHANGELOG.md", V1)
        self.sync()

    def release_v2(self):
        self.put("majles/__init__.py", '__version__ = "0.2.0"\n', commit=False)
        self.put("rules/a.md", "rule a v2\n", commit=False)
        self.put("CHANGELOG.md", V1.replace("## 0.1.0", V2_ENTRIES + "## 0.1.0"))

    def test_an_up_to_date_project_shows_nothing_new(self):
        code, out = self.sync(apply=False)
        self.assertEqual(code, 0)
        self.assertIn("up to date", out)
        self.assertNotIn("What's new", out)

    def test_the_preview_opens_with_the_news_then_the_steps_then_the_files(self):
        self.release_v2()
        out = self.sync(apply=False)[1]
        self.assertIn("What's new for your project, since 0.1.0:", out)
        self.assertIn("- Rules got sharper.", out)
        self.assertIn("Not released yet", out)  # a checkout ahead of its release says so
        self.assertNotIn("The first release", out)
        order = [out.index(s) for s in ("What's new", "0.2.0", "Steps only you can do:",
                                        "add a `Ships when:` line", "update  rules/a.md")]
        self.assertEqual(order, sorted(order))
        self.assertNotIn("Done.", out)
        self.assertNotIn("\u2014", out)  # no em dash

    def test_apply_tells_it_once_more_at_the_end(self):
        self.release_v2()
        out = self.sync()[1]
        done = out.index("Done. Here's what changed for you, since 0.1.0:")
        self.assertGreater(done, out.index("synced."))
        self.assertIn("add a `Ships when:` line", out[done:])
        self.assertIn("up to date", self.sync(apply=False)[1])

    def test_an_unknown_version_says_so_and_still_syncs(self):
        lock = self.lock()
        lock["commit"] = "a" * 40  # a commit this checkout does not have
        (self.project / core.LOCK).write_text(json.dumps(lock))
        self.release_v2()
        code, out = self.sync()
        self.assertEqual(code, 0)
        self.assertIn("What's new for your project: not known", out)
        self.assertEqual(self.read("rules/a.md"), "rule a v2\n")

    def test_a_majles_without_a_changelog_tells_nothing(self):
        (self.bp / "CHANGELOG.md").unlink()
        self.put("rules/a.md", "rule a v2\n")
        out = self.sync(apply=False)[1]
        self.assertNotIn("What's new", out)
        self.assertIn("update  rules/a.md", out)

    def test_the_session_notice_counts_the_new_versions(self):
        self.release_v2()
        msg = json.loads(quiet(bp.cmd_check, self.bp, self.project)[1])["systemMessage"]
        self.assertIn("1 new version since 0.1.0, and 1 shared file changed.", msg)
        self.assertIn("`majles sync` shows what's new for you.", msg)


class Hook(Base):
    """The template ships settings with the hook; the project has its own settings."""

    def setUp(self):
        super().setUp()
        hooked = MANIFEST.replace("once   CLAUDE.md", "once   CLAUDE.md\nonce   settings.json -> .claude/settings.json")
        self.put("majles/manifest.txt", hooked, commit=False)
        self.put("settings.json", json.dumps(HOOKED))
        self.settings = self.project / core.SETTINGS
        self.settings.parent.mkdir(parents=True, exist_ok=True)

    def test_a_missing_hook_is_offered_in_the_preview_and_merged_only_with_apply(self):
        self.settings.write_text('{"permissions": {"deny": ["Read(.env)"]}}')
        out = self.sync(apply=False)[1]
        self.assertIn(f"merge   {core.SETTINGS}", out)
        self.assertNotIn("majles check", self.settings.read_text())
        self.sync()
        merged = json.loads(self.settings.read_text())
        self.assertEqual(merged["permissions"], {"deny": ["Read(.env)"]})
        self.assertIn("majles check", json.dumps(merged["hooks"]))
        self.assertNotIn("merge", self.sync(apply=False)[1])

    def test_a_file_it_cannot_merge_becomes_a_step(self):
        self.settings.write_text("not json")
        out = self.sync()[1]
        self.assertIn("Steps only you can do:", out)
        self.assertIn("by hand: it is not valid JSON", out)
        self.assertEqual(self.settings.read_text(), "not json")


if __name__ == "__main__":
    unittest.main()
