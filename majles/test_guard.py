"""Tests for the plugin's git guard (guard.py).   python3 -m unittest discover -s majles -p 'test_*.py'

The table is the contract: each command, and whether the guard blocks it. The branch a
folder has checked out comes from a fake, except in the tests that ask a real repo.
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
from majles import guard  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugin" / "hooks" / "pre-bash.sh"
CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

# (command, blocked?) with the folder on branch `feature` unless the test says otherwise.
TABLE = [
    # losing local work
    ("git reset --hard", True),
    ("git reset --hard HEAD~1", True),
    ("git reset --soft HEAD~1", False),
    ("git reset HEAD file.txt", False),
    ("git clean -f", True),
    ("git clean -fd", True),
    ("git clean -xdf", True),
    ("git clean --force -d", True),
    ("git clean -n", False),
    ("git clean -fdn", False),  # a dry run deletes nothing
    ("git branch -D old", True),
    ("git branch --delete --force old", True),
    ("git branch -d -f old", True),
    ("git branch -d merged-one", False),
    ("git branch -a", False),
    ("git checkout .", True),
    ("git checkout -- src/app.py", True),
    ("git checkout main -- .", True),
    ("git checkout -b new-feature", False),
    ("git checkout feature/x", False),
    ("git restore src/app.py", True),
    ("git restore .", True),
    ("git restore --staged src/app.py", False),
    ("git restore -S src/app.py", False),
    ("git restore --staged --worktree src/app.py", True),
    ("git stash drop", True),
    ("git stash clear", True),
    ("git stash drop stash@{1}", True),
    ("git stash", False),
    ("git stash pop", False),
    ('git stash push -m "drop it"', False),
    # pushing
    ("git push --force", True),
    ("git push -f origin feature", True),
    ("git push -uf origin feature", True),
    ("git push --force-with-lease origin feature", True),
    ("git push --force-with-lease=feature:abc origin feature", True),
    ("git push --force-if-includes origin feature", True),
    ("git push origin +feature", True),
    ("git push origin main", True),
    ("git push origin master", True),
    ("git push -u origin main", True),
    ("git push origin HEAD:main", True),
    ("git push origin feature:refs/heads/main", True),
    ("git push origin refs/heads/main", True),
    ("git push origin --delete old", True),
    ("git push origin -d old", True),
    ("git push origin :old", True),
    ("git push --all", True),
    ("git push --mirror backup", True),
    ("git push", False),
    ("git push origin", False),
    ("git push -u origin feature", False),
    ("git push origin feature/main-menu", False),
    ("git push origin main-fix", False),
    ("git push origin HEAD", False),
    ("git push origin main:feature", False),
    ("git push -o ci.skip origin feature", False),
    ("git push origin --tags", False),
    ('git push origin "$(git branch --show-current)"', False),  # unknowable: allowed
    # how the command is written
    ("cd x && git reset --hard", True),
    ("git -C ../y push -f", True),
    ("git -c core.editor=true reset --hard", True),
    ("/usr/bin/git reset --hard", True),
    ("GIT_TRACE=1 git reset --hard", True),
    ("sudo git clean -fd", True),
    ("git status; git reset --hard", True),
    ("git fetch || git reset --hard origin/feature", True),
    ("git status\ngit reset --hard", True),
    ("git push origin main 2>&1 | tail -5", True),
    ("git push origin main > /tmp/log 2>&1", True),
    ("(cd sub && git push -f)", True),
    ("echo $(git reset --hard)", True),
    ("echo `git stash clear`", True),
    ('bash -c "git reset --hard"', True),
    ("sh -lc 'git push --force'", True),
    ("eval git reset --hard", True),
    ("for b in a b; do git branch -D $b; done", True),
    ("if true; then git push -f; fi", True),
    ('echo "git reset --hard"', False),
    ("echo 'git push --force origin main'", False),
    ('git commit -m "reset --hard is now blocked"', False),
    ("git log --grep='push --force'", False),
    ("git status # then git reset --hard", False),
    ("grep -rn 'git reset --hard' docs", False),
    ("git commit -m \"$(cat <<'EOF'\nblock git push --force\n\ngit reset --hard too\nEOF\n)\"", False),
    ("cat <<EOF > notes.md\ngit push -f origin main\nEOF\ngit status", False),
    ("cat <<-EOF\n\tgit clean -fdx\n\tEOF", False),
    ("git diff | head", False),
    ("ls", False),
]


def on_feature(_folder):
    return "feature"


class Table(unittest.TestCase):
    def test_every_command_in_the_table(self):
        wrong = []
        for command, blocked in TABLE:
            found = guard.check(command, "/work/repo", on_feature)
            if bool(found) != blocked:
                wrong.append(f"{'allowed' if blocked else 'blocked'}: {command!r} {found}")
        self.assertEqual(wrong, [])
        self.assertGreaterEqual(len(TABLE), 40)


class Branch(unittest.TestCase):
    def asked(self, command, branch, cwd="/work/repo"):
        seen = []

        def branch_of(folder):
            seen.append(pathlib.PurePath(folder))
            return branch
        return guard.check(command, cwd, branch_of), seen

    def test_a_bare_push_is_blocked_only_on_main_or_master(self):
        for branch in ("main", "master"):
            for command in ("git push", "git push origin", "git push -u origin", "git push origin HEAD"):
                found, _ = self.asked(command, branch)
                self.assertIn(f"straight to {branch}", found[1], command)
        self.assertIsNone(self.asked("git push", "feature")[0])
        self.assertIsNone(self.asked("git push", None)[0])  # detached, or not a repo
        self.assertIsNone(self.asked("git push origin --tags", "main")[0])

    def test_the_branch_is_asked_where_the_push_runs(self):
        _, seen = self.asked("cd ../other && git -C sub push", "feature")
        self.assertEqual(seen, [pathlib.PurePath("/work/repo/../other/sub")])

    def test_with_no_folder_a_bare_push_is_allowed(self):
        found, seen = self.asked("git push", "main", cwd=None)
        self.assertEqual((found, seen), (None, []))

    def test_the_real_branch_of_a_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", "-b", "main", tmp], check=True, env=CLEAN_ENV)
            self.assertEqual(guard.current_branch(tmp), "main")
            self.assertIn("straight to main", guard.check("git push", tmp)[1])
            self.assertIsNone(guard.current_branch(pathlib.Path(tmp).parent / "no-such-folder"))


class Parsing(unittest.TestCase):
    def test_quoted_text_is_one_word(self):
        self.assertEqual(guard.simple_commands('echo "a; b" \'c && d\''), [["echo", "a; b", "c && d"]])

    def test_separators_and_redirects(self):
        self.assertEqual(guard.simple_commands("a 2>&1 x; b && c | d > out\ne"),
                         [["a", "x"], ["b"], ["c"], ["d"], ["e"]])

    def test_unparsable_text_raises(self):
        for text in ('echo "open', "echo $(git status", "cat <<EOF\nno end"):
            with self.assertRaises(guard.Unparsable, msg=text):
                guard.simple_commands(text)

    def test_unparsable_is_allowed_by_the_hook(self):
        self.assertEqual(hook({"tool_input": {"command": 'git reset --hard "open'}, "cwd": "/x"}), (0, ""))


def hook(event, raw=None):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = guard.cmd_hook(io.StringIO(raw if raw is not None else json.dumps(event)), on_feature)
    return code, out.getvalue()


class Hook(unittest.TestCase):
    def test_a_blocked_command_prints_the_deny_decision(self):
        code, out = hook({"tool_name": "Bash", "tool_input": {"command": "cd x && git reset --hard"},
                          "cwd": "/work/repo", "hook_event_name": "PreToolUse"})
        self.assertEqual(code, 0)
        decision = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((decision["hookEventName"], decision["permissionDecision"]), ("PreToolUse", "deny"))
        reason = decision["permissionDecisionReason"]
        self.assertIn("`git reset --hard`", reason)
        self.assertIn("uncommitted changes", reason)
        self.assertIn("ask the developer to run it themselves", reason)

    def test_an_allowed_command_prints_nothing(self):
        self.assertEqual(hook({"tool_input": {"command": "git push origin feature"}, "cwd": "/w"}), (0, ""))
        self.assertEqual(hook({"tool_input": {"command": "ls -la"}, "cwd": "/w"}), (0, ""))

    def test_garbage_or_missing_fields_allow(self):
        for raw in ("", "garbage", "[]", "null", '{"tool_input": {}}', '{"tool_input": {"command": 5}}',
                    '{"tool_input": "git reset --hard"}'):
            self.assertEqual(hook(None, raw), (0, ""), raw)

    def test_a_long_command_is_cut_in_the_reason(self):
        reason = guard.deny_reason("git reset --hard " + "x" * 400, "why")
        self.assertLess(len(reason), 400)


class OtherTools(unittest.TestCase):
    """Another plugin's tool that runs shell, seen through the MCP matcher."""

    def decision(self, tool_input, tool="mcp__plugin_x__run"):
        code, out = hook({"tool_name": tool, "tool_input": tool_input, "cwd": "/w"})
        self.assertEqual(code, 0)
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else None

    def test_shell_code_and_command_lists_are_judged(self):
        self.assertEqual(self.decision({"language": "shell", "code": "git reset --hard"}), "deny")
        self.assertEqual(self.decision({"language": "Bash", "code": "cd x && git clean -fd"}), "deny")
        self.assertEqual(self.decision({"commands": ["ls", "git push --force origin feature"]}), "deny")
        self.assertEqual(self.decision({"cmd": "git push origin main"}), "deny")
        self.assertEqual(self.decision({"steps": [{"script": "git branch -D old"}]}), "deny")

    def test_safe_or_non_shell_input_passes(self):
        self.assertIsNone(self.decision({"commands": ["git status", "git push origin feature"]}))
        self.assertIsNone(self.decision({"language": "python", "code": "print('git reset --hard')"}))
        self.assertIsNone(self.decision({"query": "git reset --hard", "note": "explain it"}))
        self.assertIsNone(self.decision({"commands": ["git reset --hard", 5]}))  # not all text: not read

    def test_shell_texts_finds_each_field(self):
        self.assertEqual(guard.shell_texts({"command": "a"}), ["a"])
        self.assertEqual(guard.shell_texts({"language": "sh", "code": "b"}), ["b"])
        self.assertEqual(guard.shell_texts({"x": [{"y": {"shell": "c"}}]}), ["c"])
        self.assertEqual(guard.shell_texts({"a": {"b": {"c": {"d": {"e": {"command": "deep"}}}}}}), [])
        self.assertEqual(guard.shell_texts("git reset --hard"), [])


class Script(unittest.TestCase):
    """The plugin's `pre-bash.sh`, run with sh the way Claude Code runs it."""

    def script(self, stdin, majles):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir, marker = pathlib.Path(tmp) / "bin", pathlib.Path(tmp) / "called"
            bin_dir.mkdir()
            (bin_dir / "majles").write_text(f'#!/bin/sh\ntouch "{marker}"\n{majles}')
            (bin_dir / "majles").chmod(0o755)
            env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(pathlib.Path(tmp) / "nohome"),
                   "PYTHONPATH": str(ROOT)}
            r = subprocess.run(["sh", str(SCRIPT)], input=stdin, env=env, capture_output=True, text=True,
                               timeout=30)
            return r.returncode, r.stdout, marker.exists()

    def test_a_command_without_git_never_starts_majles(self):
        event = json.dumps({"tool_input": {"command": "ls -la"}, "cwd": "/w"})
        self.assertEqual(self.script(event, "exit 3\n"), (0, "", False))

    def test_a_git_command_reaches_the_guard_through_the_real_command(self):
        event = json.dumps({"tool_input": {"command": "git push --force"}, "cwd": "/w"})
        code, out, called = self.script(event, f'exec "{sys.executable}" -m majles "$@"\n')
        self.assertEqual((code, called), (0, True))
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_a_failing_majles_lets_the_command_through(self):
        event = json.dumps({"tool_input": {"command": "git push --force"}, "cwd": "/w"})
        self.assertEqual(self.script(event, "echo partial; exit 2\n"), (0, "", True))


if __name__ == "__main__":
    unittest.main()
