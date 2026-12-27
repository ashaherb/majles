"""Checks on the template itself.   python3 -m unittest discover -s majles -p 'test_*.py'

These keep the template honest as it grows: everything shipped is in the
manifest, shared files carry no project facts, and every placeholder is
documented for setup.
"""

import fnmatch
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import cli as bp  # noqa: E402
from majles import core, lint  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUIDE = ROOT / "template" / "SETUP.md"  # the setup procedure, shipped once
PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")
EXAMPLES = {"LIKE_THIS", "PLACEHOLDER"}  # illustrations in the setup text
# The repo's own files, for Majles as a public project. None reaches a project.
# The project's CLAUDE.md and README.md ship from template/.
REPO_LEVEL = {"README.md", "CLAUDE.md", "DECISIONS.md", "LICENSE", "CHANGELOG.md",
              "CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "SECURITY.md", "pyproject.toml",
              "setup.py", ".github/FUNDING.yml", ".github/ISSUE_TEMPLATE/config.yml",
              "plugin/.claude-plugin/plugin.json"}
NOT_SHIPPED = {"MAINTAINING.md"} | REPO_LEVEL  # plus everything under majles/
# bench/: the maintainer's benchmark; plugin/ and .claude-plugin/: the Claude Code plugin and
# its marketplace, installed by `majles work setup`, never copied into a project; then build output
NOT_SHIPPED_DIRS = (".github", "bench", "plugin", ".claude-plugin", "build", "dist", "majles.egg-info")
# Domain words that only a particular product would bring into a shared file. Neutral
# examples, not any real product's; private names are checked by digest below.
PRODUCT_WORDS = re.compile(r"\b(catalog|invoices?|recipes?|playlists?|arabic)\b", re.I)
# Places where a product word is a deliberate example, not a leak.
ALLOWED_WORDS = {"optional/i18n/.claude/rules/i18n.md",
                 "template/SETUP.md"}  # the interview names example domains

ENTRIES = core.parse_manifest((ROOT / core.MANIFEST).read_text(encoding="utf-8"))


def git_listed(root):
    """The files git would commit at root: tracked, plus untracked ones not ignored.

    None when root is not the top of a git checkout (an sdist, or git missing), so the
    caller walks the tree instead. A file a contributor forgot to add is still listed;
    ignored build output (build/, *.egg-info/) is not.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}  # a hook sets GIT_DIR

    def git(*args):
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, env=env)

    try:
        top = git("rev-parse", "--show-toplevel")
        if top.returncode or pathlib.Path(top.stdout.decode().strip()).resolve() != root.resolve():
            return None
        out = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    except OSError:
        return None
    if out.returncode:
        return None
    return [name for name in out.stdout.decode("utf-8", "surrogateescape").split("\0") if name]


def scannable(names, skip_top=()):
    """The relative paths worth scanning: no .git, __pycache__ or .DS_Store, and no
    path under a top-level folder in skip_top."""
    for name in names:
        parts = pathlib.PurePosixPath(name).parts
        if parts and parts[0] not in (".git", *skip_top) and "__pycache__" not in parts \
                and parts[-1] != ".DS_Store":
            yield name


def files_under(root, skip_top=()):
    """The files a scan reads at root: what git would commit, or every file outside git."""
    names = git_listed(root)
    if names is None:
        names = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]
    # ls-files --cached still names a tracked file deleted from the working tree.
    return {n for n in scannable(names, skip_top) if (root / n).is_file()}


def repo_files():
    return files_under(ROOT, skip_top=("majles",))


def text(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


class Manifest(unittest.TestCase):
    def test_every_source_exists(self):
        missing = [src for _, _, src, _ in ENTRIES if not (ROOT / src).is_file()]
        self.assertFalse(missing, f"in the manifest but not on disk: {missing}")

    def test_every_shipped_file_is_in_the_manifest(self):
        listed = {src for _, _, src, _ in ENTRIES}
        unlisted = sorted(f for f in set(repo_files()) - listed - NOT_SHIPPED
                          if f.split("/")[0] not in NOT_SHIPPED_DIRS)
        self.assertFalse(unlisted, f"not in {core.MANIFEST}; add it as shared or once: {unlisted}")

    def test_the_repo_files_never_ship(self):
        # The root CLAUDE.md and README.md describe this repo; a project gets template/'s.
        listed = {src for _, _, src, _ in ENTRIES}
        self.assertFalse(listed & NOT_SHIPPED)
        self.assertFalse([s for s in listed if s.split("/")[0] in NOT_SHIPPED_DIRS])
        for dest in ("CLAUDE.md", "README.md"):
            self.assertIn(("template/" + dest, dest), {(s, d) for _, _, s, d in ENTRIES})

    def test_the_repo_root_is_not_the_template(self):
        # A session opened here reads the root CLAUDE.md; a setup block there would send it
        # off setting up the template as if it were a new project.
        for rel in ("CLAUDE.md", "README.md"):
            real = set(PLACEHOLDER.findall(text(rel))) - EXAMPLES
            self.assertFalse(real, f"{rel} carries a placeholder")
            self.assertNotIn("<!-- SETUP", text(rel), rel)

    def test_no_two_entries_land_on_the_same_path(self):
        dests = [d for _, _, _, d in ENTRIES]
        self.assertEqual(len(dests), len(set(dests)))

    def test_the_role_modules_ship_their_agents(self):
        dests = {(m, d) for m, _, _, d in ENTRIES}
        for module, dest in [("core", ".claude/agents/tester.md"), ("core", ".claude/agents/security.md"),
                             ("core", ".claude/agents/ops.md"), ("core", "docs/security/README.md"),
                             ("core", ".claude/agents/first-user.md"), ("core", ".claude/rules/best-part.md"),
                             ("ui", ".claude/agents/art-director.md"), ("ui", ".claude/rules/quality-bar.md"),
                             ("ui", "art-direction/README.md"), ("ui", "art-direction/bar.md"),
                             ("core", "ops/README.md"), ("core", "docs/research/backlog.md"),
                             ("ai", ".claude/agents/ai.md"), ("ai", ".claude/rules/ai.md"),
                             ("ai", "evals/README.md"), ("legal", ".claude/agents/legal.md"),
                             ("legal", "docs/legal/README.md"), ("beads", ".claude/rules/beads.md")]:
            self.assertIn((module, dest), dests)

    def test_beads_is_on_by_default(self):
        self.assertIn("beads", bp.DEFAULT_MODULES)

    def test_no_agent_can_start_agents_or_search_but_the_researcher_and_critic(self):
        agents = [d for _, _, _, d in ENTRIES if d.startswith(".claude/agents/")]
        for _, _, src, dest in ENTRIES:
            if dest not in agents:
                continue
            tools = next(l for l in text(src).splitlines() if l.startswith("tools:"))
            self.assertNotIn("Agent", tools, dest)
            if dest not in (".claude/agents/researcher.md", ".claude/agents/critic.md"):
                self.assertNotIn("WebSearch", tools, dest)
                self.assertNotIn("WebFetch", tools, dest)

    def test_no_agent_description_says_use_proactively(self):
        for _, _, src, dest in ENTRIES:
            if dest.startswith(".claude/agents/"):
                self.assertNotIn("proactively", text(src).split("\n---", 1)[0].lower(), dest)

    def test_default_modules_exist(self):
        modules = {m for m, _, _, _ in ENTRIES}
        self.assertTrue(set(bp.DEFAULT_MODULES) <= modules)

    def test_the_manifest_header_names_the_default_modules(self):
        # Issue #26: the comment said core and ui while `new` also turned on beads.
        header = next(l for l in text(core.MANIFEST).splitlines() if l.startswith("# New projects get"))
        self.assertEqual(set(re.findall(r"\[(\w+)\]", header)), set(bp.DEFAULT_MODULES))

    def test_every_agent_pins_opus_or_sonnet(self):
        # Issue #25: a model some plans lack (fable) left the agent unusable on those plans.
        for _, _, src, dest in ENTRIES:
            if dest.startswith(".claude/agents/"):
                model = next(l for l in text(src).splitlines() if l.startswith("model:"))
                self.assertIn(model.split(":", 1)[1].strip(), ("opus", "sonnet"), dest)

    def test_every_agent_runs_at_high_effort(self):
        # Without `effort:`, an agent takes the effort of whichever session started it.
        agents = [src for _, _, src, dest in ENTRIES if dest.startswith(".claude/agents/")]
        for src in [*agents, "plugin/agents/reviewer.md"]:
            head = text(src).split("\n---\n", 1)[0]
            self.assertIn("effort: high", head.splitlines(), src)


class Placeholders(unittest.TestCase):
    def test_shared_files_contain_none(self):
        # A project fact in a shared file would be overwritten by the next sync.
        bad = [src for _, kind, src, _ in ENTRIES if kind == "shared" and PLACEHOLDER.search(text(src))]
        self.assertFalse(bad, f"shared files must be placeholder-free: {bad}")

    def test_every_placeholder_is_documented_in_the_guide(self):
        guide = text("template/SETUP.md")
        missing = sorted({f"{name} ({src})" for _, _, src, _ in ENTRIES
                          for name in PLACEHOLDER.findall(text(src))
                          if name not in EXAMPLES and name not in guide})
        self.assertFalse(missing, f"undocumented placeholders: {missing}")


class SetupGuide(unittest.TestCase):
    def section(self, heading):
        guide = text("template/SETUP.md")
        return guide.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]

    FILLED_LATER = {"GIT_REMOTE", "DECISION_LOG_URL", "STATUS_PAGE_URL"}  # steps 4 and 5
    PACE_QUESTION = ('"Do you want something real you can use in about a week, '
                     'or a fuller build over about a month?"')
    ROUND_1_SHOWS = {"ONE_PARAGRAPH_DESCRIPTION", "WHO_IT_IS_FOR", "THESIS", "PROJECT_NAME",
                     "NAME_STATUS", "CORE_LOOP", "CORE_FLOWS", "MVP_MUST_DO",
                     "OUT_OF_SCOPE_BUT_KEEP_POSSIBLE", "SUCCESS_METRIC"}
    DESIGN_QUESTION = ('"Do you already know how it should be built (stack, hosting, data)? '
                       'If yes, tell me. If not, the architect will decide and explain."')

    def round_1(self):
        interview = self.section("1. Interview")
        return interview.split("\n### Round 1 of 2: ", 1)[1].split("\n### ", 1)[0]

    def subsection(self, heading):
        return self.round_1().split(f"\n#### {heading}\n", 1)[1].split("\n#### ", 1)[0]

    @staticmethod
    def table(body):
        """The rows of every Markdown table in body, as lists of stripped cells, headers out."""
        rows = [[c.strip() for c in line.strip().strip("|").split("|")]
                for line in body.splitlines() if line.startswith("| ")]
        headers = {tuple(r) for r in rows if r[0] in ("#", "Item", "Fact")}
        return [r for r in rows if tuple(r) not in headers]

    def test_the_summary_shows_assumptions_without_numbers(self):
        # A benchmark run showed "[working assumption, A-2]" before A-2 existed; a number
        # means nothing to the developer at the summary, so it is plain words only.
        guide = text("template/SETUP.md")
        self.assertNotIn("(A-N)", guide)
        self.assertIn("it has no number until it is registered after the yes", " ".join(guide.split()))

    def test_the_interview_is_two_rounds(self):
        # d-86: five rounds took seven developer turns before one file was written.
        interview = self.section("1. Interview")
        heads = re.findall(r"^### Round (\d) of (\d): (.+)$", interview, flags=re.M)
        self.assertEqual([(n, m) for n, m, _ in heads], [("1", "2"), ("2", "2")])
        self.assertIn("at most four questions", heads[0][2])
        self.assertIn("one yes", heads[1][2])

    def test_round_1_asks_at_most_four_questions_and_always_the_pace_and_design(self):
        questions = self.table(self.subsection("Round 1's questions"))
        self.assertLessEqual(len(questions), 4, f"round 1 asks {len(questions)} questions")
        self.assertEqual([q[0] for q in questions], [str(n) for n in range(1, len(questions) + 1)])
        pace, design = questions[0], questions[1]
        self.assertIn(self.PACE_QUESTION, pace[1])
        self.assertIn("a week is the default, and is labelled as one", pace[1])
        self.assertIn(self.DESIGN_QUESTION, design[1])
        self.assertEqual([pace[-1], design[-1]], ["always", "always"])
        self.assertIn("**Where the code lives:**", questions[2][1])  # DECISIONS.md entry 31
        # Asked only when gh has no account, so round 1 always asks just two (d-86).
        self.assertTrue(questions[2][-1].startswith("only when `gh auth status` shows no account"))
        self.assertTrue(all(q[-1] == "only if needed" for q in questions[3:]))
        self.assertIn("never asks more than four", " ".join(self.round_1().split()))

    @staticmethod
    def placeholders_in(rows):
        return {p for row in rows for p in re.findall(r"`([A-Z][A-Z_]+)`", " ".join(row[1:]))}

    def fills(self):
        """{placeholder: [rows that fill it]}, over every table of round 1."""
        where = {}
        for heading in ("What round 1 shows", "Round 1's questions",
                        "What only the summary shows", "The account facts"):
            for row in self.table(self.subsection(heading)):
                for placeholder in self.placeholders_in([row]):
                    where.setdefault(placeholder, []).append(row[0])
        return where

    def test_round_1_shows_only_the_idea_and_the_product(self):
        # The critic: round 1 showed about 18 lines, and the summary repeated them all.
        shows = self.subsection("What round 1 shows")
        self.assertEqual(re.findall(r"^\*\*(.+)\*\*$", shows, flags=re.M),
                         ["The idea", "The product"])
        self.assertEqual(self.placeholders_in(self.table(shows)), self.ROUND_1_SHOWS)
        later = self.table(self.subsection("What only the summary shows"))
        self.assertIn("HARDEST_TECHNICAL_QUESTION", self.placeholders_in(later))
        items = " ".join(row[0] for row in later).lower()
        for jargon in ("technical question", "work queue"):
            self.assertNotIn(jargon, items, "summary lines are in plain words")
        summary = " ".join(self.section("1. Interview").split("### Round 2 of 2", 1)[1].split())
        self.assertIn('once, every item of "What only the summary shows", in plain words', summary)

    def test_every_placeholder_the_interview_fills_is_in_exactly_one_row(self):
        where = self.fills()
        twice = {p: r for p, r in where.items() if len(r) > 1}
        self.assertFalse(twice, f"filled in more than one row: {twice}")
        shipped = {name for _, _, src, _ in ENTRIES for name in PLACEHOLDER.findall(text(src))}
        workspace = self.placeholders_in(self.table(Workspace().setup()))  # a workspace's own
        missing = sorted(shipped - EXAMPLES - self.FILLED_LATER - set(where) - workspace)
        self.assertFalse(missing, f"the interview fills none of: {missing}")

    def test_the_account_facts_are_read_from_the_machine_not_asked(self):
        facts = self.table(self.subsection("The account facts"))
        filled = {p for row in facts for p in re.findall(r"`([A-Z][A-Z_]+)`", row[-1])}
        self.assertEqual(filled, {"REPO_SLUG", "GH_ACCOUNT", "GIT_EMAIL", "REPO_VISIBILITY"})
        account = " ".join(self.subsection("The account facts").split())
        self.assertIn("never asked as a round", account)
        self.assertIn("**Never take the machine's default when it is a work account.**", account)
        asked = " ".join(" ".join(q) for q in self.table(self.subsection("Round 1's questions")))
        for placeholder in filled:
            self.assertNotIn(placeholder, asked)

    def test_the_pace_and_the_design_reach_claude_md_for_the_architect(self):
        # The architect reads these two lines; setup fills them with a cite.
        claude = text("template/CLAUDE.md")
        self.assertIn("**Pace.** {{PACE}}", claude)
        self.assertIn("**The developer's design.** {{DEVELOPER_DESIGN}}", claude)
        fill = " ".join(self.section("2. Fill the placeholders").split())
        for value in ("`a week` or `a month`", "docs/direction.md#d-", "A-N",
                      "a project without a `**Pace.**` line as a week",
                      "exactly `none given: the architect decides`"):
            self.assertIn(value, fill)
        self.assertNotIn("only two ADRs", fill)
        self.assertIn("first ADR is the deployment model; after it, the pace sets how many more", fill)
        record = " ".join(self.section("1. Interview").split("### Then record it", 1)[1].split())
        self.assertIn("pace and to the developer's design are recorded there too, word for word",
                      record)

    def test_follow_ups_name_their_trigger_and_the_summary_comes_first(self):
        interview = self.section("1. Interview")
        follow = interview.split("### Follow-up questions", 1)[1].split("\n### ", 1)[0]
        for trigger in ("costly if wrong", "**Vague:**", "**Contradiction:**",
                        "**Costly guess:**", "say which one"):
            self.assertIn(trigger, follow)
        summary = interview.split("### Round 2 of 2", 1)[1]
        self.assertLess(summary.index("Write nothing"), summary.index("docs/direction.md"))
        self.assertIn('marked "drafted"', " ".join(summary.split()))
        board = next(row[-1] for row in self.table(self.subsection("What only the summary shows"))
                     if "board" in row[0])
        self.assertIn("step 4b", board)

    def test_every_path_shows_the_summary_and_asks_one_yes(self):
        # A developer said "skip the questions", and setup wrote every file, then created
        # and pushed the GitHub repo, with no summary and no yes.
        interview = self.section("1. Interview")
        self.assertLess(interview.index("### When the developer skips the questions"),
                        interview.index("### Round 2 of 2"))
        skip = " ".join(interview.split("### When the developer skips the questions", 1)[1]
                        .split("\n### ", 1)[0].split())
        for step in ("Fill what can be derived", "Make every other answer a default",
                     "working assumption", "docs/assumptions.md", "Show the one summary below",
                     "account setup", "Ask for one yes", "answers part of the interview",
                     "the pace is a week", "so the architect decides"):
            self.assertIn(step, skip)
        summary = " ".join(interview.split("### Round 2 of 2", 1)[1].split("\n### ", 1)[0].split())
        for line in ("after a skip", "**[you]**", "**[working assumption]**", "**[default]**",
                     "The pace and the developer's design are on their own lines",
                     "**Owner:**", "**Remote:**", "**Email:**", "**Visibility:**",
                     "ask for one yes", "gh repo create", "No path reaches step 2 or step 4"):
            self.assertIn(line, summary)
        self.assertLess(summary.index("ask for one yes"), summary.index("gh repo create"))
        self.assertIn("summary's yes", self.section("4. Repo").split("1. `git init", 1)[0])

    def test_a_placeholder_inside_backticks_takes_a_raw_value(self):
        # A value given with its own backticks came out doubled in git-account.md.
        fill = self.section("2. Fill the placeholders")
        raw = " ".join(fill.split("Every value goes in raw", 1)[1].split("\n\n", 1)[0].split())
        wrapped = {name for _, _, src, _ in ENTRIES
                   for name in re.findall(r"`\{\{([A-Z_]+)\}\}`", text(src))} - EXAMPLES
        self.assertTrue(wrapped)
        missing = sorted(name for name in wrapped if f"`{name}`" not in raw)
        self.assertFalse(missing, f"wrapped in backticks but not listed as raw: {missing}")

    def test_it_names_the_file_adopt_writes_beside_claude_md(self):
        # Issue #4: setup merges the template adopt wrote beside the project's CLAUDE.md.
        self.assertIn(f"`{bp.CLAUDE_BESIDE}`", text("template/SETUP.md"))

    def test_an_adopted_project_skips_creating_the_repo(self):
        # Issue #6: an adopted project already has a repo, a remote and a main branch.
        repo = self.section("4. Repo")
        self.assertIn("An existing repo", repo.split("1. `git init", 1)[0])
        self.assertIn("An adopted project", self.section("6. Finish"))

    def test_beads_installs_without_homebrew_or_turns_off(self):
        # Issue #23: brew and npm -g were the only ways in, so Linux without Homebrew stopped.
        beads = self.section("4b. The work queue (beads module, on by default)")
        for way in ("brew install beads", "npm i -g @beads/bd", "gh release download",
                    "checksums.txt", "--prefix ~/.local", "majles disable beads"):
            self.assertIn(way, beads)
        self.assertNotIn("sudo npm", beads)

    def bd_binary_block(self):
        beads = self.section("4b. The work queue (beads module, on by default)")
        return next(b.split("\n", 1)[1] for b in beads.split("```bash")[1:] if "gh release download" in b)

    def run_bd_block(self, checksum_ok):
        # Issue #44: the block runs for real against a stand-in gh (it writes the files it
        # is asked for) and a stand-in shasum, so a mismatch must stop before tar and mv.
        root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        stubs, home = root / "stubs", root / "home"
        stubs.mkdir(), home.mkdir()
        (stubs / "gh").write_text(
            '#!/bin/sh\necho "$@" > "$HOME/gh-args"\n'
            'while [ $# -gt 0 ]; do if [ "$1" = -p ]; then shift; case "$1" in\n'
            '  checksums.txt) : > checksums.txt ;;\n'
            '  *) mkdir s && echo stub > s/bd && tar czf "$1" -C s ./bd && rm -r s ;;\n'
            'esac; fi; shift; done\n')
        (stubs / "shasum").write_text(f"#!/bin/sh\nexit {0 if checksum_ok else 1}\n")
        for stub in stubs.iterdir():
            stub.chmod(0o755)
        block = self.bd_binary_block().split("```", 1)[0]
        env = {**os.environ, "HOME": str(home), "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}"}
        subprocess.run(["bash", "-c", block], cwd=root, env=env, capture_output=True, text=True)
        return home

    def test_bd_installs_only_after_its_checksum_passes(self):
        self.assertFalse((self.run_bd_block(checksum_ok=False) / ".local/bin/bd").exists())
        home = self.run_bd_block(checksum_ok=True)
        self.assertTrue((home / ".local/bin/bd").is_file())

    def test_bd_is_pinned_to_a_release(self):
        home = self.run_bd_block(checksum_ok=True)
        args = (home / "gh-args").read_text().split()
        self.assertRegex(args[2], r"^v\d+\.\d+\.\d+$", "gh release download takes a pinned tag")
        version = args[2][1:]
        beads = self.section("4b. The work queue (beads module, on by default)")
        self.assertIn(f"npm i -g @beads/bd@{version}", beads)
        self.assertIn(f"pinned to version {version}", beads)

    def test_a_missing_board_stops_setup_and_asks(self):
        # Issue #54: setup turned the board off quietly when bd or Node was missing.
        beads = self.section("4b. The work queue (beads module, on by default)")
        for line in ("majles board", "**If anything is missing, stop.**",
                     "**install it now, or continue without the board for now?**",
                     "brew install node", core.NODE_DOWNLOAD,
                     "majles board --off", "once a week, not every session"):
            self.assertIn(line, beads)
        self.assertNotIn("skip it, say so", beads)
        self.assertNotRegex(beads, r"\|\s*(ba|z)?sh\b", "nothing is piped into a shell")
        self.assertNotIn("curl", beads)

    def test_majles_board_gives_the_same_queue_setup_and_pin_as_setup(self):
        beads = self.section("4b. The work queue (beads module, on by default)")
        for line in bp.QUEUE_SETUP:
            self.assertIn(line, beads)
        self.assertIn(f"pinned to version {core.BD_VERSION}", beads)
        self.assertIn(f"Never install {core.BD_BAD_VERSION}", " ".join(beads.split()))

    def test_the_decision_log_falls_back_to_files_without_artifacts(self):
        # Issue #24: setup assumed every session can publish Artifacts.
        log = self.section("5. Decision log")
        self.assertIn("python3 tools/render_decisions.py docs/status/decisions.html", log)
        self.assertIn("--decisions-url decisions.html", log)
        self.assertIn("docs/status/*.html", text(".gitignore").splitlines())

    def test_a_benchmark_run_creates_no_github_repo_and_pushes_nowhere_but_its_folder(self):
        # DECISIONS.md entries 26 and 31: bench/ sets MAJLES_BENCH and MAJLES_BENCH_REMOTE, and
        # setup takes "this computer only" for it, asking nothing.
        facts = " ".join(self.section("1. Interview").split())
        self.assertIn("When the environment variable `MAJLES_BENCH` is set", facts)
        self.assertIn("**A benchmark run** is this computer only, with nothing asked.", facts)
        self.assertIn("Do not ask where the code lives", facts)
        self.assertIn("Create no GitHub repo, push nothing to GitHub, and do not ask about the owner.", facts)
        repo = " ".join(self.section("4. Repo").split())
        self.assertIn("this computer only, and add `$MAJLES_BENCH_REMOTE` as `origin` when it is set", repo)
        self.assertIn("Never run `gh`.", repo)
        finish = " ".join(self.section("6. Finish").split())
        self.assertIn("In a benchmark run, the push goes to the local `origin` from step 4", finish)

    def test_each_place_the_code_can_live_has_its_own_repo_step(self):
        # DECISIONS.md entry 31, issue #8: setup assumed GitHub.
        choices = " ".join(self.round_1().split("\n#### Where the code lives\n", 1)[1].split())
        for value in ("`CODE_HOST` is `GitHub`", "`another host: <its name>`", "`CODE_HOST` is `this computer only`",
                      "`GH_ACCOUNT` is `none: not on GitHub`"):
            self.assertIn(value, choices)
        repo = " ".join(self.section("4. Repo").split())
        steps = {name: repo.split(f"- **{name}:**", 1)[1].split(" - **", 1)[0]
                 for name in ("GitHub", "Another host", "This computer only")}
        self.assertIn("gh repo create <owner>/<slug> --private", steps["GitHub"])
        self.assertIn("`git ls-remote origin`", steps["Another host"])
        self.assertIn("go on: work is safe locally", steps["Another host"])
        self.assertIn('`git init --bare "<folder>/<slug>.git"`', steps["This computer only"])
        for name in ("Another host", "This computer only"):
            self.assertNotIn("gh ", steps[name], name)
        self.assertIn("`CODE_HOST` (`GitHub`, `another host: <its name>` or `this computer only`)", repo)
        self.assertIn("- The code lives on: `{{CODE_HOST}}`.", text(".claude/rules/git-account.md"))
        finish = " ".join(self.section("6. Finish").split())
        self.assertIn("push it if there is an `origin`", finish)
        self.assertIn("say so plainly, with how it is backed up (`.claude/rules/talking.md`)", finish)

    def test_off_github_the_rules_merge_locally_after_the_gate(self):
        # DECISIONS.md entry 31: no pull requests, so the main session merges after the local gate.
        git = " ".join(text(".claude/rules/git.md").split("## Without pull requests", 1)[1]
                       .split("\n## ", 1)[0].split())
        for part in ("`main` changes only through a merge after the gate", "the local gate on the branch's last commit",
                     "the main session squash-merges, and no one else", "git merge --squash <branch>",
                     "the body names the branch and the gate", "`ALLOW_MAIN_PUSH=1 git push origin main`",
                     "Only this step uses that variable"):
            self.assertIn(part, git)
        self.assertIn("Without pull requests (`git.md`), the local gate", flat(".claude/rules/done.md"))
        self.assertIn("Your code is only on this computer.", flat(".claude/rules/talking.md"))
        for rel in ("git.md", "done.md", "talking.md"):
            self.assertLessEqual(len((ROOT / ".claude/rules" / rel).read_bytes()), lint.MAX_RULE_BYTES, rel)


class Neutrality(unittest.TestCase):
    def test_shipped_files_name_no_particular_product(self):
        hits = []
        for _, _, src, _ in ENTRIES:
            if src in ALLOWED_WORDS or src.startswith("tools/"):
                continue
            for n, line in enumerate(text(src).splitlines(), 1):
                if PRODUCT_WORDS.search(line):
                    hits.append(f"{src}:{n}: {line.strip()[:80]}")
        self.assertFalse(hits, "product-specific words in shipped files:\n" + "\n".join(hits))


# Words from the one machine Majles was first built on. None may appear in a
# shipped file, or anywhere in the repo outside the compatibility code and tests.
# Generic path and account patterns are written out, split so this file does not
# match itself.
BLOCKLIST = re.compile("|".join(re.escape(w) for w in (
    "/Us" + "ers/", "/ho" + "me/", "~/" + "Personal", "asha" + "herb")), re.I)
# Private names (other projects, products, accounts and repos) are kept only as the
# first 16 hex digits of the SHA-256 of the lowercased word, so this public file does
# not name them. That hides them from a reader, not from someone guessing words and
# hashing them. To add one: python3 -c 'import hashlib,sys;
# print(hashlib.sha256(sys.argv[1].lower().encode()).hexdigest()[:16])' <word>
PRIVATE_DIGESTS = frozenset((
    "fa6b37ce6c8c55da", "57a3bd5ec8fe4e6c", "58ad7768e3dda79c", "521e394a04020307",
    "03410778d20da2cf", "de323ff15874fcf6", "6ce3e618ee87dce1", "4bbe89d001880a72",
    "fcc8b8f27f40bb4f", "0db15b57404158b9", "8cdb169b45db566d", "4840a07c7067788b",
    "115facefbdc83bda", "be0171563305dae1", "38620bece05ef08f"))
TOKEN = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")


def digest(word):
    return hashlib.sha256(word.lower().encode()).hexdigest()[:16]


class PrivateName:
    """A pattern-like matcher: search(line) is true when any word, or any run of words
    joined by "." or "-", has a digest in the set. "a.b-c" is checked as a, b, c, a.b,
    b-c and a.b-c."""

    def __init__(self, digests):
        self.digests = digests

    def search(self, line):
        for token in TOKEN.findall(line.lower()):
            parts = re.split(r"([.-])", token)  # words at even indexes, separators between
            for i in range(0, len(parts), 2):
                for j in range(i, len(parts), 2):
                    if digest("".join(parts[i:j + 1])) in self.digests:
                        return True
        return False


PRIVATE = PrivateName(PRIVATE_DIGESTS)
# The old name may stay only where it is needed to read projects made before the rename.
OLD_NAME = re.compile("boiler" + "plate|maj" + "lis", re.I)  # the two earlier names
COMPATIBILITY = {"majles/cli.py", "majles/core.py", "majles/test_cli.py", "majles/test_template.py"}
# Repo-level files that name the maintainer's account on purpose: the sponsor link,
# the author line, the conduct contact and the package URLs. Exempt by name only.
# The issue chooser links to the repo's private security advisories.
# The plugin's manifest links the repo, as pyproject.toml does.
NAMES_THE_MAINTAINER = {".github/FUNDING.yml", ".github/ISSUE_TEMPLATE/config.yml", "README.md",
                        "CODE_OF_CONDUCT.md", "pyproject.toml", "plugin/.claude-plugin/plugin.json"}
# The standard Apache 2.0 text has the phrase "boilerplate notice"; the changelog and the
# decision log name the earlier names on purpose, to say what was renamed.
SAYS_THE_OLD_NAME = {"LICENSE", "CHANGELOG.md", "DECISIONS.md"}


def all_repo_files():
    return files_under(ROOT)


class Portability(unittest.TestCase):
    def hits(self, pattern, files):
        out = []
        for rel in sorted(files):
            for n, line in enumerate(text(rel).splitlines(), 1):
                if pattern.search(line):
                    out.append(f"{rel}:{n}: {line.strip()[:80]}")
        return out

    def test_the_blocklist_catches_each_word(self):
        # A guard against a regex that quietly matches nothing.
        for sample in ("/Us" "ers/me/x", "/ho" "me/me/x", "~/" "Personal/x", "asha" "herb"):
            self.assertTrue(BLOCKLIST.search(sample), sample)
        self.assertFalse(BLOCKLIST.search("majles new my-idea"))

    def test_the_private_names_are_digests_and_are_caught_in_context(self):
        # The digests cannot be checked against the words without naming them here, so the
        # matcher is checked with stand-in words instead.
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", d) for d in PRIVATE_DIGESTS))
        stand_in = PrivateName({digest("acme"), digest("acme-lab"), digest("lab.py")})
        for line in ("see ../Acme/README", "git@host:me/acme-lab.git", "run tools/lab.py now",
                     "mail x.y@acme.example"):
            self.assertTrue(stand_in.search(line), line)
        for line in ("acmes", "lab", "a lab.pyc file", "majles new my-idea"):
            self.assertFalse(stand_in.search(line), line)

    def test_the_exempt_files_are_never_shipped(self):
        # An exemption covers the repo's own copy only. A shipped file is always checked in full.
        exempt = NAMES_THE_MAINTAINER | SAYS_THE_OLD_NAME
        self.assertFalse(exempt & {src for _, _, src, _ in ENTRIES}, "an exempt file is shipped")
        self.assertTrue(exempt <= REPO_LEVEL, "only repo-level files may be exempt")

    def test_shipped_files_carry_no_personal_paths_or_accounts(self):
        shipped = {src for _, _, src, _ in ENTRIES}
        hits = self.hits(BLOCKLIST, shipped) + self.hits(PRIVATE, shipped)
        self.assertFalse(hits, "personal words in shipped files:\n" + "\n".join(hits))

    def test_the_repo_carries_none_outside_the_compatibility_code(self):
        hits = self.hits(BLOCKLIST, set(all_repo_files()) - COMPATIBILITY - NAMES_THE_MAINTAINER)
        hits += self.hits(PRIVATE, set(all_repo_files()) - COMPATIBILITY)
        self.assertFalse(hits, "personal words in the repo:\n" + "\n".join(hits))

    def test_the_scans_read_the_plugin_and_its_marketplace(self):
        # They sit outside the manifest, so only the whole-repo scans reach them.
        scanned = set(all_repo_files())
        for rel in ("plugin/work/rules.md", "plugin/hooks/session-start.sh", "plugin/hooks/pre-bash.sh",
                    "plugin/README.md",
                    ".claude-plugin/marketplace.json", "plugin/.claude-plugin/plugin.json"):
            self.assertIn(rel, scanned)

    def test_the_old_name_is_only_in_the_compatibility_code(self):
        hits = self.hits(OLD_NAME, set(all_repo_files()) - COMPATIBILITY - SAYS_THE_OLD_NAME)
        self.assertFalse(hits, "the old name outside the compatibility code:\n" + "\n".join(hits))


class ScannedFiles(unittest.TestCase):
    """The scans read what the repo would ship, not build output left by an install."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, *names):
        for name in names:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("x")

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       cwd=self.root, check=True, capture_output=True, env=env)

    def test_a_checkout_skips_ignored_files_and_keeps_untracked_ones(self):
        self.git("init", "-q")
        (self.root / ".gitignore").write_text("build/\n*.egg-info/\n")
        self.write("tracked.md", "gone.md", "tools/x.py")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")
        (self.root / "gone.md").unlink()  # tracked, deleted from the working tree
        self.write("forgot-to-add.md", "build/lib/copy.md", "pkg.egg-info/PKG-INFO",
                   "tools/__pycache__/x.pyc", "tools/.DS_Store")
        self.assertEqual(files_under(self.root),
                         {".gitignore", "tracked.md", "tools/x.py", "forgot-to-add.md"})
        self.assertEqual(files_under(self.root, skip_top=("tools",)),
                         {".gitignore", "tracked.md", "forgot-to-add.md"})

    def test_outside_git_every_file_is_walked(self):
        # An sdist has no .git: nothing says what is ignored, so everything is scanned.
        self.write("a.md", "build/lib/copy.md", "__pycache__/x.pyc", ".DS_Store")
        self.assertIsNone(git_listed(self.root))
        self.assertEqual(files_under(self.root), {"a.md", "build/lib/copy.md"})

    def test_the_filter_drops_git_caches_and_skipped_folders(self):
        names = [".git/config", "a/__pycache__/b.pyc", "a/.DS_Store", "majles/cli.py", "a/b.md"]
        self.assertEqual(list(scannable(names)), ["majles/cli.py", "a/b.md"])
        self.assertEqual(list(scannable(names, skip_top=("majles",))), ["a/b.md"])


class MainGuard(unittest.TestCase):
    """The shipped .githooks/pre-push, run by a real git push to a scratch remote."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        self.remote, self.repo = root / "remote.git", root / "repo"
        self.git(root, "init", "-q", "--bare", str(self.remote))
        self.git(root, "init", "-q", "-b", "main", str(self.repo))
        hooks = self.repo / ".githooks"
        hooks.mkdir()
        shutil.copy2(ROOT / ".githooks/pre-push", hooks / "pre-push")
        self.git(self.repo, "config", "core.hooksPath", ".githooks")
        self.git(self.repo, "remote", "add", "origin", str(self.remote))
        (self.repo / "f").write_text("x")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "c")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, cwd, *args, env=None):
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                              env={**os.environ, **(env or {})})

    def test_shipped_executable(self):
        self.assertTrue(os.access(ROOT / ".githooks/pre-push", os.X_OK))

    def test_a_push_to_main_is_refused(self):
        r = self.git(self.repo, "push", "origin", "main")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refusing to push to main", r.stderr)
        r = self.git(self.repo, "push", "origin", "HEAD:refs/heads/main")
        self.assertNotEqual(r.returncode, 0)

    def test_a_local_squash_merge_reaches_a_backup_folder_only_with_the_variable(self):
        # DECISIONS.md entry 31: off GitHub, the main session merges locally, then pushes main.
        self.git(self.repo, "push", "origin", "main", env={"ALLOW_MAIN_PUSH": "1"})
        self.git(self.repo, "checkout", "-q", "-b", "work")
        (self.repo / "g").write_text("y")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "w")
        self.git(self.repo, "checkout", "-q", "main")
        self.git(self.repo, "merge", "--squash", "work")
        self.git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "merge work")
        refused = self.git(self.repo, "push", "origin", "main")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("off GitHub merge it locally after the gate", refused.stderr)
        self.assertEqual(self.git(self.repo, "push", "origin", "main", env={"ALLOW_MAIN_PUSH": "1"}).returncode, 0)

    def test_a_branch_push_and_the_first_push_pass(self):
        self.assertEqual(self.git(self.repo, "push", "origin", "main:feature").returncode, 0)
        self.assertEqual(self.git(self.repo, "push", "origin", "main", env={"ALLOW_MAIN_PUSH": "1"}).returncode, 0)

    def test_the_local_hook_runs_with_the_refs(self):
        local = self.repo / ".githooks/pre-push.local"
        local.write_text('#!/bin/sh\ncat > "$(dirname "$0")/seen"\nexit 3\n')
        local.chmod(0o755)
        r = self.git(self.repo, "push", "origin", "main:feature")
        self.assertNotEqual(r.returncode, 0)  # the local hook's failure blocks the push
        self.assertIn("refs/heads/feature", (self.repo / ".githooks/seen").read_text())

    def branch_push(self, name, path, lines):
        """Push a branch off main that adds `lines` lines at `path`; return (code, stderr)."""
        self.git(self.repo, "push", "origin", "main", env={"ALLOW_MAIN_PUSH": "1"})  # gives origin/main
        self.git(self.repo, "checkout", "-q", "-b", name, "main")
        f = self.repo / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("".join(f"{i}\n" for i in range(lines)))
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", name)
        r = self.git(self.repo, "push", "origin", name)
        return r.returncode, r.stderr

    def test_a_large_branch_warns_but_is_pushed(self):
        code, err = self.branch_push("big", "src/app.ts", 1200)
        self.assertEqual(code, 0)
        self.assertIn("warning: big adds 1200 lines", err)

    def test_a_path_containing_lock_still_counts(self):
        self.assertIn("warning", self.branch_push("blocks", "web/src/blocks/card.tsx", 1200)[1])

    def test_lockfiles_and_small_branches_do_not_warn(self):
        self.assertNotIn("warning", self.branch_push("lock", "web/pnpm-lock.yaml", 1200)[1])
        self.git(self.repo, "checkout", "-q", "main")
        self.assertNotIn("warning", self.branch_push("small", "src/small.ts", 50)[1])


    def test_unchanged_template_files_do_not_count(self):
        # A first adoption: 1,200 lines of template files, recorded in .majles.json as installed.
        body = "".join(f"{i}\n" for i in range(1200))
        lock = {"files": {".claude/rules/big.md": hashlib.sha256(body.encode()).hexdigest()}}
        (self.repo / ".majles.json").write_text(json.dumps(lock))
        self.assertNotIn("warning", self.branch_push("adopt", ".claude/rules/big.md", 1200)[1])

    def test_an_edited_template_file_counts(self):
        (self.repo / ".majles.json").write_text(json.dumps({"files": {".claude/rules/big.md": "0" * 64}}))
        self.assertIn("warning", self.branch_push("edited", ".claude/rules/big.md", 1200)[1])


class Settings(unittest.TestCase):
    def test_settings_parse_and_wire_the_update_check(self):
        settings = json.loads(text(".claude/settings.json"))
        self.assertEqual(settings["fallbackModel"], ["opus"])
        command = settings["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        self.assertIn("command -v majles", command)
        self.assertIn("majles check", command)
        self.assertIn(" check ", command)
        self.assertTrue(command.rstrip().endswith("exit 0"), "the hook must never fail a session")


    def denied(self, path):
        # Each rule is Read(./<glob>) for the project root or Read(**/<glob>) for any folder.
        # fnmatchcase on the file name is a stand-in for Claude Code's own matching.
        rules = json.loads(text(".claude/settings.json"))["permissions"]["deny"]
        name, nested = path.split("/")[-1], "/" in path
        for rule in rules:
            where, glob = rule[len("Read("):-1].split("/", 1)
            if fnmatch.fnmatchcase(name, glob) and (where == "**" or not nested):
                return True
        return False

    def test_secret_files_are_denied_to_the_read_tool(self):
        # Issue #45. A deny rule stops Claude's Read tool, not a shell command; the agents
        # rule and the README say so. Each name is denied at the root and in any folder.
        rules = json.loads(text(".claude/settings.json"))["permissions"]["deny"]
        self.assertTrue(all(r.startswith("Read(") for r in rules))
        for path in (".env", ".env.local", ".env.production.local", ".env.development",
                     ".env.production", ".env.staging", ".env.test", "server.pem", "tls/private.key",
                     "gcp-service-account.json", "service-account.json", "serviceAccountKey.json",
                     "api/.env", "api/.env.production", "keys/deploy.pem"):
            self.assertTrue(self.denied(path), path)

    def test_the_committed_example_stays_readable(self):
        # .env.example is committed and holds names only (.gitignore keeps it), so agents
        # must be able to read and edit it. A blanket .env.* would deny it.
        for path in (".env.example", "api/.env.example", "package.json", "keys.md"):
            self.assertFalse(self.denied(path), path)

    def test_the_limit_of_a_deny_rule_is_stated(self):
        for rel in (".claude/rules/agents.md", "README.md"):
            self.assertTrue("shell command" in " ".join(text(rel).split()), rel)


class Release(unittest.TestCase):
    def test_the_readme_banner_matches_the_version(self):
        # Issue #38: the pre-release banner leaves the README in the same pull request
        # that sets the final version, and the upload follows the merge (MAINTAINING.md).
        import majles
        prerelease = bool(re.search(r"(a|b|rc|dev)\d*$", majles.__version__))
        readme = text("README.md")
        for marker in ("**Status: pre-release.**", "### Installing before 0.1.0"):
            self.assertEqual(marker in readme, prerelease, f"{marker} vs {majles.__version__}")


def flat(rel):
    """A shipped file's text with its line breaks folded, so a phrase can wrap."""
    return " ".join(text(rel).split())


class PhaseZero(unittest.TestCase):
    # DECISIONS.md entry 19. Setup writes `**Pace.**` and `**The developer's design.**`
    # into a project's CLAUDE.md; the architect and the rule read them by those names.
    ARCHITECT = ".claude/agents/architect.md"
    RULE = ".claude/rules/agents.md"

    def section(self, rel, heading):
        body = text(rel).split(f"## {heading}\n", 1)[1]
        return " ".join(body.split("\n## ", 1)[0].split())

    def test_the_architect_decides_the_deployment_model_first(self):
        self.assertIn("Your first decision in Phase 0 is the deployment model", flat(self.ARCHITECT))
        phase0 = self.section(self.RULE, "Phase 0 is the foundation only")
        self.assertLess(phase0.index("deployment model"), phase0.index("stack"), phase0)
        for part in ("where it runs", "ships", "monthly cost", "backups"):
            self.assertIn(part, phase0)

    def test_the_architect_has_a_path_for_a_given_design_and_for_none(self):
        architect = flat(self.ARCHITECT)
        self.assertIn("`**The developer's design.**`", architect)
        self.assertIn("`none given: the architect decides`", architect)
        given = architect.split("**A design given.**", 1)[1].split("**None given.**", 1)[0]
        for duty in ("argue in writing", "Record each disagreement in the ADR",
                     "Never silently replace", "never ignore", "build theirs and record the risk"):
            self.assertIn(duty, given)
        none = architect.split("**None given.**", 1)[1].split("\n## ", 1)[0]
        for duty in ("Decide the correct design", "plain words", "rejected options"):
            self.assertIn(duty, none)

    def test_the_rule_defines_both_paces_and_a_week_by_default(self):
        pace = self.section(self.RULE, "Phase 0's depth follows the pace")
        self.assertIn("`**Pace.**`", pace)
        week = pace.split("**A week:**", 1)[1].split("**A month:**", 1)[0]
        for limit in ("Shallow research only", "at most one request", "riskiest unknown",
                      "deployment-model ADR and at most one more", "within the week"):
            self.assertIn(limit, week)
        self.assertIn("**A month:** the full Phase 0 brief", pace)
        self.assertIn("With none, it is a week, labelled as a default", pace)
        self.assertIn("`**Pace.**`", flat(self.ARCHITECT))

    def test_the_must_not_break_test_fails_on_a_planted_bug_and_the_critic_checks(self):
        self.assertIn("riskiest unknown", self.section(self.RULE, "Phase 0 is the foundation only"))
        self.assertIn("must never break, in the user's words", flat(self.RULE))
        self.assertIn("failing on a planted bug, then passing without it", flat(self.RULE))
        for rel in (self.ARCHITECT, ".claude/agents/tester.md", ".claude/agents/critic.md"):
            self.assertIn("planted bug", flat(rel), rel)
        tester = self.section(".claude/agents/tester.md", "The one thing that must not break")
        for step in ("Run the test and show it fails", "Run the test and show it passes",
                     "revert it before you report"):
            self.assertIn(step, tester)

    def test_a_week_runs_a_light_slice_1_and_names_what_moves_to_slice_2(self):
        week = self.section(self.RULE, "Phase 0's depth follows the pace").split("**A week:**", 1)[1]
        week = week.split("**A month:**", 1)[0]
        for part in ("one spec", "the designer once", "the must-not-break test with its planted bug",
                     "the critic once at the gate", "the developer's try", "slice 2"):
            self.assertIn(part, week)
        self.assertIn("A light slice has one spec", flat(self.ARCHITECT))

    def brief(self):
        claude = text("template/CLAUDE.md")
        brief = claude.split("## Phase 0 brief\n", 1)[1].split("\n---\n", 1)[0]
        return " ".join(brief.split("<!-- /PRODUCT -->", 1)[0].split())  # not the workspace's block

    def test_the_phase_0_brief_has_one_version_per_pace_with_deployment_first(self):
        # The critic on PR #29: the brief asked for Deep research and hosting inside the
        # stack ADR, against the architect at both paces.
        brief = self.brief()
        self.assertIn("**Pace.** above", brief)
        self.assertIn("**The deployment model is the first ADR:**", brief)
        self.assertNotIn("stack and hosting", brief)
        self.assertNotIn("data layer and hosting", brief)
        week = brief.split("**A week:**", 1)[1].split("**A month:**", 1)[0]
        for part in ("Shallow only, at most one request", "Two ADRs at most",
                     "light slice", "within the week", "`Left for later:`"):
            self.assertIn(part, week)
        self.assertNotIn("Deep", week)
        month = brief.split("**A month:**", 1)[1]
        self.assertIn("**The deployment model.**", month)
        self.assertIn("It cites the deployment model for hosting", month)

    def test_the_slice_template_has_the_riskiest_unknown_and_must_not_break(self):
        claude = text("template/CLAUDE.md")
        block = claude.split("### Slice N. <name>", 1)[1].split("```", 1)[0]
        for line in ("Riskiest unknown:", "Must not break:", "Left for later:"):
            self.assertIn(f"\n{line} ", block, line)

    def test_every_shipped_rule_fits_under_the_lint_size_limit(self):
        # A rule over the limit would put a lint warning in every new project's first session.
        big = [src for _, _, src, dest in ENTRIES if dest.startswith(".claude/rules/")
               and len((ROOT / src).read_bytes()) > lint.MAX_RULE_BYTES]
        self.assertFalse(big, big)


class AutonomousMode(unittest.TestCase):
    # DECISIONS.md entry 20: "/autonomous 4h <goal>" runs on its own until a deadline.
    # Entry 45: the mode lives in the skill alone, since only the skill uses it.
    RULE = ".claude/skills/autonomous/SKILL.md"  # the mode's whole text
    SKILL = RULE
    STATE = ".majles/autonomy.json"
    POINTER = ".claude/rules/working-style.md"

    def test_the_skill_ships_in_core_and_syncs_and_the_old_rule_is_gone(self):
        shipped = {(m, kind, d) for m, kind, _, d in ENTRIES}
        self.assertIn(("core", "shared", self.SKILL), shipped)
        self.assertNotIn(".claude/rules/autonomy.md", {d for _, _, _, d in ENTRIES})
        self.assertFalse((ROOT / ".claude/rules/autonomy.md").exists())

    def core_rules(self):
        return [(src, dest) for m, _, src, dest in ENTRIES
                if m == "core" and dest.startswith(".claude/rules/")]

    def test_no_core_rule_carries_the_mode_but_the_pointer(self):
        # Every call carries the rules; the mode is read only when it starts.
        found = {dest for src, dest in self.core_rules() if "autonom" in text(src).lower()}
        self.assertLessEqual(found, {self.POINTER, ".claude/rules/done.md"}, found)
        done = flat(".claude/rules/done.md")
        self.assertEqual(done.lower().count("autonom"), 1)
        self.assertIn("the `/autonomous` skill", done)
        style = text(self.POINTER)
        pointer = style.split("## Autonomous mode\n", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(style.lower().count("autonom"), pointer.lower().count("autonom") + 1)
        self.assertLess(len(pointer.encode()), 300)
        for part in ("`/autonomous 4h <goal>`", "be autonomous for 4 hours", self.SKILL,
                     "follow it to the end of the run"):
            self.assertIn(part, " ".join(pointer.split()), part)

    def test_new_projects_name_the_skill_in_their_rules_list(self):
        rules = text("template/CLAUDE.md").split("# How we work", 1)[1]
        self.assertNotIn("autonomy.md", rules)
        self.assertIn(self.SKILL, rules)

    def test_the_core_rules_stay_under_45000_bytes(self):
        # A guard against regrowth, not a cap on any one rule (entry 45).
        total = sum(len((ROOT / src).read_bytes()) for src, _ in self.core_rules())
        self.assertLessEqual(total, 45_000)

    def test_the_rule_keeps_its_stop_list(self):
        rule = text(self.RULE)
        self.assertIn("## The stop list", rule)
        stop = " ".join(rule.split("## The stop list", 1)[1].split("\n## ", 1)[0].split())
        for item in ("deleting", "force-pushing", "public", "money", "paid call",
                     "secrets", "CI is not green on that pull request",
                     "A local gate the run ran itself never counts", "CI off",
                     "slice gate", "approving the phase plan",
                     "ADR that limits what the user gets", "`asking.md`", "two readings",
                     "a capability", "a new service, dependency or money",
                     "something is not useful", "mark the pull request ready",
                     "`gh pr checks <n> --watch`", "never by polling", "developer's yes", "park the item"):
            self.assertIn(item, stop, item)

    def test_the_rule_caps_retries_and_the_overrun(self):
        during = " ".join(text(self.RULE).split("## During", 1)[1].split("\n## ", 1)[0].split())
        for part in ("same check fails twice", "re-trigger CI more than twice",
                     "Start no new item after it", "30 minutes past the deadline",
                     "in the foreground", "No polling loops"):
            self.assertIn(part, during, part)

    def test_work_for_the_developer_is_skipped(self):
        during = " ".join(text(self.RULE).split("## During", 1)[1].split("\n## ", 1)[0].split())
        self.assertIn("Skip issues labelled `developer`", during)
        self.assertIn("assigned to the developer", during)

    def test_the_rule_names_the_deadline_the_state_file_and_the_report(self):
        rule = text(self.RULE)
        for part in (self.STATE, "deadline", "start_commit", "under 300 words",
                     "/autonomous continue", "the turn waits for all of them"):
            self.assertIn(part, rule, part)

    def test_only_the_developer_starts_the_skill(self):
        skill = text(self.SKILL)
        self.assertTrue(skill.startswith("---\n"), "frontmatter must open the file")
        front = skill.split("---\n", 2)[1]
        self.assertIn("disable-model-invocation: true", front)
        self.assertIn("description:", front)
        self.assertIn("$ARGUMENTS", skill)
        self.assertNotIn(".claude/rules/autonomy.md", skill)

    def test_git_ignores_the_state_file(self):
        root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        subprocess.run(["git", "init", "-q", str(root)], check=True, env=env)
        shutil.copy(ROOT / ".gitignore", root / ".gitignore")
        found = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", self.STATE], env=env)
        self.assertEqual(found.returncode, 0, f"{self.STATE} is not git-ignored")


class TalkingToTheDeveloper(unittest.TestCase):
    # DECISIONS.md entry 21: a developer had to learn the team's ids to answer ("A-5: lift it").
    RULE = ".claude/rules/talking.md"
    BARE_ID = re.compile(r"\bA-(?:N|\d+)\b")

    def test_the_rule_ships_in_core_and_sync_and_fits_the_size_limit(self):
        self.assertIn(("core", "shared", self.RULE), {(m, k, d) for m, k, _, d in ENTRIES})
        self.assertLessEqual(len((ROOT / self.RULE).read_bytes()), lint.MAX_RULE_BYTES)

    def test_the_rule_keeps_its_six_parts(self):
        rule = flat(self.RULE)
        for part in ("The first line is the answer", "At most three points",
                     "Ask one question, last, with the default", "one-word reply",
                     "say in plain words what it is, then give the id",
                     "Anything irreversible or costly is written out",
                     "does not write code, can act on the message", "**Why:**"):
            self.assertIn(part, rule, part)

    def test_it_is_pointed_to_from_working_style_and_the_rules_list(self):
        self.assertIn("`.claude/rules/talking.md`", text(".claude/rules/working-style.md"))
        self.assertIn("- `talking.md`:", text("template/CLAUDE.md"))

    def test_the_assumptions_rule_never_brings_one_by_its_id_alone(self):
        confirm = flat(".claude/rules/assumptions.md").split(
            "## The developer confirms or lifts each one", 1)[1]
        self.assertIn("`talking.md`", confirm)
        self.assertIn("never the id alone", confirm)

    def setup_messages(self):
        """What SETUP.md has Claude show the developer: round 1, the skip path, the summary."""
        guide = text("template/SETUP.md")
        interview = guide.split("\n## 1. Interview\n", 1)[1].split("\n## ", 1)[0]
        return {name: interview.split(f"\n### {name}", 1)[1].split("\n### ", 1)[0]
                for name in ("Round 1 of 2", "When the developer skips the questions",
                             "Round 2 of 2")}

    def test_setup_never_shows_an_assumption_number_without_words(self):
        for name, body in self.setup_messages().items():
            for m in self.BARE_ID.finditer(body):
                before = body[max(0, m.start() - 60):m.start()]
                self.assertTrue(before.endswith("(") and re.search(r"[a-z]{3,}", before),
                                f"{name}: a bare {m.group()} near ...{before}")
        self.assertIn("`.claude/rules/talking.md`", self.setup_messages()["Round 2 of 2"])
        self.assertIn("`.claude/rules/talking.md`", self.setup_messages()["Round 1 of 2"])


class TrialRunFixes(unittest.TestCase):
    # DECISIONS.md entry 22: what a real run on a fresh project got wrong.
    AUTONOMY = ".claude/skills/autonomous/SKILL.md"  # entry 45: the rule moved into the skill
    SKILL = AUTONOMY
    OPS_README = "ops/README.md"

    def section(self, rel, heading):
        return " ".join(text(rel).split(f"## {heading}", 1)[1].split("\n## ", 1)[0].split())

    def test_autonomy_splits_the_work_into_pull_requests_before_starting(self):
        start = self.section(self.AUTONOMY, "Start")
        for part in ("Split the goal into pull requests before any work starts",
                     "about 1,000 added lines", "the tests apart from the code",
                     "Never let a branch grow past the limit"):
            self.assertIn(part, start, part)
        self.assertEqual(flat(self.SKILL).count("Split the goal"), 1)  # written once
        self.assertLess(start.index("Split the goal"), start.index("Then start."))

    def test_the_report_has_a_fixed_shape_and_budgets_within_the_cap(self):
        end = self.section(self.AUTONOMY, "End")
        for part in ("under 300 words", "`.claude/rules/talking.md`", "Count the words before sending"):
            self.assertIn(part, end, part)
        shape = text(self.SKILL).split("in exactly this shape:", 1)[1].split("```", 2)[1]
        budgets = [int(n) for n in re.findall(r"at most (\d+) words", shape)]
        self.assertEqual(len(budgets), 5, shape)
        self.assertLessEqual(sum(budgets), 300 - 10)  # room for the continue phrase
        for part in ("Done", "Decided for you", "Parked", "Next", "/autonomous continue"):
            self.assertIn(part, shape, part)
        self.assertIn("`.claude/rules/talking.md`", text(self.SKILL))

    def test_a_skipped_check_is_never_green(self):
        stop = self.section(self.AUTONOMY, "The stop list")
        self.assertIn("nor does a check that was skipped or never ran", stop)
        self.assertIn("a change CI skips by design, park the pull request", stop)

    def test_claims_about_the_developer_come_only_from_this_project(self):
        architect = flat(".claude/agents/architect.md")
        self.assertIn("come only from this project's `docs/direction.md` or a registered "
                      "assumption", architect)
        self.assertIn("never from other projects, memory or the machine", architect)
        critic = flat(".claude/agents/critic.md")
        self.assertIn("A claim about the developer", critic)
        self.assertIn("One drawn from another project, memory or the machine is blocking", critic)

    def test_a_stacked_pull_request_is_retargeted_before_its_base_is_deleted(self):
        git = flat(".claude/rules/git.md")
        self.assertIn("Before merging with `--delete-branch`, retarget every open pull request", git)
        self.assertIn("`gh pr edit <n> --base main`", git)
        self.assertLessEqual(len((ROOT / ".claude/rules/git.md").read_bytes()), lint.MAX_RULE_BYTES)

    def test_work_lands_as_it_finishes(self):
        # DECISIONS.md entry 60.
        git = flat(".claude/rules/git.md")
        self.assertIn("A finished unit merges before anything is built on it, and the next one starts "
                      "from `main`. No branch collects several units.", git)
        skill = flat(self.AUTONOMY)
        self.assertIn("Merge each finished pull request the stop list lets you merge before you start "
                      "the next item", skill)
        self.assertIn("in the order to merge them", skill)

    def test_the_number_of_agents_is_set_and_checks_take_turns(self):
        git = flat(".claude/rules/git.md")
        self.assertIn("one agent for every three cores of this machine, rounded up, from two to six; "
                      "the developer's own number, in `constraints.md`, wins", git)
        self.assertIn("as many as `git.md` allows at once", flat(self.AUTONOMY))
        self.assertIn("`python3 tools/gate_step.py <seconds> -- <command>`", flat(".claude/agents/ops.md"))

    def ci_block(self):
        return text(self.OPS_README).split("```yaml\n", 1)[1].split("```", 1)[0]

    def test_the_ci_starter_never_filters_by_path(self):
        # A path-filtered workflow reports no check, so a docs-only pull request never merges.
        block = self.ci_block()
        self.assertNotIn("paths", block)
        self.assertIn("if: steps.scope.outputs.code == 'true'", block)
        self.assertIn("Never filter the trigger by path", flat(".claude/agents/ops.md"))

    def test_the_ci_scope_step_skips_docs_and_fails_closed(self):
        script = "\n".join(line[10:] for line in
                           self.ci_block().split("run: |\n", 1)[1].split("\n      #", 1)[0].splitlines())
        root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        origin, clone = root / "origin", root / "clone"

        def git(cwd, *args):
            subprocess.run(["git", "-C", str(cwd), *args], check=True, env=env, capture_output=True)

        def commit(path, message):
            (clone / path).parent.mkdir(parents=True, exist_ok=True)
            (clone / path).write_text(message)
            git(clone, "add", "-A")
            git(clone, "commit", "-qm", message)

        def scope(base):
            out = root / "out"
            out.write_text("")
            run = subprocess.run(["bash", "-e", "-c", script], cwd=clone, capture_output=True,
                                 env={**env, "BASE": base, "GITHUB_OUTPUT": str(out)})
            return run.returncode, out.read_text().strip()

        origin.mkdir()
        git(origin, "init", "-q", "-b", "main")
        (origin / "app.js").write_text("a")
        git(origin, "add", "-A")
        git(origin, "commit", "-qm", "init")
        subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True, env=env)
        git(clone, "checkout", "-qb", "docs")
        commit("docs/guide.md", "docs")
        commit("NOTES.md", "notes")
        self.assertEqual(scope("main"), (0, "code=false"))
        commit("app.js", "code")
        self.assertEqual(scope("main"), (0, "code=true"))
        self.assertEqual(scope(""), (0, "code=true"))  # not a pull request: run everything
        self.assertNotEqual(scope("missing")[0], 0)  # no base to diff: the check fails


class DecidingAndAsking(unittest.TestCase):
    # DECISIONS.md entry 24 and issues #2, #4, #5, #7, #13.
    HISTORY = {"DECISIONS.md", "CHANGELOG.md"}  # they quote the old wording on purpose

    def test_the_old_phase_0_gate_is_gone_everywhere(self):
        # Issue #7: "argue with at least two decisions" counted arguments, not a yes.
        old = re.compile(r"argu\w*\s+with\s+at\s+least\s+two", re.I)
        hits = [rel for rel in repo_files() - self.HISTORY
                if rel.endswith(".md") and old.search(" ".join(text(rel).split()))]
        self.assertFalse(hits, hits)

    def test_each_phase_0_adr_waits_for_the_developers_yes(self):
        rule = " ".join(text(".claude/rules/agents.md").split("## Phase 0 is the foundation only\n", 1)[1]
                        .split("\n## ", 1)[0].split())
        for part in ("the developer's yes on each ADR", "rejected options in plain words (`talking.md`)",
                     "Only that yes moves an ADR from proposed to accepted", "No feature code until all are"):
            self.assertIn(part, rule, part)
        brief = " ".join(text("template/CLAUDE.md").split("## Phase 0 brief\n", 1)[1]
                         .split("\n---\n", 1)[0].split())
        for part in ("the options it rejected", "`.claude/rules/talking.md`",
                     "from proposed to accepted only with that yes",
                     "every ADR Phase 0 rests on is accepted and the critic has reviewed"):
            self.assertIn(part, brief, part)
        self.assertIn("never accept one yourself", flat(".claude/agents/architect.md"))
        self.assertIn("A Phase 0 ADR marked `accepted` with no yes", flat(".claude/agents/critic.md"))
        stop = " ".join(text(".claude/skills/autonomous/SKILL.md").split("## The stop list", 1)[1]
                        .split("\n## ", 1)[0].split())
        self.assertIn("accepting a Phase 0 ADR", stop)

    def test_the_readme_says_what_asking_md_says(self):
        # Issue #13: the README promised a team that "asks you first"; the rule says decide
        # by default and ask only the developer's calls.
        readme = flat("README.md")
        self.assertNotIn("asks you first", readme)
        for part in ("decides in writing", "asks you only the calls that are yours",
                     "shows you every default it chose"):
            self.assertIn(part, readme, part)
        self.assertIn("Make the call, and state it as a default", flat(".claude/rules/asking.md"))
        self.assertIn("They ask you only the calls that are yours", readme)

    def test_asking_and_talking_agree_on_one_question_at_a_time(self):
        # Entry 45: asking.md said two questions at a time while talking.md said one.
        asking = flat(".claude/rules/asking.md")
        self.assertNotIn("two questions", asking)
        self.assertIn("one question at a time as `talking.md` says", asking)
        self.assertIn("At most one question, at the end", text(".claude/rules/talking.md"))

    def test_setup_reuses_an_existing_decision_log_page(self):
        # Issue #2: an adopted project with its own log page got a second one, same title.
        step = " ".join(text("template/SETUP.md").split("\n## 5. Decision log\n", 1)[1]
                        .split("\n## ", 1)[0].split())
        self.assertTrue(step.startswith("**A project that already publishes a decision log page**"))
        for part in ("reuse that link", "publish no new page for the log",
                     "a page for the project's own log stays as it is", "`STATUS_PAGE_URL`"):
            self.assertIn(part, step, part)

    def test_the_rules_have_a_place_for_a_projects_own_log_and_folders(self):
        # Issues #4 and #5: decisions about running a project, and folders the template
        # does not know, are named in a rule file the project owns.
        decisions = flat(".claude/rules/decisions.md")
        self.assertIn("Decisions about running the project rather than building it", decisions)
        self.assertIn("names that file and who writes it in `constraints.md`", decisions)
        ownership = flat(".claude/rules/ownership.md")
        self.assertIn("A project's own folders", ownership)
        self.assertIn("in a rule file the project owns, such as `constraints.md`", ownership)
        for rel in (".claude/rules/decisions.md", ".claude/rules/ownership.md",
                    ".claude/rules/agents.md"):
            self.assertLessEqual(len((ROOT / rel).read_bytes()), lint.MAX_RULE_BYTES, rel)

class TheUsersWords(unittest.TestCase):
    def test_no_shipped_rule_attributes_dated_words_to_the_developer(self):
        # Issue #37: in a project, "the developer" is its user. A dated quote of "the
        # developer" in a shipped file reads as something that user said. Only
        # docs/direction.md holds the developer's words, and it ships empty.
        date = re.compile(r"\b20\d\d-\d\d-\d\d\b")
        hits = []
        for _, _, src, _ in ENTRIES:
            if not src.endswith(".md") or src.startswith("docs/research/"):
                continue
            for para in text(src).split("\n\n"):
                if "developer" in para.lower() and date.search(para):
                    hits.append(f"{src}: {para.strip()[:80]}")
                if re.search(r"\*\*Why:\*\* the developer", para):
                    hits.append(f"{src}: {para.strip()[:80]}")
        self.assertFalse(hits, "dated or unscoped words given as the developer's:\n" + "\n".join(hits))

class Assumptions(unittest.TestCase):
    def test_every_agent_ends_its_report_with_its_assumptions(self):
        agents = [src for _, _, src, _ in ENTRIES if "/.claude/agents/" in f"/{src}"]
        self.assertTrue(agents)
        missing = [a for a in agents if "`Assumptions I added:" not in text(a)]
        self.assertFalse(missing, f"no 'Assumptions I added' line: {missing}")

    def test_the_register_ships_empty_and_its_format_has_every_field_lint_checks(self):
        root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        (root / "docs").mkdir()
        shutil.copy(ROOT / lint.REGISTER, root / lint.REGISTER)
        self.assertEqual(lint.register(root), [], "the format example is not an entry")
        example = text(lint.REGISTER).split("```markdown", 1)[1].split("```", 1)[0]
        for key in lint.ENTRY_FIELDS + ("Decided",):
            self.assertIn(f"\n{key}: ", example, key)
        self.assertTrue(lint.ENTRY.match(example.strip().splitlines()[0].replace("A-N", "A-1")))

    def test_the_shipped_text_cites_no_numbered_assumption(self):
        # Shipped rules and docs show the id as A-N; a numbered one would be cited from a
        # register the project does not have, and fail its lint.
        hits = [src for _, _, src, _ in ENTRIES if src.endswith(".md") and lint.A_ID.search(text(src))]
        self.assertFalse(hits, hits)



class ShippingASlice(unittest.TestCase):
    # DECISIONS.md entry 27: no real run had shipped a slice past the developer's machine.
    # The deploy runbook, the try-it checklist and the live check make slice 1 "shipped".
    DONE = ".claude/rules/done.md"
    OPS = ".claude/agents/ops.md"
    TESTER = ".claude/agents/tester.md"

    def section(self, rel, heading):
        return " ".join(text(rel).split(f"## {heading}", 1)[1].split("\n## ", 1)[0].split())

    def test_done_says_what_shipped_means_for_slice_1(self):
        tried = self.section(self.DONE, "A slice is done when the developer has tried it")
        for part in ("**try-it checklist**", "three to six steps", "what they should see",
                     "`talking.md`", "park the try"):
            self.assertIn(part, tried, part)
        shipped = self.section(self.DONE, "Slice 1 is shipped when it is live and checked")
        for part in ("**deploy runbook**", "`ops/deploy.md`", "deployment-model ADR",
                     "the developer's own steps first", "undo a bad deploy", "costs a month",
                     "local-only", "**live check**", "must-not-break behaviour",
                     "`live-check.md`", "`Ships when:`", "so their part takes minutes"):
            self.assertIn(part, shipped, part)
        self.assertLessEqual(len((ROOT / self.DONE).read_bytes()), lint.MAX_RULE_BYTES)

    def test_ops_writes_the_runbook_with_the_developers_part_first(self):
        runbook = self.section(self.OPS, "The deploy runbook, before slice 1's gate")
        order = ("**Your part, by hand:**", "**What the session does:**",
                 "**Check it worked:**", "**Undo a bad deploy:**", "**What it costs a month:**")
        places = [runbook.index(part) for part in order]
        self.assertEqual(places, sorted(places), runbook)
        for part in ("`ops/deploy.md`", "deployment-model ADR", "never into the chat",
                     "local-only", "same network", "minutes", "live check"):
            self.assertIn(part, runbook, part)
        self.assertIn("deploy runbook", text(self.OPS).split("\n---\n", 1)[0])

    def test_the_ops_readme_carries_the_runbook_format(self):
        readme = text("ops/README.md")
        self.assertIn("deploy.md ", readme.split("## Layout", 1)[1].split("```", 2)[1])
        block = readme.split("## The deploy runbook", 1)[1].split("```markdown\n", 1)[1]
        block = block.split("```", 1)[0]
        headings = re.findall(r"^## (.+)$", block, re.M)
        self.assertEqual(headings, ["Your part, by hand", "What the session does", "Check it worked",
                                    "Undo a bad deploy", "What it costs a month"])

    def test_the_tester_writes_the_checklist_and_the_live_check(self):
        tester = flat(self.TESTER)
        self.assertIn("**The try-it checklist**", tester)
        self.assertIn("**the live check**", tester)
        checklist = self.section(self.TESTER, "The try-it checklist")
        for part in ("`try-it.md`", "three to six", "You should see:", "talking.md",
                     "must-not-break", "you never mark it tried"):
            self.assertIn(part, checklist, part)
        live = self.section(self.TESTER, "The live check")
        for part in ("first deploy", "`ops/deploy.md`", "The address answers",
                     "must-not-break behaviour works there", "`live-check.md`",
                     "not shipped until the check passes", "the main session runs it",
                     "never joins the suite"):
            self.assertIn(part, live, part)

    def test_the_builder_keeps_the_app_ready_for_the_runbook(self):
        ready = self.section(".claude/agents/builder.md", "Ready to ship")
        for part in ("`ops/deploy.md`", "one command", "`README.md`", "`.env.example`"):
            self.assertIn(part, ready, part)

    def test_the_slice_template_says_when_it_ships(self):
        claude = text("template/CLAUDE.md")
        block = claude.split("### Slice N. <name>", 1)[1].split("```", 1)[0]
        self.assertIn("\nShips when: ", block)
        ships = " ".join(block.split("\nShips when: ", 1)[1].split("\n\n", 1)[0].split())
        for part in ("deploy runbook", "live check", "try-it checklist", "local-only"):
            self.assertIn(part, ships, part)
        self.assertIn("`Ships when:`", PhaseZero().brief())

    def test_autonomy_parks_the_deploy_but_prepares_the_rest(self):
        stop = self.section(".claude/skills/autonomous/SKILL.md", "The stop list")
        for part in ("a deploy", "deploy runbook", "try-it checklist", "local run",
                     "so their part takes minutes"):
            self.assertIn(part, stop, part)

    def test_a_deploy_goes_out_from_main(self):
        deploy = self.section(".claude/rules/git.md", "A deploy goes out from main")
        for part in ("`main`'s last commit", "never from a branch", "`ops/deploy.md`"):
            self.assertIn(part, deploy, part)

class V0(unittest.TestCase):
    # DECISIONS.md entry 37: Phase 0 ends with a running v0, and every pull request keeps it running.
    def section(self, rel, heading):
        return " ".join(text(rel).split(f"## {heading}", 1)[1].split("\n## ", 1)[0].split())

    def test_the_phase_0_brief_ends_with_v0_and_a_two_line_try_it(self):
        brief = PhaseZero().brief()
        v0 = brief.split("**v0, the last step:**", 1)[1].split(" - ", 1)[0]
        for part in ("one command", "one real screen", "hard-coded data is fine", "deployment model",
                     "minutes-long step", "must-not-break test", "planted bug", "v0 check"):
            self.assertIn(part, v0, part)
        self.assertIn("two-line try-it", brief)
        self.assertIn("set **Try it:** to v0's address", brief)

    def test_the_phase_plan_opens_with_a_v0_line_and_the_status_says_where_to_try(self):
        claude = text("template/CLAUDE.md")
        block = claude.split("```markdown\n", 1)[1].split("```", 1)[0]
        self.assertLess(block.index("v0: "), block.index("### Slice N. <name>"))
        status = claude.split("## Current phase\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("\n**Try it:** ", status)
        self.assertLess(status.index("**Try it:**"), status.index("**Next:**"))

    def test_the_rules_keep_v0_running(self):
        phase0 = self.section(".claude/rules/agents.md", "Phase 0 is the foundation only")
        self.assertIn("ends with **v0**", phase0)
        self.assertIn("iterates on v0, keeps it running", flat(".claude/rules/agents.md"))
        done = self.section(".claude/rules/done.md", "v0 keeps running")
        for part in ("**v0 check**", "one command", "breaks the running version is not done",
                     "**Try it:**", "two-line try-it"):
            self.assertIn(part, done, part)
        for rel in (".claude/rules/agents.md", ".claude/rules/done.md"):
            self.assertLessEqual(len((ROOT / rel).read_bytes()), lint.MAX_RULE_BYTES, rel)

    def test_the_agents_build_check_and_run_v0(self):
        builder = self.section(".claude/agents/builder.md", "v0, Phase 0's last step")
        for part in ("one command", "`README.md`", "`v0:`", "hard-coded data is fine",
                     "deployment-model ADR", "breaks v0 is not done"):
            self.assertIn(part, builder, part)
        self.assertIn("**The v0 check**", flat(".claude/agents/tester.md"))
        self.assertIn("against v0", self.section(".claude/agents/tester.md", "The one thing that must not break"))
        self.assertIn("`v0:` line", flat(".claude/agents/architect.md"))
        self.assertIn("first version for v0", flat(".claude/agents/ops.md"))


class Writing(unittest.TestCase):
    # DECISIONS.md entry 32: every document opens with the TLDR block, within a word budget.
    RULE = ".claude/rules/writing.md"
    LABELS = ("**TLDR.**", "**Your call:**", "**Next:**")

    def test_the_rule_ships_shared_short_and_listed(self):
        self.assertIn(("core", self.RULE), {(m, d) for m, kind, _, d in ENTRIES if kind == "shared"})
        self.assertLess(len((ROOT / self.RULE).read_bytes()), 3000)
        self.assertIn("`writing.md`", text("template/CLAUDE.md"))
        rule = flat(self.RULE)
        for label in self.LABELS:
            self.assertIn(label, rule)
        for budget in ("| ADR | 350 |", "| Spec | 600 per flow |", "| Critic or security review | 400 |",
                       "500 Shallow, 900 Medium, 1,500 Deep", "| Research request | 250 |",
                       "| Research decision | 200 |", "| Engineering spec | 600 |", "| Agent report | 300"):
            self.assertIn(budget, rule)

    def test_each_format_opens_with_the_block_and_names_its_budget(self):
        for rel, budget, copies in [("docs/adr/README.md", "350 words", 1),
                                    ("docs/specs/README.md", "600 words", 1),
                                    ("docs/reviews/README.md", "400 words", 1),
                                    ("docs/security/README.md", "400 words", 1),
                                    ("docs/research/README.md", "1,500 words", 3),
                                    (".claude/agents/100x-engineer.md", "600 words", 1)]:
            body = text(rel)
            for label in self.LABELS:
                self.assertEqual(body.count("> " + label), copies, (rel, label))
            self.assertIn(budget, flat(rel), rel)
            self.assertIn("writing.md", body, rel)
        self.assertIn("writing.md", text("docs/engineering/README.md"))

    def test_the_agents_that_write_them_point_at_the_rule(self):
        for agent in ("architect", "product", "researcher", "critic", "security", "100x-engineer",
                      "builder", "tester", "designer", "art-director"):
            self.assertIn("`.claude/rules/writing.md`", flat(f".claude/agents/{agent}.md"), agent)


class Workspace(unittest.TestCase):
    # Issue #6, DECISIONS.md entry 40: one template, a block per kind of project.
    MARKERS = ("<!-- PRODUCT -->", "<!-- /PRODUCT -->", "<!-- WORKSPACE -->", "<!-- /WORKSPACE -->")

    def render(self, rel, kind):
        return bp.variant(rel.split("/")[-1], (ROOT / rel).read_bytes(), kind).decode()

    def setup(self):
        return text("template/SETUP.md").split("\n## A workspace instead of a product\n", 1)[1] \
            .split("<!-- /WORKSPACE -->", 1)[0]

    def test_a_workspace_gets_workstreams_a_log_and_built_parts_and_no_mvp(self):
        claude = self.render("template/CLAUDE.md", "workspace")
        flat_claude = " ".join(claude.split())
        for part in ("## The workstreams", "| Workstream | What it is | Cadence | Where its files live |",
                     "{{WORKSTREAMS}}", "## The decision log", "`plan/DECISIONS.md`",
                     "TLDR block", "## Built parts", "{{BUILT_WORKSTREAMS}}", "\nv0: ",
                     "\nShips when: ", "## Current phase", "**Next:**", "# How we work",
                     "A workspace instead of a product"):
            self.assertIn(part, claude if part.startswith("\n") else flat_claude, part)
        for part in ("## The MVP", "{{CORE_LOOP}}", "{{MVP_MUST_DO}}", "## Phase 0 brief",
                     "## Phases", "{{HARDEST_TECHNICAL_QUESTION}}", "<!-- PRODUCT", "<!-- /WORKSPACE"):
            self.assertNotIn(part, claude, part)
        self.assertNotIn("\n\n\n", claude)

    def test_a_product_gets_the_template_as_before(self):
        claude = self.render("template/CLAUDE.md", "product")
        self.assertNotIn("## The workstreams", claude)
        self.assertNotIn("## Built parts", claude)
        self.assertNotIn("A workspace instead", " ".join(claude.split()))
        self.assertNotIn("\n\n\n", claude)
        for part in ("## The MVP", "## Phase 0 brief", "{{CORE_LOOP}}"):
            self.assertIn(part, claude)
        self.assertNotIn("A workspace instead of a product", self.render("template/SETUP.md", "product"))
        # Every marker opens and closes in pairs, so no block runs on to the end of the file.
        for rel in ("template/CLAUDE.md", "template/SETUP.md"):
            body = text(rel)
            self.assertEqual(body.count(self.MARKERS[0]), body.count(self.MARKERS[1]), rel)
            self.assertEqual(body.count(self.MARKERS[2]), body.count(self.MARKERS[3]), rel)

    def test_setup_asks_a_workspace_at_most_four_questions_and_the_pace_only_when_built(self):
        questions = SetupGuide.table(self.setup())
        self.assertLessEqual(len(questions), 4)
        self.assertIn("never more than four", " ".join(self.setup().split()))
        asked = {q[1].split(":**", 1)[0].strip("*") for q in questions}
        for topic in ("What it runs", "The workstreams", "What is built"):
            self.assertIn(topic, asked)
        pace = next(q for q in questions if q[1].startswith("**The pace"))
        self.assertTrue(pace[-1].startswith("only when something is built"), pace)

    def test_setup_makes_one_epic_per_workstream_and_the_log(self):
        body = " ".join(self.setup().split())
        for part in ("one epic per workstream", "-t epic", "`plan/DECISIONS.md` with entry 1",
                     "TLDR block", "Step 4b"):
            self.assertIn(part, body, part)


class UiDefaults(unittest.TestCase):
    # DECISIONS.md entry 43: a design contract per screen, and the habits generated screens fall into.
    RULE = ".claude/rules/ui-defaults.md"
    CONTRACTS = "design/contracts/README.md"

    def test_the_rule_and_the_contract_template_ship_with_the_ui_module(self):
        shared = {(m, d) for m, kind, _, d in ENTRIES if kind == "shared"}
        for rel in (self.RULE, self.CONTRACTS):
            self.assertIn(("ui", rel), shared)
        self.assertLess(len((ROOT / self.RULE).read_bytes()), 3000)
        self.assertIn("- `ui-defaults.md`:", text("template/CLAUDE.md"))

    def test_the_rule_names_each_habit_and_both_defects(self):
        rule = flat(self.RULE)
        for habit in ("icon, a title and a line of text", "charts that decorate", "nested inside panels",
                      "gradient", "glass", "pills", "same animation", "inert control",
                      "`.claude/rules/i18n.md`", "majles-allow", "**Why:**",
                      "one side of a rounded card", "glows", "no blur", "label over every heading",
                      "bounces", "letters join gets letter-spacing 0", "## Check these on the render",
                      "4.5:1", "under 1.5 for a script that sets taller"):
            self.assertIn(habit, rule)

    def test_the_contract_template_has_the_block_and_every_section(self):
        body = text(self.CONTRACTS)
        for label in Writing.LABELS:
            self.assertEqual(body.count("> " + label), 1, label)
        for heading in ("## Purpose", "## Composition", "## Type and colour roles", "## Phone and desktop",
                        "## Languages and direction", "## States", "## Finished when"):
            self.assertIn("\n" + heading + "\n", body, heading)
        self.assertIn("`design/contracts/`", text("design/README.md"))

    def test_the_designer_and_the_critic_name_the_contract_and_the_rule(self):
        for agent in ("designer", "critic"):
            body = flat(f".claude/agents/{agent}.md")
            self.assertIn("design/contracts/", body, agent)
            self.assertIn("`.claude/rules/ui-defaults.md`", body, agent)
        designer = flat(".claude/agents/designer.md")
        for phrase in ("two or three directions", "persuade", "no invented metrics", "a user can reach",
                       "fonts loaded", "what you did not check"):
            self.assertIn(phrase, designer)
        self.assertIn("Invented substance", flat(".claude/agents/critic.md"))


class QualityBar(unittest.TestCase):
    # DECISIONS.md entries 57 and 58: the developer's bar, two verdicts, one part loved first.
    AGENT = ".claude/agents/art-director.md"

    def test_the_bar_is_the_developers_and_the_judge_never_writes_it(self):
        self.assertIn(("ui", "once", "art-direction/bar.md", "art-direction/bar.md"), ENTRIES)
        self.assertIn("Owner: **main session**", text("art-direction/bar.md"))
        self.assertIn("you never edit it", flat(self.AGENT))
        self.assertIn("## Proposed", text("art-direction/bar.md"))
        self.assertIn("nobody else edits it", flat(".claude/rules/quality-bar.md"))
        self.assertIn("`bar.md`: main session", text(".claude/rules/ownership.md"))

    def test_there_are_two_verdicts_and_no_approval_with_changes(self):
        self.assertIn("Verdict: Approved | Sent back\nStage: design | built\n", text("art-direction/README.md"))
        self.assertIn('"Approved with changes" is not a verdict', flat(self.AGENT))
        for either_way in ("Approve what they will reject", "Send back what they would love"):
            self.assertIn(either_way, flat(self.AGENT))
        self.assertIn("v0, and a fix that restores an approved look, need none", flat(".claude/rules/quality-bar.md"))
        self.assertIn("there is no approval with changes", flat(".claude/rules/quality-bar.md"))

    def test_the_designer_and_the_critic_work_to_the_bar(self):
        for agent in ("designer", "critic"):
            self.assertIn("`art-direction/bar.md`", flat(f".claude/agents/{agent}.md"), agent)

    def test_the_best_part_is_planned_tried_and_checked(self):
        self.assertEqual(text("template/CLAUDE.md").count("Best part: (slice 1)"), 2)  # product and workspace
        for rel in (".claude/agents/architect.md", ".claude/agents/critic.md", ".claude/rules/agents.md",
                    "docs/status/README.md"):
            self.assertIn("best-part.md", text(rel), rel)
        for part in ("`Liked: d-N`", "`Waived: d-N`", "silence is not a yes", "majles try-check best-part"):
            self.assertIn(part, flat(".claude/rules/best-part.md"))

    def test_the_two_rules_stay_short(self):
        for rel in (".claude/rules/quality-bar.md", ".claude/rules/best-part.md"):
            self.assertLess(len((ROOT / rel).read_bytes()), 2500, rel)


if __name__ == "__main__":
    unittest.main()
