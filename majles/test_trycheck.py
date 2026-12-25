"""Tests for `majles try-check`.   python3 -m unittest majles/test_trycheck.py"""

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import cli, core, trycheck  # noqa: E402
from majles.test_cli import quiet  # noqa: E402

SHOTS = ("home-phone-en.png", "home-desktop-en.png", "home-phone-ar.png", "home-desktop-ar.png")
TRY = """# Try: slice 1

By: the main session
Languages: en, ar

## Screens

![Home, phone, English](slice-1/home-phone-en.png)
- slice-1/home-desktop-en.png
- `slice-1/home-phone-ar.png`
- [desktop, Arabic](slice-1/home-desktop-ar.png)

## Blind try

- Played: a parent of two, goal: book a check-up for Thursday
- Finished without help: yes
- Stuck: the date picker, it opened on last month and I
  expected today: fixed

## Against the developer's complaints

- "The first screen is a wall of text" (direction.md#d-4): holds, the home has three lines.

## How it felt

Quick to book; the Arabic date picker reads right to left.

## Would trip over

nothing found
"""


class TryCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = pathlib.Path(self.tmp.name)
        self.tries = self.project / "docs" / "status" / "tries"
        (self.tries / "slice-1").mkdir(parents=True)
        for name in SHOTS:
            (self.tries / "slice-1" / name).write_bytes(b"\x89PNG\r\n\x1a\n")
        self.write(TRY)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, text):
        (self.tries / "slice-1.md").write_text(text, encoding="utf-8")

    def items(self):
        return {trycheck.KEYS[i.what]: i for i in trycheck.parts(self.project, 1)}

    def missing(self):
        return {key: i.detail for key, i in self.items().items() if i.status != trycheck.PRESENT}

    def test_a_complete_try_file_passes_and_exits_0(self):
        self.assertEqual(self.missing(), {})
        self.assertEqual(self.items()["screens"].detail, "4 screenshots, phone and desktop in en, ar")
        code, out = quiet(trycheck.cmd_try_check, self.project, "slice-1")
        self.assertEqual(code, 0, out)
        self.assertIn("present           screens:", out)

    def test_it_writes_nothing(self):
        def files():
            return sorted((p, p.stat().st_mtime_ns) for p in self.project.rglob("*"))

        for text in (TRY, TRY.replace("Languages: en, ar", "")):  # passing, then failing
            self.write(text)
            before = files()
            quiet(trycheck.cmd_try_check, self.project, "slice-1")
            quiet(trycheck.cmd_try_check, self.project, "slice-2")
            self.assertEqual(files(), before)

    def test_no_file_is_one_missing_item_and_exits_1(self):
        code, out = quiet(trycheck.cmd_try_check, self.project, "slice-2")
        self.assertEqual(code, 1, out)
        self.assertIn("no docs/status/tries/slice-2.md; its format is in docs/status/README.md", out)
        self.assertIn("Not ready: 1 part missing", out)

    def test_every_language_needs_a_phone_and_a_desktop_screenshot(self):
        self.write(TRY.replace("- [desktop, Arabic](slice-1/home-desktop-ar.png)\n", ""))
        self.assertEqual(self.missing(), {"screens": "no desktop screenshot for ar"})
        self.write(TRY.replace("Languages: en, ar", "Languages: en, ar, fr"))
        self.assertEqual(self.missing()["screens"], "no phone screenshot for fr; no desktop screenshot for fr")

    def test_a_code_matches_only_as_its_own_part_of_the_name(self):
        self.assertTrue(trycheck.shows("home-phone-ar.png", "ar", "phone"))
        self.assertTrue(trycheck.shows("01_desktop-pt-br.png", "pt-br", "desktop"))
        self.assertFalse(trycheck.shows("home-phone-arabic.png", "ar", "phone"))
        self.assertFalse(trycheck.shows("home-iphone-ar.png", "ar", "phone"))
        self.assertFalse(trycheck.shows("phone_en.png", "en", "phone"))  # the code follows a hyphen

    def test_a_listed_screenshot_must_exist_and_not_be_empty(self):
        (self.tries / "slice-1" / "home-phone-ar.png").write_bytes(b"")
        self.assertEqual(self.missing(), {"screens": "slice-1/home-phone-ar.png is missing or empty"})
        self.write(TRY.replace("## Blind", "- slice-1/overview.png\n\n## Blind"))
        self.assertIn("slice-1/overview.png is missing or empty", self.missing()["screens"])

    def test_a_product_with_no_screen_says_why(self):
        head, tail = TRY.split("## Screens")[0], TRY.split("## Blind try")[1]
        body = head + "Screens: none, a command-line tool\n\n## Blind try" + tail
        self.write(body)
        self.assertEqual(self.missing(), {})
        self.assertEqual(self.items()["screens"].detail, "none: a command-line tool")
        self.write(body.replace("none, a command-line tool", "none"))
        self.assertIn("needs its reason", self.missing()["screens"])

    def blind(self, *swaps):
        body = TRY
        for old, new in swaps:
            self.assertIn(old, body)
            body = body.replace(old, new)
        self.write(body)
        return self.missing().get("blind-try")

    STUCK = "- Stuck: the date picker, it opened on last month and I\n  expected today: fixed"

    def test_the_blind_try_section_is_needed(self):
        self.assertEqual(self.items()["blind-try"].detail, "finished without help: yes, stuck in 1 place")
        self.assertIn("no `## Blind try` section", self.blind(("## Blind try", "## Another try")))
        code, out = quiet(trycheck.cmd_try_check, self.project, "slice-1")
        self.assertEqual(code, 1, out)
        self.assertIn("missing           blind-try:", out)

    def test_the_blind_try_names_the_person_the_goal_and_yes_or_no(self):
        played = "Played: a parent of two, goal: book a check-up for Thursday"
        for bad in ("Played: a parent of two", "Played: goal: book", "Played: <the person>, goal: <the goal>"):
            self.assertIn("no `Played:", self.blind((played, bad)) or "", bad)
        self.assertIsNone(self.blind((played, "**Played:** a parent, **goal:** book")))
        for bad in ("help: yes | no", "help: mostly", "help:"):
            self.assertIn("yes or no", self.blind(("help: yes", bad)) or "", bad)

    def test_not_finishing_passes_only_when_a_place_is_named(self):
        no = ("help: yes", "help: no, gave up at the date")
        self.assertIsNone(self.blind(no))
        self.assertIn("must name where", self.blind(no, (self.STUCK, "- Stuck: nowhere")))
        self.assertIsNone(self.blind((self.STUCK, "- Stuck: nowhere")))

    def test_every_stuck_place_says_fixed_or_reported(self):
        for bad in ("the date picker", "the date picker: not fixed", "fixed", "<where, and why>: fixed",
                    "the date picker: fixed | reported", "Nowhere to type a date"):
            self.assertIn("fixed or reported: ", self.blind((self.STUCK, f"- Stuck: {bad}")) or "", bad)
        self.assertIsNone(self.blind((self.STUCK, "- Stuck: Nowhere to type a date: reported, as a card")))
        self.assertIn("reported: the menu", self.blind((self.STUCK, self.STUCK + "\n- Stuck: the menu")))
        self.assertIn("no `Stuck:` line", self.blind((self.STUCK, "")))

    def test_only_a_product_with_no_screen_may_skip_the_blind_try_with_a_reason(self):
        head, rest = TRY.split("## Blind try")
        after = "## Against" + rest.split("## Against")[1]
        self.write(head + after.replace("## Against", "Blind try: none, no time\n\n## Against"))
        self.assertIn("only for a product with `Screens: none", self.missing()["blind-try"])
        self.write(head + after.replace("## Against", "Blind try: none, no driver: no iOS simulator\n\n## Against"))
        self.assertNotIn("blind-try", self.missing())
        self.write(head + after.replace("## Against", "Blind try: none, no driver\n\n## Against"))
        self.assertIn("blind-try", self.missing())
        start = TRY.split("## Screens")[0] + "Screens: none, a command-line tool\n"
        self.write(start + "Blind try: none, nothing to look at\n\n" + after)
        self.assertEqual(self.missing(), {})
        self.assertEqual(self.items()["blind-try"].detail, "none: nothing to look at")
        self.write(start + "Blind try: none\n\n" + after)
        self.assertIn("needs its reason", self.missing()["blind-try"])
        self.write(start + "\n" + after)
        self.assertIn("no `## Blind try` section", self.missing()["blind-try"])

    def test_by_and_languages_lines(self):
        self.write(TRY.replace("By: the main session", "**By:** the try agent"))
        self.assertEqual(self.items()["by"].detail, "the try agent")
        self.write(TRY.replace("By: the main session", "By:"))
        self.assertEqual(list(self.missing()), ["by"])
        self.write(TRY.replace("Languages: en, ar", "Languages: English"))
        self.assertIn("not a language code: English", self.missing()["languages"])
        self.write(TRY.replace("Languages: en, ar\n", ""))
        self.assertEqual(sorted(self.missing()), ["languages", "screens"])
        self.assertIn("no language codes", self.missing()["screens"])

    def test_complaints_need_a_verdict_and_the_other_sections_a_line(self):
        self.write(TRY.replace(": holds, the home has three lines", ""))
        self.assertIn("holds or fails", self.missing()["complaints"])
        self.write(TRY.replace("holds, the home", "fails, the home"))
        self.assertEqual(self.missing(), {})
        self.write(TRY.replace("Against the developer's", "Against the developer\u2019s"))
        self.assertEqual(self.missing(), {})
        self.write(TRY.replace("Quick to book; the Arabic date picker reads right to left.", "<!-- later -->"))
        self.assertEqual(self.missing(), {"how-it-felt": "`## How it felt` is empty"})
        self.write(TRY.replace("nothing found", ""))
        self.assertIn("write `nothing found`", self.missing()["trip-over"])
        self.write(TRY.split("## Would trip over")[0])
        code, out = quiet(trycheck.cmd_try_check, self.project, "slice-1")
        self.assertEqual(code, 1, out)
        self.assertIn("missing           trip-over: what a user would trip over: no `## Would trip over` section", out)

    def test_summary_names_what_is_lacking_for_done_check(self):
        self.assertEqual(trycheck.summary(self.project, 1), (trycheck.PRESENT, "docs/status/tries/slice-1.md"))
        self.write(TRY.replace("By: the main session\n", ""))
        status, detail = trycheck.summary(self.project, 1)
        self.assertEqual(status, trycheck.MISSING)
        self.assertIn("lacks by; run majles try-check slice-1", detail)
        self.assertEqual(trycheck.summary(self.project, 3)[1],
                         "no docs/status/tries/slice-3.md; its format is in docs/status/README.md")

    def test_targets_and_the_command_line(self):
        self.assertEqual(trycheck.parse_slice("s2"), 2)
        with self.assertRaises(core.MajlesError):
            trycheck.parse_slice("57")
        code, out = quiet(cli.main, ["try-check", "slice-1", str(self.project)])
        self.assertEqual(code, 0, out)
        code, out = quiet(cli.main, ["try-check", "main", str(self.project)])
        self.assertEqual(code, 2)
        self.assertIn("not a slice", out)


if __name__ == "__main__":
    unittest.main()
