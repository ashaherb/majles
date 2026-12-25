"""Tests for `majles worktrees` (worktrees.py).   python3 -m unittest discover -s majles -p 'test_*.py'

Each repo is a temporary git repo with real worktrees. `git` and `du` run for real; `gh`
goes through a fake runner, so no test calls GitHub.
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
from majles import cli, core, worktrees  # noqa: E402

CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, env=CLEAN_ENV,
                          capture_output=True, text=True, check=True).stdout


def run(fn, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args, **kwargs)
    return code, out.getvalue()


class Runner:
    """Runs git and du for real; answers gh from `prs`, a branch to its pull requests."""

    def __init__(self, prs=None):
        self.prs, self.calls = prs or {}, []

    def __call__(self, argv, cwd=None):
        self.calls.append(argv)
        if argv[0] == "gh":
            branch = argv[argv.index("--head") + 1]
            return subprocess.CompletedProcess(argv, 0, json.dumps(self.prs.get(branch, [])), "")
        return subprocess.run(argv, cwd=cwd, env=CLEAN_ENV, capture_output=True, text=True)


def no_gh(_name):
    return None


def with_gh(name):
    return "/usr/bin/gh" if name == "gh" else None


class WorktreeCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name).resolve()
        self.repo = self.tmp / "app"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "README.md").write_text("x\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "first")

    def worktree(self, name, commit=True):
        path = self.tmp / name
        git(self.repo, "worktree", "add", "-q", "-b", name, str(path))
        if commit:
            (path / f"{name}.txt").write_text("work\n")
            git(path, "add", "-A")
            git(path, "commit", "-q", "-m", name)
        return path

    def head(self, path):
        return git(path, "rev-parse", "HEAD").strip()

    def listing(self, runner=None, which=no_gh):
        return run(worktrees.cmd_worktrees, self.repo, run=runner or Runner(), which=which)

    def remove(self, path, yes, runner=None, which=no_gh, cwd=None):
        return run(worktrees.cmd_worktrees, self.repo, str(path), yes, run=runner or Runner(), which=which,
                   cwd=cwd or self.repo)


class Listing(WorktreeCase):
    def test_each_worktree_with_its_state_and_the_totals(self):
        done = self.worktree("done")
        git(self.repo, "merge", "-q", "--ff-only", "done")
        busy = self.worktree("busy")
        (busy / "scratch.txt").write_text("not committed\n")
        open_ = self.worktree("open")
        code, out = self.listing()
        self.assertEqual(code, 0)
        self.assertIn("merged meaning into main", out)
        lines = out.splitlines()

        def facts(path):
            return lines[lines.index(next(line for line in lines if line.startswith(core.shown(path)))) + 1]
        self.assertIn("main checkout", next(line for line in lines if line.startswith(core.shown(self.repo))))
        self.assertIn("clean, merged", facts(done))
        self.assertIn("can be removed", facts(done))
        self.assertIn("dirty, not merged", facts(busy))
        self.assertIn("clean, not merged", facts(open_))
        self.assertNotIn("can be removed", facts(open_))
        self.assertRegex(facts(done), r"\d+(\.\d)? [KM]B, last commit \d{4}-\d\d-\d\d")
        self.assertIn("4 worktrees,", out)
        self.assertIn("1 dirty, 1 can be removed.", out)
        self.assertIn("--remove <path> --yes", out)

    def test_the_default_branch_is_origins_head_first(self):
        git(self.repo, "update-ref", "refs/remotes/origin/trunk", "HEAD")
        git(self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.assertEqual(worktrees.default_branch(self.repo, Runner()), "origin/trunk")

    def test_a_squash_merged_pull_request_counts_as_merged(self):
        squashed = self.worktree("squashed")
        self.worktree("stale")
        prs = {"squashed": [{"number": 7, "state": "MERGED", "headRefOid": self.head(squashed)}],
               "stale": [{"number": 8, "state": "MERGED", "headRefOid": "0" * 40}]}
        git(self.repo, "remote", "add", "origin", "git@github.com:acme/app.git")
        _, out = self.listing(Runner(prs), with_gh)
        self.assertIn("clean, merged, PR #7 merged, can be removed", out)
        self.assertIn("clean, not merged, PR #8 merged", out)  # commits after the merge
        self.assertIn("1 can be removed", out)

    def test_gh_is_skipped_without_it_or_off_github(self):
        self.worktree("feature")
        runner = Runner({"feature": [{"number": 1, "state": "OPEN", "headRefOid": "x"}]})
        self.listing(runner, no_gh)
        git(self.repo, "remote", "add", "origin", "https://example.com/acme/app.git")
        self.listing(runner, with_gh)
        self.assertFalse([c for c in runner.calls if c[0] == "gh"])

    def test_a_worktree_whose_folder_is_gone(self):
        gone = self.worktree("gone")
        subprocess.run(["rm", "-rf", str(gone)], check=True)
        _, out = self.listing()
        self.assertIn("folder missing: `git worktree prune`", out)

    def test_outside_git_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(core.MajlesError, "not in a git repo"):
            worktrees.cmd_worktrees(pathlib.Path(tmp), run=Runner(), which=no_gh)

    def test_listing_changes_nothing(self):
        self.worktree("done")
        before = git(self.repo, "worktree", "list", "--porcelain")
        self.listing()
        self.assertEqual(git(self.repo, "worktree", "list", "--porcelain"), before)


class Remove(WorktreeCase):
    def test_without_yes_it_only_says_what_it_would_do(self):
        done = self.worktree("done", commit=False)
        code, out = self.remove(done, False)
        self.assertEqual(code, 0)
        self.assertIn(f"Would run: git worktree remove {core.shown(done)}", out)
        self.assertTrue(done.is_dir())

    def test_with_yes_it_removes_a_clean_merged_one_and_keeps_its_branch(self):
        done = self.worktree("done")
        git(self.repo, "merge", "-q", "--ff-only", "done")
        code, out = self.remove(done, True)
        self.assertEqual(code, 0)
        self.assertFalse(done.exists())
        self.assertIn("Its branch done is kept", out)
        self.assertIn("done", git(self.repo, "branch", "--list", "done"))

    def test_each_refusal_says_why_and_removes_nothing(self):
        open_ = self.worktree("open")
        busy = self.worktree("busy", commit=False)
        (busy / "scratch.txt").write_text("untracked\n")
        locked = self.worktree("locked", commit=False)
        git(self.repo, "worktree", "lock", str(locked))
        for path, why, cwd in ((self.repo, "the main checkout", None), (open_, "not merged", None),
                               (busy, "uncommitted or untracked", None), (locked, "locked", None),
                               (self.tmp / "nowhere", "not a worktree of this repo", None)):
            with self.assertRaisesRegex(core.MajlesError, why):
                self.remove(path, True, cwd=cwd)
        done = self.worktree("done", commit=False)
        with self.assertRaisesRegex(core.MajlesError, "you are inside it"):
            self.remove(done, True, cwd=done)
        for path in (self.repo, open_, busy, locked, done):
            self.assertTrue(path.is_dir(), path)

    def test_a_git_refusal_is_reported(self):
        done = self.worktree("done", commit=False)

        class Refuses(Runner):
            def __call__(self, argv, cwd=None):
                if argv[:3] == ["git", "worktree", "remove"]:
                    return subprocess.CompletedProcess(argv, 128, "", "fatal: no\n")
                return super().__call__(argv, cwd)
        with self.assertRaisesRegex(core.MajlesError, "git refused .*fatal: no"):
            self.remove(done, True, Refuses())


class IgnoredFiles(WorktreeCase):
    """`git status` leaves out git-ignored files and `git worktree remove` deletes them."""

    def merged_with_ignored(self):
        (self.repo / ".gitignore").write_text("notes/\n*.log\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "ignore")
        done = self.worktree("done")
        git(self.repo, "merge", "-q", "--ff-only", "done")
        (done / "notes").mkdir()
        (done / "notes" / "plan.md").write_text("only copy\n")
        (done / "run.log").write_text("log\n")
        return done

    def test_the_listing_names_them_and_holds_the_worktree_back(self):
        done = self.merged_with_ignored()
        _, out = self.listing()
        self.assertIn("clean, merged, 2 ignored, can be removed with --include-ignored", out)
        self.assertIn("ignored, deleted with it: notes/, run.log", out)
        self.assertIn("0 can be removed, 1 more with --include-ignored.", out)
        self.assertIn("--remove <path> --yes --include-ignored", out)
        self.assertTrue((done / "notes" / "plan.md").is_file())

    def test_remove_refuses_without_the_flag_and_names_them(self):
        done = self.merged_with_ignored()
        with self.assertRaisesRegex(core.MajlesError, r"2 git-ignored path\(s\): notes/, run.log.*--include-ignored"):
            self.remove(done, True)
        self.assertTrue((done / "notes" / "plan.md").is_file())

    def test_with_the_flag_it_says_what_goes_then_removes(self):
        done = self.merged_with_ignored()
        _, out = run(worktrees.cmd_worktrees, self.repo, str(done), False, run=Runner(), which=no_gh,
                     cwd=self.repo, include_ignored=True)
        self.assertIn("It would also delete these git-ignored paths: notes/, run.log", out)
        self.assertTrue(done.is_dir())
        _, out = run(worktrees.cmd_worktrees, self.repo, str(done), True, run=Runner(), which=no_gh,
                     cwd=self.repo, include_ignored=True)
        self.assertFalse(done.exists())
        self.assertIn("Deleted with it, git-ignored: notes/, run.log", out)

    def test_a_long_list_is_cut_short(self):
        self.assertEqual(worktrees.some(("a", "b", "c", "d", "e")), "a, b, c and 2 more")

    def test_read_status_tells_dirty_from_ignored(self):
        self.assertEqual(worktrees.read_status("!! notes/\n!! x.log"), (False, ("notes/", "x.log")))
        self.assertEqual(worktrees.read_status("?? new.txt\n!! notes/"), (True, ("notes/",)))
        self.assertEqual(worktrees.read_status("M a.py"), (True, ()))  # git() strips the first space
        self.assertEqual(worktrees.read_status(""), (False, ()))
        self.assertEqual(worktrees.read_status(None), (None, ()))

    def test_the_cli_takes_the_flag(self):
        done = self.merged_with_ignored()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["worktrees", str(self.repo), "--remove", str(done), "--yes",
                                       "--include-ignored"]), 0)
        self.assertFalse(done.exists())


class CommandLine(WorktreeCase):
    def test_the_cli_lists_and_refuses(self):
        self.assertEqual(run(cli.main, ["worktrees", str(self.repo)])[0], 0)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["worktrees", str(self.repo), "--remove", str(self.repo), "--yes"]), 2)
        self.assertIn("the main checkout", err.getvalue())


if __name__ == "__main__":
    unittest.main()
