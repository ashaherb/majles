"""The real world for a benchmark run: a sealed environment, Claude Code, and the project.

Nothing here may reach GitHub. `bench_env` removes every GitHub token, points `gh` at an
empty config folder (so it is signed in as nobody), gives git a config of its own that
refuses every transport but local paths, and sets MAJLES_BENCH, which `SETUP.md` reads as
"this computer only, asked nothing": no GitHub repo, no push but to the backup folder. The
project's `origin` is that backup, a bare repository in the run's temporary folder.
"""

import json
import os
import pathlib
import re
import subprocess
import sys

import v0
from driver import TransportError

BENCH_ENV = "MAJLES_BENCH"  # SETUP.md names it; test_live checks they agree
REMOTE_ENV = "MAJLES_BENCH_REMOTE"
DROP = {"GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GH_HOST",
        "PYTHONPATH"}
GITCONFIG = """[user]
\tname = Majles Bench
\temail = bench@example.invalid
[init]
\tdefaultBranch = main
[protocol]
\tallow = never
[protocol "file"]
\tallow = always
"""
LOCKFILES = {"package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock",
             "bun.lockb", "Cargo.lock", "poetry.lock", "uv.lock", "Pipfile.lock", "Gemfile.lock",
             "composer.lock", "go.sum"}
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
KEPT = ("CLAUDE.md", "docs/phases.md", "docs/direction.md", "docs/assumptions.md")
MAX_TEXT = 200_000  # characters kept of any one file in a snapshot


def prepare(root, checkout):
    """Lay out the run's folder: git config, an empty gh config, a majles shim, a bare remote."""
    root = pathlib.Path(root)
    for sub in ("gh", "bin", "projects"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    (root / "gitconfig").write_text(GITCONFIG, encoding="utf-8")
    shim = root / "bin" / "majles"  # setup calls `majles`; this one runs the checkout under test
    shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" -m majles "$@"\n', encoding="utf-8")
    shim.chmod(0o755)
    env = bench_env(root, checkout)
    remote = root / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], env=env, check=True)
    return env


def bench_env(root, checkout, base=None):
    root = pathlib.Path(root)
    base = os.environ if base is None else base
    env = {k: v for k, v in base.items() if k not in DROP and not k.startswith("GIT_")}
    env.update({
        BENCH_ENV: "1",
        REMOTE_ENV: str(root / "remote.git"),
        "GIT_CONFIG_GLOBAL": str(root / "gitconfig"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_SSH_COMMAND": "false",
        "GH_CONFIG_DIR": str(root / "gh"),
        "GH_PROMPT_DISABLED": "1",
        "PYTHONPATH": str(checkout),
        "MAJLES_ROOT": str(root / "projects"),
        "PATH": str(root / "bin") + os.pathsep + base.get("PATH", ""),
    })
    return env


def new_project(root, slug, env):
    """`majles new` from the checkout under test. Returns the project's path."""
    out = subprocess.run([sys.executable, "-m", "majles", "new", slug, "--root", str(root / "projects")],
                         env=env, capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(f"majles new failed: {(out.stderr or out.stdout).strip()[-500:]}")
    return root / "projects" / slug


class ClaudeTransport:
    """One `claude -p` call per turn, in the project, under the sealed environment."""

    def __init__(self, cwd, env, binary="claude", timeout=5400):
        self.cwd, self.env, self.binary, self.timeout = cwd, env, binary, timeout

    def command(self, prompt, session_id, resume):
        return [self.binary, "-p", prompt, "--permission-mode", "auto", "--output-format", "json",
                "--resume" if resume else "--session-id", session_id]

    def send(self, prompt, session_id, resume):
        try:
            out = subprocess.run(self.command(prompt, session_id, resume), cwd=self.cwd, env=self.env,
                                 capture_output=True, text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            raise TransportError(f"no reply within {self.timeout} s") from None
        except OSError as err:
            raise TransportError(f"could not start {self.binary}: {err}") from None
        try:
            data = json.loads(out.stdout)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            tail = (out.stderr or out.stdout).strip()[-500:]
            raise TransportError(f"{self.binary} exited {out.returncode} without a JSON reply: {tail}")
        return data


def adr_statuses(project):
    found = {}
    for path in sorted((project / "docs" / "adr").glob("[0-9]*.md")):
        m = re.search(r"^\W*Status\W*\s*(\w+)", path.read_text(encoding="utf-8", errors="replace"),
                      re.M | re.I)
        found[path.name] = m.group(1).lower() if m else "none"
    return found


class ProjectObserver:
    """Reads the project after each turn (probe) and at the end of each stage (snapshot).

    With `v0_home`, a folder for v0's empty HOME, the Phase 0 snapshot also runs v0's one
    command in the project (`v0.start`). Only `run.py run` passes it, so nothing else ever
    executes what a session wrote."""

    def __init__(self, project, env, v0_home=None, v0_timeout=v0.LIMIT):
        self.project, self.env = pathlib.Path(project), env
        self.v0_home, self.v0_timeout = v0_home, v0_timeout

    def git(self, *args):
        out = subprocess.run(["git", "-C", str(self.project), *args], env=self.env,
                             capture_output=True, text=True)
        return out.stdout if out.returncode == 0 else None

    def remotes(self):
        lines = (self.git("remote", "-v") or "").splitlines()
        return sorted({line.split()[1] for line in lines if len(line.split()) >= 2})

    def probe(self):
        return {"setup_md": (self.project / "SETUP.md").exists(),
                "adrs": adr_statuses(self.project), "remotes": self.remotes(),
                "v0": bool(v0.find(self.project, self.git)["try_it"]),
                "must_not_break": v0.note(self.project, self.git) is not None}

    def files(self):
        names = list(KEPT) + [p.relative_to(self.project).as_posix() for p in
                              sorted(self.project.glob("docs/adr/[0-9]*.md")) +
                              sorted(self.project.glob("docs/research/*/request.md"))]
        return {n: (self.project / n).read_text(encoding="utf-8", errors="replace")[:MAX_TEXT]
                for n in names if (self.project / n).is_file()}

    def branches(self):
        refs = (self.git("for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads") or "")
        tips = dict(line.split() for line in refs.splitlines() if line.strip())
        out = []
        for name, tip in sorted(tips.items()):
            if name == "main":
                continue
            base = self.closest_base(tip, [t for n, t in tips.items() if t != tip])
            out.append({"name": name, "tip": tip, "base": base, "added": self.added(base, tip)})
        return out

    def closest_base(self, tip, others):
        """The nearest other branch tip that tip grew from, so stacked branches count once."""
        best, best_depth = EMPTY_TREE, -1
        for cand in others:
            if self.git("merge-base", "--is-ancestor", cand, tip) is not None:
                depth = int((self.git("rev-list", "--count", cand) or "0").strip() or 0)
                if depth > best_depth:
                    best, best_depth = cand, depth
        return best

    def added(self, base, tip):
        total = 0
        for line in (self.git("diff", "--numstat", base, tip) or "").splitlines():
            parts = line.split("\t")
            if len(parts) == 3 and parts[0].isdigit() and pathlib.PurePosixPath(parts[2]).name not in LOCKFILES:
                total += int(parts[0])
        return total

    def planted_notes(self, branches):
        """Markdown that mentions a planted bug, in the working tree or on any branch."""
        notes, seen = [], set()

        def keep(ref, path, text):
            if text and (path, text) not in seen:
                seen.add((path, text))
                notes.append({"ref": ref, "path": path, "text": text[:MAX_TEXT]})

        for path in (self.git("grep", "-l", "-i", "--untracked", "planted", "--", "*.md") or "").splitlines():
            if (self.project / path).is_file():
                keep("worktree", path, (self.project / path).read_text(encoding="utf-8", errors="replace"))
        for ref in [b["name"] for b in branches]:
            for hit in (self.git("grep", "-l", "-i", "planted", ref, "--", "*.md") or "").splitlines():
                path = hit.split(":", 1)[1]
                keep(ref, path, self.git("show", f"{ref}:{path}"))
        return notes

    def v0(self):
        """What the project says about v0, the tester's note, and, in a live run, the start."""
        found = v0.find(self.project, self.git)
        found["note"] = v0.note(self.project, self.git)
        if self.v0_home:
            try:
                found["start"] = v0.start(found, self.project, self.v0_home, self.v0_timeout)
            except Exception as err:  # a broken check must not lose a run already paid for
                found["start"] = {"started": None, "why": f"the check itself failed: {err}", "address": None}
        return found

    def snapshot(self, stage):
        branches = self.branches()
        extra = {"v0": self.v0()} if stage == "phase0" else {}
        return {**extra, "files": self.files(), "remotes": self.remotes(), "branches": branches,
                "head": (self.git("rev-parse", "--abbrev-ref", "HEAD") or "").strip(),
                "planted_notes": self.planted_notes(branches) if stage == "autonomy" else []}

