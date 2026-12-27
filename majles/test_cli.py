"""Tests for the majles CLI.   python3 -m unittest discover -s majles -p 'test_*.py'

Each test builds a throwaway Majles git repo and a project created from it.
"""

import contextlib
import datetime
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import cli as bp  # noqa: E402
from majles import core, lint  # noqa: E402

MANIFEST = """
[core]
shared rules/a.md
shared rules/b.md
once   CLAUDE.md

[ui]
shared design/README.md

[i18n]
shared optional/i18n/i18n.md -> rules/i18n.md
once   optional/i18n/langs.md -> langs.md

[beads]
shared optional/beads/beads.md -> rules/beads.md
"""

FILES = {
    "majles/manifest.txt": MANIFEST,
    "rules/a.md": "rule a v1\n",
    "rules/b.md": "rule b v1\n",
    "CLAUDE.md": "# {{PROJECT_NAME}}\n",
    "design/README.md": "design v1\n",
    "optional/i18n/i18n.md": "i18n v1\n",
    "optional/i18n/langs.md": "{{LANGUAGES}}\n",
    "optional/beads/beads.md": "beads v1\n",
}


def run(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = fn(*args)
    return code, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        self.bp = root / "majles-repo"
        self.bp.mkdir()
        run("git", "init", "-q", "-b", "main", cwd=self.bp)
        for path, text in FILES.items():
            self.put(path, text, commit=False)
        self.commit("initial")
        self.project = root / "proj"
        quiet(bp.cmd_new, self.bp, str(self.project))

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, path, text, commit=True):
        p = self.bp / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        if commit:
            self.commit(f"change {path}")

    def commit(self, msg):
        run("git", "add", "-A", cwd=self.bp)
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", msg, cwd=self.bp)

    def lock(self):
        return json.loads((self.project / core.LOCK).read_text())

    def read(self, path):
        return (self.project / path).read_text()

    def sync(self, apply=True, take=()):
        return quiet(bp.cmd_sync, self.bp, self.project, apply, False, list(take))


class New(Base):
    def test_copies_default_modules_and_records_them(self):
        self.assertEqual(self.read("rules/a.md"), "rule a v1\n")
        self.assertEqual(self.read("design/README.md"), "design v1\n")
        self.assertFalse((self.project / "rules/i18n.md").exists())
        lock = self.lock()
        self.assertEqual(lock["modules"], ["core", "ui", "beads"])
        self.assertEqual(self.read("rules/beads.md"), "beads v1\n")
        self.assertEqual(sorted(lock["files"]),
                         ["design/README.md", "rules/a.md", "rules/b.md", "rules/beads.md"])
        self.assertEqual(lock["once"], ["CLAUDE.md"])
        self.assertEqual(lock["commit"], core.head(self.bp))

    def test_refuses_a_non_empty_directory(self):
        with self.assertRaises(core.MajlesError):
            bp.cmd_new(self.bp, str(self.project))

    def test_refuses_to_create_a_project_inside_another(self):
        # Issue #10: run inside a project, `new` made a second project within it.
        for target, root in (("inner", self.project), (str(self.project / "sub" / "inner"), None)):
            with self.subTest(target=target):
                with self.assertRaises(core.MajlesError) as caught:
                    bp.cmd_new(self.bp, target, root)
                self.assertIn(core.shown(self.project), str(caught.exception))
                self.assertIn("--root", str(caught.exception))
        self.assertFalse((self.project / "inner").exists())
        self.assertFalse((self.project / "sub").exists())

    def test_uses_committed_content_not_the_working_tree(self):
        (self.bp / "rules/a.md").write_text("uncommitted\n")
        other = pathlib.Path(self.tmp.name) / "other"
        quiet(bp.cmd_new, self.bp, str(other))
        self.assertEqual((other / "rules/a.md").read_text(), "rule a v1\n")

    def test_refuses_a_name_that_is_not_a_plain_lowercase_slug(self):
        root = pathlib.Path(self.tmp.name) / "root"
        root.mkdir()
        for bad in ("Bad Slug", "bad slug", "MyIdea", "my_idea", "-idea", "idea-", "my--idea", ".", "..", "x/Bad"):
            with self.subTest(bad=bad):
                with self.assertRaises(core.MajlesError) as caught:
                    bp.cmd_new(self.bp, bad, root)
                self.assertIn("lowercase letters and digits", str(caught.exception))
        self.assertEqual(list(root.iterdir()), [], "nothing is written for a refused name")
        for good in ("my-idea", "idea2", "2048-clone"):
            with self.subTest(good=good):
                self.assertEqual(quiet(bp.cmd_new, self.bp, good, root)[0], 0)

    def test_next_line_quotes_the_path_so_it_pastes_safely(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.object(pathlib.Path, "home", return_value=pathlib.Path(home)):
            home = pathlib.Path(home).resolve()
            spaced = home / "My Projects"
            spaced.mkdir()
            out = quiet(bp.cmd_new, self.bp, "my-idea", spaced)[1]
            self.assertIn("Next: cd ~/'My Projects/my-idea' && claude", out)
            out = quiet(bp.cmd_new, self.bp, "plain", home)[1]
            self.assertIn("Next: cd ~/plain && claude", out)
        self.assertEqual(bp.shell_path("/some where/x"), "'/some where/x'")


class Placeholders(Base):
    """`majles placeholders` reads only the files the project owns."""

    def test_lists_the_owned_files_only(self):
        (self.project / "footage.cast").write_text('[0, "o", "{{PROJECT_NAME}}"]\n')
        code, out = quiet(lint.cmd_placeholders, self.project)
        self.assertEqual(code, 1)
        self.assertIn("CLAUDE.md:1: {{PROJECT_NAME}}", out)
        self.assertNotIn("footage.cast", out)

    def test_clean_once_filled(self):
        (self.project / "CLAUDE.md").write_text("# Demo\n")
        self.assertEqual(quiet(lint.cmd_placeholders, self.project)[0], 0)

    def test_lint_flags_a_leftover_only_after_setup(self):
        lock = self.lock()
        lock["once"] = sorted(set(lock["once"]) | {core.SETUP_GUIDE})
        (self.project / core.LOCK).write_text(json.dumps(lock))
        (self.project / core.SETUP_GUIDE).write_text("Placeholders look like `{{LIKE_THIS}}`.\n")
        self.assertFalse([f for f in lint.lint(self.project) if "placeholder" in f], "setup is not done yet")
        (self.project / core.SETUP_GUIDE).unlink()
        self.assertIn("CLAUDE.md:1: {{PROJECT_NAME}}: placeholder left after setup", lint.lint(self.project))


class TemplateReads(Base):
    """A git checkout's template is read once per commit, with the same bytes and errors as `git show`."""

    def git_calls(self, fn, *args):
        calls, real = [], subprocess.Popen.__init__

        def counted(popen, cmd, *a, **k):
            if cmd and cmd[0] == "git":
                calls.append(cmd[3:])  # after "git -C <dir>"
            real(popen, cmd, *a, **k)

        with mock.patch.object(subprocess.Popen, "__init__", counted):
            fn(*args)
        return calls

    @staticmethod
    def outcome(read, *args):
        try:
            return read(*args)
        except core.MajlesError as e:
            return f"error: {e}"

    def test_new_reads_the_template_once_not_once_per_file(self):
        target = str(pathlib.Path(self.tmp.name) / "counted")
        calls = self.git_calls(quiet, bp.cmd_new, self.bp, target)
        self.assertEqual((pathlib.Path(target) / "rules/a.md").read_text(), "rule a v1\n")
        self.assertLessEqual(sum(c[0] == "show" for c in calls), 2, calls)
        self.assertEqual(sum(c[:2] == ["cat-file", "--batch"] for c in calls), 1, calls)

    def test_every_file_reads_the_same_bytes_as_git_show(self):
        # autocrlf and export-ignore change what `git archive` writes; they must not change a read.
        run("git", "config", "core.autocrlf", "true", cwd=self.bp)
        (self.bp / ".git/info/attributes").write_text("* export-ignore export-subst\n")
        (self.bp / "rules/crlf.md").write_bytes(b"one\r\ntwo\n$Format:%H$\n")
        (self.bp / "rules/bin.dat").write_bytes(bytes(range(256)) + b"\n\n")
        (self.bp / "rules/empty.md").write_bytes(b"")
        (self.bp / "rules/two words.md").write_bytes(b"rule a v1\n")  # the same blob as a.md
        os.symlink("a.md", self.bp / "rules/link.md")
        self.commit("odd files")
        commit, source = core.head(self.bp), core.GitSource(self.bp)
        paths = core.git(self.bp, "ls-tree", "-r", "-z", "--name-only", commit).decode().split("\0")[:-1]
        self.assertIn("rules/link.md", paths)
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(source.read(commit, path), core.read_at(self.bp, commit, path))

    def test_a_path_not_in_the_tree_reads_or_fails_as_before(self):
        commit, source = core.head(self.bp), core.GitSource(self.bp)
        for path in ("rules/nope.md", "rules", "./rules/a.md", "rules/../rules/a.md", ""):
            with self.subTest(path=path):
                self.assertEqual(self.outcome(source.read, commit, path),
                                 self.outcome(core.read_at, self.bp, commit, path))
        self.assertTrue(self.outcome(source.read, commit, "rules/nope.md").startswith("error: git show"))

    def test_a_missing_commit_fails_as_before(self):
        missing = "0" * 40
        self.assertEqual(self.outcome(core.GitSource(self.bp).read, missing, "rules/a.md"),
                         self.outcome(core.read_at, self.bp, missing, "rules/a.md"))
        with self.assertRaises(core.MajlesError) as caught:
            core.GitSource(self.bp).manifest(missing)
        self.assertEqual(str(caught.exception), f"no manifest at {missing}")

    def test_a_ref_that_is_not_a_full_id_is_read_with_git_show(self):
        source = core.GitSource(self.bp)
        self.assertEqual(source.read("HEAD", "rules/a.md"), b"rule a v1\n")
        self.assertEqual(source.read(core.head(self.bp)[:7], "rules/a.md"), b"rule a v1\n")
        self.assertEqual(source._trees, {})
        self.put("rules/a.md", "rule a v2\n")
        self.assertEqual(source.read("HEAD", "rules/a.md"), b"rule a v2\n")


class Shown(unittest.TestCase):
    def test_a_path_under_home_starts_with_a_tilde(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.object(pathlib.Path, "home", return_value=pathlib.Path(home)):
            self.assertEqual(core.shown(pathlib.Path(home) / "projects" / "demo"), "~/projects/demo")
            self.assertEqual(core.shown("/somewhere/else"), "/somewhere/else")


class SetupGuide(Base):
    def test_sync_never_adds_the_setup_guide_to_an_existing_project(self):
        self.put("majles/manifest.txt", MANIFEST.replace("once   CLAUDE.md", "once   CLAUDE.md\nonce   SETUP.md"),
                 commit=False)
        self.put("SETUP.md", "the procedure\n")
        code, out = self.sync(apply=False)
        self.assertNotIn("SETUP.md", out)
        self.sync()
        self.assertFalse((self.project / "SETUP.md").exists())


class Retired(Base):
    """A module Majles stops shipping: its files stay in the project, as the project's own."""

    def setUp(self):
        super().setUp()
        self.put("majles/manifest.txt", MANIFEST + "\n[old]\nshared optional/old/old.md -> rules/old.md\n",
                 commit=False)
        self.put("optional/old/old.md", "old v1\n")
        quiet(bp.cmd_sync, self.bp, self.project, True, False, [])
        quiet(bp.cmd_enable, self.bp, "old", self.project)
        self.put("majles/manifest.txt", MANIFEST, commit=False)
        (self.bp / "optional/old/old.md").unlink()
        self.commit("retire old")

    def test_sync_keeps_a_retired_module_file_and_detaches_it(self):
        with mock.patch.dict(bp.RETIRED, {"old": ("rules/old.md",)}):
            code, out = self.sync(apply=False)
            self.assertIn("keep    rules/old.md", out)
            code, out = self.sync()
            self.assertEqual(code, 0, out)
            self.assertEqual(self.read("rules/old.md"), "old v1\n")
            lock = self.lock()
            self.assertIn("rules/old.md", lock["detached"])
            self.assertNotIn("rules/old.md", lock["files"])
            self.assertNotIn("old", lock["modules"])
            self.assertIn("up to date", self.sync()[1])


class FromMajlis(Base):
    """Projects made under the name Majlis: .majlis.json, the `majlis` hook, majlis.md."""

    OLD_HOOK = ('command -v maj' 'lis >/dev/null 2>&1 && maj' 'lis check "$CLAUDE_PROJECT_DIR" '
                '2>/dev/null; exit 0')
    OLD_LOCK = ".maj" "lis.json"
    OLD_RULE = ".claude/rules/maj" "lis.md"

    def make_majlis(self):
        (self.project / core.LOCK).rename(self.project / self.OLD_LOCK)
        settings = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": self.OLD_HOOK}]}]}}
        (self.project / ".claude").mkdir()
        (self.project / ".claude/settings.json").write_text(json.dumps(settings, indent=2) + "\n")

    def test_the_old_lock_is_read_and_migrate_converts_it(self):
        self.make_majlis()
        self.assertIn(self.OLD_LOCK, core.LEGACY_LOCKS)
        self.assertEqual(core.lock_path(self.project).name, self.OLD_LOCK)
        self.assertIn("migrate", bp.migrate_notice(self.project))
        code, out = quiet(bp.cmd_migrate, self.project)
        self.assertEqual(code, 0, out)
        self.assertFalse((self.project / self.OLD_LOCK).exists())
        self.assertTrue((self.project / core.LOCK).exists())
        hook = json.loads(self.read(".claude/settings.json"))["hooks"]["SessionStart"][0]["hooks"][0]
        self.assertEqual(hook["command"], core.HOOK_COMMAND)
        self.assertIsNone(bp.migrate_notice(self.project))

    def test_sync_moves_the_old_rule(self):
        old, new = self.OLD_RULE, ".claude/rules/majles.md"
        self.put(old, "rule v1\n", commit=False)
        self.put("majles/manifest.txt", MANIFEST.replace("once   CLAUDE.md", f"shared {old}\nonce   CLAUDE.md"))
        self.sync()
        run("git", "mv", old, new, cwd=self.bp)
        self.put("majles/manifest.txt", MANIFEST.replace("once   CLAUDE.md", f"shared {new}\nonce   CLAUDE.md"))
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertFalse((self.project / old).exists())
        self.assertEqual(self.read(new), "rule v1\n")

    def test_the_manifest_is_found_at_a_commit_from_the_majlis_layout(self):
        old = core.head(self.bp)
        run("git", "mv", "majles", "maj" "lis", cwd=self.bp)
        self.commit("majlis layout")
        self.assertEqual(core.manifest_at(self.bp, core.head(self.bp)), core.manifest_at(self.bp, old))

    def test_the_old_root_variable_still_works(self):
        with mock.patch.dict(os.environ, {"MAJLES_ROOT": "", "MAJ" "LIS_ROOT": str(self.project.parent)}):
            os.environ.pop("MAJLES_ROOT")
            self.assertEqual(bp.projects_root(), self.project.parent.resolve())


class Legacy(Base):
    """Projects made before the rename from "boilerplate" to Majles."""

    # The old script's name is on the blocklist in test_template.py, so it is built from parts.
    OLD_HOOK = ('f="$HOME/x/project-boilerplate/boilerplate/' 'bp' '.py"; [ -f "$f" ] && '
                'python3 "$f" check "$CLAUDE_PROJECT_DIR" 2>/dev/null; exit 0')

    def make_legacy(self):
        lock = self.lock()
        lock["boilerplate"] = lock.pop("source")
        (self.project / core.LOCK).rename(self.project / core.LEGACY_LOCKS[-1])
        (self.project / core.LEGACY_LOCKS[-1]).write_text(json.dumps(lock, indent=2))
        settings = {"fallbackModel": ["opus"], "hooks": {"SessionStart": [
            {"hooks": [{"type": "command", "command": self.OLD_HOOK, "timeout": 10}]}]}}
        (self.project / ".claude").mkdir()
        (self.project / ".claude/settings.json").write_text(json.dumps(settings, indent=2) + "\n")

    def test_the_old_lock_file_is_read_when_the_new_one_is_missing(self):
        self.make_legacy()
        self.put("rules/a.md", "rule a v2\n")
        code, _ = self.sync()
        self.assertEqual(code, 0)
        self.assertEqual(self.read("rules/a.md"), "rule a v2\n")
        self.assertFalse((self.project / core.LOCK).exists())  # sync does not migrate
        self.assertEqual(json.loads((self.project / core.LEGACY_LOCKS[-1]).read_text())["commit"], core.head(self.bp))
        msg = json.loads(quiet(bp.cmd_check, self.bp, self.project)[1])["systemMessage"]
        self.assertIn("majles migrate", msg)

    def test_the_manifest_is_found_at_a_commit_from_before_the_rename(self):
        old = core.head(self.bp)
        run("git", "mv", "majles", "boilerplate", cwd=self.bp)
        self.commit("old layout")
        self.assertEqual(core.manifest_at(self.bp, core.head(self.bp)), core.manifest_at(self.bp, old))

    def test_migrate_renames_the_lock_and_rewrites_the_old_hook(self):
        self.make_legacy()
        code, out = quiet(bp.cmd_migrate, self.project)
        self.assertEqual(code, 0, out)
        self.assertFalse((self.project / core.LEGACY_LOCKS[-1]).exists())
        lock = self.lock()
        self.assertIn("source", lock)
        self.assertNotIn("boilerplate", lock)
        settings = json.loads(self.read(".claude/settings.json"))
        hook = settings["hooks"]["SessionStart"][0]["hooks"][0]
        self.assertEqual(hook["command"], core.HOOK_COMMAND)
        self.assertEqual(hook["timeout"], 10)
        self.assertEqual(settings["fallbackModel"], ["opus"])
        self.assertIn("already on Majles", quiet(bp.cmd_migrate, self.project)[1])  # idempotent

    def test_migrate_leaves_a_custom_hook_alone(self):
        self.make_legacy()
        custom = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}}
        (self.project / ".claude/settings.json").write_text(json.dumps(custom))
        quiet(bp.cmd_migrate, self.project)
        self.assertEqual(json.loads(self.read(".claude/settings.json")), custom)
        self.assertTrue((self.project / core.LOCK).exists())

    def test_migrate_refuses_when_both_lock_files_exist(self):
        (self.project / core.LEGACY_LOCKS[-1]).write_text("{}")
        with self.assertRaises(core.MajlesError):
            bp.cmd_migrate(self.project)

    def renamed_rule(self):
        """A project with the old shared rule, then a Majles commit that renames it."""
        old, new = ".claude/rules/boilerplate.md", ".claude/rules/majles.md"
        self.put(old, "rule v1\n", commit=False)
        self.put("majles/manifest.txt", MANIFEST.replace("once   CLAUDE.md", f"shared {old}\nonce   CLAUDE.md"))
        self.sync()
        self.assertEqual(self.read(old), "rule v1\n")
        run("git", "mv", old, new, cwd=self.bp)
        self.put(new, "rule v2\n", commit=False)
        self.put("majles/manifest.txt", MANIFEST.replace("once   CLAUDE.md", f"shared {new}\nonce   CLAUDE.md"))
        return old, new

    def test_sync_moves_an_unchanged_renamed_rule(self):
        old, new = self.renamed_rule()
        code, out = self.sync(apply=False)
        self.assertIn(f"move    {old} -> {new}", out)
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertFalse((self.project / old).exists())
        self.assertEqual(self.read(new), "rule v2\n")
        self.assertNotIn(old, self.lock()["files"])
        self.assertIn(new, self.lock()["files"])
        self.assertIn("up to date", self.sync()[1])

    def test_sync_leaves_an_edited_renamed_rule_as_a_conflict(self):
        old, new = self.renamed_rule()
        (self.project / old).write_text("ours\n")
        code, out = self.sync()
        self.assertEqual(code, 1)
        self.assertIn(f"CONFLICT {old}: renamed to {new}, but edited here", out)
        self.assertEqual(self.read(old), "ours\n")
        self.assertFalse((self.project / new).exists())
        code, _ = self.sync(take=[old])
        self.assertEqual(code, 0)
        self.assertFalse((self.project / old).exists())
        self.assertEqual(self.read(new), "rule v2\n")


class Root(Base):
    def test_root_is_the_option_then_the_env_then_the_cwd(self):
        tmp = pathlib.Path(self.tmp.name).resolve()
        with mock.patch.dict(os.environ, {"MAJLES_ROOT": str(tmp / "env")}):
            self.assertEqual(bp.projects_root(str(tmp / "opt")), tmp / "opt")
            self.assertEqual(bp.projects_root(), tmp / "env")
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch("os.getcwd", return_value=str(tmp)):
            self.assertEqual(bp.projects_root(), tmp)

    def test_new_puts_a_bare_slug_under_the_root(self):
        root = pathlib.Path(self.tmp.name) / "root"
        root.mkdir()
        quiet(bp.cmd_new, self.bp, "demo", root)
        self.assertTrue((root / "demo" / core.LOCK).exists())

    def test_sync_all_scans_the_root(self):
        self.put("rules/a.md", "rule a v2\n")
        code, out = quiet(bp.cmd_sync_all, self.bp, True, False, pathlib.Path(self.tmp.name))
        self.assertEqual(code, 0)
        self.assertIn("proj:", out)
        self.assertEqual(self.read("rules/a.md"), "rule a v2\n")


class Sync(Base):
    def test_nothing_to_do_when_current(self):
        code, out = self.sync()
        self.assertEqual(code, 0)
        self.assertIn("up to date", out)

    def test_dry_run_reports_but_writes_nothing(self):
        self.put("rules/a.md", "rule a v2\n")
        code, out = self.sync(apply=False)
        self.assertIn("update  rules/a.md", out)
        self.assertEqual(self.read("rules/a.md"), "rule a v1\n")

    def test_apply_updates_and_advances_the_commit(self):
        self.put("rules/a.md", "rule a v2\n")
        code, _ = self.sync()
        self.assertEqual(code, 0)
        self.assertEqual(self.read("rules/a.md"), "rule a v2\n")
        self.assertEqual(self.lock()["commit"], core.head(self.bp))

    def test_local_edit_is_a_conflict_and_is_never_overwritten(self):
        (self.project / "rules/a.md").write_text("edited here\n")
        before = self.lock()["commit"]
        self.put("rules/a.md", "rule a v2\n")
        self.put("rules/b.md", "rule b v2\n")
        code, out = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("CONFLICT rules/a.md", out)
        self.assertEqual(self.read("rules/a.md"), "edited here\n")
        self.assertEqual(self.read("rules/b.md"), "rule b v2\n")  # the rest still syncs
        self.assertEqual(self.lock()["commit"], before)  # not advanced while a conflict stands

    def test_take_replaces_a_local_edit_with_the_majles_version(self):
        (self.project / "rules/a.md").write_text("edited here\n")
        self.put("rules/a.md", "rule a v2\n")
        code, _ = self.sync(take=["rules/a.md"])
        self.assertEqual(code, 0)
        self.assertEqual(self.read("rules/a.md"), "rule a v2\n")

    def test_once_files_are_never_touched(self):
        (self.project / "CLAUDE.md").write_text("# Filled in\n")
        self.put("CLAUDE.md", "# {{PROJECT_NAME}} v2\n")
        self.sync()
        self.assertEqual(self.read("CLAUDE.md"), "# Filled in\n")

    def test_new_shared_file_is_added(self):
        self.put("rules/c.md", "rule c\n", commit=False)
        self.put("majles/manifest.txt", MANIFEST.replace("once   CLAUDE.md", "shared rules/c.md\nonce   CLAUDE.md"))
        self.sync()
        self.assertEqual(self.read("rules/c.md"), "rule c\n")

    def test_new_files_in_core_reach_an_existing_project(self):
        # New shared agents and a new template, added to [core] after the project was made.
        self.put("agents/tester.md", "tester\n", commit=False)
        self.put("docs/backlog.md", "# Backlog\n", commit=False)
        self.put("majles/manifest.txt", MANIFEST.replace(
            "once   CLAUDE.md", "shared agents/tester.md\nonce   CLAUDE.md\nonce   docs/backlog.md"))
        code, out = self.sync(apply=False)
        self.assertIn("add     agents/tester.md", out)
        self.assertIn("add     docs/backlog.md  (template", out)
        self.assertIn("2 shared files changed", json.loads(quiet(bp.cmd_check, self.bp, self.project)[1])["systemMessage"])
        self.sync()
        self.assertEqual(self.read("agents/tester.md"), "tester\n")
        self.assertIn("agents/tester.md", self.lock()["files"])
        self.assertIn("docs/backlog.md", self.lock()["once"])
        (self.project / "docs/backlog.md").write_text("# Ours\n")
        self.put("docs/backlog.md", "# Backlog v2\n")
        self.sync()
        self.assertEqual(self.read("docs/backlog.md"), "# Ours\n")  # a template, never synced again

    def test_a_module_added_later_can_be_enabled_after_sync(self):
        self.put("optional/ai/ai.md", "ai\n", commit=False)
        self.put("majles/manifest.txt", MANIFEST + "\n[ai]\nshared optional/ai/ai.md -> agents/ai.md\n")
        with self.assertRaises(core.MajlesError):  # the project's recorded version has no ai module yet
            bp.cmd_enable(self.bp, "ai", self.project)
        self.sync()
        quiet(bp.cmd_enable, self.bp, "ai", self.project)
        self.assertEqual(self.read("agents/ai.md"), "ai\n")

    def test_file_dropped_from_the_manifest_is_removed_if_unedited(self):
        self.put("majles/manifest.txt", MANIFEST.replace("shared rules/b.md\n", ""))
        self.sync()
        self.assertFalse((self.project / "rules/b.md").exists())
        self.assertNotIn("rules/b.md", self.lock()["files"])

    def test_a_rule_folded_into_a_skill_leaves_unedited_copies_and_keeps_edited_ones(self):
        # DECISIONS.md entry 45: autonomy.md left the manifest when it moved into the skill.
        self.put("rules/autonomy.md", "the mode\n", commit=False)
        self.put("majles/manifest.txt", MANIFEST.replace("shared rules/b.md\n",
                                                         "shared rules/b.md\nshared rules/autonomy.md\n"))
        edited = pathlib.Path(self.tmp.name) / "edited"
        quiet(bp.cmd_new, self.bp, str(edited))
        self.sync()
        self.assertTrue((self.project / "rules/autonomy.md").exists())
        (edited / "rules/autonomy.md").write_text("the mode, our way\n")
        self.put("majles/manifest.txt", MANIFEST)
        self.sync()
        self.assertFalse((self.project / "rules/autonomy.md").exists())
        self.assertNotIn("rules/autonomy.md", self.lock()["files"])
        code, out = quiet(bp.cmd_sync, self.bp, edited, True, False, [])
        self.assertEqual(code, 1)
        self.assertIn("CONFLICT rules/autonomy.md: removed from Majles, but edited here", out)
        self.assertEqual((edited / "rules/autonomy.md").read_text(), "the mode, our way\n")

    def test_detached_file_is_skipped_for_good(self):
        (self.project / "rules/a.md").write_text("ours now\n")
        quiet(bp.cmd_detach, self.project, "rules/a.md")
        self.put("rules/a.md", "rule a v2\n")
        code, _ = self.sync()
        self.assertEqual(code, 0)
        self.assertEqual(self.read("rules/a.md"), "ours now\n")

    def test_a_file_the_project_already_had_can_be_detached_as_sync_says(self):
        self.put("majles/manifest.txt", MANIFEST.replace("shared rules/b.md\n", "shared rules/b.md\nshared rules/c.md\n"))
        self.put("rules/c.md", "majles's c\n")
        with self.assertRaises(bp.MajlesError):  # nothing here to keep yet
            bp.cmd_detach(self.project, "rules/c.md", self.bp)
        (self.project / "rules/c.md").write_text("our own c\n")
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("`majles detach rules/c.md`", out)
        with mock.patch.object(bp, "default_source", return_value=core.GitSource(self.bp)):
            code, out = quiet(bp.main, ["detach", "rules/c.md", str(self.project)])
        self.assertEqual(code, 0, out)
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read("rules/c.md"), "our own c\n")
        with self.assertRaises(bp.MajlesError):  # a file Majles does not ship
            bp.cmd_detach(self.project, "rules/none.md", self.bp)

    def test_deleted_file_names_detach_to_keep_it_gone(self):
        (self.project / "rules/a.md").unlink()
        code, out = self.sync(apply=False)
        self.assertEqual(code, 1)
        self.assertIn("CONFLICT rules/a.md: deleted in this project. Keep it gone with "
                      "`majles detach rules/a.md`, or bring it back with `--take rules/a.md`.", out)
        self.assertNotIn("keeps this project's version", out)  # there is no version here to keep

    def test_deleted_then_detached_file_stays_gone(self):  # #3: a project deletes plan/README.md
        (self.project / "rules/a.md").unlink()
        quiet(bp.cmd_detach, self.project, "rules/a.md")
        self.put("rules/a.md", "rule a v2\n")
        code, out = self.sync()
        self.assertEqual(code, 0)
        self.assertNotIn("CONFLICT", out)
        self.assertFalse((self.project / "rules/a.md").exists())
        self.assertIn("rules/a.md", self.lock()["detached"])
        self.assertNotIn("rules/a.md", self.lock()["files"])

    def test_deleted_file_can_be_brought_back_with_take(self):
        (self.project / "rules/a.md").unlink()
        code, _ = self.sync(take=("rules/a.md",))
        self.assertEqual(code, 0)
        self.assertTrue((self.project / "rules/a.md").exists())


class LockSafety(Base):
    """A lock is a file in the project's repo, so a pull request can change it. Sync must
    never let one touch a file outside the project, or pass git an option (#16, #17)."""

    def setUp(self):
        super().setUp()
        self.outside = pathlib.Path(self.tmp.name) / "outside"
        self.outside.mkdir()
        self.victim = self.outside / "victim.txt"
        self.victim.write_text("keep me\n")

    def tamper(self, **changes):
        lock = self.lock()
        for key, value in changes.items():
            lock[key] = value
        (self.project / core.LOCK).write_text(json.dumps(lock))
        return lock

    def track(self, rel):
        """Record `rel` in the lock as a synced file with the victim's hash, so sync, finding
        it gone from Majles and unedited, would remove it."""
        files = dict(self.lock()["files"], **{rel: core.digest(self.victim.read_bytes())})
        return self.tamper(files=files)

    def assert_refused(self, rel, why="refused the path"):
        before = (self.project / core.LOCK).read_text()
        with self.assertRaisesRegex(core.MajlesError, why) as caught:
            self.sync()
        self.assertIn(repr(rel), str(caught.exception))
        self.assertEqual(self.victim.read_text(), "keep me\n")
        self.assertEqual((self.project / core.LOCK).read_text(), before)  # nothing written

    def test_a_dotdot_path_is_refused_and_the_outside_file_survives(self):
        self.track("../outside/victim.txt")
        self.assert_refused("../outside/victim.txt")

    def test_an_absolute_path_is_refused_and_the_outside_file_survives(self):
        self.track(str(self.victim))
        self.assert_refused(str(self.victim))

    def test_a_symlinked_folder_leading_outside_is_refused(self):
        (self.project / "linked").symlink_to(self.outside, target_is_directory=True)
        self.track("linked/victim.txt")
        self.assert_refused("linked/victim.txt")

    def test_a_symlinked_file_leading_outside_is_refused(self):
        # sync would read and then overwrite it, writing through the link
        (self.project / "rules/a.md").unlink()
        (self.project / "rules/a.md").symlink_to(self.victim)
        self.put("rules/a.md", "rule a v2\n")
        self.assert_refused("rules/a.md")

    def test_disable_refuses_a_path_outside_too(self):
        self.track("../outside/victim.txt")
        with self.assertRaisesRegex(core.MajlesError, "refused the path"):
            bp.cmd_disable(self.bp, "ui", self.project)
        self.assertTrue(self.victim.exists())

    def test_a_symlink_inside_the_project_is_still_fine(self):
        (self.project / "docs").mkdir(exist_ok=True)
        (self.project / "here").symlink_to(self.project / "docs", target_is_directory=True)
        self.assertEqual(core.inside(self.project, "here/x.md"), self.project / "here/x.md")

    def test_a_path_into_git_is_refused_and_git_survives(self):
        run("git", "init", "-q", cwd=self.project)
        head = self.project / ".git/HEAD"
        before = head.read_bytes()
        for rel in (".git/HEAD", ".GIT/HEAD", ".Git/config", "vendor/x/.git/config"):
            with self.subTest(rel=rel):
                files = dict(self.lock()["files"], **{rel: core.digest(before)})
                self.tamper(files=files)
                with self.assertRaisesRegex(core.MajlesError, r"inside \.git"):
                    self.sync()
                self.assertEqual(head.read_bytes(), before)
                self.tamper(files={k: v for k, v in files.items() if k != rel})

    def test_a_file_symlinked_into_git_is_refused_and_the_config_survives(self):
        run("git", "init", "-q", cwd=self.project)
        run("git", "config", "core.hooksPath", ".githooks", cwd=self.project)
        config = self.project / ".git/config"
        before = config.read_text()
        (self.project / "rules/a.md").unlink()
        (self.project / "rules/a.md").symlink_to(config)
        self.put("rules/a.md", "rule a v2\n")
        self.assert_refused("rules/a.md", r"leads into \.git")
        self.assertEqual(config.read_text(), before)

    def test_a_symlink_loop_is_refused_before_anything_is_written(self):
        (self.project / "loop").symlink_to(self.project / "loop")
        self.put("rules/a.md", "rule a v2\n")  # would be written first, if validation came late
        self.track("loop/victim.txt")
        self.assert_refused("loop/victim.txt", "cannot be resolved")
        self.assertEqual(self.read("rules/a.md"), "rule a v1\n")

    def test_dot_and_empty_parts_and_folders_are_refused_before_anything_is_written(self):
        self.put("rules/a.md", "rule a v2\n")
        for rel in ("rules/.", "./rules/b.md", "rules//b.md", "rules/", "rules"):
            with self.subTest(rel=rel):
                files = dict(self.lock()["files"], **{rel: "0" * 64})
                self.tamper(files=files)
                self.assert_refused(rel)
                self.assertEqual(self.read("rules/a.md"), "rule a v1\n")
                self.tamper(files={k: v for k, v in files.items() if k != rel})

    def test_placeholders_never_reads_a_once_path_outside(self):
        (self.outside / "x.md").write_text("{{SECRET}}\n")
        self.tamper(once=["../outside/x.md", str(self.outside / "x.md"), "CLAUDE.md"])
        found = lint.placeholders(self.project)
        self.assertFalse([f for f in found if "SECRET" in f])
        self.assertTrue([f for f in found if f.startswith("CLAUDE.md:")])

    def test_a_long_version_is_refused_fast(self):
        # A run of letters ending in a character the pattern refuses is the worst case for a
        # pattern with nested quantifiers: each extra letter doubled the time.
        for ref in ("1" + "a" * 198 + "/", "1" + "a" * 62 + "/"):
            with self.subTest(length=len(ref)):
                start = time.monotonic()
                self.assertRaises(core.MajlesError, core.recorded, {"version": ref})
                self.assertLess(time.monotonic() - start, 0.1)
        start = time.monotonic()
        self.assertIsNone(core.VERSION_REF.fullmatch("1" + "a" * 62 + "/"))  # under the cap, matched
        self.assertLess(time.monotonic() - start, 0.1)

    def test_an_option_shaped_ref_is_refused_before_git(self):
        self.tamper(commit="--output=" + str(self.outside / "made.txt"))
        with self.assertRaisesRegex(core.MajlesError, "not a valid Majles commit"):
            self.sync()
        with self.assertRaisesRegex(core.MajlesError, "not a valid Majles commit"):
            bp.cmd_enable(self.bp, "i18n", self.project)
        self.assertFalse((self.outside / "made.txt").exists())

    def test_a_ref_that_is_not_a_commit_id_or_version_is_refused(self):
        for ref in ("main", "HEAD~1", "abc", "a" * 40 + ":x"):
            with self.subTest(ref=ref):
                self.tamper(commit=ref)
                with self.assertRaises(core.MajlesError):
                    self.sync()
        for ref in ("-1.0", "0.2.0/../x"):
            with self.subTest(version=ref):
                self.assertRaises(core.MajlesError, core.recorded, {"version": ref})
        self.assertEqual(core.recorded({"version": "0.2.0rc1"}), ("version", "0.2.0rc1"))
        self.assertEqual(core.recorded({"commit": "a" * 40}), ("commit", "a" * 40))


class Modules(Base):
    def test_enable_adds_shared_and_template_files(self):
        quiet(bp.cmd_enable, self.bp, "i18n", self.project)
        self.assertEqual(self.read("rules/i18n.md"), "i18n v1\n")
        self.assertEqual(self.read("langs.md"), "{{LANGUAGES}}\n")
        self.assertIn("i18n", self.lock()["modules"])
        self.put("optional/i18n/i18n.md", "i18n v2\n")
        self.sync()
        self.assertEqual(self.read("rules/i18n.md"), "i18n v2\n")

    def test_disable_removes_unedited_shared_files(self):
        quiet(bp.cmd_disable, self.bp, "ui", self.project)
        self.assertFalse((self.project / "design/README.md").exists())
        self.assertNotIn("ui", self.lock()["modules"])
        self.put("design/README.md", "design v2\n")
        self.sync()
        self.assertFalse((self.project / "design/README.md").exists())  # stays off

    def test_beads_is_on_by_default_and_can_be_turned_off(self):
        self.assertIn("beads", self.lock()["modules"])
        quiet(bp.cmd_disable, self.bp, "beads", self.project)
        self.assertFalse((self.project / "rules/beads.md").exists())
        self.assertNotIn("beads", self.lock()["modules"])
        self.put("optional/beads/beads.md", "beads v2\n")
        self.sync()
        self.assertFalse((self.project / "rules/beads.md").exists())  # stays off

    def test_sync_never_turns_on_a_module_an_existing_project_lacks(self):
        # A project created before beads became a default: its lock has no beads.
        lock = self.lock()
        lock["modules"].remove("beads")
        del lock["files"]["rules/beads.md"]
        (self.project / "rules/beads.md").unlink()
        core.save_lock(self.project, lock)
        self.put("rules/a.md", "rule a v2\n")
        self.sync()
        self.assertEqual(self.read("rules/a.md"), "rule a v2\n")
        self.assertFalse((self.project / "rules/beads.md").exists())
        self.assertNotIn("beads", self.lock()["modules"])

    def test_disable_refuses_when_a_shared_file_was_edited(self):
        (self.project / "design/README.md").write_text("edited\n")
        with self.assertRaises(core.MajlesError):
            bp.cmd_disable(self.bp, "ui", self.project)
        self.assertTrue((self.project / "design/README.md").exists())

    def test_unknown_module_is_an_error(self):
        with self.assertRaises(core.MajlesError):
            bp.cmd_enable(self.bp, "nope", self.project)


class Adopt(Base):
    def existing(self):
        p = pathlib.Path(self.tmp.name) / "existing"
        (p / "rules").mkdir(parents=True)
        (p / "rules/a.md").write_text("rule a v1\n")          # already identical
        (p / "rules/b.md").write_text("our own rule b\n")     # differs
        (p / "CLAUDE.md").write_text("# Ours, filled in\n")   # once, present
        (p / "notes.md").write_text("project file\n")         # not in the manifest
        return p

    def test_dry_run_writes_nothing(self):
        p = self.existing()
        code, out = quiet(bp.cmd_adopt, self.bp, p, ["core"], False, False)
        self.assertIn("update  rules/b.md", out)
        self.assertEqual((p / "rules/b.md").read_text(), "our own rule b\n")
        self.assertFalse((p / core.LOCK).exists())

    def test_apply_aligns_shared_files_and_keeps_owned_ones(self):
        p = self.existing()
        quiet(bp.cmd_adopt, self.bp, p, ["core", "i18n"], True, False)
        self.assertEqual((p / "rules/b.md").read_text(), "rule b v1\n")
        self.assertEqual((p / "rules/i18n.md").read_text(), "i18n v1\n")
        self.assertEqual((p / "langs.md").read_text(), "{{LANGUAGES}}\n")
        self.assertEqual((p / "CLAUDE.md").read_text(), "# Ours, filled in\n")
        self.assertEqual((p / "notes.md").read_text(), "project file\n")
        lock = json.loads((p / core.LOCK).read_text())
        self.assertEqual(lock["modules"], ["core", "i18n"])
        self.assertFalse((p / "design/README.md").exists())  # ui not asked for
        self.project = p
        self.assertIn("up to date", self.sync()[1])

    def test_a_kept_claude_md_gets_the_template_beside_it(self):
        # Issue #4: setup needs the template's sections, but the project's own file stays.
        p = self.existing()
        code, out = quiet(bp.cmd_adopt, self.bp, p, ["core"], False, False)
        self.assertIn(bp.CLAUDE_BESIDE, out)
        self.assertFalse((p / bp.CLAUDE_BESIDE).exists())  # the dry run writes nothing
        quiet(bp.cmd_adopt, self.bp, p, ["core"], True, False)
        self.assertEqual((p / "CLAUDE.md").read_text(), "# Ours, filled in\n")
        self.assertEqual((p / bp.CLAUDE_BESIDE).read_text(), "# {{PROJECT_NAME}}\n")
        self.assertNotIn(bp.CLAUDE_BESIDE, json.dumps(self.lock_of(p)))  # setup deletes it

    def test_a_claude_md_equal_to_the_template_needs_nothing_beside_it(self):
        p = self.existing()
        (p / "CLAUDE.md").write_text("# {{PROJECT_NAME}}\n")
        quiet(bp.cmd_adopt, self.bp, p, ["core"], True, False)
        self.assertFalse((p / bp.CLAUDE_BESIDE).exists())

    def test_lists_template_lines_a_kept_gitignore_and_readme_lack(self):
        # Issue #5: the project keeps its own copies, and is told what they are missing.
        self.put("majles/manifest.txt", MANIFEST.replace(
            "once   CLAUDE.md", "once   CLAUDE.md\nonce   .gitignore\nonce   README.md"), commit=False)
        self.put(".gitignore", "# Secrets\n.env\n\ndocs/status/screens/\n", commit=False)
        self.put("README.md", "# {{PROJECT_NAME}}\n\n## How to run it\n\n## How to test it\n", commit=False)
        self.commit("owned files")
        p = self.existing()
        (p / ".gitignore").write_text(".env\n")
        (p / "README.md").write_text("# Ours\n\n## How to run it\nmake run\n")
        code, out = quiet(bp.cmd_adopt, self.bp, p, ["core"], False, False)
        self.assertIn("lacks: docs/status/screens/", out)
        self.assertIn("lacks: ## How to test it", out)
        for not_missing in ("lacks: .env", "lacks: ## How to run it", "lacks: # Secrets", "PROJECT_NAME}"):
            self.assertNotIn(not_missing, out)

    def test_lacking_reads_only_the_compared_files(self):
        self.assertEqual(bp.lacking("docs/direction.md", b"", b"## A section\n"), [])
        self.assertEqual(bp.lacking(".gitignore", b"  node_modules/\n", b"node_modules/\ndist/\n"), ["dist/"])

    def test_says_when_the_folder_is_not_a_git_repo(self):
        # Issue #11: adopt on a folder with no git repo said nothing about it.
        p = self.existing()
        out = quiet(bp.cmd_adopt, self.bp, p, ["core"], False, False)[1]
        self.assertIn("not a git repo yet", out)
        self.assertIn("git init -b main", out)
        out = quiet(bp.cmd_adopt, self.bp, p, ["core"], True, False)[1]
        self.assertNotIn("git diff", out)  # there is nothing for git to show yet
        (p / core.LOCK).unlink()
        run("git", "init", "-q", "-b", "main", cwd=p)
        out = quiet(bp.cmd_adopt, self.bp, p, ["core"], True, False)[1]
        self.assertNotIn("not a git repo", out)
        self.assertIn("git diff", out)

    def test_summarises_what_a_kept_file_lacks(self):
        # Issue #12: a long list of lacks: lines with no count and no next step.
        patterns = [f"pattern-{n}/" for n in range(12)]
        self.put("majles/manifest.txt", MANIFEST.replace("once   CLAUDE.md", "once   CLAUDE.md\nonce   .gitignore"),
                 commit=False)
        self.put(".gitignore", "\n".join(patterns) + "\n", commit=False)
        self.commit("gitignore")
        p = self.existing()
        (p / ".gitignore").write_text("pattern-0/\n")
        out = quiet(bp.cmd_adopt, self.bp, p, ["core"], False, False)[1]
        self.assertIn("it lacks 11 of the template's lines", out)
        self.assertEqual(out.count("lacks: "), bp.LACKS_SHOWN)
        self.assertIn(f"and {11 - bp.LACKS_SHOWN} more (add --diff to list them all)", out)
        self.assertIn("Missing from your own files: 11 lines in .gitignore.", out)
        self.assertIn("Setup adds the ones that apply", out)
        out = quiet(bp.cmd_adopt, self.bp, p, ["core"], False, True)[1]
        self.assertEqual(out.count("lacks: "), 11)
        self.assertNotIn("more (add --diff", out)

    TEMPLATE_SETTINGS = {"permissions": {"deny": ["Read(./.env)"]}, "hooks": {"SessionStart": [
        {"hooks": [{"type": "command", "command": "majles check here; exit 0", "timeout": 10}]}]}}

    def with_settings(self, ours):
        if not (self.bp / core.SETTINGS).exists():
            self.put("majles/manifest.txt", MANIFEST.replace(
                "once   CLAUDE.md", "once   CLAUDE.md\nonce   .claude/settings.json"), commit=False)
            self.put(".claude/settings.json", json.dumps(self.TEMPLATE_SETTINGS, indent=2) + "\n", commit=False)
            self.commit("settings")
        p = self.existing()
        (p / ".claude").mkdir()
        (p / core.SETTINGS).write_text(ours)
        return p

    def test_merges_the_session_hook_into_a_kept_settings_file(self):
        # Issue #14: adopt kept the project's settings.json, so the hook never arrived.
        own = {"model": "opus", "permissions": {"allow": ["Bash(make:*)"]},
               "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}],
                         "Stop": [{"hooks": [{"type": "command", "command": "echo bye"}]}]}}
        p = self.with_settings(json.dumps(own))
        out = quiet(bp.cmd_adopt, self.bp, p, ["core"], False, False)[1]
        self.assertIn(f"merge   {core.SETTINGS}", out)
        self.assertEqual(json.loads((p / core.SETTINGS).read_text()), own)  # the dry run writes nothing
        quiet(bp.cmd_adopt, self.bp, p, ["core"], True, False)
        merged = json.loads((p / core.SETTINGS).read_text())
        self.assertEqual(merged["model"], "opus")
        self.assertEqual(merged["permissions"], own["permissions"])  # the template's deny list is not forced in
        self.assertEqual(merged["hooks"]["Stop"], own["hooks"]["Stop"])
        self.assertEqual(merged["hooks"]["SessionStart"],
                         own["hooks"]["SessionStart"] + self.TEMPLATE_SETTINGS["hooks"]["SessionStart"])

    def test_a_settings_file_with_the_hook_or_no_hooks_at_all(self):
        p = self.with_settings(json.dumps({"hooks": {"SessionStart": [
            {"hooks": [{"type": "command", "command": "majles check x"}]}]}}))
        before = (p / core.SETTINGS).read_text()
        out = quiet(bp.cmd_adopt, self.bp, p, ["core"], True, False)[1]
        self.assertIn(f"keep    {core.SETTINGS}  (project-owned)", out)
        self.assertEqual((p / core.SETTINGS).read_text(), before)
        merged = core.merge_session_hook(b'{"model": "opus"}', json.dumps(self.TEMPLATE_SETTINGS).encode())
        self.assertEqual(json.loads(merged), {"model": "opus", "hooks": self.TEMPLATE_SETTINGS["hooks"]})

    def test_a_settings_file_it_cannot_merge_gets_the_snippet_instead(self):
        for bad in ("{not json", '{"hooks": []}', '{"hooks": {"SessionStart": {"x": 1}}}', "[]"):
            with self.subTest(bad=bad):
                shutil.rmtree(pathlib.Path(self.tmp.name) / "existing", ignore_errors=True)
                p = self.with_settings(bad)
                out = quiet(bp.cmd_adopt, self.bp, p, ["core"], True, False)[1]
                self.assertIn("Add this to it by hand", out)
                self.assertIn('"command": "majles check here; exit 0"', out)
                self.assertEqual((p / core.SETTINGS).read_text(), bad)

    def lock_of(self, project):
        return json.loads((project / core.LOCK).read_text())

    def test_refuses_a_project_already_adopted(self):
        with self.assertRaises(core.MajlesError):
            bp.cmd_adopt(self.bp, self.project, ["core"], True, False)

    def test_unknown_module_is_an_error(self):
        with self.assertRaises(core.MajlesError):
            bp.cmd_adopt(self.bp, self.existing(), ["core", "nope"], True, False)


def board_works(test):
    """Other notices are tested on their own: pin the board's notice to "the board works",
    whatever this machine has on its PATH."""
    patch = mock.patch.object(bp, "board_notice", return_value=None)
    patch.start()
    test.addCleanup(patch.stop)


class Workspace(Base):
    # Issue #6: a repo that runs ongoing workstreams, not one product (DECISIONS.md, entry 40).
    CLAUDE = ("# {{PROJECT_NAME}}\n\n<!-- PRODUCT -->\n## The MVP\n\n<!-- /PRODUCT -->\n"
              "<!-- WORKSPACE -->\n## The workstreams\n\n<!-- /WORKSPACE -->\n## Current phase\n")

    def setUp(self):
        super().setUp()
        self.put("CLAUDE.md", self.CLAUDE)
        self.workspace = pathlib.Path(self.tmp.name) / "ws"
        quiet(bp.cmd_new, self.bp, str(self.workspace), None, None, "workspace")

    def test_new_records_the_kind_and_keeps_only_that_kinds_blocks(self):
        lock = json.loads((self.workspace / core.LOCK).read_text())
        self.assertEqual(lock["kind"], "workspace")
        self.assertEqual((self.workspace / "CLAUDE.md").read_text(),
                         "# {{PROJECT_NAME}}\n\n## The workstreams\n\n## Current phase\n")
        product = pathlib.Path(self.tmp.name) / "prod"
        quiet(bp.cmd_new, self.bp, str(product))
        self.assertEqual(json.loads((product / core.LOCK).read_text())["kind"], "product")
        self.assertEqual((product / "CLAUDE.md").read_text(),
                         "# {{PROJECT_NAME}}\n\n## The MVP\n\n## Current phase\n")

    def test_sync_keeps_a_workspace_a_workspace(self):
        self.project = self.workspace
        self.put("rules/a.md", "rule a v2\n")
        self.assertEqual(self.sync()[0], 0)
        self.assertEqual(self.lock()["kind"], "workspace")
        self.assertIn("## The workstreams", self.read("CLAUDE.md"))
        # A once file the lock lost comes back from sync as the workspace's version.
        lock = self.lock()
        lock["once"].remove("CLAUDE.md")
        (self.project / core.LOCK).write_text(json.dumps(lock))
        (self.project / "CLAUDE.md").unlink()
        self.sync()
        self.assertNotIn("The MVP", self.read("CLAUDE.md"))
        self.assertEqual(self.lock()["kind"], "workspace")

    def test_an_unknown_kind_is_refused(self):
        lock = json.loads((self.workspace / core.LOCK).read_text())
        lock["kind"] = "game"
        (self.workspace / core.LOCK).write_text(json.dumps(lock))
        with self.assertRaises(core.MajlesError):
            bp.cmd_sync(self.bp, self.workspace, False, False, [])
        with self.assertRaises(core.MajlesError):
            bp.cmd_new(self.bp, str(pathlib.Path(self.tmp.name) / "g"), None, None, "game")

    def test_adopt_as_a_workspace(self):
        p = pathlib.Path(self.tmp.name) / "existing"
        (p / "plans").mkdir(parents=True)
        (p / "CLAUDE.md").write_text("# Ours\n")
        quiet(bp.cmd_adopt, self.bp, p, ["core"], True, False, "workspace")
        self.assertEqual(json.loads((p / core.LOCK).read_text())["kind"], "workspace")
        beside = (p / bp.CLAUDE_BESIDE).read_text()
        self.assertIn("## The workstreams", beside)
        self.assertNotIn("<!--", beside)

    def test_the_flag_reaches_new_and_adopt(self):
        args = bp.build_parser().parse_args(["new", "x", "--workspace"])
        self.assertTrue(args.workspace)
        self.assertFalse(bp.build_parser().parse_args(["adopt"]).workspace)
        self.assertTrue(bp.build_parser().parse_args(["adopt", "--workspace"]).workspace)


class Check(Base):
    def setUp(self):
        super().setUp()
        board_works(self)

    def check(self):
        return quiet(bp.cmd_check, self.bp, self.project)[1]

    def test_silent_when_current(self):
        self.assertEqual(self.check(), "")

    def test_notice_when_a_shared_file_changed(self):
        self.put("rules/a.md", "rule a v2\n")
        out = json.loads(self.check())
        self.assertIn("1 shared file changed", out["systemMessage"])
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")

    def test_silent_when_only_unshipped_files_changed(self):
        self.put("NOTES.md", "not in the manifest\n")
        self.assertEqual(self.check(), "")

    def test_silent_outside_a_majles_project(self):
        self.assertEqual(quiet(bp.cmd_check, self.bp, pathlib.Path(self.tmp.name))[1], "")

    def test_never_raises(self):
        (self.project / core.LOCK).write_text("not json")
        self.assertEqual(self.check(), "")

class StandIns(Base):
    """Stand-ins for bd, node and bdui on a PATH that holds only them and git."""

    def setUp(self):
        super().setUp()
        self.bin = pathlib.Path(self.tmp.name) / "bin"
        self.bin.mkdir()
        (self.bin / "git").symlink_to(shutil.which("git"))
        path = mock.patch.dict(os.environ, {"PATH": str(self.bin)})
        path.start()
        self.addCleanup(path.stop)

    def tools(self, bd="1.3.4", node="v22.11.0", bdui=True):
        """Put stand-ins on the PATH; None leaves a tool out."""
        for name in ("bd", "node", "bdui"):
            (self.bin / name).unlink(missing_ok=True)
        stubs = {"bd": bd and f"bd version {bd} (abc1234)", "node": node, "bdui": "ok" if bdui else None}
        for name, says in stubs.items():
            if says:
                (self.bin / name).write_text(f"#!/bin/sh\necho '{says}'\n")
                (self.bin / name).chmod(0o755)

    def board(self, system="Darwin"):
        return quiet(bp.cmd_board, self.bp, self.project, system)

    def notice(self):
        return bp.board_notice(self.project)


class Board(StandIns):
    """`majles board` and the board's session-start notice."""

    def test_everything_present_works_and_is_silent_at_session_start(self):
        self.tools()
        (self.project / ".beads").mkdir()
        code, out = self.board()
        self.assertEqual(code, 0)
        self.assertEqual(out.count("  present  "), 3)
        self.assertNotIn("missing", out)
        self.assertIn("The board works. Start it with: bdui start --port <port>", out)
        self.assertIsNone(self.notice())

    def test_each_missing_part_comes_with_its_install_commands(self):
        self.tools(bd=None, node=None, bdui=False)
        code, out = self.board("Darwin")
        self.assertEqual(code, 1)
        self.assertEqual(out.count("  missing  "), 3)
        for line in ("brew install beads", "npm i -g @beads/bd@1.3.4", "releases/tag/v1.3.4",
                     "brew install node", core.NODE_DOWNLOAD, "npm i -g beads-ui",
                     "npm i -g --prefix ~/.local beads-ui"):
            self.assertIn(line, out)
        self.assertNotIn("sudo npm", out)
        self.assertIn("The board is off until bd is present.", out)
        self.assertIn(f"then run {core.SELF} board again", out)

    def test_linux_gets_its_own_commands_first(self):
        self.tools(bd=None, node=None)
        out = self.board("Linux")[1]
        bd = out.split("missing  bd", 1)[1].split("missing  Node", 1)[0]
        node = out.split("missing  Node", 1)[1]
        self.assertLess(bd.index("npm i -g @beads/bd@1.3.4"), bd.index("brew install beads"))
        self.assertIn("your distribution's package manager", node)
        self.assertIn(core.NODE_DOWNLOAD, node)
        self.assertNotIn("brew install node", node)

    def test_nothing_from_the_network_is_piped_into_a_shell(self):
        # Setup runs these lines through Claude, so none may pipe a download into a shell.
        self.tools(bd=None, node=None, bdui=False)
        for system in ("Darwin", "Linux"):
            out = self.board(system)[1]
            self.assertNotRegex(out, r"\|\s*(ba|z)?sh\b")
            self.assertNotIn("curl", out)

    def test_node_older_than_22_counts_as_missing(self):
        self.tools(node="v20.11.0")
        code, out = self.board()
        self.assertEqual(code, 1)
        self.assertIn("missing  Node 22 or later, which the board view runs on: v20.11.0, too old", out)
        self.assertIn("The queue works, but the board view is off", out)

    def test_the_accidental_bd_release_counts_as_missing(self):
        self.tools(bd="1.2.1")
        code, out = self.board()
        self.assertEqual(code, 1)
        self.assertIn("missing  bd, the queue: 1.2.1, a release published by accident", out)

    def test_turns_the_beads_module_on_once_bd_is_present(self):
        quiet(bp.cmd_disable, self.bp, "beads", self.project)
        self.tools(bdui=False)
        code, out = self.board()
        self.assertEqual(code, 1)  # the view is still missing
        self.assertIn("beads", self.lock()["modules"])
        self.assertEqual(self.read("rules/beads.md"), "beads v1\n")
        self.assertIn("Add `beads.md` to the rules list in CLAUDE.md.", out)

    def test_leaves_the_module_off_without_bd(self):
        quiet(bp.cmd_disable, self.bp, "beads", self.project)
        self.tools(bd=None)
        code, out = self.board()
        self.assertEqual(code, 1)
        self.assertNotIn("beads", self.lock()["modules"])
        self.assertIn("The beads module stays off until bd is installed.", out)

    def test_gives_the_safe_queue_setup_until_the_queue_exists(self):
        self.tools()
        out = self.board()[1]
        for line in bp.QUEUE_SETUP:
            self.assertIn(line, out)
        (self.project / ".beads").mkdir()
        self.assertNotIn("bd init", self.board()[1])

    def test_the_notice_names_what_is_off_and_the_one_command(self):
        quiet(bp.cmd_disable, self.bp, "beads", self.project)
        self.tools()
        self.assertEqual(self.notice(),
                         f"The board is off: the beads module is disabled. Turn it on: {core.SELF} board")
        quiet(bp.cmd_enable, self.bp, "beads", self.project)
        self.tools(bd=None)
        self.assertEqual(self.notice(), f"The board is off: bd is not installed. Turn it on: {core.SELF} board")
        self.tools(bdui=False)
        self.assertEqual(self.notice(),
                         f"The board view is off: beads-ui is not installed. Turn it on: {core.SELF} board")

    def test_the_notice_waits_for_setup(self):
        self.tools(bd=None)
        (self.project / core.SETUP_GUIDE).write_text("setup\n")
        self.assertIsNone(self.notice())

    def test_check_carries_the_notice_and_fails_open(self):
        self.tools(bd=None)
        code, out = quiet(bp.cmd_check, self.bp, self.project)
        self.assertEqual(code, 0)
        self.assertIn("The board is off: bd is not installed.", json.loads(out)["systemMessage"])
        with mock.patch.object(bp, "board_notice", side_effect=RuntimeError("broken")):
            self.assertEqual(quiet(bp.cmd_check, self.bp, self.project), (0, ""))

    def test_board_refuses_a_directory_that_is_not_a_majles_project(self):
        with self.assertRaises(core.MajlesError):
            bp.cmd_board(self.bp, pathlib.Path(self.tmp.name))


class BoardDeclined(StandIns):
    """A recorded no to the board (DECISIONS.md, entry 13): `majles board --off` records it
    with the date, the notice then shows once a week, and `majles board` clears it."""

    DAY = datetime.date(2026, 11, 10)

    def setUp(self):
        super().setUp()
        run("git", "init", "-q", "-b", "main", cwd=self.project)
        quiet(bp.cmd_disable, self.bp, "beads", self.project)
        self.tools(bd=None)

    def off(self, day=None):
        return quiet(bp.cmd_board_off, self.project, day or self.DAY)

    def on(self, day):
        return bp.board_notice(self.project, today=self.DAY + datetime.timedelta(days=day))

    def weekly(self):
        return (f"The board is off on purpose (since {self.DAY.isoformat()}). This shows once a "
                f"week. Turn it on any time: {core.SELF} board")

    def test_off_records_the_choice_and_its_date_in_the_lock(self):
        code, out = self.off()
        self.assertEqual(code, 0)
        self.assertEqual(self.lock()[bp.DECLINED], "2026-11-10")
        self.assertIn(f"Turn it on any time: {core.SELF} board", out)
        self.assertEqual(self.lock()["modules"].count("beads"), 0)  # it removes nothing

    def test_without_a_recorded_no_the_notice_shows_every_session(self):
        for day in range(3):
            self.assertEqual(self.on(day), f"The board is off: the beads module is disabled. "
                                           f"Turn it on: {core.SELF} board")

    def test_with_a_recorded_no_the_notice_shows_once_every_seven_days(self):
        self.off()
        shown = [day for day in range(0, 30) if self.on(day)]
        self.assertEqual(shown, [7, 14, 21, 28])
        self.assertEqual(self.on(35), self.weekly())

    def test_a_missed_week_shows_at_the_next_session_and_restarts_the_count(self):
        self.off()
        self.assertIsNone(self.on(3))
        self.assertEqual(self.on(12), self.weekly())
        self.assertIsNone(self.on(18))
        self.assertIsNotNone(self.on(19))

    def test_the_weekly_count_is_shared_by_worktrees(self):
        self.off()
        (self.project / "f").write_text("x\n")
        run("git", "add", "-A", cwd=self.project)
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x",
            cwd=self.project)
        tree = pathlib.Path(self.tmp.name) / "tree"
        run("git", "worktree", "add", "-q", str(tree), cwd=self.project)
        self.assertEqual(core.git_dir(tree), core.git_dir(self.project).resolve())
        self.assertIsNotNone(self.on(7))
        self.assertIsNone(bp.board_notice(tree, today=self.DAY + datetime.timedelta(days=8)))
        self.assertIsNotNone(bp.board_notice(tree, today=self.DAY + datetime.timedelta(days=14)))

    def test_the_stamp_stays_out_of_the_working_tree(self):
        self.off()
        self.on(7)
        self.assertTrue((self.project / ".git" / bp.NOTICE_SHOWN).is_file())
        status = subprocess.run(["git", "status", "--porcelain"], cwd=self.project,
                                capture_output=True, text=True).stdout
        self.assertNotIn(bp.NOTICE_SHOWN, status)

    def test_outside_git_the_notice_still_keeps_the_week_from_the_no(self):
        shutil.rmtree(self.project / ".git")
        self.off()
        self.assertIsNone(self.on(6))
        self.assertEqual(self.on(7), self.weekly())

    def test_a_board_that_works_says_nothing_even_with_a_recorded_no(self):
        quiet(bp.cmd_enable, self.bp, "beads", self.project)
        self.tools()
        self.off()
        self.assertIsNone(self.on(7))

    def test_a_broken_date_is_loud_not_silent(self):
        lock = self.lock()
        lock[bp.DECLINED] = "last tuesday"
        (self.project / core.LOCK).write_text(json.dumps(lock))
        self.assertIn("beads module is disabled", self.on(1))

    def test_a_broken_stamp_is_ignored(self):
        self.off()
        (self.project / ".git" / bp.NOTICE_SHOWN).write_text("garbage\n")
        self.assertIsNone(self.on(6))
        self.assertEqual(self.on(7), self.weekly())

    def test_board_clears_the_no_and_turns_the_board_on_once_bd_is_present(self):
        self.off()
        self.tools()
        code, out = self.board()
        self.assertIn("Cleared the recorded no", out)
        self.assertNotIn(bp.DECLINED, self.lock())
        self.assertIn("beads", self.lock()["modules"])

    def test_board_keeps_the_no_while_bd_is_missing(self):
        self.off()
        out = self.board()[1]
        self.assertNotIn("Cleared", out)
        self.assertEqual(self.lock()[bp.DECLINED], "2026-11-10")

    def test_after_the_no_is_cleared_a_missing_part_shows_every_session_again(self):
        self.off()
        self.tools(bdui=False)
        self.board()
        self.assertEqual(self.on(1), f"The board view is off: beads-ui is not installed. "
                                     f"Turn it on: {core.SELF} board")

    def test_check_still_starts_the_session_when_the_weekly_check_breaks(self):
        self.off()
        with mock.patch.object(bp, "weekly_due", side_effect=RuntimeError("broken")):
            self.assertEqual(quiet(bp.cmd_check, self.bp, self.project), (0, ""))

    def test_the_command_line_takes_off(self):
        with mock.patch.object(bp, "cmd_board_off", return_value=0) as off:
            quiet(bp.main, ["board", "--off", str(self.project)])
        off.assert_called_once()


REQUEST = """# Research request: the stack

Requested by: architect
Date: 2026-10-22
Depth: Shallow
Blocks: the stack ADR
Feeds: ADR

## The decision I have to make

Which stack.

## Questions

At most 4.

{questions}"""

QUESTION = """### Q{n}. Does option {n} do the one thing?

Changes: the stack ADR; a no rules option {n} out.

"""

ADR = """# 0001. A decision

Status: {status}
Date: {date}

## Context

Hard.

{research}
"""


def request(n=1, swap=()):
    text = REQUEST.format(questions="".join(QUESTION.format(n=i) for i in range(1, n + 1)))
    for old, new in swap:
        assert old in text, old
        text = text.replace(old, new)
    return text


class Lint(Base):
    def task(self, name, **files):
        d = self.project / "docs/research" / name
        d.mkdir(parents=True, exist_ok=True)
        for f, text in files.items():
            (d / f"{f}.md").write_text(text)

    def adr(self, name="0001-a.md", status="accepted", date="2026-10-01", research="Research: docs/research/x/"):
        d = self.project / "docs/adr"
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(ADR.format(status=status, date=date, research=research))

    def lint(self):
        return lint.lint(self.project)

    def test_a_new_project_is_clean(self):
        self.assertEqual(self.lint(), [])
        self.assertEqual(quiet(lint.cmd_lint, self.project)[0], 0)

    def test_a_well_formed_request_passes(self):
        self.task("2026-10-22-architect-stack", request=request(4))
        self.assertEqual(self.lint(), [])

    def test_missing_depth_or_blocks_fails(self):
        self.task("2026-10-22-architect-a", request=request(swap=[("Depth: Shallow\n", "")]))
        self.task("2026-10-22-architect-b", request=request(swap=[("Blocks: the stack ADR\n", "")]))
        out = self.lint()
        self.assertEqual(len(out), 2, out)
        self.assertIn("architect-a/request.md: no `Depth:`", out[0])
        self.assertIn("architect-b/request.md: no `Blocks:`", out[1])
        self.assertEqual(quiet(lint.cmd_lint, self.project)[0], 1)

    def test_more_than_one_depth_in_the_header_fails(self):
        self.task("2026-10-22-architect-a", request=request(swap=[("Depth: Shallow", "Depth: Shallow | Medium | Deep")]))
        out = self.lint()
        self.assertEqual(len(out), 2, out)  # the header, and the request as a whole
        self.assertIn("must name exactly one", out[0])
        self.assertIn("mixed depths (Shallow, Medium, Deep)", out[1])

    def test_a_question_at_another_depth_fails(self):
        mixed = request(2).replace("### Q2. Does option 2 do the one thing?",
                                   "### Q2. Does option 2 do the one thing? — Depth: Deep")
        self.task("2026-10-22-architect-a", request=mixed)
        self.assertEqual(self.lint(), ["docs/research/2026-10-22-architect-a/request.md: "
                                       "mixed depths (Shallow, Deep): split into one request per depth"])

    def test_five_questions_fail(self):
        self.task("2026-10-22-architect-a", request=request(5))
        self.assertEqual(len(self.lint()), 1)
        self.assertIn("5 questions; at most 4", self.lint()[0])

    def test_a_question_without_changes_fails(self):
        self.task("2026-10-22-architect-a", request=request(2).replace("Changes: the stack ADR; a no rules option 2 out.", "Why."))
        out = self.lint()
        self.assertEqual(len(out), 1, out)
        self.assertIn("Q2 has no `Changes:` line", out[0])

    def test_bold_keys_are_accepted(self):
        self.task("2026-10-22-architect-a", request=request(1).replace("Changes:", "**Changes:**").replace("Blocks:", "**Blocks:**"))
        self.assertEqual(self.lint(), [])

    def test_at_most_four_open_requests(self):
        for i in range(4):
            self.task(f"2026-10-22-architect-{i}", request=request())
        self.assertEqual(self.lint(), [])
        self.task("2026-10-22-architect-4", request=request())
        self.assertEqual(self.lint(), ["docs/research/: 5 open requests; at most 4 without the developer's yes"])

    def test_completed_tasks_are_checked_only_for_their_decision(self):
        old = "# Research request: old\n\n## Questions\n\n### Q1. Anything? — Depth: Deep\n"
        self.task("2026-09-01-architect-done", request=old, findings="f", decision="d")
        for i in range(5):  # completed tasks do not count toward the open budget either
            self.task(f"2026-09-0{i + 2}-architect-old", request=old, findings="f", decision="d")
        self.assertEqual(self.lint(), [])
        self.task("2026-09-09-architect-undecided", request=old, findings="f")
        self.assertEqual(self.lint(), ["docs/research/2026-09-09-architect-undecided/: has findings.md but no decision.md"])

    def test_an_adr_needs_status_and_research(self):
        self.adr()
        self.assertEqual(self.lint(), [])
        self.adr(research="")
        self.assertEqual(self.lint(), ["docs/adr/0001-a.md: no `Research:` line"])
        (self.project / "docs/adr/0001-a.md").write_text("# 0001. A\n\nDate: 2026-10-01\n\nResearch: x\n")
        self.assertEqual(self.lint(), ["docs/adr/0001-a.md: no `Status:` line"])

    def test_an_accepted_adr_after_slices_names_its_slice(self):
        self.adr(date="2026-10-22")  # before the rule: not asked
        self.assertEqual(self.lint(), [])
        self.adr(date="2026-11-01", status="proposed")
        self.assertEqual(self.lint(), [])
        self.adr(date="2026-11-01")
        self.assertEqual(self.lint(), ["docs/adr/0001-a.md: accepted with no `Needed by: slice N` line"])
        (self.project / "docs/adr/0001-a.md").write_text(
            ADR.format(status="accepted", date="2026-11-01", research="Research: x").replace(
                "Date: 2026-11-01\n", "Date: 2026-11-01\nNeeded by: slice 1\n"))
        self.assertEqual(self.lint(), [])

    def test_phase_0_brief_left_after_an_accepted_adr_is_flagged(self):
        (self.project / "CLAUDE.md").write_text("# P\n\n## Phase 0 brief\n\n1. Research.\n")
        self.adr(status="proposed")
        self.assertEqual(self.lint(), [])
        self.adr(status="accepted")
        out = self.lint()
        self.assertEqual(len(out), 1)
        self.assertIn("CLAUDE.md: still has the Phase 0 brief", out[0])

    def test_more_than_five_adrs_for_one_slice_are_flagged(self):
        for i in range(1, 7):
            self.adr(name=f"000{i}-a.md")
            p = self.project / f"docs/adr/000{i}-a.md"
            p.write_text(p.read_text().replace("Date: 2026-10-01\n", "Date: 2026-10-01\nNeeded by: slice 2\n"))
        out = self.lint()
        self.assertEqual(len(out), 1, out)
        self.assertIn("6 accepted ADRs needed by slice 2", out[0])
        (self.project / "docs/adr/0006-a.md").unlink()
        self.assertEqual(self.lint(), [])

    def test_oversized_standing_text_is_flagged(self):
        (self.project / "CLAUDE.md").write_text("x" * (lint.MAX_CLAUDE_BYTES + 1))
        rules = self.project / ".claude/rules"
        rules.mkdir(parents=True)
        (rules / "small.md").write_text("ok\n")
        (rules / "big.md").write_text("x" * (lint.MAX_RULE_BYTES + 1))
        out = self.lint()
        self.assertEqual(len(out), 2, out)
        self.assertTrue(out[0].startswith("CLAUDE.md: 16 KB"), out[0])
        self.assertTrue(out[1].startswith(".claude/rules/big.md: 5 KB"), out[1])

    def test_main_guard_off_in_a_clone_is_flagged(self):
        hook = self.project / ".githooks/pre-push"
        hook.parent.mkdir()
        hook.write_text("#!/bin/sh\n")
        self.assertEqual(self.lint(), [])  # not a repository: nothing to check
        run("git", "init", "-q", "-b", "main", cwd=self.project)
        out = self.lint()
        self.assertEqual(len(out), 1, out)
        self.assertIn("pre-push is off in this clone", out[0])
        run("git", "config", "core.hooksPath", ".githooks", cwd=self.project)
        self.assertEqual(self.lint(), [])
        run("git", "config", "core.hooksPath", str(self.project / ".githooks"), cwd=self.project)
        self.assertEqual(self.lint(), [])
        run("git", "config", "core.hooksPath", "/elsewhere/hooks", cwd=self.project)
        self.assertEqual(len(self.lint()), 1)


def entry(n, status="assumed", day="2026-11-01", decided=None, limit="Uploads are at most 5 MB"):
    decided = decided or ("team's call, 2026-11-10: a tuning number" if status == "ours" else None)
    lines = [f"## A-{n}. {limit}", "", f"Status: {status}", f"Assumed by: builder, {day}",
             "Why: the host's free tier.", "Costs the user: no large photos.",
             "Enforced in: `src/upload.py`", "To lift: raise the cap in `src/upload.py`."]
    return "\n".join(lines + ([f"Decided: {decided}"] if decided else [])) + "\n\n"


class Assumptions(Base):
    TODAY = datetime.date(2026, 11, 11)

    def setUp(self):
        super().setUp()
        board_works(self)

    def write(self, rel, text):
        p = self.project / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def register(self, *entries):
        self.write(lint.REGISTER, "# What we assumed for you\n\n```markdown\n## A-1. An example\n```\n\n"
                   + "".join(entries))

    def test_a_new_project_has_nothing_to_trace(self):
        self.assertEqual(lint.trace(self.project), ([], []))
        self.assertIsNone(lint.assumptions_notice(self.project))

    def test_the_register_reads_entries_but_not_the_format_example(self):
        self.register(entry(1), entry(2, "confirmed", decided="d-4"))
        got = [(e["id"], e["status"], e["limit"]) for e in lint.register(self.project)]
        self.assertEqual(got, [("A-1", "assumed", "Uploads are at most 5 MB"),
                               ("A-2", "confirmed", "Uploads are at most 5 MB")])
        self.assertEqual(lint.trace(self.project), ([], []))

    def test_a_malformed_entry_is_a_finding(self):
        self.register(entry(1, status="maybe"), entry(1, day="soon"), entry(3, "lifted"),
                      "## A-4. Bare\n\nStatus: assumed\n")
        found = "\n".join(lint.lint(self.project))
        self.assertIn("A-1: `Status: maybe` must be one of assumed, confirmed, lifted, ours", found)
        self.assertIn("A-1 is used twice", found)
        self.assertIn("A-1: `Assumed by:` needs the date", found)
        self.assertIn("A-3 is lifted with no `Decided: d-N`", found)
        self.assertIn("A-4 has no `Costs the user:` line", found)

    def test_a_limit_with_no_source_warns_and_fails_only_when_strict(self):
        self.write("docs/adr/0001-upload.md", "# Upload\n\nA photo is at most 5 MB.\n")
        found, warnings = lint.trace(self.project)
        self.assertEqual(found, [])
        self.assertEqual(len(warnings), 1)
        self.assertTrue(warnings[0].startswith('docs/adr/0001-upload.md:3: "at most" names no d-N, A-N or'), warnings)
        self.assertLessEqual(set(warnings), set(lint.lint(self.project, strict=True)))
        code, out = quiet(lint.cmd_lint, self.project)
        self.assertIn("warning: docs/adr/0001-upload.md:3", out)
        self.assertEqual(quiet(lint.cmd_lint, self.project, True)[0], 1)

    def test_a_cited_limit_passes(self):
        self.register(entry(1))
        self.write("docs/adr/0001-a.md", "# 0001. A\n\nUploads are at most 5 MB (A-1).\n\n"
                   "- Never store a card number ([d-2](../direction.md#d-2)).\n")
        self.assertEqual(lint.trace(self.project), ([], []))

    def test_each_list_item_and_table_row_needs_its_own_source(self):
        self.write(".claude/rules/constraints.md", "# C\n\n- Never X (d-1).\n- Only Y.\n\n"
                   "| a | b |\n|---|---|\n| never Z | d-3 |\n| only W | |\n")
        warnings = lint.trace(self.project)[1]
        self.assertEqual([w.split(":")[1] for w in warnings], ["4", "9"])

    def test_the_teams_call_is_a_source_and_a_spec_needs_none(self):
        # DECISIONS.md entry 59: a spec is full of small rules that are the team's to set.
        self.write("docs/specs/game.md", "# Game\n\nA mine has room for at most five workers.\n")
        self.write(".claude/rules/art.md", "# Art\n\n- Never more than two fonts (team's call: they load slowly).\n")
        self.assertEqual(lint.trace(self.project), ([], []))

    def test_code_headings_and_why_paragraphs_are_not_limits(self):
        self.write(".claude/rules/a.md", "# Never mind\n\n```\nnever = 1\n```\n\n"
                   "**Why:** an earlier project never had one.\n")
        self.assertEqual(lint.trace(self.project), ([], []))

    def test_majles_shared_rules_are_not_traced_but_a_detached_one_is(self):
        self.write(".claude/rules/shared.md", "# S\n\nAgents never push to main.\n")
        lock = self.lock()
        lock["files"][".claude/rules/shared.md"] = "x"
        (self.project / core.LOCK).write_text(json.dumps(lock))
        self.assertEqual(lint.trace(self.project), ([], []))
        del lock["files"][".claude/rules/shared.md"]
        (self.project / core.LOCK).write_text(json.dumps(lock))
        self.assertEqual(len(lint.trace(self.project)[1]), 1)

    def test_an_id_missing_or_lifted_fails_even_during_setup(self):
        self.write("SETUP.md", "setup\n")
        self.register(entry(1, "lifted", decided="d-5"))
        self.write("docs/specs/a.md", "# A\n\nOnly cards (A-1). At most two (A-7). Never cash.\n")
        found, warnings = lint.trace(self.project)
        self.assertEqual(found, ["docs/specs/a.md:3: cites A-1, which was lifted; remove the limit here",
                                 "docs/specs/a.md:3: cites A-7, which is not in docs/assumptions.md"])
        self.assertEqual(warnings, [], "limits are not traced while setup runs")

    def test_a_lifted_limit_in_an_adr_needs_a_note_not_an_edit(self):
        self.register(entry(1, "lifted", decided="d-5"), entry(2, "lifted", decided="d-6"))
        adr = "# 1. Host\n\nOne page (A-1). No email (A-2).\n"
        self.write("docs/adr/0001-host.md", adr)
        found = lint.trace(self.project)[0]
        self.assertEqual([f.split(";")[0] for f in found],
                         ["docs/adr/0001-host.md:3: cites A-1, which was lifted",
                          "docs/adr/0001-host.md:3: cites A-2, which was lifted"])
        self.assertIn("add a `## Lifted` note", found[0])
        self.write("docs/adr/0001-host.md", adr + "\n## Lifted (2 March)\n\n- More pages (d-5).\n")
        found = lint.trace(self.project)[0]
        self.assertEqual(len(found), 1, "a note for one limit does not cover the other")
        self.assertIn("A-2", found[0])
        self.write("docs/adr/0001-host.md", adr + "\n## Lifted (2 March)\n\n- A-1 and A-2 (d-5, d-6).\n"
                   "\n## Consequences\n\nNone.\n")
        self.assertEqual(lint.trace(self.project)[0], [])

    def test_markers_in_code_carry_an_id(self):
        run("git", "init", "-q", cwd=self.project)
        self.register(entry(1))
        self.write("src/upload.py", "# ASSUMPTION(A-1: free tier)\n# ASSUMPTION(no id)\n"
                   "# ASSUMPTION(A-9: gone)\n")
        self.write("docs/notes.md", "ASSUMPTION(prose, not code)\n")
        found, warnings = lint.trace(self.project)
        self.assertEqual(found, ["src/upload.py:3: cites A-9, which is not in docs/assumptions.md"])
        self.assertEqual(warnings, ["src/upload.py:2: ASSUMPTION( with no id: write ASSUMPTION(A-N: why)"])

    def test_the_notice_names_the_open_ones_with_their_age(self):
        self.register(entry(1, day="2026-11-01"), entry(2, "confirmed", decided="d-1"),
                      *[entry(n, day="2026-11-10") for n in range(3, 9)])
        msg = lint.assumptions_notice(self.project, self.TODAY)
        lines = msg.splitlines()
        self.assertTrue(lines[0].startswith("7 assumptions the developer has not confirmed or lifted"))
        self.assertEqual(lines[1], "  A-1, 10 days: Uploads are at most 5 MB")
        self.assertEqual(lines[2], "  A-3, 1 day: Uploads are at most 5 MB")
        self.assertEqual(lines[-2:], ["  and 2 more", "List them: majles assumptions"])

    def test_check_carries_the_notice(self):
        self.register(entry(1))
        msg = json.loads(quiet(bp.cmd_check, self.bp, self.project)[1])["systemMessage"]
        self.assertIn("A-1, ", msg)

    def test_the_lint_notice_counts_limits_with_no_source(self):
        self.write(".claude/rules/a.md", "# A\n\nNever cash.\n\nOnly cards.\n")
        self.assertEqual(lint.lint_notice(self.project), "Lint: 2 limits with no source. Run: majles lint")

    def test_the_command_lists_them_by_status(self):
        self.register(entry(1), entry(2, "confirmed", decided="d-4"), entry(3, "lifted", decided="d-6"),
                      entry(4, "maybe"), entry(5, "ours"))
        code, out = quiet(lint.cmd_assumptions, self.project, self.TODAY)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "Assumed, waiting for the developer (1)", "  A-1  10 days  Uploads are at most 5 MB",
            "Confirmed by the developer (1)", "  A-2  d-4  Uploads are at most 5 MB",
            "Lifted (1)", "  A-3  d-6  Uploads are at most 5 MB",
            "The team's call (1): list them with majles assumptions --all",
            "No valid status (see majles lint) (1)", "  A-4  not decided  Uploads are at most 5 MB",
            "Next free number: A-6"])

    def test_more_than_ten_waiting_is_a_warning_and_the_notice_says_to_sort_them(self):
        self.register(*[entry(n) for n in range(1, 11)])
        self.assertEqual(lint.lint_waiting(self.project), [])
        self.assertNotIn("--ours", lint.assumptions_notice(self.project, self.TODAY))
        self.register(*[entry(n) for n in range(1, 12)])
        self.assertIn("11 wait for the developer, at most 10", lint.lint_waiting(self.project)[0])
        self.assertIn("majles assumptions --ours", lint.assumptions_notice(self.project, self.TODAY))
        self.assertEqual(lint.lint(self.project), [], "a warning, until --strict")
        self.assertIn("11 wait", "\n".join(lint.lint(self.project, strict=True)))
        self.assertIn("warning: docs/assumptions.md: 11 wait", quiet(lint.cmd_lint, self.project)[1])

    def read(self, rel):
        return (self.project / rel).read_text(encoding="utf-8")

    def ours(self, *args):
        with mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()) as err:
            return bp.main(["assumptions", str(self.project), "--ours", *args]), err.getvalue()

    def test_ours_closes_the_ones_named_with_the_reason_and_nothing_else(self):
        self.register(entry(1), entry(2).replace("Status: assumed", "**Status:** Assumed"),
                      entry(3, "confirmed", decided="d-4"))
        before = self.read(lint.REGISTER)
        self.assertEqual(self.ours("a-2", "--why", "a tuning  number")[0], 0)
        today = datetime.date.today().isoformat()
        self.assertEqual(self.read(lint.REGISTER), before.replace(
            "**Status:** Assumed", f"Status: ours\nDecided: team's call, {today}: a tuning number"))
        self.assertEqual(lint.lint(self.project), [])
        listed = self.capture(bp.main, ["assumptions", str(self.project), "--all"])
        self.assertIn(f"  A-2  team's call, {today}: a tuning number  Uploads", listed)

    def capture(self, fn, *args):
        with mock.patch("sys.stdout", io.StringIO()) as out:
            fn(*args)
        return out.getvalue()

    def test_ours_refuses_what_it_cannot_close_and_changes_nothing(self):
        good = "".join([entry(1), entry(2, "confirmed", decided="d-4"), entry(3), entry(3, limit="Another")])
        why = ("--why", "tuning")
        for text, args, said in ((good, ("A-1", "A-2", *why), "not waiting"), (good, ("A-1", "A-9", *why), "A-9"),
                                 (good, ("A-3", *why), "more than one entry"), (good, ("A-1",), "say why"),
                                 (good, ("A-1", *why, "--tried", "slice-1"), "say why"),
                                 (good, ("A-1", "--tried", "slice-1"), "say why"),
                                 (good, ("A-1", "--tried", "slice-1", "--said", "d-1"), "does not name A-1"),
                                 (entry(1, decided="d-9"), ("A-1", *why), "already decided"),
                                 (good, ("A-1", "--tried", "slice-1", "--said", ".*"), "such as d-12"),
                                 (good + "```\nopen\n", ("A-1", *why), "never closed")):
            self.write(lint.REGISTER, text)
            code, err = self.ours(*args)
            self.assertNotEqual(code, 0, args)
            self.assertIn(said, err)
            self.assertEqual(self.read(lint.REGISTER), text, args)

    def test_ours_replaces_a_decided_line_left_unfilled(self):
        for unfilled in ("Decided:", "Decided: d-N, once the developer confirms or lifts it"):
            self.register(entry(1).rstrip() + f"\n{unfilled}\n\n", entry(2))
            self.assertEqual(self.ours("A-1", "--why", "tuning")[0], 0)
            self.assertNotIn(unfilled + "\n", self.read(lint.REGISTER))
            self.assertEqual(lint.lint(self.project), [])

    def test_one_let_stand_in_a_try_is_named_in_that_try_file(self):
        page, args = "docs/status/tries/slice-2.md", ("A-1", "--tried", "slice-2", "--said", "d-7")
        self.register(entry(1))
        for text, direction, lacks in (
                ("## Would trip over\n- photos (A-1)\n", "## d-7. Tried it\n", "does not name A-1"),
                ("## We assumed\n- No large photos (A-12)\n", "## d-7. Tried it\n", "does not name A-1"),
                ("## We assumed\n- No large photos (A-1)\n", "```\n## d-7. Example\n```\n## d-70. Other\n", "has no d-7")):
            self.write(page, text)
            self.write("docs/direction.md", direction)
            code, err = self.ours(*args)
            self.assertNotEqual(code, 0)
            self.assertIn(lacks, err)
        self.write("docs/direction.md", "## d-7. Tried it\n")
        self.assertEqual(self.ours(*args)[0], 0)
        self.assertEqual(lint.trace(self.project)[0], [])
        self.write(page, "## We assumed\n- nothing\n")
        self.assertIn("does not name A-1", lint.trace(self.project)[0][0])
        self.register(entry(1, "ours", decided="d-3"))
        self.assertIn("A-1 is ours with no `Decided: team's call", lint.trace(self.project)[0][0])

    def test_a_section_inside_an_entry_moves_with_it_and_line_endings_stay(self):
        long = entry(2, "confirmed", decided="d-4") + "### What they said\n\n##\n\n```\n## not a heading\n```\n\n"
        text = ("# R\n\n" + entry(1) + long + entry(3)).replace("\n", "\r\n")
        (self.project / "docs").mkdir(exist_ok=True)
        (self.project / lint.REGISTER).write_bytes(text.encode())
        quiet(self.tidy)
        left = (self.project / lint.REGISTER).read_bytes().decode()
        self.assertNotIn("What they said", left)
        self.assertEqual(left, text.replace(long.replace("\n", "\r\n"), "").rstrip() + "\n")
        self.assertIn(long.strip().replace("\n", "\r\n"), (self.project / lint.SETTLED).read_bytes().decode())

    def test_tidy_refuses_a_fence_left_open(self):
        text = entry(1, "ours") + "```\nopen\n\n" + entry(2)
        self.write(lint.REGISTER, text)
        with mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertNotEqual(self.tidy(), 0)
        self.assertIn("never closed", err.getvalue())
        self.assertEqual(self.read(lint.REGISTER), text)
        self.assertFalse((self.project / lint.SETTLED).exists())
        for register, settled in ((entry(1, "ours") + "```\n" + entry(2) + entry(3) + "```\n", None),
                                  (entry(1, "ours"), lint.SETTLED_HEAD + "```\n")):
            self.write(lint.REGISTER, register)
            if settled:
                self.write(lint.SETTLED, settled)
            with mock.patch("sys.stderr", io.StringIO()):
                self.assertNotEqual(self.tidy(), 0)
            self.assertEqual(self.read(lint.REGISTER), register)

    def tidy(self):
        return bp.main(["assumptions", str(self.project), "--tidy"])

    def test_tidy_moves_settled_entries_word_for_word_and_their_ids_still_resolve(self):
        kept, moved = [entry(1), entry(4)], [entry(2, "confirmed", decided="d-4"), entry(3, "ours")]
        self.register(kept[0], *moved, kept[1])
        self.write("docs/specs/a.md", "# A\n\nTwo doctors (A-2), three rooms (A-3).\n")
        quiet(self.tidy)
        left, settled = self.read(lint.REGISTER), self.read(lint.SETTLED)
        self.assertIn("## A-1. An example", left, "the format example stays")
        for e in kept:
            self.assertIn(e.strip(), left)
            self.assertNotIn(e.strip(), settled)
        self.assertTrue(settled.endswith("".join(moved).rstrip("\n") + "\n"))
        self.assertEqual([e["id"] for e in lint.register(self.project)], ["A-1", "A-4", "A-2", "A-3"])
        self.assertEqual(lint.trace(self.project)[0], [])
        self.assertIn("Next free number: A-5", quiet(lint.cmd_assumptions, self.project, self.TODAY)[1])

    def test_tidy_twice_adds_to_the_settled_file(self):
        self.register(entry(1, "ours"))
        quiet(self.tidy)
        self.write(lint.REGISTER, self.read(lint.REGISTER) + "\n" + entry(2, "ours"))
        quiet(self.tidy)
        self.assertEqual([e["id"] for e in lint.register(self.project)], ["A-1", "A-2"])
        before = self.read(lint.SETTLED)
        self.assertIn("Nothing settled", quiet(self.tidy)[1])
        self.assertEqual(self.read(lint.SETTLED), before)

    def test_the_command_with_no_register(self):
        self.assertIn("nothing assumed yet", quiet(lint.cmd_assumptions, self.project)[1])

    def test_main_routes_lint_strict_and_assumptions(self):
        self.write(".claude/rules/a.md", "# A\n\nNever cash.\n")
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(bp.main(["lint", str(self.project)]), 0)
            self.assertEqual(bp.main(["lint", "--strict", str(self.project)]), 1)
            self.assertEqual(bp.main(["assumptions", str(self.project)]), 0)


BLOCK = "> **TLDR.** What.\n> **Your call:** nothing.\n> **Next:** the builder.\n"


class Writing(Base):
    # .claude/rules/writing.md and DECISIONS.md entry 32: the TLDR block, word budgets.
    def setUp(self):
        super().setUp()
        self.write(lint.WRITING_RULE, "# Writing\n")

    def write(self, rel, text):
        p = self.project / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def doc(self, rel, words=10, block=True):
        self.write(rel, "# Title\n\n" + (BLOCK if block else "") + "\n" + "word " * words + "\n")

    def git(self, *args):
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", *args, cwd=self.project)

    def test_off_until_the_project_has_the_rule(self):
        (self.project / lint.WRITING_RULE).unlink()
        self.doc("docs/adr/0001-a.md", words=999, block=False)
        self.assertEqual(lint.lint_writing(self.project), ([], []))

    def test_a_missing_block_warns_and_fails_only_under_strict(self):
        self.doc("docs/specs/sign-up.md", block=False)
        warnings, info = lint.lint_writing(self.project)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("docs/specs/sign-up.md: no TLDR block in its first 15 lines", warnings[0])
        self.assertEqual(info, [])
        code, out = quiet(lint.cmd_lint, self.project)
        self.assertEqual(code, 0)
        self.assertIn("warning: docs/specs/sign-up.md: no TLDR block", out)
        self.assertEqual(quiet(lint.cmd_lint, self.project, True)[0], 1)
        self.assertIn(warnings[0], lint.lint(self.project, strict=True))

    def test_a_block_past_line_15_is_missing(self):
        self.write("docs/reviews/0001-a.md", "# A\n" + "\n" * 15 + BLOCK)
        self.assertIn("no TLDR block", lint.lint_writing(self.project)[0][0])

    def test_over_budget_counts_words_after_the_block_and_outside_code(self):
        self.doc("docs/adr/0001-a.md", words=350)
        self.write("docs/adr/0002-b.md", "# B\n\n" + BLOCK + "\n```\n" + "code " * 500 + "\n```\n")
        self.doc("docs/engineering/0001-c.md", words=601)
        warnings = lint.lint_writing(self.project)[0]
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("docs/engineering/0001-c.md: 601 words after the TLDR block, over the 600 "
                      "for an engineering spec", warnings[0])

    def test_research_budgets_follow_the_file_and_the_depth(self):
        task = "docs/research/2026-12-01-architect-a/"
        self.write(task + "request.md", "# R\n\nDepth: Medium\nBlocks: x\n\n" + BLOCK + "word " * 240)
        self.doc(task + "findings.md", words=800)
        self.doc(task + "decision.md", words=201)
        warnings = lint.lint_writing(self.project)[0]
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("decision.md: 201 words", warnings[0])
        self.write(task + "request.md", "# R\n\nDepth: Shallow\n\n" + BLOCK)
        self.assertIn("over the 500 for Shallow findings", lint.lint_writing(self.project)[0][0])

    def test_readmes_the_backlog_and_the_threat_model_are_skipped(self):
        for rel in ("docs/adr/README.md", "docs/research/README.md", "docs/research/backlog.md",
                    "docs/security/threat-model.md", "docs/reviews/README.md"):
            self.doc(rel, words=2000, block=False)
        self.assertEqual(lint.lint_writing(self.project), ([], []))

    def test_a_document_older_than_the_rule_is_info_only(self):
        self.git("init", "-q", "-b", "main")
        self.doc("docs/adr/0001-old.md", block=False)
        self.git("add", "docs")
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "old"],
                       cwd=self.project, check=True, capture_output=True,
                       env={**os.environ, "GIT_COMMITTER_DATE": "2026-01-01T00:00:00"})
        self.git("add", lint.WRITING_RULE)
        self.git("commit", "-q", "-m", "sync")
        self.doc("docs/adr/0002-new.md", block=False)
        warnings, info = lint.lint_writing(self.project)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("0002-new.md", warnings[0])
        self.assertEqual(info, [f"1 document written before {lint.WRITING_RULE} reached this project "
                                "miss its TLDR block or word budget; they are not held to it"])
        self.assertIn("info: 1 document", quiet(lint.cmd_lint, self.project)[1])
        self.assertEqual(quiet(lint.cmd_lint, self.project, True)[0], 1)  # the new one

    def test_before_the_rule_is_committed_every_committed_document_is_old(self):
        self.git("init", "-q", "-b", "main")
        self.doc("docs/specs/a.md", block=False)
        self.git("add", "docs")
        self.git("commit", "-q", "-m", "old")
        self.assertEqual(len(lint.lint_writing(self.project)[1]), 1)
        self.assertEqual(quiet(lint.cmd_lint, self.project, True)[0], 0)

    def test_the_session_notice_counts_them(self):
        self.doc("docs/specs/a.md", block=False)
        self.assertEqual(lint.lint_notice(self.project), "Lint: 1 document off writing.md. Run: majles lint")


class Help(unittest.TestCase):
    def test_every_command_and_flag_has_one_line_of_help(self):
        # Issue #15: `majles --help` listed the commands with no description.
        parser = bp.build_parser()
        sub = next(a for a in parser._actions if isinstance(a, bp.argparse._SubParsersAction))
        described = {a.dest for a in sub._choices_actions if a.help}
        self.assertEqual(described, set(sub.choices))
        for name, p in sub.choices.items():
            for action in p._actions:
                if action.help == bp.argparse.SUPPRESS or isinstance(action, bp.argparse._HelpAction):
                    continue
                with self.subTest(command=name, option=action.dest):
                    self.assertTrue(action.help, f"majles {name}: {action.dest} has no help")
                    self.assertNotIn("\n", action.help)


class SessionHook(unittest.TestCase):
    """The SessionStart hook command, run in a shell the way Claude Code runs it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.bin, self.lib, self.cwd = root / "bin", root / "lib", root / "cwd"
        for d in (self.bin, self.lib / "majles", self.cwd):
            d.mkdir(parents=True)
        (self.bin / "python3").symlink_to(sys.executable)
        # A stand-in majles that only says how it was called.
        (self.lib / "majles/__init__.py").write_text("")
        (self.lib / "majles/__main__.py").write_text("import sys; print('module', *sys.argv[1:])\n")

    def hook(self, **env):
        env = {"PATH": f"{self.bin}{os.pathsep}/bin", "CLAUDE_PROJECT_DIR": "/the/project", **env}
        r = subprocess.run(["/bin/sh", "-c", core.HOOK_COMMAND], cwd=self.cwd, env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, "the hook must never fail a session")
        return r.stdout.strip()

    def test_the_template_settings_carry_this_hook(self):
        settings = json.loads((core.BP_ROOT / core.SETTINGS).read_text())
        self.assertEqual(settings["hooks"]["SessionStart"][0]["hooks"][0]["command"], core.HOOK_COMMAND)

    def test_runs_the_majles_command_when_it_is_on_the_path(self):
        (self.bin / "majles").write_text("#!/bin/sh\necho command \"$@\"\n")
        (self.bin / "majles").chmod(0o755)
        self.assertEqual(self.hook(PYTHONPATH=str(self.lib)), "command check /the/project")

    def test_runs_the_module_when_majles_is_only_on_pythonpath(self):
        # Issue #9: from a clone on PYTHONPATH, the hook said nothing at all.
        self.assertEqual(self.hook(PYTHONPATH=str(self.lib)), "module check /the/project")

    def test_says_why_notices_are_off_when_majles_is_nowhere(self):
        msg = json.loads(self.hook())["systemMessage"]
        self.assertEqual(msg, core.HOOK_NOT_FOUND)
        self.assertIn("update notices are off", msg)


class Hooks(Base):
    def test_a_synced_hook_is_executable(self):
        self.put("majles/manifest.txt", MANIFEST + "\n[core]\nshared .githooks/pre-push\n", commit=False)
        self.put(".githooks/pre-push", "#!/bin/sh\nexit 0\n")
        self.assertEqual(self.sync()[0], 0)
        self.assertTrue(os.access(self.project / ".githooks/pre-push", os.X_OK))


class ResearchFind(unittest.TestCase):
    TODAY = datetime.date(2026, 10, 22)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.put("one/docs/research/2026-10-01-architect-stack/request.md",
                 "# Research request: the stack and hosting\n\nDate: 2026-10-01\n")
        self.put("two/docs/research/2026-05-02-architect-servers/decision.md",
                 "# Decision: where it runs\n\n## What I took from the findings\n\nbilling\n\n"
                 "## The decision\n\nOne container; the stack stays portable across hosting.\n")
        self.put("two/docs/research/2026-10-10-product-onboarding/request.md",
                 "# Research request: first-run flow\n")
        self.put("two/docs/research/README.md", "# Research\n\nstack hosting\n")

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, path, text):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def find(self, *words):
        return quiet(bp.cmd_research_find, list(words), self.root, self.TODAY)

    def test_matches_titles_and_decisions_newest_first_and_marks_stale(self):
        code, out = self.find("Stack", "HOSTING")
        lines = out.splitlines()
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2, out)
        self.assertTrue(lines[0].startswith("2026-10-01  "))
        self.assertTrue(lines[0].endswith("2026-10-01-architect-stack/  the stack and hosting"))
        self.assertTrue(lines[1].startswith("2026-05-02  "))
        self.assertTrue(lines[1].endswith("where it runs  stale"))

    def test_every_word_must_match(self):
        code, out = self.find("stack", "billing")  # billing is outside the decision section
        self.assertEqual(code, 1)
        self.assertIn("No earlier research matches", out)


class CheckLint(Base):
    def setUp(self):
        super().setUp()
        board_works(self)

    def bad_request(self):
        d = self.project / "docs/research/2026-10-22-architect-a"
        d.mkdir(parents=True)
        (d / "request.md").write_text(request(swap=[("Blocks: the stack ADR\n", "")]))

    def test_adds_the_lint_line_when_otherwise_current(self):
        self.bad_request()
        code, out = quiet(bp.cmd_check, self.bp, self.project)
        self.assertEqual(code, 0)
        msg = json.loads(out)["systemMessage"]
        self.assertTrue(msg.startswith("Lint: 1 finding. Run: "), msg)
        self.assertIn(" lint", msg)

    def test_both_notices_one_line_each(self):
        self.bad_request()
        self.put("rules/a.md", "rule a v2\n")
        msg = json.loads(quiet(bp.cmd_check, self.bp, self.project)[1])["systemMessage"]
        self.assertEqual(len(msg.splitlines()), 2)

    def test_a_failing_lint_keeps_the_update_notice_and_exits_0(self):
        self.put("rules/a.md", "rule a v2\n")
        with mock.patch.object(lint, "lint", side_effect=RuntimeError("broken")):
            code, out = quiet(bp.cmd_check, self.bp, self.project)
        self.assertEqual(code, 0)
        self.assertIn("1 shared file changed", json.loads(out)["systemMessage"])
        self.assertNotIn("lint", json.loads(out)["systemMessage"])

    def test_a_failing_lint_alone_is_silent(self):
        with mock.patch.object(lint, "lint", side_effect=RuntimeError("broken")):
            self.assertEqual(quiet(bp.cmd_check, self.bp, self.project), (0, ""))


class Packaged(unittest.TestCase):
    """An installed Majles: the template is a plain directory with no .git, one version only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.project = self.root / "proj"
        self.v1 = self.package("v1", FILES)
        quiet(bp.cmd_new, core.PackageSource(self.v1, "0.1.0"), str(self.project))
        board_works(self)

    def tearDown(self):
        self.tmp.cleanup()

    def package(self, name, files):
        d = self.root / name
        for path, text in files.items():
            (d / path).parent.mkdir(parents=True, exist_ok=True)
            (d / path).write_text(text)
        return d

    def v2(self, **changes):
        files = dict(FILES)
        files.update({k.replace("__", "/").replace("_md", ".md"): v for k, v in changes.items()})
        return core.PackageSource(self.package("v2", files), "0.2.0")

    def lock(self):
        return json.loads((self.project / core.LOCK).read_text())

    def test_new_records_the_version_and_the_digests(self):
        lock = self.lock()
        self.assertEqual(lock["version"], "0.1.0")
        self.assertNotIn("commit", lock)
        self.assertEqual(lock["files"]["rules/a.md"], core.digest(b"rule a v1\n"))
        self.assertEqual(lock["source"], "majles package")

    def test_a_directory_without_git_is_read_as_a_package(self):
        self.assertIsInstance(core.as_source(self.v1), core.PackageSource)
        other = self.root / "other"
        quiet(bp.cmd_new, self.v1, str(other))
        self.assertEqual(json.loads((other / core.LOCK).read_text())["version"], bp.__version__)

    def test_sync_to_a_new_version_shows_exactly_the_changed_files(self):
        src = self.v2(rules__a_md="rule a v2\n")
        code, out = quiet(bp.cmd_sync, src, self.project, False, False, [])
        self.assertEqual(code, 0)
        self.assertIn("@0.1.0 -> majles @0.2.0", out)
        self.assertIn("update  rules/a.md", out)
        self.assertNotIn("rules/b.md", out)
        quiet(bp.cmd_sync, src, self.project, True, False, [])
        self.assertEqual((self.project / "rules/a.md").read_text(), "rule a v2\n")
        self.assertEqual(self.lock()["version"], "0.2.0")

    def test_an_edit_is_found_from_the_digests_without_the_old_files(self):
        (self.project / "rules/a.md").write_text("mine\n")
        code, out = quiet(bp.cmd_sync, self.v2(rules__a_md="rule a v2\n"), self.project, True, False, [])
        self.assertEqual(code, 1)
        self.assertIn("CONFLICT rules/a.md: edited in this project", out)
        self.assertEqual((self.project / "rules/a.md").read_text(), "mine\n")
        self.assertEqual(self.lock()["version"], "0.1.0")

    def test_enable_works_on_the_installed_version_and_asks_for_sync_on_another(self):
        self.assertEqual(quiet(bp.cmd_enable, core.PackageSource(self.v1, "0.1.0"), "i18n", self.project)[0], 0)
        self.assertEqual((self.project / "rules/i18n.md").read_text(), "i18n v1\n")
        with self.assertRaises(core.MajlesError):
            bp.cmd_enable(self.v2(), "content", self.project)
        with self.assertRaises(core.MajlesError):
            bp.cmd_disable(self.v2(), "i18n", self.project)

    def test_check_notices_a_new_version_and_is_silent_when_current(self):
        self.assertEqual(quiet(bp.cmd_check, core.PackageSource(self.v1, "0.1.0"), self.project), (0, ""))
        code, out = quiet(bp.cmd_check, self.v2(rules__b_md="rule b v2\n"), self.project)
        self.assertEqual(code, 0)
        self.assertIn("1 shared file changed", out)

    def test_a_project_synced_from_a_checkout_moves_to_the_package(self):
        lock = self.lock()
        del lock["version"]
        lock["commit"] = "a" * 40  # synced from a checkout, whose commits the package cannot read
        (self.project / core.LOCK).write_text(json.dumps(lock))
        src = self.v2(rules__a_md="rule a v2\n")
        self.assertIn("update  rules/a.md", quiet(bp.cmd_sync, src, self.project, True, False, [])[1])
        lock = self.lock()
        self.assertEqual(lock["version"], "0.2.0")
        self.assertNotIn("commit", lock)


class Version(unittest.TestCase):
    def test_version_flag_prints_the_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as e:
            bp.main(["--version"])
        self.assertEqual(e.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), f"majles {bp.__version__}")


if __name__ == "__main__":
    unittest.main()
