<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/logo-dark.svg"><img src=".github/logo.svg" width="112" alt="Majles logo: two square brackets of floor cushions, with a saffron dot in the middle"></picture></p>

# Majles

**Your idea. Your team. Your call.**

You ask an AI agent to build your idea. It guesses what you meant, writes a lot of code,
and keeps its reasons in a chat you will never find again.

**Majles gives your Claude Code project a team that decides in writing, asks you only the
calls that are yours, shows you every default it chose, and proves what must not break.**

In a recorded test run, the developer played someone who does not write code and wants a
reading-list app "in a week". Three messages set the project up. In all, eight messages
and 77 minutes after `majles new`, the first slice was built and tested, waiting on a
deploy only they can approve. It used about $21 of Claude plan usage, at list price.

```bash
pipx install majles          # or: uv tool install majles
majles new my-idea
cd my-idea && claude
```

Then say **"set up this project"** and describe your idea in a sentence or two. You need
Python 3.10 or later, Git and [Claude Code](https://docs.claude.com/en/docs/claude-code),
plus the GitHub CLI (`gh`), signed in, if the code is to live on GitHub
([requirements](#requirements)).

## What you get

Here is that run, from the first prompt to the first slice. The quotes are its real
output, cut short.

### 1. Two rounds of questions, then one yes

The developer typed "set up this project" and nothing else. Claude read the GitHub
account, the commit address and the repo name from the machine, and showed them instead
of asking. It skipped a work account rather than take it as the default. Then round 1
asked three questions. Two are always asked: the pace ("something real you can use in
about a week, or a fuller build over about a month") and "do you already know how it
should be built".

> A simple reading list. I want to keep track of books I want to read, books I'm reading
> now, and books I finished. It's for me, and maybe friends who read a lot. A week
> please, I want to use it soon. I don't know how it should be built, you decide.

Round 2 was one summary. Each line was tagged **[you]**, **[working assumption]** or
**[default]**, and the guess most worth checking (friends out of scope for now) was
flagged. Nothing was written to disk before the yes.

> Yes, that's right. Just me for now.

That one yes created the private GitHub repo, recorded the developer's words verbatim,
set up the board and pushed the first commit. Three messages, about three minutes, $1.10.

### 2. The architect decides where it runs, in plain words

At "a week", Phase 0 is light: one short research request and two decisions. The first
is always the deployment model: where it runs, how it ships, what it costs a month, how
it is backed up. With no design given, the architect chose one and explained it:

> In plain words: the reading list is a small web page, kept on Google's Firebase
> service for free...

The second decision was the stack and the data. Had the developer named a design, it
would have been the starting point, argued with in writing where it was wrong, and never
silently replaced.

The plan named slice 1's riskiest unknown (sign-in inside the iPhone home-screen app,
tried on day one with a throwaway page) and the one thing that must never break, in the
user's words: "A book I add is never lost...". The board showed five cards, two of them
waiting on the developer.

### 3. The critic catches what the architect got wrong

The architect had justified React partly with "the developer knows React". The developer
never said so. The critic blocked it, quoting the developer back: "I don't know how it
should be built". Both decisions were fixed before they were accepted.

Then each decision needs your yes, given after reading the options it turned down, before
any feature code. Here Claude asked two real questions before Phase 0 closed: a backup
button now or later, and React or something plainer.

> Yes, put the export button in the first version. I'd hate to lose my list.

When Claude tried to merge and the permission check refused, it said: "I didn't try to
get around it." It merged once the developer said yes. Phase 0: four messages, about 33
minutes, $8.95, including the scaffold and the critic's review.

### 4. The must-not-break test is shown failing first

Before slice 1's build counts, the tester plants a bug and shows the test catch it. Here
the bug saved a book moved to Finished as "want to read". The tester's note records:

```text
With the bug: Test Files 1 failed (1) / Tests 2 failed (2)
```

Without the bug, both tests passed. The critic reran it to confirm. The planted bug is
never committed.

### 5. An hour on its own

```text
/autonomous 1h build slice 1
```

Claude filed slice 1's cards on the board and took them in order: the spec and the
design, the build and the tests, then the critic, security and ops. Security found a
title padded with spaces that slipped past the 200-character cap, and it was fixed. Small
choices were made by default and logged for the developer to keep or lift.

It parked what was the developer's: who owns the Firebase project ("which account owns it
is your call") and the deploy ("you still approve the deploy"). It merged nothing, spent
nothing and published nothing. It stopped after 37 minutes, with one report ending:

```text
To continue: /autonomous continue 2h
```

It left 35 tests of the database's access rules, 18 unit tests and 12 browser tests at
phone and laptop size, all passing against local emulators. $11.27. The report also named
its two misses: the pull request was about 4,100 lines and "needs splitting", and nobody
had yet used the app as a real user on the real services. That step is still yours.

## What goes wrong, and what Majles does

| Without it | With Majles |
| --- | --- |
| The agent guesses what you meant. | Two rounds: every guess shown and tagged, one yes before anything is written. |
| The reasons live in a chat. | Your words, verbatim and dated. Each hard-to-reverse choice is a decision record with the options it rejected, rendered as one page. |
| A limit the agent made up reads like yours. | It is registered as an assumption, for you to keep or lift. |
| "Done" means tests passed on a fake. | Done means the gate passed on the pull request, real calls, and someone used it as the user would. The must-not-break test fails on a planted bug first. |
| Two sessions take the same task. | One board every session and agent shares, on your machine. |
| Left alone, it does what you can't undo. | A stop list: no deleting, publishing, spending, reading secrets, or merging without green CI. |

## Type this

| Type this | Where | What it does |
| --- | --- | --- |
| "set up this project" | Claude Code, in a new project | Two rounds of questions, one summary, one yes. Then the repo, the board and the first commit. |
| "a week" or "a month" | Your answer to round 1's pace question | A week (the default): short research, at most two decisions, a light first slice that ships within the week. A month: deep research, three decisions, a full first slice. |
| "run the architect on the Phase 0 brief in CLAUDE.md" | Claude Code, a new session after setup | [Phase 0](#start-phase-0): the deployment model, the stack and data, the plan, the critic. |
| `/autonomous 4h <goal>` | Claude Code | Works from the board until the deadline, never touches the stop list, ends with one report. The goal is optional. Or say "be autonomous for 4 hours". |
| `/autonomous continue 2h` | Claude Code, after a run | Keeps going with the same goal. |
| `majles board` | Terminal, in the project | Checks what the board needs and turns it on. |
| `majles sync` | Terminal, after upgrading `majles` | Previews the template's updates. `--apply` writes them. |

Every command is in [Commands](#commands).

## What it costs, and how long it takes

Majles is free and open source. The `majles` command makes no network calls of its own
and sends nothing anywhere: there is no telemetry. The agents run in your Claude Code
session, so they use your Claude plan, not a separate bill.

To give a sense of size, here is what the run above used, at API list price. On a
subscription plan, it is that much of the plan's usage.

| Step | Your messages | Time | At list price |
| --- | --- | --- | --- |
| Setup | 3 | about 3 minutes | $1.10 |
| Phase 0, at a week, with the scaffold and the critic | 4 | about 33 minutes | $8.95 |
| `/autonomous 1h build slice 1` | 1 | 37 minutes | $11.27 |

A longer run, a clinic booking app with the full Phase 0 that a month now gets, used about
$28 for Phase 0.

Autonomous mode spends fastest, about $11 for 37 minutes here, so weigh that before
typing `4h`. The heavy agents are the Opus ones and the 100x-engineer, which runs rarely,
before a release. On a smaller plan, move those to Sonnet: change the agent's `model:`
line, which makes that file yours (`majles detach`).

## Who it's for

**If you don't write code.** The run above is you. Claude writes to you in plain words:
the answer first, few questions, each with a default so a one-word reply works. You
answer what is yours to decide, and everything else is a default you can lift later. You
still need a terminal to install the tools, and the calls that cost money or can't be
undone (accounts, deploys, spending) stay yours. They are made short: before slice 1
ships, ops writes a deploy runbook with your steps first, in plain words, and at the end
of each slice the tester gives you three to six things to try on your phone, with what
you should see.

**If you write code.** Tell round 1 how you want it built. The architect starts from your
design, argues with it in writing where it is wrong, and builds it as given if you insist,
with the risk recorded. You get decision records with their rejected options, pull
requests under about 1,000 lines, a guard that keeps `main` for merged pull requests, and
CI that runs only on ready ones.

**Not for a one-off script.** Setup and Phase 0 used about $10 here before any feature
code. Majles is built for a project you will keep building.

---

## Reference

### Requirements

Python 3.10 or later, Git and [Claude Code](https://docs.claude.com/en/docs/claude-code).
Setup asks where the code lives: on GitHub, which needs the GitHub CLI (`gh`), signed in,
to create a private repo; on another host such as GitLab, where you create the empty
project and paste its address; or on this computer only, with an optional backup folder.
Off GitHub there are no pull requests: the session merges each piece of work on your
machine after its checks pass.

For [the board](#the-board), one of Majles's core features, you also need Beads (`bd`),
Node 22 or later, and the board view, beads-ui. Setup checks for them, and if any is
missing it stops and asks you whether to install it now.

`majles --version` confirms the install is on your path, and `majles doctor` checks all of
the above, saying for each problem the command that fixes it.

### Creating a project

```bash
majles new my-idea
```

This creates `my-idea` in the current directory and prints the next step:

```text
Created ~/code/my-idea from Majles @0.6.0.
Next: cd ~/code/my-idea && claude, then say "set up this project".
```

A project's name is lowercase letters and digits, with single hyphens between words;
`majles new` refuses anything else before it writes a file.

The folder holds the agents, the rules, the `docs/` folders and a setup guide,
`SETUP.md`. `.majles.json` records what was copied. It is not a git repo yet; setup makes
it one. The more your first message says about the idea, the fewer questions follow.

### What setup does

Claude follows `SETUP.md`, in order:

1. **It interviews you in two rounds.** Round 1 shows what it understood of the idea and
   the product, one line each, tagged [you], [working assumption] or [default]. It asks
   at most four questions: always the pace (a week or a month, a week by default),
   whether you already know how it should be built, and where the code lives (GitHub,
   another host, or this computer only), plus at most one more, the guess
   that would most change the plan. It never asks what you already said. It asks a
   follow-up only when an answer is too vague to check, when two answers contradict, or
   when a wrong guess would be costly, and it says which. The GitHub account, the commit
   address and the repo name are read from your machine, never asked, and a work account
   is never taken as the default. Round 2 is one summary of everything, in plain words,
   ending with the account lines, and one yes. Nothing is written until you give it. If
   you skip the questions, you still get the summary and its yes.
2. It writes your own words, quoted and dated, in `docs/direction.md`. A rule Claude
   drafted for you is marked "drafted", and never becomes a gate without your yes. Your
   pace and your design go in `CLAUDE.md` as **Pace.** and **The developer's design.**,
   for the architect to read. A project without a **Pace.** line is read as a week.
3. It turns [modules](#modules) on or off to match your answers.
4. It runs `git init`, makes the remote where you chose (a private GitHub repo with `gh`,
   the address you pasted, or a backup folder), and turns on a git hook that refuses
   pushes to `main`.
5. It sets up [the board](#the-board). If `bd`, Node 22 or the board view is missing, it
   stops, tells you what is missing and why it matters, gives you the install commands,
   and asks: install now, or go on without the board for now. It never decides that for
   you.
6. It renders the decision log and a status page as HTML. Where your session can publish
   claude.ai Artifacts, it publishes each as one, a private page you can open on your
   phone. Where it cannot, it keeps them as files, `docs/status/decisions.html` and
   `docs/status/status.html`, which git ignores; open them in a browser. An adopted
   project that already has such a page keeps its link, and gets no second page.
7. It deletes `SETUP.md`, makes the first commit, and pushes it. That is the only push
   straight to `main`. Everything after goes through a branch and a pull request.

At the end it asks you to start a new Claude Code session, so the agents, the rules and
the session-start hook load.

### Start Phase 0

In the new session, say:

> run the architect on the Phase 0 brief in CLAUDE.md

What happens next:

- The architect's first decision is the deployment model: where the product runs, who
  runs it, how it ships and is updated, what it costs a month, and how it is backed up.
  The stack and the core data model follow from it.
- It reads **The developer's design.** in `CLAUDE.md`. A design you gave is its starting
  point, argued with in writing where it is wrong, never silently replaced or ignored.
  With none, it decides the design and explains it in plain words.
- **Pace.** sets the depth. At a week: Shallow research, at most one request unless the
  riskiest unknown needs more, and at most two decisions. At a month: Deep research on
  the deployment model and the hardest part to build, and three decisions (the
  deployment model, the stack, the core data model).
- The architect writes its research requests in `docs/research/` and hands back. Claude,
  in your session, puts the architect's questions to you, runs a researcher on each
  request and saves each reply, unedited, as `findings.md`. The research requests are
  what drive Phase 0's cost.
- It writes a `decision.md` for each research task, the decisions, a phase plan cut into
  slices a user could try, `docs/open-questions.md`, and only the scaffolding the stack
  needs. No feature code. The plan names slice 1's riskiest unknown and the one thing
  that must not break, in the user's words. The tester shows that test failing on a
  planted bug, then passing, before slice 1's build counts.
- The critic reviews it. Then it is your turn: Claude shows you each decision with the
  options it turned down, in plain words, and it is accepted only when you say yes. No
  feature code is written until every decision Phase 0 rests on is accepted.

Each later phase is one slice, end to end. At a week, slice 1 is light (one spec, the
designer once, the critic once) and names what it leaves for slice 2. The **Next:** line
in `CLAUDE.md` always says what comes next.

### Autonomous mode

`/autonomous 4h <goal>` (or "be autonomous for 4 hours") hands Claude a block of time.
It writes the deadline, the goal and the starting commit to `.majles/autonomy.json`,
which git ignores, and says once what it will and will not do. Then it takes ready work
from the board, skipping anything that waits on you, decides instead of asking, and logs
every call where you will see it. It starts nothing new after the deadline.

The stop list is always yours: deleting anything the run did not make, force-pushing,
publishing or making anything public, spending money, reading secrets, merging unless CI
is green on that pull request, closing a slice gate, approving the phase plan, and
anything your rules say needs your yes. When the next step needs one, it parks that item
with a note and moves on. You get one report at the end, and the continue phrase. The
detail is in `.claude/skills/autonomous/SKILL.md` and [MAINTAINING.md](MAINTAINING.md).

To leave it truly unattended, run the session in a permission mode that does not stop to
ask before each tool call. In manual mode, a permission prompt waits for you.

**Usage limits.** On a claude.ai plan, the status line shows your 5-hour and 7-day usage
(`5h 62% · resets 15:40 · 7d 41%`) and records it in `.majles/usage.json`; `majles usage`
prints it. When a window reaches 90% (`usage_threshold` in the state file), the run stops
starting work, pushes its branch, and runs `majles resume schedule`. That arms one job
with your operating system (`launchd` on macOS, `at` or cron on Linux, Task Scheduler on
Windows) for the reset plus 5 minutes. The job resumes the same session with
`claude -p --resume`, in the run's own permission mode, never a wider one, and does
nothing if the deadline passed, the run ended or parked, another resume holds the lock,
or a session here has already used the plan since the reset. It removes itself once it
runs, and logs to `.majles/resume.log`. `majles resume list` shows it; `majles resume
cancel` removes it. The computer must be on and logged in at that time. Whether a job
missed while the computer slept still runs when it wakes is not verified yet, on any of
the three.

### Where decisions land

| What | Where |
| --- | --- |
| Your own words, quoted and dated | `docs/direction.md` |
| Limits the team assumed, waiting for your yes or no | `docs/assumptions.md` |
| Architecture: the choices that are hard to reverse | `docs/adr/` |
| What a user gets, one spec per flow | `docs/specs/` |
| Choices made from research, beside the request and findings | `docs/research/<task>/decision.md` |
| How the team works | `.claude/rules/` |
| The critic's reviews | `docs/reviews/` |
| The phase, the pace, the status and the next step | `CLAUDE.md` |

`python3 tools/render_decisions.py <out.html>` renders them as one page.

### What we assumed for you

Agents make many small choices as they work, and most are theirs to make. A few put a
limit on you or your users that you never agreed to: someone or some device is left out,
the product overrules what a person told it, they wait or lose something, or a whole kind
of tool or look is ruled out. That is an assumption, and it is never written down as if it
were yours. The agent registers it first in `docs/assumptions.md`, as `A-1`, `A-2` and so
on: the limit, why, who assumed it and when, what it costs you, every place it is enforced,
and how to lift it. Every agent's report ends with the assumptions it added. At most ten
wait for you at once; a tuning number or a detail of how something is built is not one.

Each session opens with the ones you have not answered, with their age:

```text
1 assumption the developer has not confirmed or lifted (docs/assumptions.md):
  A-1, 3 days: Uploads are at most 5 MB
List them: majles assumptions
```

Claude brings you the two that cost the most, by name, not by number, in one question, with
keeping as the default. One you saw in a try and let stand stops waiting for you. Keep one, and it is marked `confirmed`. Lift one, and every place that
enforced it goes in the same pull request. `majles lint` reports a limit in
a project's rules or ADRs that names no source, and more than ten waiting (`--strict` fails
on both). Both rendered pages show the ones waiting. The team closes its own calls with a
reason and a date; `majles assumptions --all` and the decisions page list those too, so you
can lift any you disagree with.

### The board

The board is one of Majles's core features. It is one queue of work that every session
and agent shares, with a page on your machine that shows who has what and what blocks
what. It runs on your machine only, and costs nothing.

It needs three things, all open source:

| What | Why | Install |
| --- | --- | --- |
| Beads (`bd`) 1.3.4 | The queue itself | `brew install beads`, or `npm i -g @beads/bd@1.3.4` |
| Node 22 or later | The board view runs on it | macOS: `brew install node`. Linux: your package manager, if it has 22 or later. Either: [nodejs.org/en/download](https://nodejs.org/en/download) |
| beads-ui (`bdui`) | The board view | `npm i -g beads-ui` |

Without Homebrew or Node, setup can install `bd` as the release binary instead, checked
against the release's checksums.

> **Without the board,** sessions and agents cannot see each other's work: two of them
> can take the same task, and a new session has to piece together what is in flight
> from git history. You also lose the one page that shows it all. Without Node or
> beads-ui, the queue still works but you have no page to see it on.

If something is missing, setup asks before it goes on without it. While the board is
off, every new session opens with one line that says so, for example:

```text
The board is off: bd is not installed. Turn it on: majles board
```

Install what is missing, then run `majles board`. It lists what is present and what is
still missing, with the install commands for macOS or Linux, and turns the `beads`
module back on once `bd` is there. The session line goes away once the board works.

If you go without the board on purpose, saying no in setup or running
`majles board --off` records that choice, with the date, in `.majles.json`. The line
then shows once a week instead of every session, and `majles board` still turns the
board on any time.

### The team and the rules

**The team.** Twelve agents in `.claude/agents/`, each with one job:

| Agent | Job | Model |
|---|---|---|
| architect | The deployment model, stack, data model, structure; writes the ADRs | Opus |
| product | What each flow does, what is in scope, acceptance criteria | Opus |
| designer | The design system and every interface (ui module) | Opus |
| art-director | Approves or sends back every screen, against what you praised and rejected (ui module) | Opus |
| builder | Writes the code and its unit tests, from specs and ADRs | Opus |
| tester | Acceptance and end-to-end tests, the must-not-break test, your try-it checklist, the live check | Sonnet |
| first-user | The blind try: plays your user, seeing only the screen, before you hear a build is ready | Sonnet |
| critic | Adversarial review at every phase gate | Opus |
| security | The threat model; reviews changes to auth, data, secrets | Opus |
| ops | Deployment and the deploy runbook, CI, monitoring, backups, runbooks | Sonnet |
| researcher | Answers research requests at a set depth, with sources | Sonnet |
| 100x-engineer | Whole-codebase review before a release; writes the builder's specs | Opus |

**The rules.** Short working rules in `.claude/rules/`, each with the reason it exists:
research only what blocks the next step; record each decision in exactly one place; keep
pull requests reviewable; never call work done until someone has used it as the user
would; a limit you did not set is registered as an assumption, for you to keep or lift;
write to you in plain words, the answer first.

You stay the decision-maker. Agents make the routine calls in writing and show each one
as a default you can overrule. They ask you only the calls that are yours: an instruction
with two readings, a cut that costs you a capability, a new service or money, and a yes
on each Phase 0 decision.

### Modules

New projects start with `ui` and `beads` on. Setup changes them from your answers, or you
can later: `majles enable <module>`, `majles disable <module>`.

| Module | For |
| --- | --- |
| `ui` | A visual interface: the designer and the art director, `design/` with a contract per screen, `art-direction/` with your bar, and the UI defaults rule. On by default. |
| `beads` | [The board](#the-board): a shared work queue and its local view. On by default. |
| `i18n` | More than one language, or any right-to-left one. |
| `content` | Products where the content is the product: an editor agent. |
| `ai` | Products that call a model at runtime: an ai agent, its rule, and evals. |
| `legal` | Minors, payments, health or financial data, or regulated clients. |

### Keeping it current

Majles records what each project received, and splits the files in two:

- **Shared** files (the agents, most rules, the docs READMEs, the renderers, the
  `/autonomous` skill) belong to Majles. When a newer Majles changes them, your next
  session opens with a one-line notice.
- **Owned** files (`CLAUDE.md`, `README.md`, your settings and constraints, and
  everything you create) belong to the project. Sync never touches them.

The notice compares your project with the `majles` installed on your machine, and that
with the latest release on PyPI, asked at most every 6 hours; offline it stays quiet. The
first time a new release is out, the session asks whether to turn on automatic updates
(default yes), and records your answer with `majles autoupdate on` or `off`:

- **On:** at session start, Majles upgrades itself with uv or pipx, whichever installed
  it, then runs the new version's `majles sync --apply`. Each reply then ends with a line
  saying which version arrived and what it brings, until you start a new session. If a
  step fails, the session says which, and you update by hand.
- **Off:** each session says a new release is out, with the one command that installs it.

The reminder in each reply is a Claude Code prompt hook; in other tools only the session
notice runs. To update by hand:

```bash
pipx upgrade majles    # or: uv tool upgrade majles
```

Then, in the project:

```bash
majles sync            # preview: what's new for you, your own steps, then the files
majles sync --apply    # write it; review with git diff, commit on a branch
```

The preview opens with what changed for your project since its version, one line per
change, and then **Steps only you can do**: the few changes sync cannot make for you,
such as a line in your own `CLAUDE.md`, with the exact text. If your own
`.claude/settings.json` lacks the hooks that bring update notices, sync offers to add
them, keeping everything else in the file, and writes it only with `--apply`.

If you edited a shared file, sync calls it a conflict and leaves it alone while the rest
updates. Take Majles's version with `--take <path>`, or keep yours for good with
`majles detach <path>`. A shared file you deleted on purpose, such as `plan/README.md`
when you keep no `plan/` folder, stays gone after `majles detach <path>` too. Each release's changes are in [CHANGELOG.md](CHANGELOG.md).

### Using Majles with other tools

Majles is written for Claude Code, and a project can also be worked on in OpenAI Codex
CLI, Cursor, GitHub Copilot's agent mode or Gemini CLI. Name them when you create the
project, or later:

```bash
majles new my-idea --tools claude,cursor,copilot
majles tools add codex        # then: majles sync, and majles sync --apply
majles tools remove codex
```

The Claude files stay the one source. For any tool besides Claude Code, sync renders
`AGENTS.md`, which those tools read, and copies each skill to `.agents/skills/`; then each
tool's own files, below. Each Markdown file opens with a line saying Majles generated it:
edit the source, not the copy. Sync treats an edit to any of them like an edit to a shared
file, and removing a tool deletes its files only when you have not changed them. A file
of your own at one of these paths is a conflict sync leaves alone, so merge it by hand.

| Tool | What it gets | What it loses |
|---|---|---|
| Codex | `.codex/agents/<name>.toml` per role; `.codex/hooks.json`, the session notice, which runs once you trust it in `/hooks` | It cannot limit an agent's tools, so each role's file states its limit in words. Each role runs on the session's model. |
| Cursor | `.cursor/rules/majles.mdc`, always applied, listing the rules; `.cursor/hooks.json`, the session notice. It reads `CLAUDE.md` and `.claude/agents/` itself. | It cannot limit an agent's tools. The notice does not run in cloud agents. |
| Copilot | `.github/agents/<name>.agent.md` per role, its tools mapped; `.github/copilot-instructions.md`, pointing to `AGENTS.md`; `.github/hooks/majles.json`, the session notice | Each role runs on Copilot's default model; its file names the one Claude Code uses. The notice runs in Copilot CLI and the cloud agent, on macOS and Linux only. |
| Gemini CLI | `.gemini/agents/<name>.md` per role, its tools mapped; `.gemini/settings.json`, which reads `AGENTS.md` and runs the session notice. A settings file of your own is kept: sync adds these two entries to it, and removing the tool takes them out. | Each role runs on a Gemini model. Google moved individual Google AI plans to Antigravity CLI in June 2026; Gemini CLI remains for API keys and Code Assist. Antigravity is [issue #46](https://github.com/ashaherb/majles/issues/46). |

In every tool, the rules hold only as far as its agent reads them, and a skill's
Claude-only settings are dropped (such as `/autonomous` being started by you alone; its
copy says so in words). Codex starts a skill with `$autonomous`. The notice needs `majles`
on the machine; without it the hook stays quiet. Not confirmed: whether Copilot in VS
Code runs `.github/hooks/`, and whether Cursor also runs the Claude Code hook when its
third-party hooks are on, which would show the notice twice. In Codex, a hyphen in an agent's name becomes an underscore (`100x_engineer`),
as in its examples.

### A workspace instead of a product

Some repos run ongoing work rather than build one product: release planning, videos,
posts, a brand, a website. Make one with `majles new <slug> --workspace` (or
`majles adopt --workspace`). It gets the same agents and rules. In place of the MVP and the
phase plan, its `CLAUDE.md` has a table of workstreams, each with a cadence (weekly, per
release or on demand) and the folder its files live in, a decision log in
`plan/DECISIONS.md`, and slices, with a v0 and `Ships when:`, only for the workstreams that
build something. Setup asks what the workspace runs, its workstreams and which are built,
and the pace only when something is; then it makes one board epic per workstream.
`.majles.json` records `"kind": "workspace"`, and sync keeps it.

### A second opinion from another vendor

If you also pay for Codex, Gemini CLI, GitHub Copilot or Cursor, the critic can get a
second reviewer on another company's model. It is off unless you ask for it, and it runs
on that other subscription, not on Claude's:

```bash
majles second-opinion main..my-branch      # or a pull request number
```

It finds the first of `codex`, `gemini`, `copilot` and Cursor's `agent` on your machine
(`--tool` picks one), and shows what it would send: the critic's brief and the diff, with
the size. The full text is in `.majles/second-opinion-prompt.md`. Nothing is sent until you
say yes at the prompt, or run it again with `--yes`. The reply is saved to
`docs/reviews/second-opinion-<date>.md`, its summary first. No tool is given leave to
change files, and each runs in an empty temporary folder, away from your project; Codex
also runs read-only.

`majles done-check slice-1` (or a pull request number) lists the evidence a slice needs
before it is called done, each item present or missing, and exits 1 when one is missing.
It reads the tester's files, and the pull request's checks with `gh` when the project is
on GitHub. An item it cannot check there counts as missing, with how to check it by hand;
once you have, `--checked-by-hand gate` (or `all`) says so.

`majles try-check slice-1` reads the session's own try, `docs/status/tries/slice-1.md`,
before the developer hears a build is ready: who used it, the languages, a phone and a
desktop screenshot in each that exist, the art director's approval, the blind try, the developer's complaints held or
failed, how it felt and what a user would trip over. The blind try is a fresh `first-user`
agent that gets only the address, who it is and one goal, and says where it got stuck. It
exits 1 when a part is missing, and done-check counts it as one item. The format is in `docs/status/README.md`.

### An existing project

```bash
cd my-existing-project
majles adopt --modules core,ui,i18n           # dry run: lists every file it adds or replaces
majles adopt --modules core,ui,i18n --apply
```

`adopt` sets every shared file to the Majles version, so move anything project-specific
out of the files the dry run marks `update` first. It never overwrites a file the
project owns. The dry run also lists what your own `.gitignore` and `README.md` lack, and
adds the session-start hook to your own `.claude/settings.json`, keeping everything else in it.
Your `CLAUDE.md` stays, with the template beside it as `CLAUDE.majles.md` for setup to
merge. Without `--modules` it uses `core,ui,beads`. Then open Claude Code and say "set up
this project from SETUP.md".

A project made under one of Majles's earlier names moves over with `majles migrate`,
then `majles sync --apply`, on a branch.

### Work repos

For a repo you work in but did not make with Majles, such as your team's codebase, the
Majles plugin for Claude Code brings a short set of working rules into each session and
adds nothing to the repo. Install it once, then switch on each repo you want it in:

```bash
majles work setup        # runs `claude plugin marketplace add ashaherb/majles`,
                         # then `claude plugin install majles@majles --scope user`
cd my-team-repo
majles work on           # writes nothing in the repo
```

At each session start in a repo that is on, the plugin adds the rules in
`plugin/work/rules.md`: done means evidence from the real thing, one question at a time
with your recommended answer, read the code before arguing, short output, disagree out
loud, and never commit or push unless asked. The repo's own `CLAUDE.md`, `AGENTS.md`, CI
and conventions come first. Notes and handoffs go in a folder outside the repo, which
`majles work path` prints.

While the plugin is enabled, in any repo, a git guard refuses the git commands that lose
work or push to `main` or `master`: `reset --hard`, forced cleans and branch deletes,
discarding checkouts, dropped stashes, force pushes. Claude is told to ask you to run one
yourself if you mean it. It reads Bash commands and the shell that another plugin's tool
runs (an MCP tool given shell `code` or a list of `commands`). It cannot see a git button
in another app, or code in another language that calls git; in a Majles project,
`.githooks/pre-push` still refuses a push to `main` from any of them.

`majles work setup` also allows Claude to read and edit the notes folder, so a handoff
saves without a prompt (`--no-allow` skips that).

What it remembers lives in `~/.majles/repos/`, one folder per repo, named from its
`origin` remote, so every clone and worktree of one repo share it. `majles work status`
says whether this repo is on, when the hook last ran, and whether the plugin is
installed. `majles work off` switches it off and keeps the notes. A Majles project
already has the full rules, so `work on` refuses one. Inside Claude Code, the same
install is `/plugin marketplace add ashaherb/majles`, then `/plugin install majles@majles`.

The plugin also brings skills, in any repo, on or off. Type them, or ask in your own words
for the six marked *also by asking*:

| Skill | What it does |
| --- | --- |
| `/majles:interview` | Asks every open question about a plan in one round, each with a recommended answer (also by asking) |
| `/majles:review` | Two fresh reviewers check a diff against the repo's standards and against its intent; a finding counts only when it is shown (also by asking) |
| `/majles:diagnose` | Builds a pass/fail reproduction before the fix, and shows it passing after (also by asking) |
| `/majles:why` | Why the code is the way it is, from its history, with guesses marked (also by asking) |
| `/majles:handoff` | A dated note for the next session, saved in the notes folder |
| `/majles:catch-up` | What changed since you were last here, and what waits on you |
| `/majles:ship-check` | A go or no-go before a merge: the repo's checks, one review, the rollback, and a drafted PR description |
| `/majles:plain` | The last answer again, in plain words |
| `/majles:edit` | Takes the habits of machine-written text out of a draft, doc or PR description, keeps every fact, and says what it cut (also by asking: "unslop this") |
| `/majles:prototype` | Throwaway code on a marked branch to answer one design question (also by asking) |
| `/majles:wizard` | A script you run yourself for steps only you can do, such as setting secrets |
| `/majles:attempts` | Several fresh tries at one problem, each in its own worktree, keeping the best |
| `/majles:lessons` | Turns a mistake made twice into a check, and proves the check fails on the real past mistake |
| `/majles:help` | Which skill fits, and the `majles work` commands |

### Commands

```text
majles new <slug>             create a project in the current directory; --tools names
                              the other agent tools it is worked in
majles tools                  the agent tools the project uses; add or remove <name>
majles enable <module>        turn a module on
majles disable <module>       turn a module off
majles sync                   preview updates: --apply, --diff, --take <path>, --all
majles detach <path>          the project takes over a shared file; sync skips it
majles lint                   check the research, ADR, size and main-branch rules, where
                              each limit came from, each document's TLDR and length, and
                              the screens against ui-defaults.md; --strict fails on these
majles assumptions            the limits the team assumed, by status, with their age
                              --all: the team's own calls too; --tidy: file the settled ones
majles placeholders           list the setup placeholders left in the project's files
majles check                  what the session-start hook runs; quiet unless there is news;
                              --prompt is the prompt hook's restart reminder
majles autoupdate [on|off]    show or record whether sessions update Majles by themselves
majles board                  check what the board needs, and turn it on
majles board --off            go without the board on purpose; the session line shows weekly
majles research-find <words>  search earlier research in every project under the root
majles done-check <slice-N|PR> the evidence done.md asks for, each present or missing;
                              exits 1 if any is missing or unchecked; --pr N,
                              --tests <dir>, --checked-by-hand <item|all>
majles try-check <slice-N>    the try file before "ready to try": who, languages, phone
                              and desktop screens in each, the blind try, complaints;
                              exits 1 if a part is missing
majles second-opinion <PR|range>
                              the critic's brief and the diff, to another vendor's tool,
                              only after your yes; --tool <name>, --yes
majles adopt                  bring an existing project in
majles migrate                move a project made under an earlier name onto Majles
majles usage                  the plan usage last recorded; --check exits 1 at the
                              threshold; --statusline adds the status line if there is none
majles resume schedule        arm one job to resume the run after the limit resets;
                              --session, --at <time or limit message>, --permission-mode
majles resume list|cancel     show the job, or remove it and its lock
majles work on|off            switch Majles's work rules on or off for this repo; nothing
                              is written in it
majles work status|path       whether this repo is on and the plugin installed; the notes
                              folder, exit 1 when off
majles work setup             install the Claude Code plugin: --from <checkout>, --dry-run
majles bar [base]             added lines that lower the quality bar: suppressions,
                              skipped tests, loosened CI, lowered thresholds; any git
                              repo; --staged, --worktree, --warn, --json
majles worktrees [--remove P]  each worktree's size, state and pull request; removes one
                              only with --yes, and only when it is clean and merged;
                              git-ignored files go only with --include-ignored
```

Commands that act on one project use the current directory, or take its path as a last
argument. The root, where `new` creates projects and `--all` and `research-find` look,
is `--root <dir>`, else `$MAJLES_ROOT`, else the current directory. `majles --version`
prints the version.

### Secrets

A project's `.claude/settings.json` denies Claude's Read tool on `.env` files, `*.pem`
and `*.key` files and service-account JSON. A deny rule cannot stop a shell command, a
script or a test from reading the same file. Past the Read tool, the guard is the rule
that only your main session reads secrets, and a rule is an instruction, not a lock.
Keep real secrets out of the project folder where you can.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first; the
maintainer guide is [MAINTAINING.md](MAINTAINING.md).

If Majles saves you time, you can [sponsor the project](https://github.com/sponsors/ashaherb).

## License

[Apache 2.0](LICENSE). Made by [Ahmed Shaher](https://github.com/ashaherb).
