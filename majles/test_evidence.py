"""Tests for the proof checks in `majles lint` (majles/evidence.py), on real git repos."""

import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import evidence, lint  # noqa: E402

SOURCE = pathlib.Path(__file__).resolve().parent.parent
RESULT = "evals/evidence/reply.md"
BARS = "evals/reply/README.md"
ENTRY = "# reply\n\n## 2026-01-02: the small model meets the bar\n\nBars: `evals/reply/README.md`\n"


class Repo(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.root = self.dir / "project"
        self.root.mkdir()

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def git(self, *args, cwd=None):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       cwd=cwd or self.root, env=env, check=True, capture_output=True)

    def commit(self, **files):
        for rel, text in files.pop("files", {}).items():
            self.write(rel, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "work")

    def start(self):
        """A repo whose evals/README.md is the shipped one, so results are held to `Bars:`."""
        self.git("init", "-q", "-b", "main")
        self.commit(files={evidence.FORMAT: (SOURCE / "optional/ai/evals/README.md").read_text(encoding="utf-8")})

    def bars(self, project=None):
        return evidence.lint_bars(project or self.root)

    def assertFinding(self, text):
        findings, warnings, info = self.bars()
        self.assertEqual((len(findings), warnings, info), (1, [], []), findings)
        self.assertIn(text, findings[0])

    def assertNoted(self, text):
        """On the only branch there is, nothing can be repaired, so it is info."""
        findings, warnings, info = self.bars()
        self.assertEqual((findings, warnings, len(info)), ([], [], 1), findings)
        self.assertIn(text, info[0])


class Bars(Repo):
    def setUp(self):
        super().setUp()
        self.start()

    def test_bars_committed_first_pass_and_nothing_changes(self):
        self.commit(files={BARS: "95%"})
        self.commit(files={RESULT: ENTRY})
        self.assertEqual(self.bars(), ([], [], []))
        r = subprocess.run(["git", "status", "--porcelain"], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(r.stdout, "")

    def test_bars_in_the_same_commit_are_noted(self):
        self.commit(files={BARS: "95%", RESULT: ENTRY})
        self.assertNoted("reply.md:3: its bars, evals/reply/README.md, were not committed in an earlier commit")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            lint.cmd_lint(self.root)
        self.assertIn("were not committed", out.getvalue())

    def test_bars_committed_after_or_never_are_noted(self):
        self.commit(files={RESULT: ENTRY})
        self.assertNoted("not committed in an earlier commit")
        self.commit(files={BARS: "80%"})
        self.assertNoted("not committed in an earlier commit")

    def test_bars_changed_by_the_result_commit_are_noted(self):
        self.commit(files={BARS: "95%"})
        self.commit(files={BARS: "80%", RESULT: ENTRY})
        self.assertNoted("also changed its bars")

    def test_bars_changed_or_renamed_later_pass(self):
        text = "The pass mark is 95 percent of the cases.\n" * 5
        self.commit(files={BARS: text})
        self.commit(files={RESULT: ENTRY})
        self.commit(files={BARS: text + "Now 97.\n"})
        self.assertEqual(self.bars(), ([], [], []))
        self.git("mv", "evals/reply", "evals/answer")
        self.commit()
        self.assertEqual(self.bars(), ([], [], []))
        self.commit(files={RESULT: ENTRY.replace("evals/reply", "evals/answer")})  # the path follows the file
        self.assertEqual(self.bars(), ([], [], []))

    def test_each_entry_is_judged_by_its_own_commit(self):
        self.commit(files={BARS: "95%"})
        self.commit(files={RESULT: ENTRY})
        second = "\n## 2026-02-02: tone\n\nBars: evals/tone/README.md\n"
        self.commit(files={"evals/tone/README.md": "90%"})
        self.commit(files={RESULT: ENTRY + second})
        self.assertEqual(self.bars(), ([], [], []))
        third = "\n## 2026-03-02: length\n\nBars: evals/length.md, set today\n"
        self.commit(files={RESULT: ENTRY + second + third, "evals/length.md": "1"})
        self.assertNoted("reply.md:11: its bars, evals/length.md,")

    def test_no_bars_line_warns_and_fails_only_under_strict(self):
        self.commit(files={RESULT: "# reply\n\n## 2026-01-02: chosen\n\n```\nBars: a/b.md\n```\n"})
        findings, warnings, _ = self.bars()
        self.assertEqual((findings, len(warnings)), ([], 1))
        self.assertIn("reply.md:3: this result has no `Bars: <path>` line", warnings[0])
        self.assertFalse([f for f in lint.lint(self.root) if "Bars:" in f])
        self.assertTrue([f for f in lint.lint(self.root, strict=True) if "Bars:" in f])
        self.assertIn("1 eval result with no bars", lint.lint_notice(self.root))

    def test_a_line_above_the_entries_covers_them_and_a_file_without_entries_is_one_result(self):
        self.commit(files={BARS: "95%"})
        self.commit(files={RESULT: "# reply\n\nBars: `evals/reply/README.md`.\n\n## 2026-01-02: a\n\nx\n",
                           "evals/evidence/loose.md": "# loose\n\nIt passed.\n", "evals/evidence/stub.md": "# stub\n"})
        findings, warnings, _ = self.bars()
        self.assertEqual((findings, len(warnings)), ([], 1))
        self.assertIn("loose.md:1:", warnings[0])

    def test_the_paths_a_line_names(self):
        for value, paths in (("evals/a/README.md", ["evals/a/README.md"]),
                             ("`evals/a.md`, committed before the change (4f50d0a0).", ["evals/a.md"]),
                             ("unchanged (`./evals/a.md`, 24fdc565). `GU9` at 98%", ["evals/a.md"]),
                             ("[the bars](evals/a.md#tone) and `evals/b.md`", ["evals/a.md", "evals/b.md"]),
                             ("the usual ones", []), ("", [])):
            self.assertEqual(evidence.bar_paths(value), paths, value)

    def test_a_project_in_a_subfolder_of_its_repo(self):
        self.root = self.root / "app"
        self.root.mkdir()
        self.commit(files={evidence.FORMAT: "Bars: <path>\n", BARS: "95%"})
        self.commit(files={RESULT: ENTRY})
        self.assertEqual(self.bars(), ([], [], []))
        self.commit(files={BARS: "80%", RESULT: ENTRY + "\n## 2026-02-02: b\n\nBars: " + BARS + "\n"})
        self.assertNoted("also changed its bars")


class Landed(Repo):
    """A branch is held to the default branch, since a squash merge erases its own order."""

    def setUp(self):
        super().setUp()
        self.start()

    def squash(self, branch):
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--squash", branch)
        self.git("commit", "-qm", branch)

    def test_bars_first_on_the_same_branch_fail_there_and_are_info_once_merged(self):
        self.git("switch", "-qc", "run")
        self.commit(files={BARS: "95%"})
        self.commit(files={RESULT: ENTRY})
        self.assertFinding("are not on a branch this one merges into. Merge the bars in an earlier pull request")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lint.cmd_lint(self.root), 1)
        self.squash("run")
        self.assertNoted("a squash merge erased the order")
        self.git("switch", "-qc", "next")
        self.assertNoted("a squash merge erased the order")
        self.assertFalse([f for f in lint.lint(self.root, strict=True) if "bars" in f])

    def test_bars_merged_in_an_earlier_pull_request_pass_before_and_after_the_merge(self):
        self.git("switch", "-qc", "bars")
        self.commit(files={BARS: "95%"})
        self.squash("bars")
        self.git("switch", "-qc", "run")
        self.commit(files={RESULT: ENTRY})
        self.assertEqual(self.bars(), ([], [], []))
        self.squash("run")
        self.git("switch", "-qc", "next")
        self.assertEqual(self.bars(), ([], [], []))

    def test_bars_moved_on_the_branch_fail(self):
        self.commit(files={BARS: "95%"})
        self.git("switch", "-qc", "run")
        self.commit(files={BARS: "80%"})
        self.commit(files={RESULT: ENTRY})
        self.assertFinding("this branch changed its bars")

    def test_origins_default_branch_counts_too(self):
        self.commit(files={BARS: "95%"})
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("switch", "-qc", "run")
        self.git("branch", "-qD", "main")
        self.commit(files={BARS: "80%"})
        self.commit(files={RESULT: ENTRY})
        self.assertFinding("this branch changed its bars")

    def test_an_oddly_named_only_branch_never_goes_red_for_good(self):
        self.git("branch", "-qm", "main", "stable")
        self.git("switch", "-qc", "run")
        self.commit(files={BARS: "95%"})
        self.commit(files={RESULT: ENTRY})
        self.assertEqual(self.bars()[0], [])  # nothing says which branch it merges into
        self.git("switch", "-q", "stable")
        self.git("merge", "-q", "--squash", "run")
        self.git("commit", "-qm", "run")
        self.assertEqual(self.bars()[0], [])

    def test_bars_merged_to_develop_count_while_main_is_the_default(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.git("switch", "-qc", "develop")
        self.commit(files={BARS: "95%"})
        self.git("update-ref", "refs/remotes/origin/develop", "HEAD")
        self.git("switch", "-qc", "run")
        self.commit(files={RESULT: ENTRY})
        self.assertEqual(self.bars(), ([], [], []))


class Unknown(Repo):
    def test_no_git_is_skipped(self):
        for rel, text in ((evidence.FORMAT, "Bars: <path>\n"), (RESULT, ENTRY)):
            self.write(rel, text)
        self.assertEqual(self.bars(), ([], [], []))

    def test_an_uncommitted_result_is_skipped(self):
        self.start()
        self.write(RESULT, ENTRY)
        self.assertEqual(self.bars(), ([], [], []))  # untracked
        self.git("add", "-A")
        self.assertEqual(self.bars(), ([], [], []))  # staged
        self.commit(files={BARS: "95%", RESULT: "# reply\n"})
        self.write(RESULT, ENTRY)
        self.assertEqual(self.bars(), ([], [], []))  # a new entry in a tracked file

    def test_a_shallow_clone_is_not_failed_for_the_history_it_lacks(self):
        self.start()
        self.commit(files={BARS: "95%"})
        self.commit(files={RESULT: ENTRY})
        self.commit(files={"notes.md": "x"})
        for depth in ("1", "2", "3"):
            clone = self.dir / f"clone{depth}"
            self.git("clone", "-q", "--depth", depth, self.root.as_uri(), str(clone), cwd=self.dir)
            self.assertEqual(self.bars(clone), ([], [], []), depth)

    def test_results_from_before_the_format_asked_for_bars_are_info(self):
        self.git("init", "-q", "-b", "main")
        self.commit(files={evidence.FORMAT: "# Evals\n", RESULT: ENTRY, BARS: "95%"})
        self.assertEqual(self.bars(), ([], [], []))
        self.commit(files={evidence.FORMAT: "# Evals\n\nBars: <path>\n"})
        findings, warnings, info = self.bars()
        self.assertEqual((findings, warnings, len(info)), ([], [], 1))
        self.assertIn("1 eval result recorded before", info[0])
        self.commit(files={RESULT: ENTRY + "\n## 2026-02-02: b\n\nx\n"})
        self.assertEqual(len(self.bars()[1]), 1)


class Markup(Repo):
    TEST = 'import { renderToStaticMarkup } from "react-dom/server";\nrenderToStaticMarkup(<Page />);\n'

    def found(self, files, modules=("ui",)):
        shutil.rmtree(self.root)
        self.root.mkdir()
        for rel, text in files.items():
            self.write(rel, text)
        return evidence.lint_markup(self.root, list(modules))

    def test_markup_tests_alone_warn_once_and_are_named(self):
        out = self.found({"src/page.test.tsx": self.TEST, "tests/menu.tsx": self.TEST})
        self.assertEqual(len(out), 1)
        self.assertIn("src/page.test.tsx, tests/menu.tsx: renders markup with no layout", out[0])

    def test_lint_gives_it_as_a_warning_and_strict_fails(self):
        shutil.rmtree(self.root)
        self.root.mkdir()
        self.write("src/page.test.tsx", self.TEST)
        self.write(".majles.json", json.dumps({"modules": ["ui"], "files": {}}))
        self.assertEqual(len(lint.lint_ui(self.root)), 1)
        self.assertFalse([f for f in lint.lint(self.root) if "no layout" in f])
        self.assertTrue([f for f in lint.lint(self.root, strict=True) if "no layout" in f])

    def test_a_browser_test_anywhere_allows_them(self):
        for rel, text in (("package.json", '{"devDependencies": {"@playwright/test": "1"}}'),
                          ("web/package.json", '{"devDependencies": {"cypress": "1"}}'),
                          ("package.json", '{"devDependencies": {"@wdio/cli": "1"}}'),
                          ("package.json", '{"dependencies": {"puppeteer-core": "1"}}'),
                          ("requirements-dev.txt", "pytest-playwright==1\n"),
                          ("e2e/test_page.py", "from selenium import webdriver\n"),
                          ("e2e/page.spec.ts", "import { test } from '@playwright/test';\n")):
            self.assertEqual(self.found({"src/a.test.tsx": self.TEST, rel: text}), [], (rel, text))

    def test_the_same_in_a_git_repo(self):
        self.git("init", "-q")
        self.write("tests/a.tsx", self.TEST)
        self.write("node_modules/x/b.test.tsx", self.TEST)
        self.assertIn("tests/a.tsx: renders", evidence.lint_markup(self.root, ["ui"])[0])
        self.write("e2e/a.spec.ts", "import { test } from '@playwright/test';\n")
        self.assertEqual(evidence.lint_markup(self.root, ["ui"]), [])

    def test_a_mention_is_not_a_browser_test(self):
        for rel, text in (("package.json", '{"description": "no playwright yet"}'),
                          ("package.json", "not json"), ("notes.md", "import playwright"),
                          ("requirements.txt", "# playwright, later\n"),
                          ("node_modules/x/package.json", '{"dependencies": {"playwright": "1"}}')):
            self.assertEqual(len(self.found({"src/a.test.tsx": self.TEST, rel: text})), 1, (rel, text))

    def test_what_is_not_a_markup_test(self):
        for rel, text in (("src/server.tsx", self.TEST),  # the app rendering, not a test
                          ("src/math.test.ts", 'import katex from "katex";\nkatex.renderToString("x");\n'),
                          ("src/a.test.tsx", "// never call renderToStaticMarkup(x) here\n"),
                          ("node_modules/x/a.test.js", self.TEST), ("dist/a.test.js", self.TEST),
                          (".cache/a.test.js", self.TEST)):
            self.assertEqual(self.found({rel: text}), [], rel)
        self.assertEqual(self.found({"src/a.test.tsx": self.TEST}, modules=()), [])


if __name__ == "__main__":
    unittest.main()
