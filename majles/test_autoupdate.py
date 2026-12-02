"""Tests for automatic updates.   python3 -m unittest majles.test_autoupdate

The PyPI fetcher and the installer runner are injected: no test reaches the network or
installs anything."""

import io
import contextlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import autoupdate, cli, core, lint, tools  # noqa: E402

CHANGELOG = """# Changelog

## 0.2.0: the second

- **Rules got sharper.** Detail.
- **Sync tells you more.** Detail.

## 0.1.0: the first

- **The first release.** Detail.
"""

TEMPLATE_SETTINGS = {"hooks": {
    "SessionStart": [{"hooks": [{"type": "command", "command": "majles check x; exit 0", "timeout": 60}]}],
    "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "majles check --prompt x", "timeout": 5}]}]}}


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args)
    return code, out.getvalue()


class Runner:
    """Stands in for the installer and the new majles; records each command."""

    def __init__(self, upgrade=(0, "Updated majles"), version="0.2.0", sync=(0, "synced")):
        self.calls, self.upgrade, self.version, self.sync = [], upgrade, version, sync

    def __call__(self, cmd, timeout):
        self.calls.append(cmd)
        if cmd[:2] in (["uv", "tool"], ["pipx", "upgrade"]):
            return self.upgrade
        if cmd[-1] == "--version":
            return 0, f"majles {self.version}\n"
        if "sync" in cmd:
            return self.sync
        raise AssertionError(f"unexpected command {cmd}")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        self.template, self.project, self.cache = root / "template", root / "project", root / "cache"
        (self.template / "majles").mkdir(parents=True)
        (self.template / "majles/manifest.txt").write_text("[core]\nonce   settings.json -> .claude/settings.json\n")
        (self.template / "settings.json").write_text(json.dumps(TEMPLATE_SETTINGS))
        (self.template / "CHANGELOG.md").write_text(CHANGELOG)
        self.project.mkdir()
        self.lock({"version": "0.1.0", "modules": ["core"], "files": {}, "once": [], "detached": []})
        self.source = core.PackageSource(self.template, "0.1.0")
        which = mock.patch.object(autoupdate.shutil, "which", return_value="/bin/uv")
        which.start()
        self.addCleanup(which.stop)

    def lock(self, lock=None, **changes):
        path = self.project / core.LOCK
        lock = lock or json.loads(path.read_text())
        lock.update(changes)
        path.write_text(json.dumps(lock))

    def notice(self, latest="0.2.0", run=None, kind="uv", tool="claude"):
        self.fetched = 0

        def fetch():
            self.fetched += 1
            return latest

        return autoupdate.notice(self.source, self.project, tool, fetch, run or Runner(), self.cache, kind)

    def restart(self):
        return autoupdate.read_restart(self.project)


class Latest(Base):
    def test_the_answer_is_cached_for_six_hours(self):
        fetch = mock.Mock(return_value="0.2.0")
        self.assertEqual(autoupdate.latest(fetch, self.cache, now=1000), "0.2.0")
        self.assertEqual(autoupdate.latest(fetch, self.cache, now=1000 + 6 * 3600 - 1), "0.2.0")
        self.assertEqual(fetch.call_count, 1)
        fetch.return_value = "0.3.0"
        self.assertEqual(autoupdate.latest(fetch, self.cache, now=1000 + 6 * 3600), "0.3.0")

    def test_offline_says_nothing_and_caches_nothing(self):
        self.assertEqual(self.notice(latest=None), (None, False))
        self.assertEqual(self.notice(latest=None), (None, False))
        self.assertEqual(self.fetched, 1, "a failed fetch is asked again next session")
        self.assertFalse((self.cache / autoupdate.CACHE_FILE).exists())

    def test_a_broken_cache_or_a_bad_reply_is_ignored(self):
        self.cache.mkdir()
        (self.cache / autoupdate.CACHE_FILE).write_text("{not json")
        self.assertEqual(autoupdate.latest(lambda: "0.2.0", self.cache), "0.2.0")
        with mock.patch.object(autoupdate.urllib.request, "urlopen", side_effect=OSError("offline")):
            self.assertIsNone(autoupdate.fetch_pypi())

    def test_nothing_newer_says_nothing(self):
        self.assertEqual(self.notice(latest="0.1.0"), (None, False))


class Choice(Base):
    def test_the_first_newer_version_asks_the_developer(self):
        msg, updated = self.notice()
        self.assertFalse(updated)
        self.assertIn('"Majles 0.2.0 is out (you have 0.1.0). Turn on automatic updates? (default: yes)"', msg)
        self.assertIn("`majles autoupdate on`", msg)

    def test_off_names_the_one_command_for_the_installer(self):
        self.lock(autoupdate=False)
        for kind, cmd in (("uv", "uv tool upgrade majles"), ("pipx", "pipx upgrade majles"),
                          (None, "python3 -m pip install --upgrade majles")):
            with self.subTest(kind=kind):
                msg, updated = self.notice(kind=kind)
                self.assertEqual(msg, f"Majles 0.2.0 is out (you have 0.1.0). Update the tool: `{cmd}`; "
                                      "then `majles sync` shows what's new for your project.")
                self.assertFalse(updated)

    def test_the_command_records_the_choice(self):
        self.assertIn("not chosen yet", quiet(autoupdate.cmd_autoupdate, self.source, self.project)[1])
        quiet(autoupdate.cmd_autoupdate, self.source, self.project, "off")
        self.assertIs(json.loads((self.project / core.LOCK).read_text())["autoupdate"], False)
        self.assertIn("Automatic updates: off", quiet(autoupdate.cmd_autoupdate, self.source, self.project)[1])

    def test_turning_it_on_merges_the_hooks_it_needs(self):
        (self.project / ".claude").mkdir()
        own = {"model": "opus", "hooks": {"SessionStart": [
            {"hooks": [{"type": "command", "command": "majles check here", "timeout": 10}]}]}}
        (self.project / core.SETTINGS).write_text(json.dumps(own))
        out = quiet(autoupdate.cmd_autoupdate, self.source, self.project, "on")[1]
        self.assertIn("merged Majles's hooks", out)
        settings = json.loads((self.project / core.SETTINGS).read_text())
        self.assertEqual(settings["model"], "opus")
        self.assertEqual(settings["hooks"]["SessionStart"][0]["hooks"][0]["timeout"], 60)
        self.assertEqual(settings["hooks"]["UserPromptSubmit"], TEMPLATE_SETTINGS["hooks"]["UserPromptSubmit"])
        self.assertIs(json.loads((self.project / core.LOCK).read_text())["autoupdate"], True)


class On(Base):
    def setUp(self):
        super().setUp()
        self.lock(autoupdate=True)

    def test_upgrades_then_syncs_with_the_new_binary_then_asks_for_a_new_session(self):
        run = Runner()
        msg, updated = self.notice(run=run)
        self.assertTrue(updated)
        new = [sys.executable, "-I", "-m", "majles"]
        self.assertEqual(run.calls, [["uv", "tool", "upgrade", "majles"], new + ["--version"],
                                     new + ["sync", "--apply", str(self.project)]])
        self.assertEqual(self.restart(), {"version": "0.2.0", "from": "0.1.0",
                                          "news": ["Rules got sharper.", "Sync tells you more."]})
        self.assertIn("Majles updated itself to 0.2.0 and synced this project", msg)
        self.assertIn("Start a new session to load: Rules got sharper; Sync tells you more.", msg)

    def test_pipx_upgrades_with_pipx(self):
        run = Runner()
        self.notice(run=run, kind="pipx")
        self.assertEqual(run.calls[0], ["pipx", "upgrade", "majles"])

    def test_a_failed_upgrade_falls_back_to_the_off_notice_and_says_why(self):
        run = Runner(upgrade=(1, "error: no network\n"))
        msg, updated = self.notice(run=run)
        self.assertIn("Update the tool: `uv tool upgrade majles`", msg)
        self.assertIn("Automatic update did not run: `uv tool upgrade majles` failed: error: no network.", msg)
        self.assertEqual(len(run.calls), 1, "nothing is synced after a failed upgrade")
        self.assertIsNone(self.restart())
        self.assertFalse(updated)

    def test_an_upgrade_that_changes_nothing_or_times_out_falls_back(self):
        for run, why in ((Runner(version="0.1.0"), "majles is still 0.1.0"),
                         (Runner(upgrade=(None, "it took longer than 40 seconds")), "longer than 40 seconds")):
            with self.subTest(why=why):
                self.assertIn(why, self.notice(run=run)[0])
                self.assertIsNone(self.restart())

    def test_no_uv_or_a_pip_install_or_a_short_hook_falls_back(self):
        with mock.patch.object(autoupdate.shutil, "which", return_value=None):
            self.assertIn("uv is not on the PATH", self.notice()[0])
        self.assertIn("needs Majles installed with uv or pipx", self.notice(kind=None)[0])
        # Every tool's hook now allows 60 seconds; a shorter one (an older render) must fall back.
        with mock.patch.object(tools, "HOOK_TIMEOUT", 10):
            self.assertIn("allows 10 seconds, too few", self.notice(tool="cursor")[0])
            run = Runner()
            self.notice(run=run, tool="cursor")
            self.assertEqual(run.calls, [])

    def test_a_failed_sync_says_so_and_asks_for_no_restart(self):
        msg, updated = self.notice(run=Runner(sync=(2, "majles: broken lock\n")))
        self.assertIn("updated to 0.2.0, but `majles sync --apply` failed: majles: broken lock.", msg)
        self.assertTrue(updated)
        self.assertIsNone(self.restart())

    def test_sync_conflicts_are_named(self):
        msg = self.notice(run=Runner(sync=(1, "  CONFLICT a.md: edited")))[0]
        self.assertIn("Sync left files you edited alone", msg)
        self.assertIsNotNone(self.restart())

    def test_a_project_behind_the_installed_tool_is_synced_without_an_upgrade(self):
        self.source = core.PackageSource(self.template, "0.2.0")
        run = Runner()
        msg, updated = self.notice(latest="0.2.0", run=run)
        self.assertEqual([c[-3:] for c in run.calls], [["sync", "--apply", str(self.project)]])
        self.assertTrue(updated)
        self.assertEqual(self.restart()["news"], ["Rules got sharper.", "Sync tells you more."])


class Reminder(Base):
    def write(self, **data):
        (self.project / ".majles").mkdir(exist_ok=True)
        (self.project / autoupdate.RESTART).write_text(json.dumps({"version": "0.2.0", **data}))

    def test_each_prompt_carries_the_line_until_a_new_session(self):
        self.write(news=["One.", "Two.", "Three.", "Four."])
        out = json.loads(quiet(autoupdate.cmd_prompt, self.project)[1])["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "UserPromptSubmit")
        self.assertEqual(out["additionalContext"], "End your reply with this line, as written: Majles was "
                         "updated to 0.2.0. Start a new session to load: One; Two; Three; and 1 more.")
        self.assertEqual(quiet(autoupdate.cmd_prompt, self.project)[1].count("0.2.0"), 1)

    def test_a_session_on_the_old_version_keeps_it_and_one_on_the_new_clears_it(self):
        self.write(news=[])
        autoupdate.clear_restart(self.project, "0.1.0")
        self.assertIn("Start a new session to load it.", autoupdate.prompt_context(self.project))
        autoupdate.clear_restart(self.project, "0.2.0")
        self.assertIsNone(self.restart())
        self.assertEqual(quiet(autoupdate.cmd_prompt, self.project), (0, ""))

    def test_a_new_session_start_clears_it_through_the_notice(self):
        self.write()
        self.source = core.PackageSource(self.template, "0.2.0")
        self.notice(latest="0.2.0")
        self.assertIsNone(self.restart())


class Wiring(Base):
    def test_an_update_drops_the_update_notice_the_old_code_worked_out(self):
        with mock.patch.object(autoupdate, "applies", return_value=True), \
                mock.patch.object(autoupdate, "notice", return_value=("Updated.", True)), \
                mock.patch.object(cli, "update_notice", side_effect=AssertionError("ran")), \
                mock.patch.object(lint, "lint_notice", return_value=None):
            self.assertEqual(cli.session_notices(self.source, self.project).split("\n")[0], "Updated.")

    def test_a_checkout_or_another_template_folder_is_never_upgraded(self):
        self.assertFalse(autoupdate.applies(self.source))

    def test_the_merge_adds_the_prompt_hook_and_raises_a_short_limit_once(self):
        ours = json.dumps({"hooks": {"SessionStart": [
            {"hooks": [{"type": "command", "command": "majles check y", "timeout": 10}]}]}}).encode()
        merged = core.merge_session_hook(ours, json.dumps(TEMPLATE_SETTINGS).encode())
        hooks = json.loads(merged)["hooks"]
        self.assertEqual(hooks["SessionStart"][0]["hooks"][0], {"type": "command", "command": "majles check y",
                                                                "timeout": 60})
        self.assertEqual(hooks["UserPromptSubmit"], TEMPLATE_SETTINGS["hooks"]["UserPromptSubmit"])
        self.assertIsNone(core.merge_session_hook(merged, json.dumps(TEMPLATE_SETTINGS).encode()))

    def test_the_template_settings_carry_the_prompt_hook(self):
        settings = json.loads((core.BP_ROOT / core.SETTINGS).read_text())
        hook = settings["hooks"]["UserPromptSubmit"][0]["hooks"][0]
        self.assertEqual(hook["command"], autoupdate.PROMPT_HOOK_COMMAND)
        self.assertEqual(settings["hooks"]["SessionStart"][0]["hooks"][0]["timeout"], 60)

    def test_check_prompt_reads_only_the_project(self):
        with mock.patch.object(cli, "default_source", side_effect=AssertionError("read a template")):
            self.assertEqual(quiet(cli.main, ["check", "--prompt", str(self.project)]), (0, ""))


if __name__ == "__main__":
    unittest.main()
