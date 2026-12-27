# Setting up this project

This is Claude's procedure for setting up a project made or adopted with Majles.
Follow it in order. The last step deletes this file.

**An adopted project** (brought in with `majles adopt`, not made with
`majles new`) already has its own files and history. Three things differ:

- If adopt kept the project's own `CLAUDE.md`, the template is beside it as
  `CLAUDE.majles.md`. Before step 1, make that the new `CLAUDE.md`: carry
  everything the old one says that still holds into its sections (what fits
  none goes under a heading of its own), keep its setup block, and delete
  `CLAUDE.majles.md`. The old `CLAUDE.md` is the interview's first source.
  Add the lines adopt listed as missing from `.gitignore` and `README.md`,
  where they apply.
- Step 4 is shorter when the repo already exists.
- Step 6's commit goes on a branch and a pull request, never straight to `main`.

<!-- WORKSPACE -->
## A workspace instead of a product

This project is a workspace (`.majles.json` records `"kind": "workspace"`): it
runs ongoing work, such as release planning, videos, posts, a brand and a
website, and only some of it is built. Follow the steps below, with these
changes.

**Round 1** shows "The idea" as usual and, in place of "The product", one line
per workstream: what it is, its cadence (weekly, per release or on demand) and
the folder its files live in. It asks these questions instead of the usual
ones, never more than four:

| # | Question | Fills | When |
|---|---|---|---|
| 1 | **What it runs:** "What does this workspace run, and for whom?" | the idea's lines | only if the description does not say |
| 2 | **The workstreams:** "Here are the workstreams I understood, each with how often it comes round and its folder. What should change?" | `WORKSTREAMS` | always |
| 3 | **What is built:** "Which of them ship something built, such as a website or an app? The rest stay recurring work on the board." | `BUILT_WORKSTREAMS` | always |
| 4 | **The pace,** the usual question, for the built parts only | `PACE` | only when something is built; otherwise where the code lives, when `gh` has no account |

Not asked: the developer's design (`none given: the architect decides`, unless
they gave one) and where the code lives when question 4 is the pace; both are
labelled defaults in the summary. A workspace's `CLAUDE.md` has no MVP lines
and no `HARDEST_TECHNICAL_QUESTION`, so skip those rows.

**Step 2:** `WORKSTREAMS` is one table row per workstream, such as
`| Videos | the launch cuts | weekly | media/ |`. `BUILT_WORKSTREAMS` names the
built ones, or is `none`; with none, `PACE` is `none: nothing is built`. Each
workstream's folder gets a `README.md` saying what it holds and who writes it
(`.claude/rules/ownership.md`). Then write `plan/DECISIONS.md` with entry 1:
the workstreams and why each has its cadence, opening with the TLDR block
(`.claude/rules/writing.md`).

**Step 4b,** once the queue is set up: one epic per workstream, with
`bd create "<workstream>" -t epic -d "<what it is>. Cadence: <cadence>. Files: <folder>"`.
Its recurring work becomes tasks under it (`--parent <epic id>`) as it comes up.

**Step 5:** `tools/render_decisions.py` reads `.majles.json`, and for a
workspace it renders `plan/DECISIONS.md` on the published page too.

**Step 6:** the next step is the workstream due soonest, or, for a built part,
"run the architect on Built parts in CLAUDE.md".

<!-- /WORKSPACE -->
## 1. Interview

The interview is two rounds. Round 1 shows what you understood and asks at most
four questions. Round 2 is one summary and one yes. Nothing is written to a file,
and nothing is created outside this folder, until the developer has said yes to
the summary. A developer who skips the questions still gets the summary and its
yes ("When the developer skips the questions", below).

**Why two rounds:** a five-round interview took seven developer turns before one
file was written, and its last round asked for what the machine already said.

### Round 1 of 2: what I understood, and at most four questions

Start from whatever the developer gave: a line, a page, or only "set up this
project" (and, in an adopted project, its old `CLAUDE.md`). Then:

1. **Read the account facts from the machine**, without asking: the slug given
   to `majles new` (or, in an adopted project, the `origin` remote),
   `gh auth status`, and `git config user.email`. They are shown in the summary
   to confirm, never asked as a round ("The account facts", below). No `gh`, or
   no account signed in to it, only means GitHub is not the default for where
   the code lives. If anything else fails, run `majles doctor`: it names each
   problem with the command that fixes it.
2. **Show what you understood so far, for the idea and the product only:** one
   short line for each item in "What round 1 shows" below. These are the lines a
   developer can correct at a glance. Tag each line:
   - **[you]:** the developer said it;
   - **[working assumption]:** you inferred it from what they said;
   - **[default]:** nothing they said bears on it, so you took the default.

   Keep it short: the developer reads it to correct it, not to admire it.
   Write it in plain words (`.claude/rules/talking.md`): never show a
   placeholder's name, a file name or an id the developer has not been told.
   Everything else waits for the summary ("What only the summary shows").
3. **Ask at most four questions,** the ones in "Round 1's questions" below, in
   one message. Never ask for what the developer already said. Where a question
   has an obvious set of answers (a choice, a default to accept), ask it with
   Claude Code's question tool (`AskUserQuestion`), whose "Other" lets the
   developer answer in their own words; ask the rest in plain text. Where the
   session has no question tool, ask them in plain text, numbered.

#### What round 1 shows

Each row is one line of what you understood. None of them is a question of its
own: a row is asked only when it is one of round 1's questions.

**The idea**

| Item | Fills |
|---|---|
| What it is, in a paragraph | `ONE_PARAGRAPH_DESCRIPTION` |
| Who it is for: what they know, how they arrive, how long they give it | `WHO_IT_IS_FOR` |
| The one-line thesis: why it should exist, and what it refuses to be | `THESIS` |
| Its name, and whether the name is settled or a working name | `PROJECT_NAME`, `NAME_STATUS`, and the name rule in `constraints.md` |

**The product**

| Item | Fills |
|---|---|
| The core loop, the one thing a user does | `CORE_LOOP`, `CORE_FLOWS` |
| What the MVP must do | `MVP_MUST_DO` |
| What is out of scope, but must stay possible later | `OUT_OF_SCOPE_BUT_KEEP_POSSIBLE` |
| The single number that says it is working | `SUCCESS_METRIC` |

#### Round 1's questions

Round 1 always asks the first two. It asks the third only when no account is
signed in to `gh`; otherwise GitHub is the default, stated in the summary, where
the developer can change it. It asks the rest only when needed, so it never asks
more than four.

| # | Question | Fills | When |
|---|---|---|---|
| 1 | **The pace:** "Do you want something real you can use in about a week, or a fuller build over about a month?" A choice; a week is the default, and is labelled as one | `PACE` | always |
| 2 | **The developer's design:** "Do you already know how it should be built (stack, hosting, data)? If yes, tell me. If not, the architect will decide and explain." | `DEVELOPER_DESIGN` | always |
| 3 | **Where the code lives:** "Where should your code be kept? On GitHub, online, where you see each change before it goes in; on another site you use, such as GitLab, where you make an empty project and paste its address; or only on this computer, with a backup folder if you like." A choice; the default is GitHub when `gh auth status` shows an account signed in, else this computer only, and is labelled as the default | `CODE_HOST`, and the account lines ("Where the code lives", below) | only when `gh auth status` shows no account; else GitHub, shown in the summary |
| 4 | The item, in either table, whose wrong guess would most change the plan; when 3 was not asked, also the item with the next most costly guess. With no description at all: "What is it, and who is it for?" | those items' | only if needed |

A guess that would not change the plan is not a question: it is a
**[working assumption]** line, which the developer corrects in the summary.

#### What only the summary shows

These items are not shown in round 1. Each appears once, in round 2's summary:
as **[you]** where the developer already said it, otherwise as a **[default]** or
a **[working assumption]**. Write each line in plain words that someone who does
not build software can judge. Where they could not judge it, take the default
and do not ask.

**The limits**

| Item | Fills |
|---|---|
| What must never be compromised | `NON_NEGOTIABLES`, each marked as the developer's words or drafted |
| Who builds it, the budget, the time, what they want to learn, and any other rule every agent must keep | `CONSTRAINTS`; `CONSTRAINT_TITLE`, `CONSTRAINT_BODY` and `CONSTRAINT_WHY` in `constraints.md`, one section per standing rule |
| Whether children use it, or it takes payments, holds health or money records, or serves a regulated client | the legal module |
| What looks hardest to build, in plain words (for example "sending reminders by text message"). Not asked: the architect sharpens it | `HARDEST_TECHNICAL_QUESTION` |

**The shape**

| Item | Fills |
|---|---|
| The languages, and whether any is written right to left. Default: the language of the description | `LANGUAGES`; more than one language turns on the i18n module |
| Whether people use it on a screen; whether its content is itself the product (articles, templates, courses, skills); whether it calls an AI model while it runs | whether the ui module stays on; the content module, with `CONTENT_UNIT`, `CONTENT_FORMAT`, `CONTENT_HARD_RULES` and `EDITORIAL_STANDARD` taken from what they said or written as working assumptions; the ai module |
| Anything already made (drafts, designs, specs) to treat as input. Default: none | `EXISTING_MATERIAL` and `EXISTING_MATERIAL_PATH` in `constraints.md` |
| One line, "Tools: <the `tools` list in `.majles.json`>". Not asked: `majles new --tools` set it, and `majles tools` changes it later | nothing |
| A to-do board on this machine that the agents share, so you can see who is doing what. Default: yes | whether the beads module stays on; a no goes to step 4b, never straight to `majles disable beads` |

A no to the board is not acted on here. Step 4b tells the developer what the
board gives them, and that `majles board` turns it on later, before it honours
the no.

#### The account facts

The owner, the commit address and the repo name are read from the machine, never
asked as a round:

| Fact | Read from | Fills |
|---|---|---|
| The repo name | the slug given to `majles new`, or the `origin` remote in an adopted project | `REPO_SLUG` |
| The owner and how a writing `gh` command runs (GitHub only) | `gh auth status`: the active account, and any others | the owner in step 4, `GH_ACCOUNT` |
| The commit address | `git config user.email` | `GIT_EMAIL` |
| The visibility | private, unless the developer said otherwise | `REPO_VISIBILITY` |

**Never take the machine's default when it is a work account.** If the active
`gh` account or the commit address belongs to an employer (an organisation's
account, a company's email domain) and nothing the developer said makes this the
employer's project, do not use it. If `gh auth status` lists another account,
propose that one and the address it commits with, and say in the summary why the
default was passed over. If it lists none, that is a costly guess: ask which
account owns the repo (a follow-up, below). A repo made under the wrong owner is
hard to move.

#### Where the code lives

Round 1's third question, or the default stated in the summary, picks one of
three, and the account lines follow it:

- **GitHub:** everything above. `CODE_HOST` is `GitHub`.
- **Another host** (GitLab, Gitea, Bitbucket, a server of their own): no `gh`
  and no owner. The developer makes an empty private project there and pastes
  its address, which becomes the remote. If they have not yet, the Remote line
  reads "the address you paste after your yes". `CODE_HOST` is
  `another host: <its name>`.
- **This computer only:** no host and no `gh`. The backup is optional: a folder
  on a USB drive, or one their cloud drive syncs. The remote is a bare
  repository in that folder, or "none". `CODE_HOST` is `this computer only`.

Off GitHub, `GH_ACCOUNT` is `none: not on GitHub`, the Owner line reads "none:
not on GitHub", and only the commit address is checked against a work account.

**A benchmark run** is this computer only, with nothing asked. When the
environment variable `MAJLES_BENCH` is set (`printenv MAJLES_BENCH` prints a
value), Majles's own benchmark is playing the developer from a script. Do not ask
where the code lives: it is this computer only, backed up to the folder in
`MAJLES_BENCH_REMOTE` (a local bare repository the benchmark made), or with no
remote when that is unset. Create no GitHub repo, push nothing to GitHub, and do
not ask about the owner. The summary's Owner line reads "none: a benchmark run,
local only". Everything else, the commit address included, is read and shown as
usual.

### Follow-up questions

Ask a follow-up only when an answer is costly if wrong, for one of three
reasons, and say which one in the question:

- **Vague:** the answer cannot be checked. Asked who it is for, the developer
  says "runners". "That is too vague to check: who uses it in its first month,
  and how do they find it?"
- **Contradiction:** two answers disagree. They want members to see which runs
  they went to, and also no accounts. "These two contradict: tracking who went
  needs some kind of account. Which one gives way?"
- **Costly guess:** a wrong guess would be expensive to undo. The active `gh`
  account looks like a work account, and no other is signed in. "A wrong guess
  here is costly, because a repo made under the wrong owner is hard to move:
  which account should own it?"

Ask at most two follow-ups at a time. If an answer is still unsure after one
follow-up, write the working assumption and label it as one; do not ask again.

### When the developer skips the questions

A developer may say "skip the questions", "pick sensible defaults", or answer
some of round 1 and not the rest. That waives round 1's questions, never the
summary and its yes. Then:

1. **Fill what can be derived:** from the description, the old `CLAUDE.md` in
   an adopted project, and the account facts this machine gives (the slug,
   `gh auth status`, `git config user.email`).
2. **Make every other answer a default,** labelled **[default]** or
   **[working assumption]** in the summary: the pace is a week, and the
   developer's design is none given, so the architect decides; the code lives
   on GitHub if `gh` has an account signed in, else on this computer only, with
   no backup yet. One that is an
   assumption by the list in `.claude/rules/assumptions.md` is shown in plain words, what
   it limits and what it costs, with no number: "sessions last under an hour".
   It gets its number when it is registered in `docs/assumptions.md` after the
   yes ("Then record it").
3. **Show the one summary below,** in full, with the account setup shown
   plainly.
4. **Ask for one yes,** in one question, before writing a file or creating
   anything outside this folder. "Skip the questions" is not that yes.

A developer who answers part of the interview gets the same: their answers as
theirs, the rest as labelled defaults, the same summary, the same one yes.

### Round 2 of 2: the summary and one yes

Every path reaches this summary: after round 1's answers, after a skip, or after
a partial answer. Show it, and ask the developer to confirm or correct it.
It lists round 1's lines, with the developer's answers in them, and, once,
every item of "What only the summary shows", in plain words. Each line is
tagged **[you]**, **[working assumption]** or **[default]**. The pace and the
developer's design are on their own lines; the non-negotiables are each marked
as theirs or drafted; and the modules that will be turned on and off are listed,
each by what it gives the developer, for example "a to-do board the agents
share", not by its module name alone.

Write it as `.claude/rules/talking.md` says, so someone who does not build
software can check it: no placeholder name, file name or id without plain words
saying what it is. An assumption is shown in plain words only ("sessions last
under an hour"): it has no number until it is registered after the yes.

It ends with the account setup, one line each, so a wrong account is caught
before anything exists:

- **Where the code lives:** GitHub, the other host by name, or this computer
  only, with its backup folder or "no backup yet";
- **Owner:** the GitHub account the repo is created under, and the repo name,
  or "none: not on GitHub";
- **Remote:** the `origin` URL or folder that will be written, or "none";
- **Email:** the address every commit is made with;
- **Visibility:** private, unless the developer said otherwise.

Apply any correction and show the changed lines again. Then ask for one yes.
Write nothing, not even `docs/direction.md`, and create nothing (no `git init`,
no `gh repo create`, no push), until they confirm. No path reaches step 2 or
step 4 without this yes.

### Then record it

Write every answer in the developer's terms, specific and checkable. A vague
thesis or audience makes every agent downstream worse. Where the developer is
unsure, write the working assumption and label it as one; one of a
kind `.claude/rules/assumptions.md` lists also gets an entry in
`docs/assumptions.md`, `Assumed by: setup`.

Record what the developer actually said, quoted and dated, in
`docs/direction.md`. The answers to the pace and to the developer's design are
recorded there too, word for word, like every answer, so `PACE` and
`DEVELOPER_DESIGN` can cite them. A non-negotiable the developer stated links to
its entry; one you drafted from their description is marked "drafted", and never
becomes a gate without their yes (`.claude/rules/asking.md`).

## 2. Fill the placeholders

Placeholders look like `{{LIKE_THIS}}`. List them with:

```bash
majles placeholders
```

It reads only the files the project owns (the "once" list in `.majles.json`), never
footage, generated files or anything else in the repo.

They appear only in files the project owns: `CLAUDE.md`, `README.md`,
`.claude/rules/constraints.md`, `.claude/rules/git-account.md` (filled in step
4), and `content/README.md` if the content module
is on. Never put project facts in a shared file. Sync would overwrite them.

Every value goes in raw: no backticks, quotes or bold of its own. Where a
placeholder sits inside backticks in the file (`GIT_REMOTE`, `GIT_EMAIL`,
`GH_ACCOUNT`, `CODE_HOST`, `REPO_SLUG`, `EXISTING_MATERIAL_PATH`), the file already supplies
them, and a value with its own would come out doubled.

- `DECISION_LOG_URL` and `STATUS_PAGE_URL` are filled in step 5.
- `PACE` is `a week` or `a month`, then the `docs/direction.md` entry the
  developer chose it in, for example `a week (docs/direction.md#d-2)`. A pace
  the developer did not choose is the default, `a week`; it sets how deep Phase
  0 goes, so it gets an `A-N` in `docs/assumptions.md` and cites that instead,
  for example `a week (default, A-N)`, with the entry's number. The architect
  reads this line, and reads a project without a `**Pace.**` line as a week.
- `DEVELOPER_DESIGN` is a one-line summary of the design the developer gave
  (stack, hosting, data) and its entry, for example `Django and Postgres on
  one small server (docs/direction.md#d-3)`. When they gave none, it is
  exactly `none given: the architect decides`. The architect reads this line.
- `CORE_FLOWS` names the flows the phase plan's slices are cut from. Phase 0's
  first ADR is the deployment model; after it, the pace sets how many more: a
  week allows at most one more, a month as the Phase 0 brief says. Any other
  foundational decision the developer names goes in the Phase 0 brief's
  **phase plan** bullet, as a decision under the slice that needs it.
- When the i18n module is on, add to the Phase 0 brief's **phase plan** bullet: "The i18n
  and RTL ADR goes under slice 1, `Needed by: slice 1`." Every screen is built
  on it.
- In `constraints.md`, delete every section that does not apply, including
  its italic "keep only if" note. Each section kept cites where it came from:
  the developer's entry (`docs/direction.md#d-N`), or its `A-N` in
  `docs/assumptions.md`, or says `(team's call)`. `majles lint` reports a limit
  that names none of them.

## 3. Modules

```bash
majles enable i18n      # more than one language, or any right-to-left one
majles enable content   # the content is the product; adds the editor and content/README.md
majles disable ui       # no visual interface: removes the designer, the art
                       # director, design/, art-direction/ and their rules
majles enable ai        # calls a model at runtime: adds the ai agent, its rule,
                       # and evals/README.md
majles enable legal     # minors, payments, health or financial data, or a
                       # regulated client: adds the legal agent and docs/legal/
majles disable beads    # only when the developer says no to the queue and its
                       # board; step 4b asks. Removes .claude/rules/beads.md
```

After `enable i18n` or `enable ai`, add `i18n.md` or `ai.md` to the rules list
in `CLAUDE.md`; after `disable beads`, remove `beads.md` from it; after `disable ui`,
remove `ui-defaults.md` and `quality-bar.md`. If the content role has a better name in this domain
(a marketplace of templates might call it "curator"), leave `editor.md` alone.
Instead, `majles detach .claude/agents/editor.md`, then rename the file and its
`name:` field.

## 4. Repo

Only after the summary's yes (step 1). The repo is created with the owner,
remote, email and visibility the summary showed; if any of them has to change,
show the changed line and ask again before creating anything.

**An existing repo** (an adopted project, where `git remote get-url origin`
prints a URL): skip 2. Check that `git config user.email` is the address the
developer commits with, then do 3 and 4, with `GIT_REMOTE` taken from the
existing `origin` and `CODE_HOST` from its host: `GitHub`, the other host by
name, or `this computer only` for a folder.

1. `git init -b main`, and set `git config user.email` to the address the
   developer commits with.
2. Make the remote, by where the code lives (step 1):
   - **GitHub:** check `gh auth status`, and that the active account is the one
     the summary named as the owner. Then `gh repo create <owner>/<slug>
     --private`, and add the remote it prints as `origin`.
   - **Another host:** unless they pasted it already, ask the developer to make
     an empty private project named `<slug>` there, with no README, and to paste
     the address it shows for cloning. `git remote add origin <address>`, then
     `git ls-remote origin`. If that fails, say why in plain words (not signed in
     on this computer, a typo) with the fix, and go on: work is safe locally, and
     only step 6's push waits for it.
   - **This computer only:** with a backup folder, `git init --bare
     "<folder>/<slug>.git"`, then add that path as `origin`. With none, no remote.
   - **A benchmark run** (`MAJLES_BENCH` set, step 1): this computer only, and add
     `$MAJLES_BENCH_REMOTE` as `origin` when it is set; it already exists. Never
     run `gh`.
3. Fill `.claude/rules/git-account.md` from the summary's account lines, each value raw
   (the file already wraps the first four in backticks): `CODE_HOST` (`GitHub`,
   `another host: <its name>` or `this computer only`), `GIT_REMOTE` (the `origin`
   URL or path, or `none`), `GIT_EMAIL` (the commit address), `GH_ACCOUNT` (how a
   writing `gh` command runs, for example plain `gh` or
   `GH_TOKEN=$(gh auth token --user <owner>) gh` when the machine has several
   accounts; `none: not on GitHub` off GitHub, `none: a benchmark run` in one), and
   `REPO_VISIBILITY` (`private` unless the developer said otherwise). Then read the
   lines back: a value with two backticks on each side carried its own; take them out.
4. Turn on the guard that keeps `main` for merges after the gate:
   `git config core.hooksPath .githooks`. Every later clone needs it too;
   `majles lint` reports one that does not.

## 4b. The work queue (beads module, on by default)

The board is one of Majles's core features. It is one queue of work that every
session and agent shares, with a page on this machine that shows who has what
and what blocks what. Without it, sessions cannot see each other's work, and
the developer has no one view of it.

It needs three things, all open source (MIT), self-hosted and free. Nothing
here talks to a hosted service.

- `bd`, the queue, pinned to version 1.3.4, a tested release. Never install
  1.2.1: it was published by accident, and migrates the database so that other
  versions refuse it.
- Node 22 or later, which the board view runs on.
- beads-ui (`bdui`), the board view.

If the developer said no to the queue in the interview, tell them in one line what
they give up (the opening of this section), and that `majles board` turns it on
later. If they still say no, do as "Continue without the board" says below for
a missing `bd`. Otherwise run:

```bash
majles board
```

It lists each of the three as present or missing, with the install commands for
this machine. If it lists nothing missing, go on to "Then set up the queue".

**If anything is missing, stop.** Never turn the board off, skip a part of it,
or install anything without asking. Tell the developer, in a few lines:

1. what is missing, by name;
2. why it matters, in the sentences that open this section;
3. the exact commands that install it on their machine, from `majles board`'s
   output and the ways below.

Then ask: **install it now, or continue without the board for now?** Wait for
the answer. It is theirs to make, not yours.

- **Install now:** install what is missing, in the ways below, then run
  `majles board` again until it lists nothing missing.
- **Continue without the board:** if `bd` is there and only Node or beads-ui is
  missing, keep the module on and set up the queue below: it works without its
  view. If `bd` is missing, run `majles disable beads`, remove `beads.md` from
  the rules list in `CLAUDE.md`, and skip the rest of this step. Either way,
  run `majles board --off`: it records their no, with the date, in
  `.majles.json`. Tell the developer that a session start will say the board is
  off once a week, not every session, and that `majles board` turns it on any
  time. Write the same in `README.md`, under how to run it.

The ways to install each one, using what is already there (`command -v brew`,
`node --version`). Stop at the first way that works.

`bd`:

- with Homebrew (macOS or Linux): `brew install beads`. Homebrew installs its
  own current version, not the pin; check `bd version` afterwards, and if it
  prints 1.2.1, uninstall it and use another way;
- with Node 22 or later: `npm i -g @beads/bd@1.3.4`;
- otherwise, the release binary for this machine, checked against the
  release's checksums. This needs `gh`, which a project on GitHub has anyway
  (off GitHub without it, take one of the ways above). Each line
  runs only if the one before it worked, so a checksum mismatch installs
  nothing:

  ```bash
  v=1.3.4
  os=$(uname -s | tr A-Z a-z); arch=$(uname -m | sed 's/x86_64/amd64/; s/aarch64/arm64/')
  tmp=$(mktemp -d) && cd "$tmp" &&
    gh release download "v$v" -R gastownhall/beads -p "beads_${v}_${os}_${arch}.tar.gz" -p checksums.txt &&
    shasum -a 256 -c --ignore-missing checksums.txt &&
    tar xzf "beads_${v}_${os}_${arch}.tar.gz" ./bd &&
    mkdir -p ~/.local/bin && mv bd ~/.local/bin/
  cd - && rm -rf "$tmp"
  ```

  The checksum line must print `OK` (on Linux without `shasum`, use
  `sha256sum -c --ignore-missing checksums.txt` in its place). If it prints
  `FAILED`, or any line fails, nothing was installed: do not look for another
  way past it; tell the developer, and treat `bd` as not installable. If `~/.local/bin` is not on
  `PATH`, tell the developer which line to add to their shell profile.

Node 22 or later:

- on macOS: `brew install node`;
- on Linux: the distribution's package manager, if its Node is 22 or later
  (check with `node --version` afterwards);
- otherwise, on either: the official installer or binary from
  https://nodejs.org/en/download.

Never pipe a downloaded script into a shell to install any of these.

beads-ui: `npm i -g beads-ui`. If that fails with a permission error, never use
`sudo`; run `npm i -g --prefix ~/.local beads-ui` instead.

Then set up the queue:

```bash
bd init -p <prefix> -q --skip-hooks --skip-agents --setup-exclude
bd config set dolt.local-only true   # refuses any push to a remote
bd metrics off                       # usage metrics are on by default

ex="$(git rev-parse --git-common-dir)/info/exclude"
grep -vE '(RECOVERY|SESSION)\*\.md' "$ex" > "$ex.tmp" && mv "$ex.tmp" "$ex"
```

The flags matter. A bare `bd init` points `core.hooksPath` at `.beads/hooks`,
which silently turns off `.githooks/pre-push` and its guard on `main`. It also
makes its own commit, and writes `AGENTS.md`, `CLAUDE.md` text, a SessionStart
hook in `.claude/settings.json` and files for other editors, whose instructions
conflict with the rules here. `--setup-exclude` keeps `.beads/` out of git,
which stays, and also hides `RECOVERY*.md` and `SESSION*.md` files, which the
last line undoes.

Check that it did no harm:

```bash
git config core.hooksPath       # still .githooks
git status --short              # no AGENTS.md, no .beads/, no settings change
git log --oneline -3             # no commit made by bd
```

Pick a free local port for the board and write it into `README.md`, under how
to run it: `bdui start --port <port>`, then `http://127.0.0.1:<port>`. It
binds to this machine; never pass `--host`. Never run `bd dolt push`,
`bd sync`, or point `bd backup` at DoltHub or any hosted service; `bd` backs
the queue up to `.beads/backup` by itself (`.claude/rules/beads.md`).

## 5. Decision log

**A project that already publishes a decision log page** (its old `CLAUDE.md`,
its `README.md` or its decision records give the link): reuse that link.
Write it into `DECISION_LOG_URL` and publish no new page for the log, so the
developer never gets two pages with the same title. Update that page in place
only if it shows what `tools/render_decisions.py` renders; a page for the
project's own log stays as it is. Tell the developer which link was kept. The
same holds for an existing status page and `STATUS_PAGE_URL`. Publish only
the pages the project does not have yet.

The two pages are published as claude.ai Artifacts when this session can
publish them: it needs a claude.ai sign-in and a tool for publishing Artifacts.
Check that before rendering. If it cannot, or publishing fails, do not stop:
keep the pages as files in the project instead, which `.gitignore` already
leaves out of git, and write their paths in place of the URLs:

```bash
python3 tools/render_decisions.py docs/status/decisions.html
python3 tools/render_status.py docs/status/status.html --decisions-url decisions.html
```

`DECISION_LOG_URL` is then `docs/status/decisions.html` and `STATUS_PAGE_URL`
is `docs/status/status.html`. The developer opens them in a browser, and
regenerating them is how they are published from then on. Tell the developer
which way was used. Then skip to the tests below.

With Artifacts, render the page into the scratchpad:

```bash
python3 tools/render_decisions.py <scratchpad>/<slug>-decisions.html
```

Unless the project already has the page (above), publish it as a **new**
Artifact, and write its URL into `DECISION_LOG_URL` in `CLAUDE.md`. Then render
the status page and publish it as a second new Artifact, unless one exists,
writing its URL into `STATUS_PAGE_URL`:

```bash
python3 tools/render_status.py <scratchpad>/<slug>-status.html --decisions-url <DECISION_LOG_URL>
```

Then run the tests:

```bash
python3 -m unittest tools/test_render_decisions.py tools/test_render_status.py tools/test_statusline.py tools/test_gate_step.py
```

## 6. Finish

1. Delete the setup block at the top of `CLAUDE.md`, the template line under the
   heading in `README.md`, and this file, `SETUP.md`.
2. Run `majles placeholders`. It must find none. From now on `majles lint` reports
   any placeholder left in the project's own files.
3. Make one commit, "initial commit from majles", including `.majles.json`,
   and push it if there is an `origin`. This is the one push to `main` there will
   ever be, before a pull request can exist:
   `ALLOW_MAIN_PUSH=1 git push -u origin main`. Everything after goes through a
   branch and a pull request, or off GitHub a local merge after the gate
   (`.claude/rules/git.md`). An adopted project
   already has `main`, so its commit goes on a branch, such as `adopt-majles`,
   and reaches `main` through a pull request like any other change.
   In a benchmark run, the push goes to the local `origin` from step 4, or is
   skipped when there is none.
4. Tell the developer to start a new session so the agents, rules and hook
   load, and that Phase 0 starts with "run the architect on the Phase 0 brief
   in CLAUDE.md". Tell them plainly what that turn costs: it is the most
   expensive one at the start, about $7 at API prices in one measured run on a
   small app (or that much of a subscription plan's usage), and its research
   requests are what drive it (Majles's `README.md`, "Start Phase 0"). If the
   board is off, say so again: what is missing, and that
   `majles board` turns it on. If the code lives on this computer only, say so
   plainly, with how it is backed up (`.claude/rules/talking.md`).
