# Maintaining Majles

The starting point for every new product. It provides an
agent team (architect, product, designer, art director, builder, tester, critic, security,
ops, researcher), a research protocol that runs only what blocks, working rules, and an architecture decision
log with a published page generated from the repo. There is no stack and no
product code; those are the first decisions of each project.

It is also how projects stay current. The files a project *shares* with the
template are updated by one reviewed command. Everything else belongs to the
project.

## Starting a new project

```bash
export MAJLES_ROOT=~/projects       # where your projects live; default: the current directory
majles new <project-slug>           # creates $MAJLES_ROOT/<project-slug>
cd "$MAJLES_ROOT/<project-slug>"
claude
```

The projects root is `--root` if given, else `$MAJLES_ROOT`, else the current
directory. `new`, `sync --all` and `research-find` use it. A path given to `new`
that contains a slash, or is absolute, is used as is. The project's name, the
slug or the path's last part, must be lowercase letters and digits with single
hyphens between words; `new` refuses anything else before it writes a file.

Then say **"set up this project"** and describe it, in as much or as little
detail as you have. Claude shows what it understood from what you said and
asks at most four questions, always including the pace (a week or a month),
whether you already know how it should be built, and where the code lives (GitHub,
another host, or this computer only). Then it confirms one summary
with you, with the account facts it read from your machine, and does the setup
below.

`majles new` copies only what a project ships with. This file, `majles/`
and `optional/` stay here. It also writes `.majles.json`, which records what
the project received, and is how it stays in step with the template later.

Install `majles` with `pipx install majles` or `uv tool install majles` (or
`pip install .` from a checkout). From a checkout, reinstall after every pull with
`uv tool install --force <checkout>` (or `pipx install --force <checkout>`). uv keys
its build cache for a local path on files it is told to watch, and by default that is
only `pyproject.toml`, `setup.py` and `setup.cfg`, so an edited `.py` file with the same
version was once installed stale (`majles board` missing from a `0.1.0rc1`).
`[tool.uv] cache-keys` in `pyproject.toml` adds `majles/**/*.py`, the manifest, the
template, `.claude/` and the git commit; keep the defaults in it, and add a key when a
new folder is shipped. If an install still looks stale, add `--reinstall --no-cache`.
pipx builds fresh with `--force` and has no such cache. Installed, it carries the template for its own version and records
that version in `.majles.json`. To track `main` instead, run it from a checkout
of this repository: put a `majles` on your PATH that runs `python3 -m majles`
from it (for example a one-line shell script), or run `python3 -m majles` from
the checkout itself. Run from a checkout, it reads the checkout's committed
HEAD and records the commit. The SessionStart hook calls `majles check`, or
`python3 -m majles check` when majles is only on `PYTHONPATH`. With neither, it
says in one line that update notices are off.

## Keeping projects up to date

A project **shares** the agents, most rules, the `docs/` READMEs and the
renderer with the template. It **owns** `CLAUDE.md`, `README.md`,
`constraints.md`, its settings, and anything it creates.
`majles/manifest.txt` is the full list.

When the template changes, each project's next session opens with a notice
that updates are available. Nothing changes until you ask:

```bash
majles sync                  # preview this project's update: what changes, +/- lines
majles sync --diff           # the same, with full diffs
majles sync --apply          # write it; then review with git diff, commit on a branch, open a PR
majles sync --all            # preview every project under the projects root
majles sync --all --apply    # update them all; each still needs its own commit
```

If a project has edited a shared file, sync reports a **conflict** and leaves
that file alone, while everything else still updates. Resolve it one of two
ways:

- `--take <path>` replaces the project's edit with the template's version.
- `majles detach <path>` makes the file the project's own, and sync skips it
  from then on. It works on a file the project deleted, which then stays gone;
  sync names it for a deleted file instead of the generic advice (#3).

The project's recorded version does not advance while a conflict stands, so the
notice keeps appearing until the conflict is resolved.

The preview opens with **what's new for the project**: the `CHANGELOG.md` sections after
its recorded version, up to the installed one, each entry cut to its bold lead, then
**Steps only you can do**, then the files. Run from a checkout, `## Unreleased` is
included while the project is behind HEAD. A project whose version this Majles cannot
read (a commit from another checkout, or from before the rename) is told so. Sync also
offers adopt's session-start hook merge when the project's own settings lack the hook
(`majles/whatsnew.py`).

Sync only reaches projects that have a `.majles.json`. A project without one
is never touched.

When the template renames a shared file, sync moves it: the old path is removed
and the new one written, provided the project had not edited it. An edited one
is a conflict, resolved the same way.

### Projects made before the rename

Projects made under Majles's earlier name have the lock file under that name,
and a SessionStart hook that calls the old script by path. The CLI still reads
the old lock file when `.majles.json` is missing, and `check` says so. To move
a project over:

```bash
majles migrate [project]   # renames the lock file, and rewrites the old SessionStart hook
majles sync --apply        # moves the renamed rule to .claude/rules/majles.md
```

## Checking research and ADRs

```bash
majles lint [project] [--strict]   # read only; exit 0 when clean, 1 otherwise
majles assumptions [project]       # the register, by status, with each open one's age
majles assumptions --ours A-N ... --why "..."   # close the team's own; or --tried slice-N --said d-N
majles assumptions --all           # list those too; --tidy moves the settled ones to their own file
majles research-find <words...>    # earlier research in every project, newest first
```

`lint` checks the research rules a script can check. Every open request (a
`request.md` with no `findings.md` yet) needs `Depth:` and `Blocks:` in its
header, one depth, at most 4 questions, and a `Changes:` line under each. There
are at most 4 open requests. Every task with findings has a `decision.md`.
Every ADR has a `Status:` and a `Research:` line, and an accepted one dated
after 2026-10-22 has `Needed by: slice N`, and no slice needs more than five.
`CLAUDE.md` should not still carry the Phase 0 brief once an ADR is accepted,
and stays under 16 KB, with no rule over 5 KB, since both go with every agent
call. And in a clone with `.githooks/pre-push`, `core.hooksPath` points at it. Completed research is
only checked for its `decision.md`, so a project that predates these rules is
not flooded with findings about work already done.

`lint` also traces each limit to its source (`.claude/rules/assumptions.md`,
`DECISIONS.md` entry 15). A cited `A-N` must be an entry in `docs/assumptions.md`
or `docs/assumptions-settled.md` that is not lifted, and each entry needs `Status:`
(assumed, confirmed, lifted, or ours: the team's call),
`Assumed by:` with a date, `Why:`, `Costs the user:`, `Enforced in:` and
`To lift:`, plus `Decided: d-N` once confirmed or lifted, or the reason and date once ours. One closed
as tried must be named under `## We assumed` in that slice's try file, with the `d-N` in
`docs/direction.md`. Anything else fails.
Three things only warn, and fail under `--strict`: more than ten entries still
`assumed`; a paragraph, list item or table row that says "never", "must", "only" or
"at most" and names no `d-N`, `A-N` or `(team's call)`, in a rule the project wrote
or an ADR; and an `ASSUMPTION(` marker with no `A-N`. A spec is not held to it: it is
full of small rules that are the team's to set (entry 59). Code fences, headings and `**Why:**` paragraphs are skipped; so are
Majles's shared rules, and limits altogether while `SETUP.md` is there. Markers
are found with `git grep` over files git tracks or would track, leaving out
Markdown and `.claude/`. The heuristic is four words on purpose: a false alarm
costs one citation, and a cleverer one would be harder to predict.

`lint` also checks `.claude/rules/writing.md` (`DECISIONS.md` entry 32), once a
project has it. Each ADR, spec, research file, review and engineering spec needs
`**TLDR.**`, `**Your call:**` and `**Next:**` in its first 15 lines, and stays
within its word budget, counted after the block and outside code fences.
READMEs and the backlog are skipped; findings take the depth from `request.md`.
Both warn, and fail under `--strict`. A document git first added before the
commit that added the rule is grandfathered: one `info:` line counts them, and
nothing fails. One `git log` over `docs/` finds the dates; without git nothing
is grandfathered.

With the ui module on, `lint` reads the screens (`majles/uilint.py`, `DECISIONS.md`
entries 43 and 44): inert controls, colours hard-coded outside a token file once one exists,
a side bar on a rounded card, glows, letter-spacing pulled tight, and left or right in CSS
and Tailwind, each with the start or end equivalent (with the i18n module on only, since
`i18n.md` is the rule that asks for start and end). With i18n on, any letter-spacing below
zero counts, because it breaks Arabic joins. It reads the
files git tracks or would track, skipping dependencies, build output, tests, files over
500 KB and the sketches in a top-level `design/` folder (entry 47; a token file there still
counts). A line with `majles-allow`, or below one, is skipped, and so is a line that is only a
comment. A colour built in a template literal and a read such as `style.paddingLeft` are not
found. These warn, and fail under `--strict`.

The session-start hook runs `lint` too, and adds one line to its notice when it
finds anything. Existing projects get this without changing their settings,
because the hook already calls `majles check`.

The board is never off quietly (`DECISIONS.md`, entry 12). While the beads module
is off, or `bd` or `bdui` is not on the `PATH`, the notice carries one more line
naming what is off, with `majles board`. That line looks only at the lock and the
`PATH`, so the hook stays fast, and stays silent while `SETUP.md` is still there.
`majles board` does the full check: `bd` and its version, Node 22 or later, and
beads-ui, each with its install commands for macOS or Linux, and it turns the
beads module on once `bd` is there. It exits 0 only when the whole board works.
`majles board --off` records a no on purpose as `board_declined`, a date, in the
lock (entry 13); with it, the line shows once every 7 days. The date it last showed
is `majles-board-notice` in the git directory, shared by worktrees and never in the
working tree. `majles board` deletes the no once `bd` is there.

The notice also lists every assumption still `assumed` in `docs/assumptions.md`,
oldest first with its age in days, at most five by name and the rest as a count.
Over ten, it says to sort them before asking the developer.
It reads only that file and the settled one.
`BD_VERSION` in `core.py` and `QUEUE_SETUP` in `cli.py` must match `template/SETUP.md`; a test
in `test_template.py` fails when they drift.

`research-find` searches the request titles and "The decision" sections of every
project under the projects root, case-insensitively, for all the words given. Matches
older than 90 days are marked `stale`. The main session runs it before starting
any researcher (`.claude/rules/research.md`).

## Bringing an existing project in

```bash
majles adopt <project> --modules core,ui,i18n,content              # dry run
majles adopt <project> --modules core,ui,i18n,content --apply
```

Adoption sets every shared file to the template's version, adding missing
ones and replacing ones that differ. It never overwrites a file the project
owns. The dry run lists each replacement. Before applying, move anything
project-specific out of those files and into ones the project owns
(`CLAUDE.md`, `constraints.md`, `content/README.md`), or it is lost. The project
is a git repo, so `git diff` shows exactly what adoption changed.

A project's own `CLAUDE.md` is kept, and the template goes beside it as
`CLAUDE.majles.md`; setup merges the two (`SETUP.md`, "An adopted project").
For a kept `.gitignore` and `README.md`, adopt counts the template's patterns and
sections each one lacks and lists the first few (`--diff` lists all). A kept
`.claude/settings.json` gets the session-start hook added, its own entries kept;
if the file is not valid JSON, adopt prints the hook to add by hand. Adopt also says
when the folder is not a git repo yet. Then say "set up this project from SETUP.md" in Claude.

## The plugin for work repos

`plugin/` is a Claude Code plugin, and `.claude-plugin/marketplace.json` at the root
makes this repo its marketplace, so it installs as `majles@majles` (DECISIONS.md, entry
49). It holds no logic: its hooks, `hooks/session-start.sh` and `hooks/pre-bash.sh`, run
`majles work hook session-start` and `majles work hook pre-bash`, and `majles/work.py` and
the git guard in `majles/guard.py` decide the rest. `pre-bash.sh` runs before every Bash
command, so it leaves at once, without Python, when the command has no `git` in it. The rules it adds are
`plugin/work/rules.md`, kept under 1.5 KB by a test, because they go with every call.
Neither folder ships into a project. After changing either, run `claude plugin validate
plugin` and `claude plugin validate .`; to try a change, `majles work setup --from .`
installs from this checkout.

## What setup does

The setup procedure ships with every project as `SETUP.md` (its source is
`template/SETUP.md`), so a project made from the installed package has it too. The
template `CLAUDE.md` points a new session at it, and setup deletes it when done.

## Autonomous mode

When you want Claude to work on its own for a few hours, type this in the project's
Claude Code session:

```
/autonomous 4h finish the sign-in slice
```

The goal is optional; without one, Claude takes whatever the board says is ready. You
can also say it in words: "be autonomous for 4 hours". `/autonomous` is a project skill,
`.claude/skills/autonomous/SKILL.md`, and that file is the whole mode. It loads only
when the mode starts, so sessions that never use it do not carry it.

What it does. Claude writes the deadline, the goal and the commit it started from to
`.majles/autonomy.json` (git ignores it), and says once what it will and will not do.
Before any work starts it splits the goal into pull requests of under about 1,000 added
lines each, opened in order. Then it takes the next ready work from the board, skipping
anything labelled or assigned to you, runs independent pieces as parallel agents and waits for them, and decides
instead of asking you. Every call it makes is written where you will see it: a limit as
an assumption in `docs/assumptions.md`, a choice in the decision record the rules name
for it. An item whose check fails twice is parked, and CI is re-run at most twice per
item. It starts nothing new after the deadline, and stops any agent still running 30
minutes past it.

What it never does. Delete anything it did not make in the run, force-push, publish or
make anything public, spend money or make a paid call you did not approve, or read
secrets. It merges a pull request only when CI on that pull request is green, never on
a local gate it ran itself or a check that was skipped, and with CI off it merges nothing. It marks the pull request
ready when the work is done, then waits once for CI (`gh pr checks <n> --watch`). It never closes a slice
gate, approves the phase plan, accepts an ADR that limits what the user gets, settles
anything `asking.md` says to ask you about (an instruction with two readings, a narrowing
that costs a capability, a service, a dependency or money, or a "this is not useful"), or
does anything else your rules say needs your yes. When the next step needs one of these,
it parks that item with a note and moves on.

At the end you get one report under 300 words, in four parts with a word budget each:
done, with links; decided for you, to confirm or lift; parked, and what each item waits
on; and next. To keep
going, type `/autonomous continue 2h`, or say "continue for 2h".

To leave it truly unattended, run the session in a permission mode that does not stop to
ask before each tool call (Claude Code's auto mode, or the permissions you are happy to
allow). In manual mode a permission prompt waits for you. Claude Code's `/loop` (a prompt
on an interval while the session is open and idle) and `/goal` (more turns until a
condition holds) may help keep a session going; both are optional, untried with this
mode, and the mode does not depend on them.

A project made before this mode gets the rule and the skill at its next `majles sync`.
Its `.gitignore` belongs to the project, so the first run adds `.majles/` to it if the
line is missing.

## What is in here

```
MAINTAINING.md            this guide; stays here
majles/cli.py             new, adopt, enable, disable, sync, check, board,
                          detach, research-find, migrate; `python3 -m majles`
majles/core.py            what every module shares: reading the template, the lock,
                          safe paths, the settings hooks, the board's versions;
                          imports nothing else from majles
majles/doctor.py          `majles doctor`: checks this machine, and the project
                          when run in one
majles/lint.py            `majles lint`, `assumptions` and `placeholders`: the rules
                          a script can check, and the session notice's lint line
majles/tools.py           `majles tools`, and the files sync renders for other
                          agent tools: AGENTS.md, .agents/skills/
majles/usage.py           `majles usage` and `majles resume`: wrap up near the usage
                          limit, and one job that resumes after the reset
majles/work.py            `majles work`: the work rules in a repo made without
                          Majles, switched on from ~/.majles/repos/
majles/bar.py             `majles bar`: added lines that lower the quality bar
majles/guard.py           the plugin's git guard: blocks the git commands that lose
                          work or push to main
majles/worktrees.py       `majles worktrees`: each worktree's size and state, and a
                          safe removal
majles/donecheck.py       `majles done-check`: the evidence a slice or pull request
                          needs before it is called done
majles/trycheck.py        `majles try-check`: the try file a build needs before the
                          developer hears it is ready
plugin/                   the Claude Code plugin for work repos; never shipped
.claude-plugin/           the marketplace that lists the plugin
majles/manifest.txt       every shipped file, as shared or once, by module
majles/test_*.py          tests for the CLI, and checks on the template itself
.githooks/pre-push        refuses pushes to main, then runs pre-push.local
template/CLAUDE.md        template: the product, the MVP, the current phase
template/README.md        template: what it is, and how to run, test and deploy
template/SETUP.md         template: the setup procedure; setup deletes it
CLAUDE.md, README.md      this repo's own, for its maintainers and visitors;
                          never shipped
LICENSE, DECISIONS.md     this repo's own; never shipped
pyproject.toml, setup.py  the package; setup.py copies the manifest's files into
                          the wheel under majles/template/
CHANGELOG.md              what changes in a project at each release
.claude/agents/           architect, product, designer, builder, tester, critic,
                          security, ops, researcher, first-user,
                          art-director
.claude/rules/            decisions, done, asking, assumptions, best-part, tokens,
                          code-organization, ownership, research, agents,
                          working-style, talking, writing, git, majles
                          (shared);
                          constraints, git-account (template)
.claude/skills/           autonomous: the `/autonomous` command (shared)
.claude/settings.json     template: the fallback model, the read-deny for secret
                          files, and the update-notice hook
docs/                     adr, specs, reviews, security, research and status, each
                          with its README; research/backlog.md, direction.md and
                          assumptions.md (templates)
ops/                      deployment, monitoring, backups and runbooks (ops)
design/                   the design system, once researched (ui module)
plan/                     the developer's business plan
tools/render_decisions.py builds the published decision log, with tests
tools/render_status.py    builds the published status page, with tests
tools/statusline.py       the status line: shows plan usage and records it in .majles/
tools/gate_step.py        one step of the pre-push checks: a time limit, and with --alone one at a time
optional/i18n/            languages and right-to-left module
optional/content/         editor agent and content/README.md template
optional/ai/              ai agent, its rule and evals/README.md, for products that call a model
optional/legal/           legal agent and docs/legal/README.md
optional/beads/           the work-queue rule, for Beads (bd) and its local board
bench/                    the benchmark: personas, a runner and scores; never shipped
```

## The benchmark

`bench/` checks the template's behaviour on a real session: it makes a fresh project
from this checkout, plays a scripted developer through setup, Phase 0 and optionally
`/autonomous`, and scores the interview, the ADRs, the plain-words rule, whether v0
starts and the pull request sizes. A real run spends Claude usage (more than $10 at list
price to the end of Phase 0, which includes v0) and never touches GitHub: setup reads `MAJLES_BENCH` as "this computer only". `bench/README.md` says
how to run one, what each check means, and how the dry mode replays a recording in the
tests.

## Changing the template

Make the change on a branch, open a pull request, and merge it. Projects
receive it the next time they sync. Sync reads the committed HEAD of the
checkout `majles` runs from, so keep that checkout on `main` and pull it after
each merge. Projects on the installed package receive it at the next release.

To release, bump `__version__` in `majles/__init__.py`, add a `CHANGELOG.md`
entry that says what changes in a project (written as below), and merge.

### Writing a CHANGELOG entry

`majles sync` shows each entry to the projects behind it, so write it for them:

```markdown
- **What changes in your project, as one bold sentence.** The detail, wrapped over as
  many lines as it needs: which files change, and what a project already set up keeps.
  Your step: the exact thing the developer does by hand, such as the line to add to
  their own `CLAUDE.md`.
```

- The bold lead is all sync shows of the entry, so it must stand alone. A lead that is
  not a sentence runs on to the end of the first sentence; one ending in a colon stops
  there.
- Add a `Your step:` line whenever a project needs a manual change to get the entry: a
  file it owns (`CLAUDE.md`, `settings.json`, `constraints.md`, a CI workflow), or a
  choice only the developer makes. Put it last in the entry, on a line of its own, two
  spaces in. It runs to the end of the entry; a second `Your step:` starts another.
  Sync lists every one under "Steps only you can do", word for word.
- Keep the version headings as `## <version>: ...`. Sync reads the release number before
  the colon; a heading it cannot read is skipped with its entries. The wheel holds only the
files the manifest lists, so a file missing from the manifest never ships.
Build one locally to look with `python3 -m pip wheel . --no-deps -w dist`.

`__version__` is the only place the package's version is written: `pyproject.toml`
reads it, and so do `majles --version` and the lock of a project made from the
package. The plugin shares that version but cannot read it, so a release also bumps
`version` in `plugin/.claude-plugin/plugin.json`; `test_work.py` fails until the two
match. Claude Code keeps every user on the cached plugin until that string changes. A tag is `v` plus that string, so the tag `v0.1.0rc2` goes on the
commit where `majles --version` prints `majles 0.1.0rc2`. Check that before
tagging.

## Cutting a release

Publishing is a GitHub Release, never a local upload. `.github/workflows/release.yml`
runs when a release is published and does three things in order:

1. `build` fails unless the tagged commit is on `main`, and the tag is `v` plus
   `__version__`, and the release's "pre-release" box matches the version (any PEP 440
   pre-release: `a`, `b`, `rc`, `dev` and the other spellings). It runs the tests,
   builds the sdist and the wheel with pinned `build` and `setuptools`, installs the
   wheel in a fresh venv, checks `majles --version` equals the tag's version, runs
   `majles new demo`, and stores the files as one artifact. Nothing is uploaded before
   all of that passes.
2. A pre-release goes to TestPyPI (`publish-testpypi`, environment `testpypi`); a full
   release goes to PyPI (`publish-pypi`, environment `pypi`). `publish-pypi` does not
   run while the repo is private.
3. Each job uploads that same artifact with Trusted Publishing: no PyPI token exists in
   the repo or on GitHub.

PyPI never accepts a filename twice. If a publish job fails and nothing was uploaded,
re-run the job. Only an upload that went through needs a new version.

A failed `build` does use up the version, because Immutable releases locks the tag. The
easy mistake is the "pre-release" box: ticked on a full version, the build refuses it, and
unticking it afterwards starts nothing. That cost 0.6.0. Create a full release from the
command line, where it is off unless asked for:
`gh release create v<version> --target main --title "majles <version>" --notes-file <file>`.

### Dry run: `v0.1.0rc2`

`v0.1.0rc1` was tagged on a commit that has no `release.yml`, so a release on it runs
nothing. The tag stays as it is. The version is `0.1.0rc2` and the dry run is `v0.1.0rc2`:
merge the pull request that adds the workflow, check that `majles --version` on `main`
prints `majles 0.1.0rc2`, then
`gh release create v0.1.0rc2 --target main --prerelease`.

While the repo is private, the TestPyPI dry run has no approval step: GitHub's required
reviewers work only on public repos on the Free plan, so the `testpypi` environment cannot
hold the job, and it uploads as soon as `build` passes. That is acceptable for TestPyPI.
It is why `publish-pypi` refuses to run while the repo is private.

### One-time setup

An environment must exist, with its rules, before the first release that uses it. A
missing one is created by the first run with no protection at all.

- test.pypi.org: `majles` is free there, so add a pending publisher (Your account,
  Publishing): owner, repository `majles`, workflow `release.yml`, environment `testpypi`.
- pypi.org: `majles` exists (0.0.1), so open the project's own Publishing settings and add
  the trusted publisher: owner, repository `majles`, workflow `release.yml`, environment
  `pypi`.
- GitHub, Settings, Environments: create `testpypi` (no reviewer is possible while the
  repo is private). Create `pypi` only after the repo is public, as in the launch order.
- GitHub, Settings: turn on Immutable releases. With it on, a release whose build fails
  still locks its tag, so a failed `v0.1.0` build means `0.1.1`, even with nothing uploaded.
- After the first good run to PyPI, revoke every PyPI API token that can upload `majles`.

### Launch day, in this order

Until `0.1.0` is on PyPI, `pipx install majles` gets the `0.0.1` placeholder: pipx and uv
skip a release candidate unless asked for one. The README's status banner and its
"Installing before 0.1.0" section say so, and stay until the upload.

1. Make the repo public.
2. Create the environment `pypi` with a required reviewer (you) and a deployment tag rule
   `v*`. Confirm the PyPI trusted publisher names environment `pypi`. Add a tag ruleset on
   `v*` that restricts creating, updating and deleting tags, with Repository admin on its
   bypass list, or step 4 cannot create its tag. Rulesets need a public repo on GitHub Free.
3. Merge the launch pull request: `__version__ = "0.1.0"`, the CHANGELOG heading dated,
   and the README banner and its "Installing before 0.1.0" section deleted.
   `test_template.py` fails if the banner and the version disagree, so neither can go in
   alone. On `main`, check that `majles --version` prints `majles 0.1.0`.
4. Create the release `v0.1.0`, not a pre-release (`gh release create v0.1.0 --target main`),
   and approve the `pypi` run in the Actions tab at once, so `main` never says more than
   PyPI holds for longer than the upload takes.
5. On a clean machine, `pipx install majles` and `majles --version` print `majles 0.1.0`.
   If the upload failed before anything went up, re-run the job. If a version was
   uploaded and is wrong, revert the pull request and cut `0.1.1`.

Once its `majles` is upgraded, a project made from `0.1.0rc2` sees the update notice at
its next session, like any release.

Keep every shared file product-neutral and free of placeholders. A fact about a
specific product belongs in a file the project owns. A behaviour only some
projects need belongs in a module.

To add a file, put it in `majles/manifest.txt` under the right module, as
`shared` or `once`. Before committing, run:

```bash
python3 -m unittest discover -s majles -p 'test_*.py'
python3 -m unittest tools/test_render_decisions.py tools/test_render_status.py tools/test_statusline.py tools/test_gate_step.py
python3 -m unittest discover -s bench -p 'test_*.py'
```

`test_template.py` fails in any of these cases:

- a file is missing from the manifest;
- a shared file contains a placeholder;
- a placeholder is not documented in this guide;
- a product-specific word appears in a shipped file;
- a personal path or account, or a private name, appears anywhere outside the
  compatibility code. Private names are listed only by digest, so the public
  test does not name them; its comment says how to add one.
