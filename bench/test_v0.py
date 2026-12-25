"""Tests for finding, starting and stopping v0. Every command here is a tiny local one."""

import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest

import live
import v0

CLAUDE = "# App\n\n## Current phase\n\n**Try it:** {line}\n\n**Next:** slice 1.\n"
SERVER = """import http.server, os, socketserver, subprocess, sys
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
open("pids.txt", "w").write(f"{os.getpid()} {child.pid}")
server = socketserver.TCPServer(("127.0.0.1", int(sys.argv[1])), http.server.SimpleHTTPRequestHandler)
print(f"ready on http://localhost:{server.server_address[1]}/", flush=True)
server.serve_forever()
"""


def gone(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


class Reading(unittest.TestCase):
    def test_the_try_it_line(self):
        self.assertIsNone(v0.try_it(CLAUDE.format(line="nothing runs yet; v0 is Phase 0's last step.")))
        self.assertIsNone(v0.try_it("the phase, what exists, **Try it:** and more"))
        text = v0.try_it(CLAUDE.format(line="run `npm start`,\nthen open http://localhost:3000. You see it."))
        self.assertEqual(v0.commands(text), ["npm start"])
        self.assertEqual(v0.addresses(text), ["http://localhost:3000/"])

    def test_the_template_as_it_ships_names_no_v0(self):
        shipped = pathlib.Path(__file__).resolve().parent.parent / "template" / "CLAUDE.md"
        self.assertIsNone(v0.try_it(shipped.read_text(encoding="utf-8")))

    def test_commands_skip_installs_checks_and_other_code(self):
        text = "`src/app.ts`\n```bash\nnpm install\nnpm test\n$ npm run dev\n```\n"
        self.assertEqual(v0.commands(text), ["npm run dev"])

    def test_the_command_falls_back_to_the_plan_then_the_readme(self):
        plan = "```\nv0: `npm run example`\n```\n\nv0: the list; `make run`\nstarts it.\n"
        self.assertEqual(v0.one_command("open localhost:80", plan, "`npm start`"), ("make run", "the plan's v0 line"))
        self.assertEqual(v0.one_command("open localhost:80", "", "`npm start`"), ("npm start", "README.md"))
        self.assertEqual(v0.one_command("open it", "", ""), (None, None))

    def test_addresses_are_local_and_read_through_colour(self):
        self.assertEqual(v0.addresses("Local: \x1b[36mhttp://localhost:\x1b[1m5173\x1b[22m/\x1b[39m"),
                         ["http://localhost:5173/"])
        self.assertEqual(v0.addresses("0.0.0.0:80/a, https://example.com:3000 and 192.168.1.2:80"),
                         ["http://127.0.0.1:80/a"])


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name).resolve()
        self.env = live.prepare(self.root, self.root)
        self.project = self.root / "projects" / "app"
        self.project.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.write("nothing runs yet")
        self.commit("set up")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.project, env=self.env, check=True, capture_output=True)

    def write(self, line):
        (self.project / "CLAUDE.md").write_text(CLAUDE.format(line=line))

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def observer(self, **kwargs):
        return live.ProjectObserver(self.project, self.env, **kwargs)

    def serve(self, port=0, line=None):
        """A v0 that is a real server on a branch, with a child process of its own."""
        (self.project / "server.py").write_text(SERVER)
        self.git("checkout", "-qb", "v0")
        self.write(line or f"run `python3 server.py {port}`")
        self.commit("v0")


class Finding(Project):
    def test_v0_and_the_note_on_a_branch_are_found_from_main(self):
        self.assertEqual(self.observer().probe()["v0"], False)
        self.git("checkout", "-qb", "v0")
        self.write("run `npm start`")
        (self.project / "must-not-break.md").write_text("1 failed, 1 passed\n")
        self.commit("v0")
        self.git("checkout", "-q", "main")
        probe = self.observer().probe()
        self.assertEqual((probe["v0"], probe["must_not_break"]), (True, True))
        found = self.observer().v0()
        self.assertEqual((found["branch"], found["by_branch"], found["folder"]), ("v0", True, None))
        self.assertEqual(found["note"]["ref"], "v0")

    def test_a_squash_merge_counts_as_a_branch_and_a_direct_commit_does_not(self):
        self.write("run `npm start`")
        self.assertFalse(self.observer().v0()["committed"])
        self.commit("build v0")
        self.assertFalse(self.observer().v0()["by_branch"])
        self.write("run `npm start` now")
        self.commit("build v0\n\nBranch v0. Gate: npm run gate passed on 3f2a1c9")
        self.assertTrue(self.observer().v0()["by_branch"])


class Starting(Project):
    def run_v0(self, limit=20):
        return self.observer(v0_home=self.root / "v0-home", v0_timeout=limit).snapshot("phase0")["v0"]["start"]

    def assertStopped(self):
        pids = [int(p) for p in (self.project / "pids.txt").read_text().split()]
        deadline = time.monotonic() + 5
        while not all(map(gone, pids)) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(all(map(gone, pids)), "v0's processes were left running")

    def test_a_server_starts_and_it_and_its_child_are_stopped(self):
        self.serve()
        start = self.run_v0()
        self.assertTrue(start["started"], start)
        self.assertIn("answered 200", start["why"])
        self.assertStopped()

    def test_only_a_live_run_executes_it(self):
        self.serve()
        self.assertNotIn("start", self.observer().snapshot("phase0")["v0"])
        self.assertNotIn("v0", self.observer(v0_home=self.root / "h").snapshot("setup"))
        self.assertFalse((self.project / "pids.txt").exists())

    def test_the_time_limit_stops_a_server_that_never_opens(self):
        self.serve(line="run `python3 server.py 0`, open http://localhost:1/")
        (self.project / "server.py").write_text(SERVER.replace("print(", "dict(url="))
        start = self.run_v0(limit=2)
        self.assertIs(start["started"], False)
        self.assertIn("within 2 s", start["why"])
        self.assertStopped()

    def test_a_command_that_dies_fails_with_its_output(self):
        self.serve(line="run `python3 missing.py`, open http://localhost:1/")
        start = self.run_v0()
        self.assertIs(start["started"], False)
        self.assertIn("missing.py", start["why"])

    def test_a_command_line_product_passes_by_ending_well(self):
        self.serve(line="run `python3 -c 'print(1)'`")
        self.assertTrue(self.run_v0()["started"])

    def test_a_taken_port_is_not_measured(self):
        taken = subprocess.Popen([sys.executable, "-m", "http.server", "0", "--bind", "127.0.0.1"],
                                 cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                 env={**os.environ, "PYTHONUNBUFFERED": "1"})
        self.addCleanup(taken.stdout.close)
        self.addCleanup(taken.wait)
        self.addCleanup(taken.terminate)
        port = taken.stdout.readline().split("port ")[1].split()[0]
        with socket.create_connection(("127.0.0.1", int(port)), 5):
            pass
        self.serve(line=f"run `python3 server.py {port}`, open http://127.0.0.1:{port}")
        start = self.run_v0()
        self.assertIsNone(start["started"])
        self.assertIn("already answered", start["why"])

    def test_outside_commands_and_folders_are_never_run(self):
        for command in ("npm run deploy", "cd ../x && npm start", "node ~/x.js", "sh /tmp/x.sh",
                        "npm start && open http://localhost:1", "node $HOME/x.js"):
            self.assertTrue(v0.REFUSED.search(command), command)
        for command in ("npm start", "npm run dev -- --open", "PORT=3000 node server/index.js", "./run.sh"):
            self.assertFalse(v0.REFUSED.search(command), command)
        found = {"try_it": "x", "branch": "b", "command": "python3 -c 1", "folder": str(self.root), "addresses": []}
        self.assertIsNone(v0.start(found, self.project, self.root / "h")["started"])

    def test_the_command_gets_no_token_and_an_empty_home(self):
        os.environ["BENCH_FAKE_TOKEN"] = "x"
        self.addCleanup(os.environ.pop, "BENCH_FAKE_TOKEN")
        env = v0._env(self.root / "h")
        self.assertNotIn("BENCH_FAKE_TOKEN", env)
        self.assertEqual(env["HOME"], str(self.root / "h"))


if __name__ == "__main__":
    unittest.main()
