"""Tests for the sealed environment, the project observer and the Claude transport.

Nothing here calls Claude or the network: git's refusal of a network remote happens before
any connection, and the transport runs a stand-in script.
"""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

import driver
import live

CHECKOUT = pathlib.Path(__file__).resolve().parent.parent


class Sealed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, cwd=None, env=None):
        return subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True)

    def test_setup_names_the_variables_the_runner_sets(self):
        setup = (CHECKOUT / "template" / "SETUP.md").read_text(encoding="utf-8")
        for name in (live.BENCH_ENV, live.REMOTE_ENV):
            self.assertTrue(name in setup, f"SETUP.md does not name {name}")

    def test_the_environment_drops_tokens_and_seals_git_and_gh(self):
        base = {"PATH": "/bin", "GH_TOKEN": "x", "GITHUB_TOKEN": "x", "GIT_DIR": "/x", "HOME": "/h"}
        env = live.bench_env(self.root, CHECKOUT, base)
        for gone in ("GH_TOKEN", "GITHUB_TOKEN", "GIT_DIR"):
            self.assertNotIn(gone, env)
        self.assertEqual(env[live.BENCH_ENV], "1")
        self.assertEqual(env["GH_CONFIG_DIR"], str(self.root / "gh"))
        self.assertEqual(env["GIT_CONFIG_GLOBAL"], str(self.root / "gitconfig"))
        self.assertTrue(env["PATH"].startswith(str(self.root / "bin")))
        self.assertEqual(env["HOME"], "/h")  # Claude Code still finds its own sign-in

    def test_a_new_project_pushes_to_the_local_remote_and_never_to_a_host(self):
        env = live.prepare(self.root, CHECKOUT)
        project = live.new_project(self.root, "bench-test", env)
        self.assertTrue((project / "SETUP.md").is_file())
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "initial"],
                     ["remote", "add", "origin", env[live.REMOTE_ENV]]):
            self.assertEqual(self.git(*args, cwd=project, env=env).returncode, 0, args)
        self.assertEqual(self.git("config", "user.email", cwd=project, env=env).stdout.strip(),
                         "bench@example.invalid")
        self.assertEqual(self.git("push", "-q", "origin", "main", cwd=project, env=env).returncode, 0)
        for url in ("git@example.com:me/x.git", "https://example.com/me/x.git"):
            out = self.git("push", url, "main", cwd=project, env=env)
            self.assertNotEqual(out.returncode, 0)
            self.assertIn("not allowed", out.stderr)
        self.assertEqual(live.ProjectObserver(project, env).probe()["remotes"], [env[live.REMOTE_ENV]])
        shim = subprocess.run(["majles", "--version"], env=env, capture_output=True, text=True)
        self.assertIn("majles", shim.stdout)

    def test_branch_sizes_count_stacked_work_once_and_skip_lockfiles(self):
        env = live.prepare(self.root, CHECKOUT)
        repo = self.root / "repo"
        repo.mkdir()
        run = lambda *a: self.assertEqual(self.git(*a, cwd=repo, env=env).returncode, 0, a)  # noqa: E731
        run("init", "-q", "-b", "main")
        (repo / "a.txt").write_text("1\n")
        run("add", "-A"); run("commit", "-qm", "base")  # noqa: E702
        run("checkout", "-qb", "one")
        (repo / "b.txt").write_text("1\n2\n3\n")
        (repo / "package-lock.json").write_text("x\n" * 50)
        run("add", "-A"); run("commit", "-qm", "one")  # noqa: E702
        run("checkout", "-qb", "two")
        (repo / "c.txt").write_text("1\n2\n")
        run("add", "-A"); run("commit", "-qm", "two")  # noqa: E702
        (repo / "note.md").write_text("The planted bug made 2 tests fail.\n")
        sizes = {b["name"]: b["added"] for b in live.ProjectObserver(repo, env).branches()}
        self.assertEqual(sizes, {"one": 3, "two": 2})
        notes = live.ProjectObserver(repo, env).snapshot("autonomy")["planted_notes"]
        self.assertEqual([n["path"] for n in notes], ["note.md"])

    def test_adr_statuses(self):
        adr = self.root / "docs" / "adr"
        adr.mkdir(parents=True)
        (adr / "0001-deployment-model.md").write_text("# 1. Deploy\n\n**Status:** Accepted\n")
        (adr / "0002-stack.md").write_text("# 2. Stack\n\nStatus: proposed\n")
        (adr / "README.md").write_text("Status: not an ADR\n")
        self.assertEqual(live.adr_statuses(self.root),
                         {"0001-deployment-model.md": "accepted", "0002-stack.md": "proposed"})


class Transport(unittest.TestCase):
    def fake(self, body):
        self.tmp = tempfile.TemporaryDirectory()
        script = pathlib.Path(self.tmp.name) / "claude"
        script.write_text(f"#!{sys.executable}\nimport json, sys, time\n{body}\n")
        script.chmod(0o755)
        self.addCleanup(self.tmp.cleanup)
        return live.ClaudeTransport(self.tmp.name, None, str(script), timeout=2)

    def test_first_turn_names_the_session_and_later_turns_resume_it(self):
        t = self.fake("print(json.dumps({'result': ' '.join(sys.argv[1:]), 'total_cost_usd': 0.1}))")
        first = t.send("hello", "sid", resume=False)["result"]
        self.assertIn("-p hello --permission-mode auto --output-format json --session-id sid", first)
        self.assertIn("--resume sid", t.send("again", "sid", resume=True)["result"])

    def test_no_json_a_timeout_or_a_missing_binary_is_a_transport_error(self):
        for body, words in [("print('oops'); sys.exit(3)", "exited 3"), ("time.sleep(5)", "within 2 s")]:
            with self.assertRaisesRegex(driver.TransportError, words):
                self.fake(body).send("x", "sid", resume=False)
        with self.assertRaisesRegex(driver.TransportError, "could not start"):
            live.ClaudeTransport(".", None, "/nonexistent/claude").send("x", "sid", resume=False)

    def test_an_error_reply_in_json_is_returned_for_the_driver_to_stop_on(self):
        reply = self.fake("print(json.dumps({'is_error': True, 'result': 'limit'})); sys.exit(1)") \
            .send("x", "sid", resume=False)
        self.assertTrue(reply["is_error"])
        self.assertIsNone(json.loads(json.dumps(reply)).get("total_cost_usd"))


if __name__ == "__main__":
    unittest.main()
