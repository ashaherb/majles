"""Tests for `majles bar` (bar.py).   python3 -m unittest majles/test_bar.py

Every repo is a temporary git repo with a `main` branch; each test commits a change on a
branch, or leaves it staged or in the work tree, and reads what `bar` says about it.
"""

import contextlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import bar, cli, core  # noqa: E402

CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

# One added line per row of bar.RULES; a new row needs a sample here (test_every_rule_has_a_sample).
SAMPLES = {
    "continue-on-error: true": ("ci.yml", "    continue-on-error: true"),
    "|| true": ("Makefile", "\tnpm test || true"),
    "--no-verify": ("release.sh", "git commit --no-verify -m x"),
    "allow_failure: true": (".gitlab-ci.yml", "  allow_failure: true"),
    "set +e": ("check.sh", "set +e"),
    "pytest skip or xfail mark": ("test_a.py", "@pytest.mark.skipif(True, reason='later')"),
    "unittest.skip": ("test_b.py", "@unittest.skip('flaky')"),
    ".skip(": ("a.test.js", "it.skip('adds', () => {})"),
    "xit( or xdescribe(": ("b.test.js", "xit('adds', () => {})"),
    ".only(": ("c.test.js", "describe.only('cart', () => {})"),
    "@Disabled or @Ignore": ("CartTest.java", "    @Disabled"),
    "t.Skip(": ("cart_test.go", "\tt.Skip(\"later\")"),
    "noqa": ("a.py", "import os  # noqa: F401"),
    "type: ignore": ("b.py", "x = f()  # type: ignore[arg-type]"),
    "pyright: ignore": ("c.py", "y = g()  # pyright: ignore"),
    "pylint: disable": ("d.py", "# pylint: disable=too-many-locals"),
    "@ts-ignore": ("a.ts", "// @ts-expect-error"),
    "eslint-disable": ("b.ts", "// eslint-disable-next-line no-console"),
    "biome-ignore": ("c.ts", "// biome-ignore lint: later"),
    "nolint": ("a.go", "x := f() //nolint:errcheck"),
    "@SuppressWarnings": ("A.java", "@SuppressWarnings(\"unchecked\")"),
    "#[allow(": ("lib.rs", "#[allow(dead_code)]"),
    "rubocop:disable": ("a.rb", "def x # rubocop:disable Metrics/AbcSize"),
    "istanbul or c8 ignore": ("e.js", "/* istanbul ignore next */"),
    "pragma: no cover": ("e.py", "if debug:  # pragma: no cover"),
}
# A threshold row's sample: the file, the line before, the line after (lower), and its kind.
THRESHOLDS = {
    "fail_under": ("pyproject.toml", "fail_under = 80", "fail_under = 70"),
    "minimum_coverage": (".simplecov", "minimum_coverage 90", "minimum_coverage 85"),
    "max-warnings": ("package.json", '"lint": "eslint . --max-warnings 0"', '"lint": "eslint . --max-warnings 25"'),
    "coverageThreshold": ("jest.config.js", "      lines: 90,", "      lines: 60,"),
    "threshold": ("codecov.yml", "        threshold: 80", "        threshold: 50"),
}


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, env=CLEAN_ENV,
                          capture_output=True, text=True, check=True).stdout


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = pathlib.Path(self.tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        self.put("README.md", "# app\n")
        self.commit("start")
        git(self.repo, "checkout", "-q", "-b", "work")

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message="change"):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)

    def bar(self, *args, **kwargs):
        """(exit code, what it printed)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = bar.cmd_bar(self.repo, *args, **kwargs)
        return code, out.getvalue()

    def found(self, **kwargs):
        """(flagged, raised) as JSON items."""
        code, out = self.bar(as_json_out=True, **kwargs)
        data = json.loads(out)
        return data["flagged"], data["raised"]


class Kinds(Repo):
    def test_every_rule_has_a_sample(self):
        self.assertEqual({r.what for r in bar.RULES if not r.goes}, set(SAMPLES))
        self.assertEqual({r.what for r in bar.RULES if r.goes}, set(THRESHOLDS))

    def test_each_sample_is_flagged_by_its_own_rule(self):
        for name, line in SAMPLES.values():
            self.put(name, f"before\n{line}\nafter\n")
        self.commit()
        flagged, _ = self.found()
        got = {(f["path"], f["what"]) for f in flagged}
        for what, (name, _) in SAMPLES.items():
            self.assertIn((name, what), got)
        self.assertTrue(all(f["line"] == 2 for f in flagged), flagged)

    def test_each_kind_has_a_heading_worst_first_and_exits_1(self):
        self.put("ci.yml", "steps:\n  - run: make test || true\n")
        self.put("test_cart.py", "@pytest.mark.skip\ndef test_total(): pass\n")
        self.put("cart.py", "import os  # noqa\n")
        self.commit()
        code, out = self.bar()
        self.assertEqual(code, 1, out)
        heads = [out.index(bar.KINDS[k]) for k in (bar.CI, bar.TESTS, bar.SUPPRESSION)]
        self.assertEqual(heads, sorted(heads), out)
        self.assertIn("ci.yml:2  || true: - run: make test || true", out)
        self.assertIn("3 added lines lower the bar", out)

    def test_each_threshold_lowered_is_flagged_and_raised_is_good_news(self):
        for name, before, _ in THRESHOLDS.values():
            self.put(name, f"x\n{before}\ny\n")
        self.commit("thresholds")
        git(self.repo, "branch", "-f", "main")
        for name, before, after in THRESHOLDS.values():
            self.put(name, f"x\n{after}\ny\n")
        self.commit("lower")
        flagged, raised = self.found()
        self.assertEqual({f["what"] for f in flagged}, set(THRESHOLDS), flagged)
        self.assertEqual(raised, [])
        self.assertIn("70", next(f["detail"] for f in flagged if f["what"] == "fail_under"))

        git(self.repo, "checkout", "-q", "-B", "raise", "main")
        for name, before, after in THRESHOLDS.values():  # the other way: each one stricter
            self.put(name, f"x\n{after}\ny\n")
        self.commit("lower first")
        git(self.repo, "branch", "-f", "main")
        for name, before, _ in THRESHOLDS.values():
            self.put(name, f"x\n{before}\ny\n")
        self.commit("raise")
        code, out = self.bar()
        flagged, raised = self.found()
        self.assertEqual((code, flagged), (0, []), out)
        self.assertEqual({f["what"] for f in raised}, set(THRESHOLDS))
        self.assertIn("tightens a threshold, fail_under 70 to 80", out)

    def test_a_threshold_key_is_read_only_in_its_kind_of_file(self):
        self.put(".golangci.yml", "funlen:\n  lines: 60\n")  # a maximum here, not coverage
        self.put("app.py", "threshold = 0.9\n")  # product code, not a config
        self.commit()
        git(self.repo, "branch", "-f", "main")
        self.put(".golangci.yml", "funlen:\n  lines: 40\n")
        self.put("app.py", "threshold = 0.5\n")
        self.commit()
        self.assertEqual(self.found(), ([], []))


class Diffs(Repo):
    def test_a_clean_diff_exits_0(self):
        self.put("cart.py", "def total(items):\n    return sum(items)\n")
        self.commit()
        code, out = self.bar()
        self.assertEqual(code, 0, out)
        self.assertIn("merge base with main", out)
        self.assertIn("Nothing in this diff lowers the bar.", out)

    def test_a_removed_suppression_is_good_news(self):
        self.put("cart.py", "import os  # noqa: F401\nx = 1  # type: ignore\n")
        self.commit()
        git(self.repo, "branch", "-f", "main")
        self.put("cart.py", "x = 1\n")
        self.commit()
        code, out = self.bar()
        self.assertEqual(code, 0, out)
        self.assertIn("Raises the bar, good news (2)", out)
        self.assertIn("cart.py, was line 1  removes a suppression, noqa", out)

    def test_an_edited_line_that_keeps_its_suppression_is_not_flagged(self):
        self.put("cart.py", "import os  # noqa: F401\n")
        self.commit()
        git(self.repo, "branch", "-f", "main")
        self.put("cart.py", "import sys  # noqa: F401\n")
        self.commit()
        self.assertEqual(self.found(), ([], []))

    def test_lockfiles_vendored_prose_and_binary_files_are_not_read(self):
        self.put("package-lock.json", '{"x": "// eslint-disable"}\n')
        self.put("vendor/lib/a.py", "import os  # noqa\n")
        self.put("node_modules/b/index.js", "// @ts-ignore\n")
        self.put("docs/guide.md", "Never add `# noqa` without a reason.\n")
        (self.repo / "logo.bin").write_bytes(b"\0\1# noqa\n")
        self.commit()
        self.assertEqual(self.found(), ([], []))

    def test_an_added_line_that_looks_like_a_header_is_content(self):
        self.put("a.py", "x = 1\n")
        self.commit()
        git(self.repo, "branch", "-f", "main")
        self.put("a.py", "x = 1\n++ y  # noqa\n")  # in the diff: "+++ y  # noqa"
        self.commit()
        flagged, _ = self.found()
        self.assertEqual([(f["path"], f["line"]) for f in flagged], [("a.py", 2)])

    def test_staged_and_worktree_check_uncommitted_changes(self):
        self.put("a.py", "import os  # noqa\n")
        git(self.repo, "add", "a.py")
        self.put("b.py", "y = 1  # type: ignore\n")  # untracked
        self.assertEqual([f["path"] for f in self.found(staged=True)[0]], ["a.py"])
        self.assertEqual([f["path"] for f in self.found(worktree=True)[0]], ["a.py", "b.py"])
        code, out = self.bar()  # the branch has no commits of its own
        self.assertEqual(code, 0)
        self.assertIn("add --worktree", out)

    def test_a_named_base_and_warn(self):
        git(self.repo, "checkout", "-q", "-b", "develop")
        self.put("a.py", "import os  # noqa\n")
        self.commit()
        git(self.repo, "checkout", "-q", "-b", "feature")
        self.put("b.py", "x = 1\n")
        self.commit()
        self.assertEqual(self.found(base="develop"), ([], []))
        self.assertEqual(len(self.found()[0]), 1)
        code, out = self.bar(warn=True)
        self.assertEqual(code, 0)
        self.assertIn("1 added line lowers the bar", out)

    def test_it_writes_nothing(self):
        self.put("a.py", "import os  # noqa\n")
        self.put("b.py", "x = 1\n")
        status = git(self.repo, "status", "--porcelain")
        self.bar(worktree=True)
        self.assertEqual(git(self.repo, "status", "--porcelain"), status)

    def test_errors_are_named(self):
        cases = [({"base": "nope"}, "'nope' is not a commit"),
                 ({"base": "main", "staged": True}, "not both"),
                 ({"staged": True, "worktree": True}, "not both")]
        for kwargs, said in cases:
            with self.assertRaisesRegex(core.MajlesError, said):
                self.bar(**kwargs)
        git(self.repo, "branch", "-m", "main", "trunk")
        with self.assertRaisesRegex(core.MajlesError, "name the base"):
            self.bar()
        with self.assertRaisesRegex(core.MajlesError, "git is not installed"):
            self.bar(run=lambda argv, cwd=None: None)
        with tempfile.TemporaryDirectory() as elsewhere:
            with self.assertRaisesRegex(core.MajlesError, "bar: git rev-parse"):
                bar.cmd_bar(pathlib.Path(elsewhere))

    def test_the_command_line_runs_it_in_the_current_folder(self):
        self.put("a.py", "import os  # noqa\n")
        self.commit()
        here = os.getcwd()
        out, err = io.StringIO(), io.StringIO()
        try:
            os.chdir(self.repo)
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                codes = [cli.main(["bar"]), cli.main(["bar", "--warn", "--json"]), cli.main(["bar", "nope"])]
        finally:
            os.chdir(here)
        self.assertEqual(codes, [1, 0, 2], err.getvalue())
        self.assertIn("majles: bar: 'nope' is not a commit", err.getvalue())


if __name__ == "__main__":
    unittest.main()
