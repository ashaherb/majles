# Changelog

Each entry says what changes in your project when you sync to that version.
Run `majles sync` to preview it, and `majles sync --apply` to write it. Sync opens with
the bold first sentence of each entry since your project's version, and lists every
`Your step:` line under "Steps only you can do".

## 0.7.0: work that lands as it finishes, and checks that take turns, 28 December 2026

- **Lifting a limit no longer asks you to edit an accepted ADR.** `majles lint` accepts an
  ADR that cites a lifted `A-N` once a `## Lifted` section at its end names the limit or
  the `d-N` that lifted it. Before, it reported every such line as one to remove.
- **Finished work merges before anything is built on it.** Each unit starts from `main`, and
  no branch collects several. When one can't merge, the team takes work that doesn't need it.
- **The team runs a number of agents your machine can hold:** one for every three cores, from
  two to six. To set your own number, write it in `.claude/rules/constraints.md`.
- **Heavy checks take turns when several agents push at once.** `tools/gate_step.py` runs a
  pre-push step under a time limit and leaves nothing running; with `--alone`, such steps wait
  for each other across the clone's worktrees.
  Your step: ask the session to have ops run each step of `.githooks/pre-push.local` through `tools/gate_step.py`, with `--alone` on the heavy one.

## 0.6.1: a judge with your taste, one part loved first, fewer questions, 26 December 2026

0.6.0 was tagged but never published to PyPI: its release was marked as a pre-release, and
the build refused it. 0.6.1 is the same package under a new number.

- **An art director approves each screen or sends it back, judged by what you praised and
  rejected.** `art-direction/bar.md` holds your words and the examples you would be proud to
  stand beside; the main session writes it, and the art director only reads it. There is no
  "approved with changes". A fault you may not mind is a doubt on an approval, for you to
  answer at the next try. `majles try-check` fails until the try file names an approved
  review of each built screen, judged beside an example you gave. In a project with the ui
  module. Until you name one, work merges against three the designer proposes.
  Your step: name one to three products or screens you would be proud to stand beside, when
  the session asks.
- **Slice 1 names its best part, and nothing wider starts until you like it.** The one
  screen, minute or answer a user would show a friend is built first, at its final quality,
  and gets its own try file, `docs/status/tries/best-part.md`. Your yes, or your choice to go
  wider first, is quoted there, and `majles done-check slice-1` looks for it. A plan drafted
  before this, with no `Best part:` line, is not held to it.
- **A project with its own art director keeps it.** Sync never overwrites
  `.claude/agents/art-director.md` or an `art-direction/` folder you made: it reports each
  one, and `majles detach <path>` keeps yours for good, along with
  `.claude/rules/quality-bar.md` if your own rule covers it. `detach` now takes a file that
  sync reported but never recorded; before, it refused the very file sync told you to detach.
- **Only a limit that takes something from you or your users waits for your answer.** One
  counts when it leaves someone out, overrules what a person told the product, costs them,
  rules out a whole kind of tool or look, or binds you. Tuning numbers and how things are
  built are the team's call, with their reason in the spec. At most ten wait at once, you
  are asked about the two that cost the most, and one you saw in a try and let stand stops
  waiting. `majles assumptions --ours A-4 A-9 --why "..."` closes the team's own, `--all` and
  the decisions page show you those, and `--tidy` moves the settled ones to
  `docs/assumptions-settled.md`. Specs no longer need a source for every
  "never" or "only"; rules you write and ADRs still do, and `(team's call)` is one.
  `majles lint` warns while more than ten wait, and `majles lint --strict` fails.
  Your step: if more than ten wait, ask the session to sort them with the new test first.

## 0.5.0: no "ready to try" until someone has used it, 26 December 2026

- **Before the developer hears a build is ready, the session writes a try file and
  `majles try-check` checks it.** `docs/status/tries/slice-N.md` names who used the
  build, the languages tried, a phone and a desktop screenshot in each, the developer's
  complaints held or failed, how it felt and what a user would trip over. `try-check
  slice-N` exits 1 while a part is missing, and `done-check slice-N` gains it as an item,
  so a slice with no try file is not done. `done.md` level 3, the `/autonomous` skill and
  `docs/status/README.md`, which holds the format, change with it.
- **A fresh agent that has seen only the screen tries each build before the developer
  does.** The new `first-user` agent gets the address, who it is and one goal, plays from
  screenshots alone, and says where it got stuck. The try file gains a `## Blind try`
  section, and `try-check` fails without it. A scripted run counts as an end-to-end test,
  not a try.
- **`majles lint` checks what counts as proof.** With the ai module on, an eval result names
  the pass marks it was judged by on a `Bars:` line, and lint fails on a branch whose bars
  were not merged before it; a result that has merged is only noted. It warns on UI tests that only render markup when the project
  has no browser test.
- **Agents say what a machine checked and what someone looked at.** Reports keep the two
  apart, the critic sees the screens before the developer does, and a complaint the
  developer repeats goes to the top of the queue and is checked first in the next try.
- **Every agent now runs at high reasoning effort.** Each agent file, and the plugin's
  reviewer, sets `effort: high`. Before, an agent took the effort of the session that
  started it, so the same critic could think harder one day than the next. Calls may cost
  more and take longer; to lower one, `majles detach` its file and edit `effort:`.

## 0.4.1: safer worktree removal, and the git guard reads other plugins' shell tools, 25 December 2026

- **`majles worktrees` no longer deletes git-ignored files unseen.** `git status` leaves
  them out, and `git worktree remove` deleted them with the worktree, so notes or a local
  `.env` in a "clean" worktree could go without a word. The listing now names them, and
  `--remove` refuses a worktree that holds any unless you add `--include-ignored`, which
  says what goes with it.
- **The git guard now also checks shell run through other plugins' tools.** Before, it
  read only Claude's Bash tool, so a plugin tool that runs shell could `git reset --hard`
  or force-push past it. It now reads the shell text in any MCP tool's input (shell `code`,
  `command`, or a list of `commands`) and blocks the same git commands. Code in other
  languages, and git buttons in other apps, stay out of its reach; the README says so.

## 0.4.0: Majles in any repo, as a Claude Code plugin, and screens that look less generated, 9 December 2026

- **Majles now works in repos it did not make, with nothing added to them.** `majles work
  on` switches a repo on from outside it, and the new Claude Code plugin (`majles work
  setup` installs it) adds a short set of working rules at each session start there. The
  repo's own `CLAUDE.md` and conventions come first. Nothing changes in a Majles project:
  `work on` refuses one, since it already has the full rules.
- **The plugin brings seven skills to any repo.** `/majles:interview`, `review`,
  `diagnose`, `why`, `handoff`, `catch-up` and `help`, with a `reviewer` agent that the
  review runs twice, once against the repo's standards and once against the intent.
- **Five more skills: ship-check, plain, prototype, wizard and attempts.** Only prototype
  starts when you ask in your own words; the others start when typed.
- **`majles bar` flags a lowered bar in any git repo,** and `/majles:lessons` turns a
  mistake made twice into a proven check. `bar` lists added suppressions, skipped or
  focused tests, loosened CI and lowered thresholds, and exits 1 when it finds one;
  `/majles:review` runs it on the diff it reviews.
- **The plugin guards git.** In every repo while it is enabled, Claude cannot run the git
  commands that lose work or push to `main` or `master`; it is told to ask you instead.
  `majles work setup` now also allows the notes folder in your Claude Code settings,
  backing the file up first (`--no-allow` skips it).
- **`majles worktrees` shows which worktrees are done.** Each one's size, last commit,
  whether it is clean and merged, and its pull request; `--remove <path> --yes` removes one
  only when it is clean and merged, and never deletes a branch.
- **`/majles:edit` takes the AI habits out of writing.** Filler, stock words, empty
  contrasts, padded lists, needless headings and bullets, extra hedges and em dashes go;
  every fact, number, link and code span stays, and it says what it cut. It also starts
  when you ask to "unslop" a draft.


- **Screens start from a design contract, and lint reads them.** The designer offers two or
  three directions for you to pick, writes `design/contracts/<screen>.md`, and drops the
  habits in the new `.claude/rules/ui-defaults.md`. With the ui module on, `majles lint` warns
  on dead links and buttons, colours outside the token file, and, with i18n on, left or right
  in CSS and Tailwind.
  Your step: add `ui-defaults.md` to the rules list in `CLAUDE.md`.
- **`ui-defaults.md` names six more habits and a list to check on the render.** A bar down
  one side of a rounded card, glows, hard offset shadows, a label over every heading,
  bouncing easing, and letter-spacing away from zero (0 for Arabic). The render list covers
  what no source check sees: hero numbers, busy backgrounds, fake live dots, flat type,
  contrast. `majles lint` now also warns on the side bar, on glows and on tight
  letter-spacing; with i18n on, on any letter-spacing below zero.
- **The screen lint stops warning on comments, sketches and computed values.** `majles lint`
  skips a line that is only a comment, files under your top-level `design/` folder (a token
  file there still counts), colours built in a template literal such as `rgb(${r} ...)`,
  and reads like `style.paddingLeft`. Fewer lines in the session notice, and each one is real.
- **Run from a checkout, `check`, `sync` and `new` read the template once per commit.**
  Two git processes replace one per file, so the session-start notice and a sync preview
  take a fraction of the time. The files they read are the same, byte for byte.
- **Autonomous mode now lives in the `/autonomous` skill.** Sync removes
  `.claude/rules/autonomy.md`, about 5 KB off every call, and adds a pointer to the skill in
  `working-style.md`, so "be autonomous for 4 hours" still works. If you edited
  `autonomy.md`, sync reports a conflict: move your change into the skill, then
  `--take .claude/rules/autonomy.md`. `asking.md` now asks one question at a time, as
  `talking.md` says.
  Your step: in the rules list in `CLAUDE.md`, replace the `autonomy.md` line with one that
  says `/autonomous 4h <goal>`, or "be autonomous for 4 hours", reads
  `.claude/skills/autonomous/SKILL.md` first.

## 0.3.0: other tools, a v0 first, auto-update, and shorter documents, 1 December 2026

- **`majles done-check` refuses an unproven "done".** It lists each item `done.md` asks
  for, present or missing; `done.md` and `/autonomous` run it before a slice or pull request
  is called done; an item it can't check fails until you vouch for it with
  `--checked-by-hand`. The tester names its files for it: `must-not-break.md`, `## Slice N`, and
  `Tried:` or `Parked:` lines in `try-it.md`. `majles second-opinion` sends the critic's
  brief and a diff to Codex, Gemini CLI, Copilot or Cursor, only after your yes.
- **`majles new --workspace` makes a workspace instead of a product.** Its `CLAUDE.md` has a
  workstreams table (cadence and folder each), a decision log in `plan/DECISIONS.md` and
  slices only for the built parts; setup makes one board epic per workstream, and
  `tools/render_decisions.py` publishes the log. Sync leaves your project's kind as it is.
- **Sync tells you how to keep a shared file you deleted gone.** Its conflict line names
  `majles detach <path>`, which then skips the file for good, and `--take <path>` to bring it back.
- **Setup's summary shows assumptions in plain words, without numbers.** A number is given
  only when the assumption is recorded after your yes.
- **Codex and Gemini CLI get their own files.** With `codex` on, sync adds `.codex/agents/`
  and `.codex/hooks.json`; with `gemini`, `.gemini/agents/` and `.gemini/settings.json`,
  merged into yours if you have one. Every tool's session hook now allows 60 seconds, as
  Claude Code's does. Your step: trust the Codex hook once in `/hooks`.
- **Majles can update itself.** Each session checks PyPI, at most every 6 hours; the first
  time a release is out, it asks whether to turn on automatic updates (default yes). On,
  a session start upgrades Majles, syncs your project, and each reply reminds you to start
  a new session; `majles autoupdate on|off` changes it. Sync adds the prompt hook to
  `.claude/settings.json` and raises the session hook's time limit to 60 seconds.
- **Cursor and Copilot get their own files.** With `cursor` on, sync adds
  `.cursor/rules/majles.mdc` and `.cursor/hooks.json`; with `copilot`, `.github/agents/`,
  `.github/copilot-instructions.md` and `.github/hooks/majles.json`.
- **Autonomous mode sees your usage limit and wraps up before it.** A new status line
  (`tools/statusline.py`) shows the 5-hour and 7-day usage and records it; `majles usage`
  prints it. At 90%, `/autonomous` starts nothing new, pushes its branch and reports.
- **An autonomous run resumes after the usage limit resets.** `majles resume schedule`
  arms one job with your operating system for the reset plus 5 minutes; it continues the
  session in the run's own permission mode, logs to `.majles/resume.log`, and removes
  itself. `majles resume list` and `majles resume cancel` show and remove it.
  Your step: if your `.claude/settings.json` has no status line, run `majles usage --statusline`.
- **Phase 0 ends with a running v0.** Once the ADRs are accepted, the builder makes the
  thinnest version that runs: one command, one real screen, where the deployment model
  says, with the must-not-break test. The gate's v0 check keeps it running in every pull
  request. Changes `agents.md`, `done.md`, the architect, builder, tester and ops agents,
  and `docs/status/README.md`.
  Your step: Under `## Current phase` in your `CLAUDE.md`, add a `**Try it:**` line above
  `**Next:**`: where to open the current version and what it should show. Before slice 1,
  also add a `v0:` line above the slices in `## Phases`: the one screen, the command that
  starts it, and where it runs.
- **Other agent tools.** `majles new --tools claude,cursor,copilot,codex` and `majles tools
  add|remove <name>` record the tools a project is worked in, in `.majles.json`. For any
  tool besides Claude Code, the next `majles sync` renders `AGENTS.md` and copies the skills
  to `.agents/skills/`, marked as generated; an edit to them is a conflict, as with a shared
  file. `gemini` is accepted and gets those files only. Nothing changes in a project that
  names no other tool. Codex's own agent files come in a later release.
- **`majles sync` tells you what changed for your project.** When your project is on an
  older Majles, the preview opens with the bold first sentence of each entry here since
  your version, then the steps only you can do, then the files; `--apply` repeats them at
  the end. If your own `.claude/settings.json` lacks the session-start hook, sync offers
  the same merge `adopt` does and writes it only with `--apply`. The session's update
  notice now says how many versions are new.
- **Your code can live off GitHub.** Setup asks where the code lives: on GitHub, as
  before; on another host such as GitLab, where you make the empty project and paste its
  address; or on this computer only, with an optional backup folder. Off GitHub there are
  no pull requests: `git.md` and `done.md` gain a short variant where the main session
  squash-merges each branch locally after the local gate passes, and `talking.md` says how
  to tell you your code is only on this machine. `majles doctor` shows its GitHub checks
  as info in a project whose `git-account.md` records another host. `SETUP.md` and the new
  line in `git-account.md` ship only with a new project; an existing one keeps GitHub and
  sees only the rule changes. The benchmark now goes through the "this computer only" path.
- **Every document opens with a TLDR and your call.** A new rule, `.claude/rules/writing.md`, puts
  a three-line block (TLDR, Your call, Next) atop each ADR, spec, research file, review,
  engineering spec and agent report, with a word budget per kind that `majles lint` checks,
  leaving documents written before your sync as info only.
- **Setup knows a benchmark run.** When `MAJLES_BENCH` is set, `SETUP.md` creates no
  GitHub repo, pushes nothing to GitHub and does not ask about the owner; it pushes to
  the local folder in `MAJLES_BENCH_REMOTE`, if any. Nothing changes otherwise. `SETUP.md`
  ships only with a new project, so existing projects see no change. The benchmark
  itself (`bench/`) stays in the Majles repository.
- **Slice 1 ships past your machine.** Before slice 1's gate, ops writes a deploy runbook,
  `ops/deploy.md`, in plain words, with your own steps (an account, a token, the yes to
  deploy) listed first, then the rollback and what it costs a month; for a local-only
  product, how to run it and open it from your phone. At the end of each slice the tester
  gives you three to six things to try, with what you should see, and the slice is done
  once you have tried them or parked that. After the first deploy the tester checks the
  live address, and only then is slice 1 called shipped. The slice template gains a
  `Ships when:` line; `template/CLAUDE.md` is your project's own, so sync does not add
  it. Changes `.claude/rules/done.md`, `git.md`, `autonomy.md`, the ops, tester and
  builder agents, and `ops/README.md`.
  Your step: Add a `Ships when:` line to each slice in your `CLAUDE.md` phase plan: where
  you try the slice at the end (an address, a store build, or your own network). For slice
  1, add that ops's deploy runbook is followed, the tester's live check passes there, and
  you have tried the try-it checklist or parked it.
- **`majles doctor` checks your machine, and your project when run in one.** Python, which
  `majles` is on your PATH and whether a second or stale install hides behind it, Claude
  Code, git, `gh` and which accounts it is signed in to, the board's tools, and in a project
  the guard on `main`, the remote and commit email against what the project records, the
  template version and the session-start hook. Each line says pass, warn or fail, each
  problem comes with the command that fixes it, and it exits non-zero only on a fail.
  `SETUP.md` points to it in a project not yet set up; nothing else changes in a project.

## 0.2.1: safer sync, clearer commands, a yes on each decision, 29 November 2026

- **`majles --help` explains every command and flag** in one plain line each, as does
  `majles <command> --help`. Nothing changes in your project.
- **`majles new` refuses to make a project inside another one,** and names the project
  it would land in. Run it from the folder that holds your projects, or pass `--root`.
- **`majles adopt` says when the folder is not a git repo yet,** and that setup creates one
  (or run `git init -b main` first).
- **`majles adopt` sums up what your own `.gitignore` and `README.md` lack:** a count per
  file, the first five lines (`--diff` lists all), and a note that setup adds them.
- **`majles adopt` adds the session-start hook to your own `.claude/settings.json`,**
  keeping every entry already in it. If the file is not valid JSON, it prints the hook to
  add by hand instead. Before, an adopted project with its own settings never got update
  notices.
- **The session-start hook finds majles on `PYTHONPATH`,** by running `python3 -m majles
  check`, and when majles is nowhere it says in one line that update notices are off.
  New and adopted projects get it. `.claude/settings.json` is your project's own file,
  so sync does not change a hook that is already there.
  Your step: If your `.claude/settings.json` already has a `SessionStart` hook that runs
  `majles check`, replace its command with the one in a new project's
  `.claude/settings.json`.
- **A yes on each Phase 0 decision.** Phase 0 no longer closes when you have "argued
  with at least two decisions". Each architecture decision moves from proposed to
  accepted only with your yes, given after reading the options it turned down in plain
  words, and no feature code starts until all of them are accepted and the critic has
  reviewed. Autonomous mode parks that yes for you. Changes `.claude/rules/agents.md`,
  `autonomy.md`, `architect.md`, `critic.md` and `docs/adr/README.md`; a new project
  also gets it in the Phase 0 brief of its `CLAUDE.md`.
- **Decisions about running a project, and a project's own folders.** `decisions.md` says
  where decisions about running the project (a launch date, which repo holds what) go: one
  log the project names in `constraints.md`. `ownership.md` says a project lists its own
  folders and their owners in a rule file it owns, such as `constraints.md`.
  Your step: If your project keeps a log of decisions about running it, or has folders of
  its own, name them and their owners in `.claude/rules/constraints.md`.
- **Setup keeps an existing decision log page.** An adopted project that already publishes
  a decision log or status page keeps its link, and setup publishes no second page with
  the same title. Changes `SETUP.md` in a project not yet set up.
- **Sync refuses a tampered lock.** `majles sync`, `enable` and `disable` now refuse, and
  change nothing, when `.majles.json` lists a path that is absolute, uses `.` or `..`, points
  into `.git`, names a folder, or leads outside the project or into `.git` through a symlink
  (or a symlink loop), or records a commit that is not a hex commit id.
  Before, a lock changed in a pull request could make `sync --apply` delete a file outside
  the project. A normal project sees no difference.

## 0.2.0: a shorter setup, a pace, and an autonomous mode, 29 November 2026

- **Fixes from a real run.** Autonomous mode now splits its goal into pull requests of
  under about 1,000 added lines before it starts, and ends with a four-part report (done,
  decided for you, parked, next) with a word budget for each. A skipped CI check no longer
  counts as green. The CI starter in `ops/README.md` no longer ignores docs paths: a
  docs-only pull request gets a check that passes in seconds, so it can merge; a `ci.yml`
  your ops agent already wrote is yours and is not changed. The architect takes facts about
  you only from your project's `docs/direction.md`, never from other projects on your
  machine, and the critic checks it. `git.md` retargets stacked pull requests before their
  base branch is deleted. Changes `autonomy.md`, the `/autonomous` skill, `git.md`,
  `architect.md`, `critic.md`, `ops.md` and `ops/README.md`.
  Your step: If your `.github/workflows/ci.yml` has a `paths-ignore` for docs, remove it,
  so a docs-only pull request gets a check and can merge.
- **Setup interviews in two rounds, not five.** `SETUP.md` (in a project not yet set up)
  shows what it understood of the idea and the product, and asks at most four
  questions, always the pace (something real you can use in about a week, or a fuller
  build over about a month) and whether you already know how it should be built. Then one summary and one yes. The GitHub account, the
  commit address and the repo name are read from your machine and shown in the summary,
  not asked. The template `CLAUDE.md` gains two lines setup fills, **Pace.** and **The
  developer's design.**, for the architect to read. A project already set up is not
  changed: both files are the project's own, and a project without a **Pace.** line is
  read as a week.
  Your step: For the fuller build, add the line `**Pace.** a month` to your `CLAUDE.md`,
  after **Constraints.** Without it, the pace is a week.
- **The architect leads on design, at your pace.** Its first Phase 0 decision is the
  deployment model (where it runs, how it ships, its monthly cost, its backups). A design
  you give is its starting point, argued with in writing where it is wrong and never
  silently replaced; with none, it decides one and explains it in plain words. `**Pace.**`
  in `CLAUDE.md` sets Phase 0's depth: a week (the default) or a month. Phase 0 names the
  riskiest unknown and the one thing that must not break, and the tester proves that
  test fails on a planted bug before slice 1 counts. At a week, slice 1 is light (one
  spec, one design pass, the critic once) and names what moves to slice 2. Changes
  `architect.md`, `tester.md`, `critic.md` and `.claude/rules/agents.md`; a new project
  also gets the per-pace Phase 0 brief in its `CLAUDE.md`.
- **Autonomous mode.** Type `/autonomous 4h <goal>` (or say "be autonomous for 4 hours")
  and Claude works from the board on its own until the deadline, decides instead of asking
  and logs every call, never touches the stop list (deleting, publishing, spending,
  secrets, merging without green CI, gates and anything else that needs your yes), and
  ends with one report and a continue phrase.
  Sync adds `.claude/rules/autonomy.md` and `.claude/skills/autonomous/SKILL.md`; the first
  run adds `.majles/` to your `.gitignore` if it is missing.
- **Plain words to you.** A new rule, `.claude/rules/talking.md`, says how every message
  to you is written: the answer first, at most three points, at most one question with a
  default so a one-word reply works, no internal id (an assumption number, a decision
  number, a board issue, a file name) without saying in plain words what it is, and
  anything irreversible or costly written out in full. Sync adds the rule, points to it
  from `working-style.md`, and has `assumptions.md` bring open assumptions to you by name,
  not by number. A new project's `CLAUDE.md` lists it, and its setup shows no bare ids.

## 0.1.0: the launch release, 14 November 2026

The first public release. (On PyPI, 0.0.1 is only a placeholder that reserves the name.)

### What you get

- **`majles new <slug>`** makes a Claude Code project with an agent team: architect,
  product, designer, builder, tester, critic, security, ops, researcher and a
  100x-engineer, each with one job, on Opus or Sonnet.
- **Working rules with their reasons**, in `.claude/rules/`: research only what blocks
  the next step, record each decision in one place, keep pull requests reviewable, and
  never call work done until someone has used it as the user would.
- **A setup guide**, `SETUP.md`: say "set up this project", answer five short rounds
  of questions (the idea, the product, the limits, the shape, the setup facts), each
  showing what Claude already understood, confirm one summary, and Claude fills in the
  project, creates a private GitHub repo, turns on a guard against pushes to `main`,
  and publishes the decision log.
- **Modules** you turn on or off: `ui`, `beads` (a local work queue and board), `i18n`,
  `content`, `ai` and `legal`.
- **The board is never off quietly.** If `bd`, Node 22 or the board view is missing,
  setup stops, says what and why, gives the install commands and asks you. While the
  board is off, every session opens with one line saying so, and `majles board` checks
  what is missing and turns it on. If you say no on purpose (in setup, or with
  `majles board --off`), the line shows once a week instead.
- **What we assumed for you.** A limit the developer did not state ("never", "must",
  "only", "at most") is registered in `docs/assumptions.md` as `A-N` before anything
  relies on it, cited wherever it is enforced, and brought to the developer to confirm
  or lift. Each session lists the open ones with their age; `majles assumptions` lists
  them all, and both rendered pages show them.
- **Staying current:** `majles sync` previews and applies template updates without
  touching the files your project owns, and `majles lint` checks the research and ADR
  rules.

### If your project was made before 0.1.0

Everything below is for a project made from an earlier, unreleased version of the
template, under this name or an earlier one. A new project needs none of it.

- **Rules no longer quote dated words as yours.** Several shared rules cited what
  "the developer" said on a date in Majles's own history; in your project that read as
  something you said. They now say "in an earlier project". `docs/direction.md` is
  still the only place your words are kept.
- **Assumptions are registered, cited and brought to you.** Sync adds
  `.claude/rules/assumptions.md`, adds `docs/assumptions.md` (empty, yours from then
  on), and changes every agent definition, which now ends its report with
  `Assumptions I added:`, and `asking.md` and `decisions.md`, which point at the new
  rule. `majles lint` now fails on an `A-N` cited but missing from the register or
  lifted, and warns on a "never", "must", "only" or "at most" with no `d-N` or `A-N` in
  a rule your project wrote, an ADR or a spec, and on an `ASSUMPTION(` marker with no
  id; `majles lint --strict` fails on those too. Expect warnings in existing specs and
  ADRs: cite the direction entry, or register the assumption. The session notice lists
  the open assumptions, and both rendered pages gain a "What we assumed for you"
  section.
- **A board that is off now says so.** With this `majles` installed, every session
  start says when the `beads` module is off, or `bd` or beads-ui is missing, until
  `majles board` lists nothing missing. Your hook already calls `majles check`, so
  nothing in the project changes for this. Sync changes one line of
  `.claude/rules/beads.md`, which now points at `majles board` for the `bd init` flags.
- **Wider read-deny rules for secrets.** New projects deny Claude's Read tool on `.env`
  variants (not `.env.example`), `*.pem`, `*.key` and service-account JSON.
  `.claude/settings.json` is yours, so sync does not change it: copy the `deny` list
  from a new project if you want it. A deny rule cannot stop a shell command from
  reading a file; `.claude/rules/agents.md` says so.
- **Setup never writes or creates without your yes, even when you skip the questions.**
  "Skip the questions" now skips the rounds only: setup fills what it can, labels every
  other answer as a default, shows the one summary ending with the account setup (owner,
  remote, email, visibility), and asks for one yes before any file or repo. Setup also
  says which placeholder values go in raw, so `git-account.md` no longer gets doubled
  backticks, and tells you what opening Phase 0 costs. This changes only `SETUP.md` and
  the setup block of `CLAUDE.md`, which new projects get.
- **Setup pins Beads to 1.3.4**, and installs the release binary only after its
  checksum passes. This changes only `SETUP.md`, which new projects get.
- **The tool is called Majles.** The CLI is `majles`. Install it with
  `pipx install majles` or `uv tool install majles`, and it works from any directory.
  Your project's lock file becomes `.majles.json`, and the shared rule about template
  files becomes `.claude/rules/majles.md`.
- **`majles migrate` moves an older project over.** A project made under an earlier
  name still works: the CLI reads its old lock file (`.majlis.json`, or the older
  `.boilerplate.json`), and `majles check` tells you it needs migrating. Run
  `majles migrate` once. It renames the lock file and rewrites the SessionStart hook
  in `.claude/settings.json` so it calls `majles check`. Then `majles sync --apply`
  moves the renamed rule, unless you edited it, in which case it is a conflict you
  resolve with `--take` or `detach`. Review with `git diff` and commit on a branch.
- **The setup guide comes with your project.** A new project gets `SETUP.md`, the
  step-by-step setup procedure, and `CLAUDE.md` points at it, so setup works from the
  installed package without the Majles repository. Setup deletes it when it is done.
  `majles new` and `majles adopt` bring it; `sync` never adds it to an existing project.
- **Adopting a project with its own `CLAUDE.md` now works.** `majles adopt` keeps the
  project's `CLAUDE.md` and writes the template beside it as `CLAUDE.majles.md`; setup
  merges the two and deletes it. For a kept `.gitignore` and `README.md`, adopt lists the
  template lines each one lacks. Setup's repo step has a short path for a project that
  already has a repo, and its first commit goes through a pull request.
- **`majles placeholders` lists what setup still has to fill**, reading only the files
  your project owns (the "once" list in `.majles.json`), never footage or generated
  files. Once setup has deleted `SETUP.md`, `majles lint` reports any placeholder left.
- **The push guard does not count files Majles installed unchanged**, so a first
  adoption or a sync does not trip the 1,000-line warning.
- **Your projects live wherever you say.** Set `MAJLES_ROOT` (or the older
  `MAJLIS_ROOT`) to the directory that holds your projects, or pass `--root`. Without either, `majles new`,
  `sync --all` and `research-find` use the current directory. Nothing assumes
  a particular folder on your machine any more.
- **Your git account details move to a file you own.** `.claude/rules/git.md`
  now holds only the rules that apply to every project: branches, pull
  requests, and nothing pushed to `main`. Your remote, commit email, which `gh`
  account writes, and the repo's visibility go in a new
  `.claude/rules/git-account.md`, which sync adds as a template for you to
  fill in. If your old `git.md` carried account details, copy them into
  `git-account.md` before you sync, since sync replaces `git.md`.
- **The studio module is no longer part of Majles.** If your project had it
  on, sync keeps `.claude/agents/studio.md` and `.claude/rules/studio.md` as
  your own files (as if you had run `majles detach` on them) and turns the
  module off. Nothing is deleted.
- **The SessionStart hook stays quiet without Majles.** It runs
  `majles check` only when `majles` is on your PATH, and never fails a session.
- **The 100x-engineer runs on Opus**, not Fable, so every agent needs only
  Opus or Sonnet. To keep it on Fable, run
  `majles detach .claude/agents/100x-engineer.md` before you sync, and the
  file stays as it is.
- **Projects without Artifacts keep the decision log as files.** The
  decisions rule now says that where `CLAUDE.md` records
  `docs/status/decisions.html` and `docs/status/status.html` instead of
  URLs, rendering to those paths is the publishing. New projects ignore
  `docs/status/*.html` in git; add that line to your `.gitignore` if you use it.
- **Setup installs Beads without Homebrew**, from npm or the checked release
  binary, and turns the module off when it cannot. This changes only
  `SETUP.md`, which new projects get.
- **`majles new` refuses a name that is not a plain lowercase slug**, such as
  one with spaces or capitals, before it writes anything, and quotes the path
  in the "Next:" line it prints. No change to existing projects.

### How sync knows what you received

Installed from a package, `.majles.json` records the Majles version your
project is on, such as `"version": "0.1.0"`. Run from a git clone of Majles, it
records the commit instead, as before. Either way, the lock holds a hash of
every shared file as delivered, which is how sync tells your edits from the
template's changes. A project synced from a clone can move to the installed
package with one `majles sync --apply`.
