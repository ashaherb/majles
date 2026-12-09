"""Tests for `majles work` (work.py) and the plugin beside the package.   python3 -m unittest discover -s majles -p 'test_*.py'

Every repo is a temporary git repo, and the state root is a temporary folder (`home`), so
nothing here reads or writes the real `~/.majles` or `~/.claude`.
"""

import contextlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import __version__, cli, core, work  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugin"
CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, env=CLEAN_ENV,
                          capture_output=True, text=True, check=True).stdout


def run(fn, *args, **kwargs):
    """(exit code, stdout) of a command function."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args, **kwargs)
    return code, out.getvalue()


class WorkCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name).resolve()
        self.home = self.tmp / "state" / "repos"
        self.repo = self.make_repo("app", remote="git@example.com:Acme/App.git")

    def make_repo(self, name, remote=None, commit=True):
        repo = self.tmp / name
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        if commit:
            (repo / "README.md").write_text("x\n")
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "first")
        if remote:
            git(repo, "remote", "add", "origin", remote)
        return repo

    def tearDown(self):
        # Invariant: nothing any command did is visible to git in the repo.
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def hook(self, stdin, plugin_root=PLUGIN):
        env = {"CLAUDE_PLUGIN_ROOT": str(plugin_root)} if plugin_root else {}
        return run(work.cmd_hook, io.StringIO(stdin), self.home, env)

    def event(self, cwd=None, source="startup"):
        return json.dumps({"cwd": str(cwd or self.repo), "session_id": "s1", "source": source,
                           "hook_event_name": "SessionStart"})


class Key(WorkCase):
    def test_every_form_of_one_remote_gives_one_path(self):
        for url in ("https://github.com/Acme/App.git", "https://github.com/acme/app", "https://github.com/acme/app/",
                    "git@github.com:acme/app.git", "git@github.com-mine:Acme/App.git",
                    "ssh://git@github.com:22/acme/app.git", "https://user@github.com/acme/app.git/"):
            with self.subTest(url=url):
                self.assertEqual(work.normalize_remote(url), "acme/app")

    def test_a_nested_path_and_an_empty_remote(self):
        self.assertEqual(work.normalize_remote("https://gitlab.example/group/sub/app.git"), "group/sub/app")
        self.assertIsNone(work.normalize_remote(""))
        self.assertIsNone(work.normalize_remote(None))

    def test_the_key_is_the_repo_name_and_a_hash_of_its_path(self):
        repo = work.identify(self.repo)
        self.assertEqual(repo.remote, "acme/app")
        self.assertRegex(repo.key, r"^app-[0-9a-f]{8}$")
        self.assertEqual(repo.key, f"app-{work.short_hash('acme/app')}")

    def test_an_alias_and_https_clone_share_a_key(self):
        other = self.make_repo("clone", remote="https://example.com/acme/app")
        self.assertEqual(work.identify(other).key, work.identify(self.repo).key)

    def test_a_subfolder_and_a_worktree_give_the_same_key(self):
        (self.repo / "src" / "deep").mkdir(parents=True)
        wt = self.tmp / "app-wt"
        git(self.repo, "worktree", "add", "-q", str(wt), "-b", "side")
        key = work.identify(self.repo).key
        self.assertEqual(work.identify(self.repo / "src" / "deep").key, key)
        self.assertEqual(work.identify(wt).key, key)
        self.assertEqual(work.identify(wt).root, wt)

    def test_with_no_remote_the_root_commit_and_main_folder_name_are_used(self):
        local = self.make_repo("local")
        first = git(local, "rev-list", "--max-parents=0", "HEAD").split()[0]
        wt = self.tmp / "local-wt"
        git(local, "worktree", "add", "-q", str(wt), "-b", "side")
        self.assertEqual(work.identify(local).key, f"local-{work.short_hash(first)}")
        self.assertEqual(work.identify(wt).key, work.identify(local).key)
        self.assertIsNone(work.identify(local).remote)

    def test_no_commit_and_no_remote_is_refused(self):
        with self.assertRaisesRegex(core.MajlesError, "no remote and no commit"):
            work.identify(self.make_repo("empty", commit=False))

    def test_outside_git_is_refused(self):
        (self.tmp / "plain").mkdir()
        with self.assertRaisesRegex(core.MajlesError, "not in a git repo"):
            work.identify(self.tmp / "plain")


class OnOff(WorkCase):
    def folder(self):
        return self.home / work.identify(self.repo).key

    def test_on_records_the_repo_outside_it(self):
        code, out = run(work.cmd_on, self.repo / ".", self.home)
        self.assertEqual(code, 0)
        state = json.loads((self.folder() / "repo.json").read_text())
        self.assertTrue(state["on"])
        self.assertEqual(state["remote"], "acme/app")
        self.assertEqual(state["roots"], [str(self.repo)])
        self.assertIn("Nothing was written in the repo", out)
        self.assertIn("majles work setup", out)

    def test_on_twice_keeps_one_root_and_says_still(self):
        run(work.cmd_on, self.repo, self.home)
        _, out = run(work.cmd_on, self.repo, self.home)
        self.assertIn("still on", out)
        self.assertEqual(json.loads((self.folder() / "repo.json").read_text())["roots"], [str(self.repo)])

    def test_on_is_refused_in_a_majles_project(self):
        project = self.make_repo("made", remote="https://example.com/acme/made")
        (project / core.LOCK).write_text("{}\n")
        with self.assertRaisesRegex(core.MajlesError, "already has the full rules"):
            work.cmd_on(project, self.home)
        self.assertFalse(self.home.exists())

    def test_on_is_refused_outside_git(self):
        (self.tmp / "plain").mkdir()
        with self.assertRaisesRegex(core.MajlesError, "not in a git repo"):
            work.cmd_on(self.tmp / "plain", self.home)

    def test_off_keeps_the_folder_and_its_notes(self):
        run(work.cmd_on, self.repo, self.home)
        (self.folder() / "notes.md").write_text("keep me\n")
        code, out = run(work.cmd_off, self.repo, self.home)
        self.assertEqual(code, 0)
        self.assertFalse(json.loads((self.folder() / "repo.json").read_text())["on"])
        self.assertEqual((self.folder() / "notes.md").read_text(), "keep me\n")
        self.assertIn("remove that folder by hand", out)

    def test_off_when_never_on(self):
        self.assertEqual(run(work.cmd_off, self.repo, self.home), (0, "Work mode is already off for acme/app.\n"))

    def test_path_prints_the_folder_only_when_on(self):
        self.assertEqual(run(work.cmd_path, self.repo, self.home), (1, ""))
        run(work.cmd_on, self.repo, self.home)
        self.assertEqual(run(work.cmd_path, self.repo, self.home), (0, f"{self.folder()}\n"))
        run(work.cmd_off, self.repo, self.home)
        self.assertEqual(run(work.cmd_path, self.repo, self.home), (1, ""))
        (self.tmp / "plain").mkdir()
        self.assertEqual(run(work.cmd_path, self.tmp / "plain", self.home), (1, ""))


class Status(WorkCase):
    def setUp(self):
        super().setUp()
        self.config = self.tmp / "claude-config"
        self.env = {"CLAUDE_CONFIG_DIR": str(self.config)}

    def status(self, path=None):
        return run(work.cmd_status, path or self.repo, self.home, self.env)

    def test_never_on_and_no_plugin(self):
        code, out = self.status()
        self.assertEqual(code, 0)
        self.assertIn("Work mode: off (never switched on", out)
        self.assertIn("Last session start: never", out)
        self.assertIn("Plugin: not installed", out)

    def test_on_with_the_last_hook_and_the_plugin(self):
        run(work.cmd_on, self.repo, self.home)
        self.hook(self.event(source="resume"))
        (self.config / "plugins").mkdir(parents=True)
        (self.config / "plugins/installed_plugins.json").write_text(
            json.dumps({"version": 2, "plugins": {"majles@majles": [{"scope": "user"}], "other@x": []}}))
        code, out = self.status()
        self.assertIn("Work mode: on", out)
        self.assertIn(f"Key: {work.identify(self.repo).key}", out)
        self.assertRegex(out, r"Last session start: \d{4}-\d\d-\d\dT[\d:]+\+00:00 \(resume\)")
        self.assertIn("Plugin: installed (majles@majles)", out)

    def test_an_unreadable_plugin_record_and_a_majles_project(self):
        (self.config / "plugins").mkdir(parents=True)
        (self.config / "plugins/installed_plugins.json").write_text("not json")
        (self.repo / core.LOCK).write_text("{}\n")
        try:
            _, out = self.status()
        finally:
            (self.repo / core.LOCK).unlink()
        self.assertIn("off: this is a Majles project", out)
        self.assertIn("Plugin: unknown", out)

    def test_outside_git_still_exits_0(self):
        (self.tmp / "plain").mkdir()
        code, out = self.status(self.tmp / "plain")
        self.assertEqual(code, 0)
        self.assertIn("not available here", out)


class Hook(WorkCase):
    def test_on_prints_the_rules_and_the_folder_and_records_the_start(self):
        run(work.cmd_on, self.repo, self.home)
        code, out = self.hook(self.event(cwd=self.repo / "."))
        self.assertEqual(code, 0)
        data = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(data["hookEventName"], "SessionStart")
        folder = self.home / work.identify(self.repo).key
        self.assertIn((PLUGIN / "work/rules.md").read_text().strip(), data["additionalContext"])
        self.assertTrue(data["additionalContext"].endswith(str(folder)))
        last = json.loads((folder / "last-hook.json").read_text())
        self.assertEqual((last["source"], last["session_id"]), ("startup", "s1"))

    def test_silent_when_off_or_never_on(self):
        self.assertEqual(self.hook(self.event()), (0, ""))
        run(work.cmd_on, self.repo, self.home)
        run(work.cmd_off, self.repo, self.home)
        self.assertEqual(self.hook(self.event()), (0, ""))

    def test_silent_in_a_majles_project_even_if_marked_on(self):
        run(work.cmd_on, self.repo, self.home)
        (self.repo / core.LOCK).write_text("{}\n")
        try:
            self.assertEqual(self.hook(self.event()), (0, ""))
        finally:
            (self.repo / core.LOCK).unlink()

    def test_silent_on_bad_input_or_a_missing_rules_file(self):
        run(work.cmd_on, self.repo, self.home)
        (self.tmp / "plain").mkdir()
        for stdin in ("", "garbage{", "[1, 2]", '"text"', json.dumps({"cwd": str(self.tmp / "plain")})):
            with self.subTest(stdin=stdin):
                self.assertEqual(self.hook(stdin), (0, ""))
        self.assertEqual(self.hook(self.event(), plugin_root=self.tmp / "nowhere"), (0, ""))
        self.assertEqual(self.hook(self.event(), plugin_root=None), (0, ""))


class Script(WorkCase):
    """The plugin's hook script, run with sh the way Claude Code runs it."""

    def script(self, stdin, majles=None):
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        if majles is not None:
            (bin_dir / "majles").write_text("#!/bin/sh\n" + majles)
            (bin_dir / "majles").chmod(0o755)
        env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(self.tmp / "nohome"), "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
               "MAJLES_HOME": str(self.home.parent), "PYTHONPATH": str(ROOT)}
        r = subprocess.run(["sh", str(PLUGIN / "hooks/session-start.sh")], input=stdin, env=env,
                           capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout

    def test_through_the_real_command(self):
        run(work.cmd_on, self.repo, self.home)
        code, out = self.script(self.event(), f'exec "{sys.executable}" -m majles "$@"\n')
        self.assertEqual(code, 0)
        self.assertIn("Majles work rules", json.loads(out)["hookSpecificOutput"]["additionalContext"])

    def test_silent_with_no_majles_or_a_failing_one(self):
        self.assertEqual(self.script(self.event()), (0, ""))
        self.assertEqual(self.script(self.event(), "echo partial; exit 2\n"), (0, ""))


class Setup(unittest.TestCase):
    def test_dry_run_prints_both_commands_and_runs_nothing(self):
        calls = []
        code, out = run(work.cmd_setup, str(ROOT), True, which=lambda _: None, run=calls.append)
        self.assertEqual((code, calls), (0, []))
        self.assertIn(f"$ claude plugin marketplace add {ROOT}", out)
        self.assertIn("$ claude plugin install majles@majles --scope user", out)

    def test_runs_each_in_order_and_stops_at_a_failure(self):
        calls = []

        def fake(cmd):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 1 if cmd[2] == "install" else 0)
        code, out = run(work.cmd_setup, str(ROOT), False, which=lambda _: "/bin/claude", run=fake)
        self.assertEqual(code, 1)
        self.assertEqual([c[2] for c in calls], ["marketplace", "install"])
        self.assertIn("failed (exit 1)", out)

    def test_no_claude_command(self):
        code, out = run(work.cmd_setup, str(ROOT), False, which=lambda _: None)
        self.assertEqual(code, 1)
        self.assertIn("claude command was not found", out)

    def test_from_a_folder_that_is_not_a_checkout(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(core.MajlesError, "not a Majles checkout"):
            work.cmd_setup(tmp, True)

    def test_the_default_source_is_the_package_repository(self):
        url = re.search(r'^Repository\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)
        self.assertEqual("https://github.com/" + work.marketplace_source(), url)


class CommandLine(WorkCase):
    def test_the_cli_reaches_each_action_with_the_state_root_from_the_environment(self):
        with mock.patch.dict(os.environ, {"MAJLES_HOME": str(self.home.parent)}):
            self.assertEqual(run(cli.main, ["work", "on", str(self.repo)])[0], 0)
            self.assertEqual(run(cli.main, ["work", "path", str(self.repo)]),
                             (0, f"{self.home / work.identify(self.repo).key}\n"))
            with mock.patch.object(sys, "stdin", io.StringIO("garbage")):
                self.assertEqual(run(cli.main, ["work", "hook", "session-start"]), (0, ""))
            self.assertEqual(run(cli.main, ["work", "setup", "--from", str(ROOT), "--dry-run"])[0], 0)

    def test_a_refusal_exits_2_with_its_message(self):
        project = self.make_repo("made", remote="https://example.com/acme/made")
        (project / core.LOCK).write_text("{}\n")
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"MAJLES_HOME": str(self.home.parent)}), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(["work", "on", str(project)]), 2)
        self.assertIn("already has the full rules", err.getvalue())


class Plugin(unittest.TestCase):
    def test_the_plugin_version_is_the_package_version(self):
        manifest = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())
        self.assertEqual((manifest["name"], manifest["version"]), ("majles", __version__))

    def test_the_marketplace_offers_the_plugin_folder(self):
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
        self.assertEqual(market["name"], "majles")
        self.assertEqual([(p["name"], p["source"]) for p in market["plugins"]], [("majles", "./plugin")])

    def test_the_hook_file_is_wrapped_and_runs_an_executable_script(self):
        hooks = json.loads((PLUGIN / "hooks/hooks.json").read_text())
        self.assertEqual(list(hooks["hooks"]), ["SessionStart"])  # without the wrapper it fails to load
        group = hooks["hooks"]["SessionStart"][0]
        self.assertEqual(group["matcher"], "startup|resume|clear|compact")
        command = group["hooks"][0]["command"]
        self.assertTrue(command.startswith('"${CLAUDE_PLUGIN_ROOT}"/'), command)
        script = PLUGIN / command.split("/", 1)[1]
        self.assertTrue(script.is_file() and os.access(script, os.X_OK), script)
        self.assertTrue(shutil.which("sh"))

    def test_the_rules_stay_short_and_defer_to_the_repo(self):
        rules = (PLUGIN / "work/rules.md").read_text(encoding="utf-8")
        self.assertLess(len(rules.encode("utf-8")), 1500)
        self.assertIn("come first", rules.split("\n\n")[1])
        self.assertIn("majles work path", rules)


if __name__ == "__main__":
    unittest.main()
