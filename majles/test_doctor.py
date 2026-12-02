"""Tests for `majles doctor`.   python3 -m unittest discover -s majles -p 'test_*.py'

Every tool doctor looks for is a stand-in script on a PATH that holds only the stand-ins
(and the real git, where a test needs a repo), so the result never depends on this machine.
The account names are made up; doctor never knows any of its own.
"""

import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import cli, core, doctor  # noqa: E402
from majles.test_cli import Base, quiet  # noqa: E402

HOME, WORK = "octo-home", "octo-work"  # two made-up GitHub accounts


class Stubs:
    """Stand-in tools on a PATH that holds only them and the real git, and an empty global
    git config. Needs `self.tmp`."""

    def stubs(self):
        root = pathlib.Path(self.tmp.name)
        self.bin = root / "bin"
        self.bin.mkdir()
        (self.bin / "git").symlink_to(shutil.which("git"))
        gitconfig = root / "gitconfig"
        gitconfig.write_text("")
        env = mock.patch.dict(os.environ, {"PATH": str(self.bin), "GIT_CONFIG_GLOBAL": str(gitconfig),
                                           "GIT_CONFIG_NOSYSTEM": "1"})
        env.start()
        self.addCleanup(env.stop)
        self.elsewhere = root / "not-on-path" / "majles"  # the majles "running" this check

    def lines(self, out, status):
        return [line.strip()[len(status):].strip() for line in out.splitlines()
                if line.startswith(f"  {status}  ")]

    # ---------------------------------------------------------------- stand-ins

    def stub(self, name, body, folder=None):
        path = (folder or self.bin) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)
        return path

    def majles(self, version=cli.__version__, lacking=(), folder=None):
        listing = "".join(f"  {name}    what it does\n" for name in sorted(cli.command_names() - set(lacking)))
        return self.stub("majles", f'[ "$1" = --version ] && {{ echo "majles {version}"; exit 0; }}\n'
                                   f"printf '%s' 'usage: majles <command>\n\ncommands:\n{listing}'", folder)

    def gh(self, *accounts, json_ok=True):
        """accounts: (login, active) or (login, active, state)."""
        hosts = {"github.com": [{"login": a[0], "active": a[1], "host": "github.com",
                                 "state": a[2] if len(a) > 2 else "success"} for a in accounts]}
        text = "".join(f"github.com\n  ✓ Logged in to github.com account {a[0]} (keyring)\n"
                       f"  - Active account: {'true' if a[1] else 'false'}\n" for a in accounts)
        json_part = (f"echo '{json.dumps({'hosts': hosts})}'; exit 0" if json_ok
                     else "echo 'unknown flag: --json' >&2; exit 1")
        self.stub("gh", f'if [ "$3" = --json ]; then {json_part}; fi\n'
                        f'[ "$1" = auth ] || exit 0\nprintf "%s" \'{text}\'')

    def everything(self):
        """A machine with every tool Majles needs, signed in to one account."""
        self.majles()
        self.stub("claude", "echo '2.1.0 (Claude Code)'")
        self.gh((HOME, True))
        self.stub("bd", "echo 'bd version 1.3.4 (abc1234)'")
        self.stub("node", "echo v22.11.0")
        self.stub("bdui", "echo ok")


class Machine(Stubs, unittest.TestCase):
    """Checks of the machine alone: no project needed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.stubs()


class Doctor(Stubs, Base):
    """Checks that need a project made from a throwaway Majles repo."""

    def setUp(self):
        super().setUp()
        self.stubs()

    def doctor(self, project=None, python=(3, 12, 1)):
        return quiet(doctor.cmd_doctor, self.bp, project or self.project, cli.command_names(), "Darwin",
                     self.elsewhere, python)

    def repo(self, remote=None, email=None, account=None):
        """Make the project a git repo, with an origin and a commit email, and a git-account.md."""
        def run(*args):
            core.run_tool("git", "-C", str(self.project), *args)
        run("init", "-q", "-b", "main")
        if remote:
            run("remote", "add", "origin", remote)
        if email:
            run("config", "user.email", email)
        if account:
            (self.project / doctor.GIT_ACCOUNT).parent.mkdir(parents=True, exist_ok=True)
            (self.project / doctor.GIT_ACCOUNT).write_text(
                f"- The remote is `{account['remote']}`.\n"
                f"- `git config user.email` is `{account['email']}`.\n"
                f"- A `gh` command that writes runs as: `GH_TOKEN=$(gh auth token --user {account['gh']}) gh ...`.\n")


class Exit(Doctor):
    def test_warnings_alone_exit_zero_and_a_fail_exits_one(self):
        self.everything()
        code, out = self.doctor()
        self.assertEqual(code, 0, out)
        self.assertFalse(self.lines(out, "fail"), out)
        (self.bin / "claude").unlink()
        code, out = self.doctor()
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("1 problem to fix"), out)

    def test_everything_in_place_says_so_first(self):
        self.everything()
        out = quiet(doctor.cmd_doctor, self.bp, pathlib.Path(self.tmp.name), cli.command_names(), "Darwin",
                    self.elsewhere, (3, 12, 1))[1]
        self.assertTrue(out.startswith("Everything majles needs is in place."), out)
        self.assertIn("Not in a Majles project", out)
        self.assertIn("Not checked: this is not a Majles project", out)

    def test_main_runs_it_and_help_lists_it(self):
        self.everything()
        self.assertEqual(quiet(cli.main, ["doctor", str(self.project)])[0], 0)
        self.assertIn("doctor", cli.build_parser().format_help())

    def test_a_check_that_breaks_becomes_a_warning_and_the_rest_still_run(self):
        self.everything()
        with mock.patch.object(doctor, "doctor_claude", side_effect=RuntimeError("boom")):
            code, out = self.doctor()
        self.assertEqual(code, 0)
        self.assertIn("This check could not run: boom", out)
        self.assertIn("git ", out)

    def test_runs_from_a_subfolder_of_the_project(self):
        self.everything()
        sub = self.project / "docs"
        sub.mkdir(exist_ok=True)
        self.assertIn("This project (", self.doctor(sub)[1])


class TheTool(Machine):
    def test_python(self):
        self.assertEqual(doctor.doctor_python((3, 12, 1))[0].status, "pass")
        old = doctor.doctor_python((3, 9, 7))[0]
        self.assertEqual(old.status, "fail")
        self.assertIn("3.9.7 is too old", old.text)

    def test_no_majles_on_the_path_warns(self):
        found = doctor.doctor_majles(cli.command_names(), self.elsewhere)
        self.assertEqual(found[0].status, "warn")
        self.assertIn("pipx install majles", found[0].fix)

    def test_the_same_majles_with_every_command_passes(self):
        self.majles()
        found = doctor.doctor_majles(cli.command_names(), self.elsewhere)
        self.assertEqual([f.status for f in found], ["pass", "pass"])

    def test_the_running_majles_is_not_run_again(self):
        path = self.stub("majles", "exit 1")  # would not run; doctor must not need it to
        self.assertEqual(doctor.doctor_majles(cli.command_names(), path)[0].status, "pass")

    def test_a_stale_build_of_the_same_version_fails_with_its_reinstall(self):
        uv_home = pathlib.Path(self.tmp.name) / "share/uv/tools/majles/bin"
        (self.bin / "majles").symlink_to(self.majles(lacking=("doctor", "board"), folder=uv_home))
        found = doctor.doctor_majles(cli.command_names(), self.elsewhere)[0]
        self.assertEqual(found.status, "fail")
        self.assertIn(f"says {cli.__version__} but lacks board, doctor", found.text)
        self.assertTrue(found.fix[0].startswith("uv tool install --force --reinstall --no-cache majles"))

    def test_another_version_warns(self):
        self.majles(version="0.0.9", lacking=("doctor",))
        found = doctor.doctor_majles(cli.command_names(), self.elsewhere)[0]
        self.assertEqual(found.status, "warn")
        self.assertIn(f"is 0.0.9, and the one running this check is {cli.__version__}", found.text)

    def test_a_second_majles_on_the_path_warns(self):
        self.majles()
        other = pathlib.Path(self.tmp.name) / "bin2"
        self.majles(folder=other)
        with mock.patch.dict(os.environ, {"PATH": f"{self.bin}{os.pathsep}{other}"}):
            found = doctor.doctor_majles(cli.command_names(), self.elsewhere)[1]
        self.assertEqual(found.status, "warn")
        self.assertIn("2 different majles commands", found.text)

    def test_uv_and_pipx_both_holding_majles_warns_with_the_uninstall_of_the_hidden_one(self):
        uv_home = pathlib.Path(self.tmp.name) / "share/uv/tools/majles/bin"
        (self.bin / "majles").symlink_to(self.majles(folder=uv_home))
        self.stub("uv", "echo 'majles v0.2.1'; echo '- majles'")
        self.stub("pipx", "echo 'majles 0.2.1'")
        found = doctor.doctor_majles(cli.command_names(), self.elsewhere)[1]
        self.assertEqual(found.status, "warn")
        self.assertIn("Both uv and pipx hold a majles", found.text)
        self.assertEqual(found.fix, ["pipx uninstall majles"])

    def test_one_manager_holding_majles_passes(self):
        self.majles()
        self.stub("uv", "echo 'majles v0.2.1'")
        self.stub("pipx", "echo 'other-tool 1.0'")
        self.assertEqual(doctor.doctor_majles(cli.command_names(), self.elsewhere)[1].status, "pass")

    def test_listed_commands_reads_both_help_layouts(self):
        self.assertEqual(doctor.listed_commands("usage: majles {new,sync,board} ..."), {"new", "sync", "board"})
        self.assertLessEqual({"new", "research-find"},
                             doctor.listed_commands("commands:\n    new     make one\n    research-find  find\n"))


class ClaudeAndGit(Doctor):
    def test_claude(self):
        self.assertEqual(doctor.doctor_claude()[0].status, "fail")
        self.stub("claude", "echo '2.1.332 (Claude Code)'")
        self.assertEqual(doctor.doctor_claude()[0], doctor.Finding("pass", "Claude Code 2.1.332"))
        self.stub("claude", "exit 1")
        self.assertEqual(doctor.doctor_claude()[0].status, "fail")

    def test_git_version(self):
        self.assertEqual(doctor.doctor_git("Darwin")[0].status, "pass")  # the real git
        self.stub("git", "echo 'git version 2.20.1'")
        old = doctor.doctor_git("Darwin")[0]
        self.assertEqual(old.status, "fail")
        self.assertIn("2.20.1 is too old: sync needs 2.24", old.text)
        self.stub("git", "echo 'git version 2.24.0'")
        self.assertEqual(doctor.doctor_git("Linux")[0].status, "pass")

    def test_no_git_fails_and_skips_the_project_git_checks(self):
        (self.bin / "git").unlink()
        self.assertEqual(doctor.doctor_git("Linux")[0].status, "fail")
        self.everything()
        out = self.doctor()[1]
        self.assertIn("not checked, git is not installed", out)


class GitHub(Machine):
    def github(self):
        return doctor.doctor_github(doctor.gh_accounts(), "Darwin")

    def test_no_gh_fails(self):
        found = doctor.doctor_github(None, "Darwin")[0]
        self.assertEqual(found.status, "fail")
        self.assertIn("brew install gh", found.fix)

    def test_not_signed_in_fails(self):
        self.gh()
        self.assertEqual(self.github()[0], doctor.Finding("fail", "gh is not signed in to GitHub.", ["gh auth login"]))

    def test_one_account_passes_and_names_it(self):
        self.gh((HOME, True))
        found = self.github()
        self.assertEqual([f.status for f in found], ["pass"])
        self.assertIn(f"writes as {HOME}", found[0].text)

    def test_two_accounts_warn_and_list_both(self):
        self.gh((WORK, True), (HOME, False))
        found = self.github()
        self.assertEqual([f.status for f in found], ["pass", "warn"])
        self.assertIn(f"{WORK} (active), {HOME}", found[1].text)
        self.assertIn("Setup asks which one owns the project", found[1].text)

    def test_a_broken_active_sign_in_fails(self):
        self.gh((HOME, True, "error"))
        self.assertEqual(self.github()[0].status, "fail")

    def test_an_older_gh_without_json_is_read_from_its_text(self):
        self.gh((WORK, True), (HOME, False), json_ok=False)
        self.assertEqual(doctor.gh_accounts(), [doctor.Account("github.com", WORK, True, True),
                                            doctor.Account("github.com", HOME, False, True)])

    def test_a_gh_from_before_several_accounts_counts_its_one_as_active(self):
        self.stub("gh", '[ "$3" = --json ] && exit 1\necho "github.com"\n'
                        f'echo "  ✓ Logged in to github.com as {HOME} (keyring)"')
        self.assertEqual(doctor.gh_accounts(), [doctor.Account("github.com", HOME, True, True)])


class Identity(Doctor):
    """The remote and commit email against what the project records and the account gh writes as."""

    def setUp(self):
        super().setUp()
        self.everything()

    def warnings(self):
        return self.lines(self.doctor()[1], "warn")

    def test_owner_and_active_account_match(self):
        self.repo(remote=f"git@github.com:{HOME}/proj.git", email="me@example.com")
        out = self.doctor()[1]
        self.assertIn(f"The remote's owner, {HOME}, is the account gh writes as", out)
        self.assertIn("Commits here are made as me@example.com (set in this repo)", out)

    def test_owner_differs_from_the_active_account_warns(self):
        self.gh((WORK, True), (HOME, False))
        self.repo(remote=f"https://github.com/{HOME}/proj.git", email="me@example.com")
        warned = [w for w in self.warnings() if "remote's owner" in w]
        self.assertEqual(len(warned), 1)
        self.assertIn(f"owner is {HOME}, and gh writes as {WORK}", warned[0])
        self.assertIn(f"fix: gh auth switch --user {HOME}", self.doctor()[1])

    def test_the_recorded_gh_account_settles_who_writes(self):
        self.gh((WORK, True), (HOME, False))
        remote = f"git@github.com-alias:{HOME}/proj.git"
        self.repo(remote=remote, email="me@example.com",
                  account={"remote": remote, "email": "me@example.com", "gh": HOME})
        out = self.doctor()[1]
        self.assertIn(f"The remote's owner, {HOME}, is the account gh writes as", out)
        self.assertFalse([w for w in self.lines(out, "warn") if "remote" in w or "Commits" in w], out)

    def test_a_remote_or_email_unlike_the_record_warns_with_its_fix(self):
        self.repo(remote=f"git@github.com:{HOME}/proj.git", email="work@example.com",
                  account={"remote": f"git@github.com-alias:{HOME}/proj.git", "email": "me@example.com",
                           "gh": HOME})
        out = self.doctor()[1]
        self.assertIn("fix: git remote set-url origin git@github.com-alias:", out)
        self.assertIn("Commits here are made as work@example.com", out)
        self.assertIn("fix: git config user.email me@example.com", out)

    def test_a_noreply_email_of_another_account_warns(self):
        self.repo(remote=f"git@github.com:{HOME}/proj.git", email=f"123+{WORK}@users.noreply.github.com")
        self.assertTrue([w for w in self.warnings() if f"belongs to {WORK}" in w])

    def test_a_global_email_with_two_accounts_signed_in_warns(self):
        self.gh((HOME, True), (WORK, False))
        self.repo(remote=f"git@github.com:{HOME}/proj.git")
        (pathlib.Path(os.environ["GIT_CONFIG_GLOBAL"])).write_text("[user]\n\temail = me@example.com\n")
        self.assertTrue([w for w in self.warnings() if "from your global git config" in w])

    def test_no_email_fails(self):
        self.repo(remote=f"git@github.com:{HOME}/proj.git")
        self.assertIn("No commit email is set, so a commit here fails.", self.lines(self.doctor()[1], "fail"))

    def test_remote_parts(self):
        for url in (f"git@github.com:{HOME}/p.git", f"https://github.com/{HOME}/p",
                    f"ssh://git@github.com/{HOME}/p.git"):
            self.assertEqual(doctor.remote_parts(url), ("github.com", HOME), url)
        self.assertEqual(doctor.remote_parts("/some/local/path"), (None, None))

    def test_a_placeholder_record_counts_as_unrecorded(self):
        (self.project / doctor.GIT_ACCOUNT).parent.mkdir(parents=True, exist_ok=True)
        (self.project / doctor.GIT_ACCOUNT).write_text("- The remote is `{{GIT_REMOTE}}`.\n"
                                                   "- A `gh` command that writes runs as: `{{GH_ACCOUNT}}`.\n")
        self.assertEqual(doctor.recorded_account(self.project), {"remote": None, "email": None, "gh": None})


class OffGitHub(Doctor):
    """A project whose git-account.md says its code is not on GitHub (DECISIONS.md, entry 31)."""

    def setUp(self):
        super().setUp()
        self.everything()

    def record(self, host, remote="none"):
        (self.project / doctor.GIT_ACCOUNT).parent.mkdir(parents=True, exist_ok=True)
        (self.project / doctor.GIT_ACCOUNT).write_text(
            f"- The code lives on: `{host}`.\n- The remote is `{remote}`.\n"
            "- A `gh` command that writes runs as: `none: not on GitHub`.\n")

    def test_recorded_host_reads_the_values_setup_writes(self):
        values = (pathlib.Path(cli.__file__).resolve().parent.parent / "template" / "SETUP.md").read_text(
            encoding="utf-8")
        self.assertIn("`CODE_HOST` (`GitHub`, `another host: <its name>` or `this computer only`)",
                      " ".join(values.split()))
        for value, host in (("GitHub", "github"), ("another host: GitLab", "other"),
                            ("this computer only", "local"), ("{{CODE_HOST}}", None)):
            self.record(value)
            self.assertEqual(doctor.recorded_host(self.project), host, value)
        (self.project / doctor.GIT_ACCOUNT).unlink()
        self.assertIsNone(doctor.recorded_host(self.project))  # unrecorded reads as GitHub

    def test_no_gh_is_info_not_a_fail(self):
        self.record("this computer only")
        (self.bin / "gh").unlink()
        code, out = self.doctor()
        self.assertEqual(code, 0, out)
        self.assertIn("The GitHub CLI (gh): not needed, this project's code lives on this computer only",
                      self.lines(out, "info"))
        self.assertFalse([f for f in self.lines(out, "fail") if "gh" in f], out)

    def test_two_accounts_are_info_not_a_warning(self):
        self.record("another host: GitLab")
        self.gh((WORK, True), (HOME, False))
        out = self.doctor()[1]
        self.assertFalse([w for w in self.lines(out, "warn") if "accounts are signed in" in w], out)
        self.assertTrue([i for i in self.lines(out, "info") if "Not needed here" in i], out)

    def test_the_remote_owner_is_not_compared_with_gh(self):
        remote = f"git@gitlab.example:{HOME}/proj.git"
        self.gh((WORK, True), (HOME, False))
        self.repo(remote=remote, email=f"123+{WORK}@users.noreply.github.com")
        self.record("another host: GitLab", remote)
        out = self.doctor()[1]
        self.assertFalse([w for w in self.lines(out, "warn") if "owner" in w or "Commits" in w], out)
        self.assertIn("The remote's owner: not compared with gh, this project's code is on a host other "
                      "than GitHub", self.lines(out, "info"))

    def test_a_remote_unlike_the_record_still_warns(self):
        self.repo(remote="/backups/elsewhere.git", email="me@example.com")
        self.record("this computer only", "/backups/proj.git")
        self.assertIn("fix: git remote set-url origin /backups/proj.git", self.doctor()[1])


class InAProject(Doctor):
    def setUp(self):
        super().setUp()
        self.everything()

    def test_the_guard_on_main(self):
        self.repo(remote=f"git@github.com:{HOME}/proj.git", email="me@example.com")
        self.stub("pre-push", "exit 0", self.project / ".githooks")
        code, out = self.doctor()
        self.assertEqual(code, 1)
        self.assertIn("fix: git config core.hooksPath .githooks", out)
        core.run_tool("git", "-C", str(self.project), "config", "core.hooksPath", ".githooks")
        code, out = self.doctor()
        self.assertEqual(code, 0)
        self.assertIn("The guard on main is on", out)

    def test_not_a_git_repo_yet_is_skipped(self):
        self.assertIn("this folder is not a git repo yet", self.doctor()[1])

    def test_a_lock_that_does_not_read_fails(self):
        (self.project / core.LOCK).write_text("not json")
        code, out = self.doctor()
        self.assertEqual(code, 1)
        self.assertIn(f"fix: git restore {core.LOCK}", out)

    def test_the_template_version(self):
        def version():
            return doctor.doctor_project(self.bp, self.project, [])[0][0]
        self.assertIn("the same as this majles", version().text)
        self.put("rules/a.md", "rule a v2\n")
        self.assertEqual(version().fix, ["majles sync"])

    def test_the_session_start_hook(self):
        settings = self.project / core.SETTINGS
        settings.parent.mkdir(parents=True, exist_ok=True)
        self.assertIn("There is no .claude/settings.json", self.doctor()[1])
        hook = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": core.HOOK_COMMAND}]}]}}
        settings.write_text(json.dumps(hook))
        self.assertEqual(doctor.doctor_settings(self.project)[0].status, "pass")
        old = {"hooks": {"SessionStart": [{"hooks": [{"command": core.LEGACY_HOOK_MARKS[-1]}]}]}}
        settings.write_text(json.dumps(old))
        self.assertEqual(doctor.doctor_settings(self.project)[0].fix, ["majles migrate"])
        settings.write_text(json.dumps({"hooks": {}}))
        self.assertIn("The session-start hook is missing", doctor.doctor_settings(self.project)[0].text)
        settings.write_text("{not json")
        code, out = self.doctor()
        self.assertEqual(code, 1)
        self.assertIn("python3 -m json.tool .claude/settings.json", out)


class TheBoard(Doctor):
    def setUp(self):
        super().setUp()
        self.everything()

    def board(self):
        return {f.text: f for f in doctor.doctor_board(self.project, self.lock(), "Darwin")}

    def test_all_present_passes(self):
        self.assertEqual({f.status for f in self.board().values()}, {"pass"})

    def test_bd_missing_fails_with_its_install(self):
        (self.bin / "bd").unlink()
        bd = next(f for f in self.board().values() if f.text.startswith("bd"))
        self.assertEqual(bd.status, "fail")
        self.assertEqual(bd.fix, ["brew install beads", "then: majles board"])

    def test_bd_versions(self):
        self.stub("bd", "echo 'bd version 1.3.3 (abc)'")
        self.assertIn("bd is 1.3.3; Majles is tested with 1.3.4.", self.board())
        self.stub("bd", f"echo 'bd version {core.BD_BAD_VERSION} (abc)'")
        bad = next(f for f in self.board().values() if f.text.startswith("bd"))
        self.assertEqual((bad.status, bad.fix), ("fail", ["npm i -g @beads/bd@1.3.4"]))

    def test_old_node_and_no_bdui_warn(self):
        self.stub("node", "echo v20.1.0")
        (self.bin / "bdui").unlink()
        found = self.board()
        self.assertEqual(found["Node is v20.1.0; the board view needs 22 or later."].status, "warn")
        self.assertEqual(found["beads-ui (bdui), the board view, is not installed."].fix, ["npm i -g beads-ui"])

    def test_skipped_while_the_beads_module_is_off(self):
        lock = self.lock()
        lock["modules"].remove("beads")
        (self.bin / "bd").unlink()
        found = doctor.doctor_board(self.project, lock, "Darwin")
        self.assertEqual([f.status for f in found], ["skip"])


if __name__ == "__main__":
    unittest.main()
