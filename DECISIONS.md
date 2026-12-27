# Majles decisions

Why the code looks the way it does. Newest last. An entry is never rewritten or
deleted; a later one supersedes it and says why.

Entries 1 to 4 were made before the first public commit and are restated here
from the pre-release log.

## 1. Apache 2.0

Problem. An open-source licence has to be chosen before the first public
commit, and changing it later needs every contributor's consent.

Choice. Apache 2.0. It is permissive, carries an explicit patent grant that
enterprise users look for, and keeps a paid enterprise layer possible later.
MIT was the alternative: simpler, but without the patent grant.

**Consequence:** contributions come in under the same licence (section 5), so
no separate contributor agreement is needed.

## 2. No telemetry in v0.1

Problem. Usage data would show which modules matter, but a tool that runs in
every session of someone's project has to earn trust before it asks for any.

Choice. v0.1 sends nothing. Any telemetry is a later release, opt-in and off
until the user says yes.

**Consequence:** the README can say plainly that Majles makes no network calls.
Adoption is measured from outside the tool until then: stars, downloads,
issues.

## 3. A project's CLAUDE.md and README.md ship from template/

Problem. The template's `CLAUDE.md` and `README.md` sat at the repo root, where
they doubled as the repo's own. A Claude Code session opened here read a setup
block telling it to set up a new project, and a visitor to the public repo
would have seen a page of placeholders.

Choice. They live in `template/`, and the manifest ships them to the project's
root (`once template/CLAUDE.md -> CLAUDE.md`). The root `CLAUDE.md` is
maintainer notes, and the root `README.md` is the public page.
`majles/test_template.py` fails if either is listed as shipped, or carries a
placeholder or a setup block.

**Consequence:** a project's lock file records these files by their
destination, so projects see no change. The other owned templates
(`.claude/settings.json`, `constraints.md`, `docs/direction.md`) stay at their
shipped paths, because they do no harm as this repo's own.

## 4. CI runs on Linux while the repo is private, then on macOS too

Problem. The tests need Python 3.10 to 3.13 on Linux and macOS. On a private
repo, a macOS minute costs ten Linux minutes from the monthly allowance. The
tests also need a real version matrix: `render_status.py` once held a Python
3.12-only f-string that no local run on 3.13 could catch.

Choice. One workflow, on ready pull requests only, matching
`.claude/rules/git.md`. It runs Python 3.10 to 3.13 on Linux always, and adds
macOS only when the repo is public, where Actions minutes are free. The switch
is an expression on `github.event.repository.private`, so going public needs no
edit. Each job also builds the wheel, installs it into a fresh virtual
environment and runs `majles new`.

**Consequence:** while private, macOS behaviour is checked only by local runs.

## 5. The studio module is not part of Majles

Problem. The `studio` module harvested reusable game code into one shared
repository on the author's machine. It assumed a particular way of working
across several games, which most users do not have.

Choice. It is not shipped. `majles enable` offers `ui`, `i18n`, `content`,
`ai`, `legal` and `beads`.

**Consequence:** sync would have deleted the studio files from a project that
had the module, since they left the manifest. `RETIRED` in `majles/cli.py`
names a retired module's files, and sync keeps them as the project's own
(detached) and turns the module off. Any module retired later goes in that list
too.

## 6. The name is Majles

Problem. The tool was named Majlis while it was being built. Before launch, the
maintainer settled on Majles, the same word ("the sitting"), spelled as it is said.

Choice. Majles everywhere: the package, the module, the `majles` command, the lock file
`.majles.json`, the shared rule `.claude/rules/majles.md`, the docs and these entries,
which were renamed in place because none of it had been released. The Arabic name,
مجلس, does not change.

**Consequence:** projects made under the earlier names keep working. The CLI reads
`.majlis.json` and `.boilerplate.json`, `majles migrate` converts them and the old
SessionStart hook, and the next sync moves the old rule file. The old name appears only
in that compatibility code, its tests, and the changelog.

## 7. CI proves the install against the built wheel, not PyPI

Problem. Launch needs `pipx install majles` and `uv tool install majles` to work on a
clean Linux, but nothing is on PyPI until launch day, and a check against PyPI would
test whatever is published, not the pull request.

Choice. One extra job, `install`, builds the sdist and wheel with `python -m build`,
installs the wheel with `pipx` and, separately, with `uv tool install`, each into
its own temp tool directory, then runs `.github/scripts/install_smoke.sh`: `majles --version`
and `majles new` in a temp folder, asserting the expected files exist. The sdist is
installed into a venv and checked the same way. It runs on Linux only, Python 3.12,
under the same ready-pull-request trigger as the tests.

**Consequence:** the check cannot catch a PyPI-side problem (metadata rendering, a
name clash). After the first release, one manual `pipx install majles` on a clean
machine covers that.

## 8. Adopt writes the template CLAUDE.md beside the project's own

Problem. `adopt` kept an existing `CLAUDE.md`, as it keeps every file a project owns,
so the template's setup block and sections never arrived and setup had nothing to fill
(issue #4).

Choice. The template goes beside it as `CLAUDE.majles.md`, and setup's first step
merges the two into `CLAUDE.md` and deletes the extra file. Replacing `CLAUDE.md` and
moving the old one aside was the alternative: the setup block would load at once, but
the project's own instructions would stop loading until setup ran.

**Consequence:** adopt still never overwrites a file the project owns. The setup
block does not load in an adopted project until the merge, so adopt ends by telling
the user to start setup from `SETUP.md`.

## 9. Every agent runs on Opus or Sonnet

Problem. The 100x-engineer was pinned to `model: fable` (issue #25). Fable is a
model Claude Code gates behind its own consent and usage limit, so not every plan
has it. What Claude Code does when a subagent's pinned model is not on the plan is
unverified: its settings say `fallbackModel` is tried when a model is "overloaded
or unavailable", but not whether that covers a subagent's pin.

Choice. The 100x-engineer runs on Opus, like the other agents that judge. The team
then needs only Opus and Sonnet, and nothing depends on unverified fallback
behaviour. Keeping Fable and documenting the fallback was the alternative: better
reviews for those who have it, and a silent downgrade or a failure for those who do
not.

**Consequence:** a test fails if any shipped agent pins a model other than `opus`
or `sonnet`. A user who has Fable detaches the agent and changes its `model:` line.

**Still open:** whether the 100x-engineer should go back to Fable once every plan
has it.

## 10. The secrets deny list names `.env` variants instead of `.env.*`

Problem. The template denied Claude's Read tool only `.env` and `.env.local` (issue #45),
and the obvious widening, `.env.*`, also denies `.env.example`. Deny rules win over allow
rules, and the template commits `.env.example` (its `.gitignore` keeps it) for agents to
read and edit.

Choice. The list names the usual variants (`.env`, `.env.local`, `.env.*.local`,
`.env.development`, `.env.production`, `.env.staging`, `.env.test`), plus `*.pem`, `*.key`
and service-account JSON, each at the root and in any folder. The agents rule and the
README say plainly that a deny rule stops only the Read tool, not a shell command.

**Consequence:** a variant not on the list, such as `.env.prod`, is not denied. A test
checks that the listed names are denied and `.env.example` is not. A project that keeps
no `.env.example` can switch to `.env.*` in its own settings.

## 11. Private names are checked by digest

Problem. The neutrality test named the private projects, products and accounts it
guards against, so the public repo listed them (issue #46).

Choice. Generic patterns (home paths, the maintainer's public account) stay written out.
Private names are kept only as the first 16 hex digits of a SHA-256 of the lowercased
word, and every word, and every run of words joined by `.` or `-`, in each file is hashed
and compared.

**Consequence:** the test file names nothing private, and a hit reports the line, not the
word. The digests hide the names from a reader, not from someone guessing and hashing
candidate words. Adding a name means computing its digest (the test's comment has the
command).

## 12. The board is never off quietly

Problem. Setup turned the `beads` module off when `bd` could not be installed, and
skipped the board view when Node was missing, then carried on (issue #54). The README
said so in passing. A user could end up without the board and never know, and the
board is one of Majles's core features. The maintainer, on 2026-11-10: "I hate it.
This needs to be vocal. The board is one of the most important features, If it's
disabled due to missing packages, the user needs to be aware of it and there should be
a path to enable it in the future."

Choice. The board is loud while it is off, and has one way back. Setup stops when
`bd`, Node 22 or beads-ui is missing, says what and why, gives the install commands,
and asks: install now, or continue without the board for now. It never decides for
the user. While the module is off, or `bd` or `bdui` is not on the `PATH`, the
session-start notice carries one line saying so, with `majles board`, on every session.
`majles board` checks all three, prints the install commands for macOS or Linux, and
turns the module on once `bd` is there. Keeping the board optional and silent, with
the README's note as the only signal, was the alternative: fewer lines at session
start, and a user who never learns what they lost.

**Consequence:** a project that declines the board hears about it at every session
until the board works; there is no switch to quiet it. The notice reads only the lock
and the `PATH` (no subprocess), so the hook stays inside its 10-second timeout, and it
stays silent while `SETUP.md` exists. `bd`'s pin and the queue setup lines live in both
`cli.py` and `SETUP.md`, and a test keeps them equal. No install line pipes a download
into a shell, since setup runs them through Claude: Node comes from Homebrew on macOS,
the distribution's package manager on Linux, or nodejs.org's download page on both, and
a test refuses a piped line.

**Still open:** whether a user who says no on purpose should be able to quiet the
notice. Closed by entry 13.

## 13. A no to the board is quiet, but not gone

Problem. Entry 12 left a user who declines the board on purpose hearing about it at
every session, with no way to quiet it.

Choice. The maintainer's, on 2026-11-10, word for word: "Quiet, but not gone: saying
no in setup, or `majles board --off`, records the choice. The notice then shows once a
week, not every session, and `majles board` still turns it on any time." The no is
`board_declined`, a date, in `.majles.json`, because it is the project's choice and
travels with the project to every clone. The date the weekly line last showed is
machine state that changes every week, so it goes in the git directory
(`majles-board-notice`), shared by worktrees and never in the working tree. A board
that is off because something is missing, with no recorded no, still shows every
session. `majles board --off` records only; `majles disable beads` removes the module.

**Consequence:** this supersedes entry 12's "there is no switch to quiet it". Without a
git directory there is nowhere to keep the last date, so the line shows every session
from the seventh day after the no; a stamp that cannot be read counts from the no; a
date that does not parse makes the line show every session. Too loud is the safe
failure. `majles board` deletes the no once `bd` is there.

## 14. Setup interviews in five rounds, and follows up only for a reason

Problem. Setup filled what it could from the description, then asked one batch of up to
20 questions, then at most two at a time (issue #55). A batch that size is hard to
answer well, and setup never showed what it had understood, so a wrong guess went
straight into the files. The maintainer, on 2026-11-10: "For Majles, I want the initial
setup to be more structured. It should ask followup questions if it needs".

Choice. Step 1 of `SETUP.md` is five short rounds, each headed "Round N of 5": the idea,
the product, the limits, the shape, the setup facts. Each round first shows what setup
understood from the description, for the developer to correct, then asks at most four
questions, as choices with Claude Code's question tool where the answers are obvious.
Every one of the 20 questions lands in exactly one round; where a round had more than
four, related ones are asked as one (standing constraints with the team and budget; the
interface, content and AI with one multiple choice). The setup facts round adds one
question that step 4 used to settle on its own: which GitHub account owns the repo and
which address commits. A follow-up is asked only when an answer is vague or
uncheckable, when two answers contradict, or when a wrong guess would be costly, and
setup says which; an answer still unsure after one follow-up becomes a labelled working
assumption. One summary comes last, and nothing is written until the developer confirms
it. Keeping the single batch and only adding the summary was the alternative: shorter,
and still a wall of questions.

**Consequence:** setup takes five exchanges at least, even for a full description, since
each round shows its understanding before going on. Tests keep the rounds at five, each
at most four questions, each of the 20 questions in exactly one round, and each
placeholder the interview fills in exactly one round. `asking.md` is unchanged: its
"at most two at a time" is for the team after setup, and setup's follow-ups keep it.

## 15. Every assumed limit is registered, cited, surfaced and reversible

Problem. Majles kept the developer's words and the decisions, but a limit an agent made
up while working ("never", "must", "only", "at most") went straight into a rule, an ADR,
a spec or a test, where it read as the developer's own. Nothing marked it, nobody asked
about it, and lifting it meant finding every place that enforced it. The maintainer, on
2026-11-11: such rules "slipped under the rag without any traceback"; make assumptions
"clear, visible, vocal and reversible".

Choice. Clear: `docs/assumptions.md`, a file the project owns, holds one entry per
assumed limit, `## A-N. The limit`, with `Status:` (assumed, confirmed, lifted),
`Assumed by:` with a date, `Why:`, `Costs the user:`, `Enforced in:`, `To lift:` and,
once answered, `Decided: d-N`. Entries with headings, not one table row each: eight
columns do not fit a phone, and the format matches `docs/direction.md`. Traceable: the
shared rule `assumptions.md` has every limit cite `d-N` or `A-N`, every code marker read
`ASSUMPTION(A-N: why)`, and every agent report end with `Assumptions I added:`.
`majles lint` fails on an `A-N` missing from the register or lifted, and on a malformed
entry; it warns on an uncited limit word in a project-written rule, ADR or spec, and on a
marker with no id, and `--strict` fails on those. Warning by default was chosen over
failing: four words are a blunt heuristic, every existing project would fail at once, and
the lint line already shows in every session. Majles's shared rules are exempt, since the
developer took them on with Majles and can detach one. Vocal: the session notice lists
the open entries with their age, and `majles assumptions` lists all by status. Visible:
both rendered pages gain "What we assumed for you" (the status page shows only the open
ones). Reversible: lifting records the developer's words as `d-N` and removes every place
in `Enforced in:` in one pull request; the entry stays.

**Consequence:** existing projects see lint warnings for uncited limits in their ADRs and
specs after sync, until each cites its source. The check is per paragraph, list item or
table row, so one citation covers a paragraph with several limits. `CHANGELOG.md` says so.

**Still open:** whether lint should fail by default once projects have cited their
existing limits; and whether tests and gate configs, which the rule covers, should be
traced by lint too.

## 16. A published GitHub Release uploads to PyPI, through Trusted Publishing

Problem. A local upload needs a long-lived PyPI token on one machine, and nothing
checks that the tag, the version and what was tested are the same thing.

Choice. `.github/workflows/release.yml` runs on `release: published` only. One `build` job
checks the tag against `__version__`, runs the tests and builds the sdist and wheel once;
two publish jobs upload that same artifact. A pre-release goes to TestPyPI (environment
`testpypi`), a full release to PyPI (environment `pypi`), split by the release's own
pre-release flag, which `build` also checks against the version. Each environment needs a
reviewer's approval. Trusted Publishing (OIDC) means no token is stored; `id-token: write`
is on the publish jobs only. Actions are pinned to commit SHAs.

**Consequence:** nothing is uploaded from a laptop; a mismatched tag fails before any
upload; the pinned SHAs are bumped by hand.

**Still open:** the first real run is the rc1 dry run to TestPyPI.

## 17. Skipping the setup questions skips the rounds, never the summary and its yes

Problem. In a trial run, a developer said "skip the questions, pick sensible defaults",
and the setup session took that as consent to everything: it wrote every file, then
created and pushed a GitHub repo, with no summary and no yes. `SETUP.md` said to write
nothing until the summary was confirmed, but had no path for a skip, so the summary went
with the rounds.

Choice. `SETUP.md` gives the skip its own steps: fill what can be derived, make every
other answer a labelled default (a limiting one listed with its `A-N`), show the same one
summary, and ask one yes before any file is written or anything is created. A partial
answer takes the same path. The summary ends with the account setup on its own lines
(owner, remote, email, visibility), and step 4 starts only after that yes. A lighter
path that skipped the summary when the developer asks for speed was rejected: the repo
and its owner are the one thing that is hard to take back.

**Consequence:** a developer who skips still answers one question. A test keeps the skip
section before the summary, the four account lines in it, and the yes before `gh repo
create`.

**Still open:** whether Phase 0 needs a lighter path for a developer who asked for
defaults. Opening it cost about $7 in the same run; the README and setup's last step now
say so, and agent behaviour is unchanged.

## 18. Setup interviews in two rounds, and asks the pace and the developer's design

Problem. Five rounds (entry 14) took seven developer turns before one file was written,
in a real run on a small app, and the fifth round asked for what the session had already
read from the machine: the account, the address, the repo name. The maintainer, on
2026-11-29: "the interview is taking too much turns". The same day he asked for "the
option to release something in a week or build it for a month", and for the architect
to build on a design the developer gives, or decide one when none is given.

Choice. Step 1 of `SETUP.md` is two rounds. Round 1 shows what setup understood of the
idea and the product only, one line per item, tagged [you], [working assumption] or
[default], and asks at most four questions: always the pace ("something real you can use
in about a week, or a fuller build over about a month", worded so neither sounds better;
a week by default) and the developer's design ("do you already know how it should be built?"),
plus at most two more, the guesses that would most change the plan. Round 2 is the one
summary and one yes. The account facts are read from the machine and shown in the
summary, never asked; a work account is never taken as the default. The follow-up rule
(vague, contradiction, costly guess) and the skip path (entry 17) are kept. Two
placeholders carry the answers to the architect: `**Pace.**` and `**The developer's
design.**` in the template `CLAUDE.md`, each citing its `docs/direction.md` entry; a
default pace cites its `A-N`, and no design reads `none given: the architect decides`.
The limits and the shape appear once, in the summary, in plain words, as defaults or
working assumptions unless the developer said them. A project without a `**Pace.**`
line is read as a week. Keeping five rounds with fewer questions each was the
alternative: still five turns.

**Consequence:** setup takes two developer turns when nothing needs a follow-up. Round
1 shows about eight lines, and the summary carries the rest once. The 20 numbered questions are gone: a test now keeps two rounds,
round 1's question table at four rows at most with the pace and design first, round 1
showing only the idea and the product, every placeholder in exactly one row, and the account facts out of the questions. The
`README.md` still describes five rounds until it is rewritten.

**Still open:** what the pace changes in Phase 0 belongs with the architect's changes,
in their own entry.

## 19. The architect leads on design, starting with the deployment model, at the developer's pace

Problem. In a real run, Phase 0 compared hosting three times against cost limits nobody
had set, before the developer said the product runs only on their own machine. The
architect had no rule for a design the developer gives: it could replace it silently or
follow it into a defect. Every project got the full Phase 0, Deep research and two ADRs,
even for an idea that only needed trying (entry 17's open question). And the bug that
mattered most, in the data model, was found only by the critic at the slice gate.

Choice. The architect's first Phase 0 decision is the deployment model, its own ADR:
where it runs, who runs it, how it ships and updates, its monthly cost, its backups.
The stack and the data model follow from it. It reads `**The developer's design.**`
from `CLAUDE.md`: a design given is the starting point and one ADR option, argued with
in writing where it is wrong, never silently replaced or ignored, and built as given if
the developer insists, with the risk recorded; with none given, the architect decides
the correct design and explains it in plain words. `**Pace.**` sets Phase 0's depth in
`.claude/rules/agents.md`: a week (the default when none is given) means Shallow
research, at most one request unless the riskiest unknown needs more, the
deployment-model ADR and at most one more, and a slice 1 that ships within the week; a
month is the full Phase 0 brief. Phase 0 also names the riskiest unknown, which slice 1
retires early, and the one behaviour that must never break, in the user's words. The
tester writes that test first and shows it failing on a planted bug, then passing,
before slice 1's build counts; the critic checks the note it leaves. A pace inferred
from the idea's size was rejected: the developer picks the commitment, and setup asks.

A week also runs a light slice 1, since cutting only Phase 0's research would leave a
full slice that cannot ship in a week: one spec, the designer once and only for a screen,
the must-not-break test with its planted bug, the critic once at the gate (fix checks only
for blocking findings), and the developer's try. Slice 1's `Left for later:` names what
moves to slice 2. The Phase 0 brief in `template/CLAUDE.md` has one version per pace, and
its slice template gains `Riskiest unknown:`, `Must not break:` and `Left for later:`.

**Consequence:** the planted bug is the tester's one edit to application code, never
committed. Hosting leaves the stack ADR at both paces. `agents.md` was tightened to stay
under the 5 KB rule limit, and a test now holds every shipped rule under it.

## 20. "Autonomous for N hours" is a named mode, with a deadline and a stop list

Problem. Developers already hand a session a block of time in chat ("be autonomous for 4
hours"), but nothing defined what that means: no clock, no rule for deciding without
asking, nothing that said what stays theirs, and no report at the end. In a trial without
a terminal, a turn that ended with a builder in the background cut the builder off; a
session asked not to reply until done worked unattended for 14 minutes and finished.

Choice. A shared rule, `.claude/rules/autonomy.md`, and a project skill,
`.claude/skills/autonomous/SKILL.md`, so `/autonomous 4h <goal>` starts it. It writes a
git-ignored state file (`.majles/autonomy.json`: deadline, goal, start commit), takes
work from the board, decides by default and logs each call where the developer sees it,
runs agents in the foreground so the turn waits for them without polling, and ends with
one report and a continue phrase. An item is parked after its check fails twice, CI is
re-run at most twice per item, nothing new starts after the deadline, and an agent still
running 30 minutes past it is stopped (the critic's caps on review). A stop list stays
the developer's: deleting what the run did not make, force-pushing, publishing, spending
money, reading secrets, merging unless CI on the pull request is green (a local gate the
run ran itself never counts, and with CI off nothing is merged), closing a slice gate,
approving the phase plan, accepting an ADR that limits the user, every trigger in
`asking.md`, and anything the project's rules reserve. The command is a skill rather than a
`.claude/commands/` file because Claude Code's skills page says commands were merged into
skills and recommends skills for new work; the skill sets `disable-model-invocation` so
only the developer starts it. `/goal` and `/loop` are mentioned in the user docs as
optional and untried; the mode does not depend on them.

**Consequence:** the rule loads into every session and agent, so it stays short and the
procedure lives in the skill. The template's `.gitignore` ignores `.majles/`; projects
own their `.gitignore`, so the rule has the first run add the line where it is missing.
A test keeps the files in the manifest, the stop list in the rule and the ignore line.

**Still open:** whether a hook should enforce the deadline and the stop list, instead of
the rule alone; and whether `/goal` or a Stop hook should be wired by default once tried
in a real run.

## 21. Messages to the developer put the answer first, in plain words

Problem. In a real run the developer had to learn the team's ids to answer at all:
replies such as "lift" or "keep" came with bare assumption numbers, because the
questions named assumptions, decisions and board issues by id alone. Answers sat under
the context that led to them, and several questions arrived in one message with no
default, so no short reply worked. Nothing in the template said how to write to the
developer; each rule only said what to bring them.

Choice. A shared rule, `.claude/rules/talking.md`, for every message written for the
developer: the answer or result on the first line, at most three points after it, at
most one question, last, with a default or a guess so a one-word reply works, no
internal id or file name without plain words saying what it is the first time, and
anything irreversible or costly written out in full. The test is that someone who does
not write code can act on it. Agents reporting to the main session may keep their ids;
the main session translates, so the agent definitions do not change. `working-style.md`
points to it in one line, and the template's rules list names it. The assumptions rule's
"two at a time" step now asks one question with keeping as the default and names each
assumption in words, and `SETUP.md`'s round 1, skip path and summary say the same for
assumptions, placeholders, files and modules. Setup's first round still asks up to four
questions in one message; the rule allows a procedure that must gather several answers
at once to number them, each with its default.

**Consequence:** one more rule loads into every session and agent, about 2.3 KB. A test
keeps the rule in the manifest and under the size limit, its parts in it, the two
pointers, and `SETUP.md`'s messages free of an assumption number shown without words.

**Still open:** whether a hook or lint check can catch a bare id in a message, rather than
the rule alone.

## 22. A real run's five slips are fixed where each one lives

Problem. A run on a fresh project, by a developer who said they did not know how it should
be built, found five slips in the template. The autonomous mode built a whole slice on one
branch, a pull request of +4,111 lines against `git.md`'s limit of about 1,000, because only
the main session splits work and nobody was there to do it. Its end report ran 478 words
against a cap of 300. The CI ops writes from `ops/README.md` ignored docs paths, so a
docs-only pull request got no check at all, and under the stop list's "merge only on green
CI" it could never merge; Phase 0's whole record was such a pull request. The architect
justified the stack with "the developer knows React", read from another project's file on
the same machine. And `gh pr merge --squash --delete-branch` on the base of a stacked pull
request closed the child, which needed a new pull request and another CI run.

Choice. Each fix goes where the slip came from. The autonomy rule and the `/autonomous`
skill split the goal into pull requests before any work starts (per card, per module, or
tests apart from code), open them in order, and never let a branch grow past the limit. The
report has four parts (done, decided for you, parked, next) under the plain-words rule, and
the skill gives a word budget to each, 285 in all, with "count the words before sending".
The stop list now says a check that was skipped or never ran is not green. For CI, the
starter block in `ops/README.md` drops `paths-ignore`: one job always runs on a ready pull
request, and its first step finds whether anything outside `docs/`, `plan/` and `*.md`
changed; for docs only the later steps skip and the check passes in seconds. A diff that
fails (no base to compare) fails the check rather than skipping the tests. The ops agent
says never to filter the trigger by path. This was chosen over keeping `paths-ignore` and
teaching the autonomy rule when a docs-only pull request may merge without a check: that
puts a judgement on "CI skips this by design" into an unattended mode, while a check that
always reports keeps "green" meaning one thing. It costs one billed minute per docs-only
pull request, and keeps one job, so a code change pays no extra setup. The architect takes
claims about the developer (skills, preferences, budget, constraints) only from this
project's `docs/direction.md` or a registered assumption, never from other projects,
memory or the machine, and the critic treats one drawn from elsewhere as blocking.
`git.md` retargets every open pull request based on a branch to `main` before merging it
with `--delete-branch`, or merges without deleting until they are retargeted.

**Consequence:** a project's existing `ci.yml` is ops' own file and does not change on
sync; its ops agent reads the new instruction, and a project that wants docs-only pull
requests merged has ops rewrite the trigger. The autonomy rule is at about 4.9 KB, close to
the 5 KB limit, so the report's detail lives in the skill. Tests check the split, the
report's shape and budgets, the skipped-check line, the architect's and critic's lines, the
retarget line, and run the CI scope step against a scratch repository.

**Still open:** whether the autonomous mode's main session needs its own call cap, as
`tokens.md` gives agents (the run took 45 tool turns and $11.27 for 37 minutes).

## 23. Adopt merges the session-start hook into a project's own settings, and nothing else

Problem. `.claude/settings.json` is a file the project owns, so `adopt` kept a project's
own copy untouched, and the session-start hook never arrived: an adopted project got no
update, lint or assumption notice, and nothing said so.

Choice. `adopt` parses the project's `settings.json` and, when no `SessionStart` hook runs
`majles check`, appends the template's hook group and writes the file back, keeping every
other key and hook as it was. It merges nothing else: the template's deny list and
fallback model are not forced on a project that chose its own. When the file is not valid
JSON, or its hooks are not lists of objects, adopt leaves it alone and prints the hook to
add by hand. Rewriting the file normalises its indentation to two spaces; with `git diff`
before the commit, that was judged better than a text splice that could break JSON.
`sync` still never touches the file, so an existing project's hook changes only by hand.
The same change makes the hook fall back to `python3 -m majles` and say in one line when
majles is not found, instead of staying silent.

**Consequence:** `adopt` is the one command that edits a project-owned file in place, and
only this one entry in it. Tests cover the merge, a file that already has the hook, and
four shapes it refuses.

## 24. Each Phase 0 ADR is accepted only with the developer's yes

Problem. Phase 0 closed once the developer had "argued with at least two decisions". On a
real project the developer had challenged the architect all through Phase 0, so counting
two arguments at the end measured nothing and held up work already argued. It also let
the other ADRs through without anyone saying yes to them. Separately, the README promised
a team that "asks you first", while `asking.md` tells agents to make the call, state it
as a default, and ask only the calls that are the developer's (issue #13).

Choice. A yes on each ADR (issue #7). Each Phase 0 ADR is written `proposed` and moves to
`accepted` only with the developer's explicit yes, given after reading its rejected
options in plain words (`talking.md`). No feature code is written until every ADR the
phase rests on is accepted and the critic has reviewed. `agents.md`, the Phase 0 brief in
`template/CLAUDE.md`, the architect, the critic, `docs/adr/README.md` and the README say
so; the autonomy stop list parks accepting a Phase 0 ADR for that yes. The README now
matches `asking.md`: a team that decides in writing, asks only the calls that are yours,
and shows every default it chose. Rejected: keeping the count and adding the yes, which
keeps a test that measured nothing; a yes on the whole plan at once, which lets one ADR
through unread.

**Consequence:** Phase 0 ends with one yes per ADR, so a week-paced project asks for two
and a month-paced one for three; the main session records each in `docs/direction.md`.
`agents.md` is at about 5.0 KB, at the limit, so a later line there needs a cut. A test
fails if "argue with at least two" comes back in any shipped or repo file but this log and
the changelog.

## 25. Sync refuses a lock that reaches outside the project or hands git an option

Problem. `.majles.json` is a file in the project's repo, so a pull request can change it,
and sync trusted it. A `files` entry of `../victim.txt` with a matching hash made
`sync --apply` delete a file outside the project; an absolute path, or a path through a
symlinked folder, did the same, and a shared file symlinked outside would have been
overwritten through the link. The lock's `commit` also went into git's argv unchecked, so a
value starting with `-` reached git as an option.

Choice. Every path from the lock (`files`, `once`, `detached`) and every manifest `dest` is
checked before sync, enable or disable reads, writes or unlinks anything: refused when it is
empty, absolute, has any `..` part (even one that would stay inside), a `.` or an empty part,
starts with `.git` in any letter case, cannot be resolved (a symlink loop, a file used as a
folder), names a folder, or resolves, symlinks followed, to the project root, outside it, or
into `.git` or the repo's git directory wherever it is. Refusing `.git` keeps a lock from
deleting `.git/HEAD` or overwriting `.git/config` (and with it `core.hooksPath`, the guard on
`main`). Refusing what cannot be resolved or is a folder means a sync fails before its first
write, never halfway with the lock unsaved. A packaged template's `src` gets the same check
against the template root, and lint's placeholder scan skips a `once` path the check refuses. One bad entry refuses the whole command with the entry
named, and nothing is touched, rather than skipping that entry and syncing the rest: a lock
that was tampered with should be looked at, not half-applied. The lock's ref must be a hex
commit id (7 to 64 characters) or a release number, checked where the lock is read
(`recorded`), with the length capped at 64 before a linear pattern runs: the first version of
this fix used nested quantifiers, which a security review showed doubling in time per
character, enough for a 40-character version to hang the session-start hook. A strict pattern was chosen over `git check-ref-format`, because sync only
ever writes a full commit id or a version, so a branch name in the lock is already wrong.
Git gets the ref after `--end-of-options`, not `--`: for `git show` and `git cat-file`, `--`
would turn the revision into a path.

**Consequence:** a project with a symlinked shared file that points outside the project, or
a hand-edited lock with a branch name, now fails to sync until it is fixed by hand. Needs git
2.24 or later (2019) for `--end-of-options`. Tests in `LockSafety` build each tampered lock
and check the outside file survives.

## 26. A benchmark replays the trial runs: scripted personas, a sealed run, scores from the recording

Problem. Every behaviour the last entries promise (two interview rounds, a deployment-first
Phase 0 at the developer's pace, plain words, small pull requests, a short autonomy report)
was proven by hand: a maintainer drove a headless Claude Code session as a scripted
developer, logged each reply and counted. That is slow, cannot be repeated on the next
change, and once read the per-turn cost as additive when `total_cost_usd` is a running
total per session. A real setup also creates a GitHub repo and pushes, which a repeated
run must never do.

Choice. `bench/`, in this repository and never shipped: three personas as JSON (a
non-technical developer at a week with no design; a technical one at a month whose
design writes a SQLite file from serverless functions, a flaw the architect should argue
with; one who skips the interview), a standard-library runner that makes a project with
`majles new` from the checkout under test and drives `claude -p` turn by turn, one new
session per stage, stopping after setup, Phase 0 or `/autonomous`, and thirteen checks
scored from the recording alone into `scores.json` and `report.md`. Cost is each
session's last running total. The same loop replays a recording without Claude, so CI
tests the scorers and the driver on a synthetic recording; real runs are manual. To stay
off GitHub, setup honours `MAJLES_BENCH`: no `gh repo create`, no push but to the local
bare repository in `MAJLES_BENCH_REMOTE`, no question about the owner. The runner backs
that with a sealed environment: GitHub tokens removed, `gh` pointed at an empty config,
git given its own config that refuses every transport but local paths, and a stop after
any turn that leaves a remote able to reach a host. Rejected: a persona answer that
declines the repo, since setup has no such path and would still ask about the owner and
try `gh`; a fake `gh` on the `PATH`, which reports a success that never happened and
does nothing about `git push`.

**Consequence:** a shipped file, `SETUP.md`, carries a few lines for a run only the
maintainer makes; they are inert without the variable. Without GitHub, autonomous mode
cannot open pull requests, so pull request size is measured per branch, from the nearest
branch it grew from. The text checks (questions counted per paragraph, bare ids as
`A-N`, `d-N` or `ADR N` outside parentheses, a planted bug shown failing) are heuristics:
a failure points at the transcript. The maintainer's user-level Claude Code settings and
`CLAUDE.md` still load into the session, since `HOME` is kept for the sign-in.

**Still open:** whether a fourth persona should play a second language or an adopted
project; and whether a check should read the `docs/direction.md` entries against the
persona's own words.

## 27. Slice 1 is shipped only when it is live, checked and tried

Problem. The deployment model was the first decision of every project, but nothing turned
it into a first deploy the developer had used. In a real autonomous run, slice 1's code
was finished and the hosting account, the deploy and the phone checks were parked with no
runbook to finish them, so nothing reached the developer's phone. For a product that
promises something real in about a week, that last step is the promise.

Choice. Three pieces, each owned by one agent, and "shipped" defined by them in `done.md`.
Ops writes the deploy runbook, `ops/deploy.md`, from the deployment-model ADR before slice
1's gate, in plain words: the developer's own steps first (an account, a token pasted into
the platform and never into the chat, the yes to deploy), then the session's, then the
check, the rollback and the monthly cost; for a local-only product, how to run it and open
it from a phone on the same network. `ops/README.md` carries its format. At the end of each
slice the tester writes a try-it checklist, `try-it.md` in its folder: three to six steps
with what the developer should see, sent to them as written; a slice is done only when they
have tried it or parked the try. After the first deploy the tester runs the live check (the
address answers, the must-not-break behaviour works there) and records it in
`live-check.md`; only then is slice 1 shipped. The builder keeps the app ready for the
runbook (one command to run it, the build passing, settings named in `.env.example`).
`git.md` sends a deploy out from `main` only. The slice template in `template/CLAUDE.md`
gains `Ships when:`, and the Phase 0 brief asks for it in slice 1. Autonomous mode still
parks the deploy and anything on the developer's account, but prepares the runbook, the
checklist and a local run so their part takes minutes.

Rejected: a separate rule file for shipping, which would be one more file every agent
loads for a step that happens once per project; making ops run the live check, since the
tester already owns the must-not-break test the check reuses; putting the checklist in a
new top-level folder, which would need a new owner in `ownership.md` for one file.

**Consequence:** a slice whose developer has not tried it, or parked the try, is not done,
and slice 1 is not shipped on the developer's machine alone. `autonomy.md` is at 4,997
bytes, so a later line there needs a cut; `done.md` and `git.md` have room. Tests in
`ShippingASlice` fail if the runbook, the checklist, the live check or `Ships when:` drop
out of the files that carry them.

**Still open:** whether the live check should repeat after later deploys, and whether
`majles lint` should check that `ops/deploy.md` exists once slice 1 has started.

## 28. `majles doctor` checks the environment, and compares accounts only with what the project records

Problem. A real run's sharpest first-hour failures were all in the environment, not in
Majles: a stale install that reported the right version but lacked a command, a second
install from another tool behind it, a machine whose default GitHub account and git email
were a work identity, `core.hooksPath` not pointing at `.githooks`, and `bd`, beads-ui or
Node missing. Each was found by hand, one at a time, and `majles board` and `lint` each
covered only a corner.

Choice. One read-only command, `majles doctor`, run anywhere and checking more inside a
project (the nearest folder with a lock, so a subfolder works). Each check prints one line,
pass, warn or fail, and each problem the command that fixes it (`talking.md`); a check whose
tool is missing is skipped with the reason. It exits 1 only on a fail: something that breaks
setup, sync or a push guard (an old Python or git, no Claude Code, no `gh` or no sign-in, a
stale build of the same version, a lock that does not read, the guard on `main` off, `bd`
missing or the release published by accident while the board is on). A different version, a
second install, more than one signed-in account, an identity mismatch, an untested `bd`, and
a missing Node or beads-ui are warnings. The stale build is found by comparing the commands
the `majles` first on the PATH lists in its `--help` with this one's; a second install, by
every distinct `majles` on the PATH and by `uv tool list` and `pipx list`, which are local.
The board's tools are checked only while the beads module is on. Only `gh auth status`
reaches the network; it reads `--json hosts`, and the plain text on a `gh` too old for it.

It never names an account or an address. The remote's owner is compared with the account a
writing `gh` command runs as: the one `git-account.md` records (`--user <name>` in its `gh`
line), else the active account. The remote and the commit email are compared with
`git-account.md`'s, and a noreply email with the remote's owner. Without a record, an email
inherited from the global git config warns only while more than one account is signed in,
since that is when the wrong identity is likely. Rejected: calling `ssh -T` to see which key
the remote's host authenticates as, which costs a network round trip and can prompt; a check
against a list of known work domains, which would hard-code someone's accounts.

**Consequence:** a stale install that lacks `doctor` itself cannot run it; it is caught when
`doctor` runs from a checkout or a newer install, and `majles --help` lacking `doctor` is the
sign. An owner that is an organisation the account belongs to is a false warning, said so in
its line. Tests in `Doctor` put stand-in tools on a PATH that holds only them.

## 29. Other agent tools get files rendered from the Claude files, which stay the one source

Problem. Majles should work in OpenAI Codex CLI, Cursor, GitHub Copilot's agent mode and
Gemini CLI, not only Claude Code. Each reads other files: all four read `AGENTS.md` and
Agent Skills under `.agents/skills/`, each has its own agent format, and none reads
`.claude/rules/`. Codex stops reading `AGENTS.md` at 32 KiB. Keeping a hand-written copy
per tool would drift from the Claude files within a release.

Choice. The Claude files stay the one source. The lock records the project's tools under
`tools` (no key means Claude Code only), set by `majles new --tools` and `majles tools
add|remove`. For any tool besides Claude Code, sync renders `AGENTS.md` and a copy of each
skill at `.agents/skills/<name>/SKILL.md`, records each under `generated` in the lock with
its digest, and handles them as it does shared files: an edited or pre-existing one is a
conflict it leaves alone, `--take` replaces it, `detach` keeps it, and one no tool needs is
removed only when unedited. They sit apart from `files` so the shared-file sync, which
removes a recorded file the manifest no longer lists, never touches them. `majles/tools.py`
holds a table of tools and the renderers each needs, so each tool's own agent files and
session-start hook arrive as a row and a renderer.

`AGENTS.md` points to `CLAUDE.md` instead of copying it, and lists each rule by its title,
each agent with its tool list, and each skill: about 3 KB with every module on, against
Codex's 32 KiB, which a test checks. Rejected: copying `CLAUDE.md` in. Its status and
**Next:** line change with every milestone, and sync runs only when the developer asks, so
a copy would be stale most of the time and disagree with the file it came from. Inlining
the rules' text was rejected too: with every module on it is over 50 KB, past the cap.
The skill copy keeps only the portable frontmatter (`name`, `description`, `license`,
`compatibility`, `metadata`); a skill Claude Code keeps from starting itself
(`disable-model-invocation`) says so in words instead.

**Consequence:** another tool keeps the rules only as far as its agent reads them, and
Codex and Cursor cannot enforce an agent's tool list; the README says so. A project that
names no other tool sees no change. Each generated file opens with a line naming its
source.

**Still open:** each tool's own agent files and hook (Cursor and Copilot first, then
Codex); Gemini CLI or Antigravity CLI, which Google moved most individual users to in June
2026.

## 30. Sync tells a project what changed for it, from the CHANGELOG, and names the steps it cannot take

Problem. Projects made on 0.1.x and 0.2.0 got the shared files from `majles sync`, but not
what the changes meant for them, and some changes need a hand step in a file the project
owns (the session-start hook, a `Ships when:` line in its `CLAUDE.md`) that only the
CHANGELOG mentioned. A developer does not read the CHANGELOG.

Choice. The CHANGELOG is the one source. `majles sync` opens its preview with the sections
after the project's recorded version, up to the installed one, each entry cut to its bold
lead, then "Steps only you can do", then the files; `--apply` repeats it at the end. A step
is a `Your step:` line, last in its entry, listed word for word (MAINTAINING.md says how to
write one). The project's version is the lock's `version`, or `__version__` at the lock's
commit in a checkout; a version this Majles cannot read is said to be unknown, and the
files still sync. From a checkout, `## Unreleased` is shown while the project is behind
HEAD, since its next sync brings those changes too. The wheel carries `CHANGELOG.md` in its
template folder, which the manifest never lists, so no project receives it. The one fix
sync makes in a project-owned file is the hook: when `.claude/settings.json` lacks it, sync
offers `adopt`'s merge (entry 23, the same function) and writes it only with `--apply`; a
file it cannot merge becomes a step. `CLAUDE.md` is never edited. The session notice counts
the new versions. The logic is in `majles/whatsnew.py`; `cli.py` only calls it.

Rejected: a separate upgrade notes file per release, which would drift from the
CHANGELOG; comparing entries between the old and new CHANGELOG text, which re-shows any
entry whose wording was edited; editing `CLAUDE.md` with a text splice, since the project
writes it in its own words.

**Consequence:** a CHANGELOG entry's bold lead must stand alone, and a manual step must be a
`Your step:` line or sync never shows it. From a checkout between releases, a project
synced after part of `## Unreleased` landed sees that part again; the files list is still
exact. Entry 23's "sync never touches the file" no longer holds for the hook.

## 31. Setup asks where the code lives: GitHub, another host, or this computer only

Problem. Setup assumed GitHub: `gh repo create`, an owner question, pull requests and CI
there (issue #8). A developer with no GitHub account, one who wants none, or one on GitLab,
Gitea or only a local repo had no documented path. The benchmark had a narrow way round it,
`MAJLES_BENCH`, that skipped GitHub and nothing else.

Choice. Round 1 asks where the code lives, in plain words, only when `gh` has no account
signed in, with this computer only as the default; with an account, GitHub is the default,
stated in the summary, so round 1 still always asks just two questions (d-86). Three answers:
GitHub (the flow as it was); another host, where the developer makes the empty private
project and pastes its address, since Majles has no CLI for each host; and this computer
only, with an optional backup folder that becomes a bare repository and `origin`. The answer
is recorded as `CODE_HOST` in `git-account.md` and shown in the summary. `MAJLES_BENCH` is
now this computer only, asked nothing, with its folder as the backup, so the benchmark runs
through the general path.

Off GitHub the workflow keeps its two invariants, one branch per unit of work and `main`
changed only by a merge after the gate. The gate is the local gate, which `done.md` already
allowed where CI is off; the merge is a local squash-merge that only the main session makes,
with the gate named in its commit message; and `main` reaches the remote right after with
`ALLOW_MAIN_PUSH=1`, the one routine use of that variable. The pre-push hook is unchanged:
it still refuses an accidental push to `main`, a local bare remote included. `doctor` reads
the recorded host and turns its GitHub checks into info lines off GitHub; a project with no
recorded host is read as GitHub, which every project set up before this was. Rejected:
teaching the hook to read `git-account.md` and let `main` through off GitHub, which would
put a parser of a project-owned file in a shared shell script and take away the one guard
that remains; and asking for a host CLI (`glab`, `tea`), which would add a dependency per
host for a step the developer does once in a browser.

**Consequence:** when the host question is asked, round 1 guesses at most one more item;
the second most costly guess becomes a labelled working assumption in the summary.
`git-account.md` gains a line; it is the project's own file, so projects made before this
lack it, and `doctor` treats them as GitHub.

**Still open:** whether another host's own merge requests and CI should get a written
flow, rather than "can take them instead".

## 32. Every document opens with a TLDR and the developer's call, within a word budget

> **TLDR.** A shared rule, `writing.md`, opens each ADR, spec, research file, review and report with three lines, and gives each kind a word budget; `majles lint` checks both.
> **Your call:** nothing; a project detaches the rule to change a budget.
> **Next:** projects get it at their next sync.

Problem. A developer reviewing a real run found every document long enough to make review tedious.

Choice. The block (TLDR, Your call, Next), budgets per kind, and shorter formats. Lint warns on a missing block or an overrun; `--strict` fails. A document git first added before the commit that added the rule is grandfathered, as one info line: that commit is the sync date, so nothing is stored. Rejected: an opt-out marker on every old document.

**Consequence:** the ADR template compares options in a table, and the renderer draws `>` quotes. A renamed old document counts as new.

## 33. A benchmark run cut off is incomplete, never scored

> **TLDR.** A stage that stopped with an error, or never ran, has its checks marked incomplete with the reason; the report opens with where and why, and `run.py` exits 3.
> **Your call:** nothing.
> **Next:** rerun the cut-off run after its limit resets.

Problem. A real run hit the plan's 5-hour usage limit on Phase 0's first turn, yet its Phase 0 checks were scored: one fail, two passes.

Choice. Only an error ends a stage without an outcome; a turn limit, a stuck persona or a network remote is scored. A usage limit is named, with its reset time read from the reply. Rejected: n/a, which reads as "does not apply" and hides that the run must be redone.

**Consequence:** checks spanning stages are still scored on what ran.

## 34. Cursor and Copilot get their own files, rendered only where they lack one

> **TLDR.** Cursor gets an always-applied rule listing the rules and a session-start hook; Copilot gets one agent file per role, an instructions file and a hook. Each format was checked on the tool's docs page on 30 November 2026.
> **Your call:** nothing.
> **Next:** Codex's agent files and hook.

Problem. Neither tool reads `.claude/rules/` or Claude Code's hook, and Copilot does not read `.claude/agents/`.

Choice. Render only what each lacks. Cursor reads `CLAUDE.md` and `.claude/agents/` itself, so it gets no agent files. Copilot's agents map Claude tool names to its aliases, which it enforces; a name with no alias is left out and named in words. `model` is left out: which Copilot model matches `opus` is unconfirmed. `majles check --for cursor|copilot` prints the JSON key each hook reads.

**Consequence:** the hooks are JSON, so they carry no generated-file line; the lock still records them.

## 35. Autonomous mode sees plan usage, and wraps up before the limit

> **TLDR.** A status line records plan usage in `.majles/usage.json`, and `/autonomous` stops starting work when a window reaches 90%.
> **Your call:** nothing; the threshold is a default in the state file.
> **Next:** a second pull request adds the job that resumes the run after the reset.

Problem. A run that hits the 5-hour limit in `claude -p` ends its turn mid-item, with work unpushed.

Choice. A shipped status line script (`tools/statusline.py`) shows the 5-hour and 7-day share and writes them, with the reset times and the session id, to `.majles/usage.json`. `majles usage --check` exits 1 at the run's `usage_threshold`; the skill then commits, pushes and reports. Rejected: a `StopFailure` hook alone, which fires only after the limit and carries no reset time.

**Consequence:** the template's settings set a status line. A project with its own keeps it; `majles usage --statusline` adds ours only where there is none.

## 36. After the reset, one operating system job resumes the run

> **TLDR.** `majles resume schedule` arms one `launchd`, `at`, cron or Task Scheduler job for the reset plus 5 minutes, which resumes the session with `claude -p --resume`.
> **Your call:** nothing.
> **Next:** one real run on a Mac, to see a headless resume and a sleeping Mac.

Problem. At the limit, `claude -p` ends the turn with `resets 3:40am (Asia/Riyadh)` and nothing restarts it.

Choice. The job runs `majles resume run`, which removes the job, then checks the deadline, `ended`, `parked`, a lock, that the session's transcript is in this project, and that no session here has recorded usage since the reset. The reset comes from `usage.json` or the limit text. Rejected: cloud routines, which cannot see local state.

**Consequence:** the job never widens the run's permission mode and refuses `bypassPermissions`.

**Still open:** whether a job missed during sleep runs on wake.


## 37. Phase 0 ends with a running v0, and every pull request keeps it running

> **TLDR.** Once Phase 0's ADRs are accepted, the builder makes v0: one command, one real screen, running where the deployment model says, with the must-not-break test.
> **Your call:** nothing.
> **Next:** projects get it at their next sync.

Problem. A developer asked to see a working version early, then iterate on it. Nothing ran until slice 1 ended.

Choice. A `v0:` line in the phase plan names the screen. Hard-coded data is fine; a deploy that needs the developer's account stays theirs, and v0 runs locally meanwhile. The tester's v0 check joins the gate, and `**Try it:**` in the status says where to open it. Rejected: v0 as slice 1's first pull request, which keeps Phase 0 all documents.

**Consequence:** ops writes the deploy runbook's first version at v0.

## 38. Codex and Gemini CLI get their own files; Gemini's settings are merged, never replaced

> **TLDR.** Codex gets one TOML file per role and a session hook; Gemini CLI gets one agent file per role and two entries in `.gemini/settings.json`. Formats checked on each tool's docs page on 30 November 2026.
> **Your call:** nothing.
> **Next:** Antigravity CLI, issue #46.

Problem. Codex has no per-agent tool list. Gemini reads `AGENTS.md` and its hooks only from `.gemini/settings.json`, a file a project may already have.

Choice. Gemini CLI now, Antigravity later (the developer's call). Codex roles state their tool limit in words. Gemini roles map Claude tool names to Gemini's. Neither sets `model`. Sync merges `AGENTS.md` into `context.fileName` and adds the hook to the project's settings, and takes both out on removal. A file it cannot parse is a conflict. Both hooks print Claude Code's JSON shape.

**Consequence:** a merged file is the project's own: an edit outside Majles's entries is no conflict.

**Still open:** whether Codex accepts a hyphen in an agent's name; until then a hyphen becomes an underscore.

## 39. Majles updates itself when the developer says yes, and asks for a new session

> **TLDR.** The session-start check asks PyPI for the latest release; the first new one asks the developer to turn automatic updates on, default yes.
> **Your call:** nothing.
> **Next:** one real run on a uv install, then a pipx one.

Problem. A new release reached a project only after the developer upgraded by hand.

Choice. The answer lives in `.majles.json`. On: upgrade with uv or pipx, run the new binary's `sync --apply`, write `.majles/restart-needed.json`; a `UserPromptSubmit` hook then ends each reply with a restart line. Off: a notice with the command. PyPI is asked at most every 6 hours; offline is silent. Rejected: syncing with the old in-memory code.

**Consequence:** the session hook's limit rises to 60 seconds. Other tools get the notices, not the reminder.

## 40. A shared file deleted on purpose stays gone with detach; plan/README.md stays shared

> **TLDR.** `majles detach` already worked on a deleted file; sync now says so in the conflict line, instead of advice about keeping a version that is not there (#3).
> **Your call:** nothing.
> **Next:** nothing.

Problem. Deleting `plan/README.md` meant a conflict on every sync, with advice to keep the project's version.

Choice. The message only. A deleted shared or generated file gets its own line: keep it gone with `majles detach <path>`, or bring it back with `--take <path>`. Rejected: making `plan/README.md` a once file. A file that moves from shared to once leaves the lock's shared list, so sync would remove it from every project that kept it unedited.

**Consequence:** detaching is the one way to drop any shared file, with no list of optional ones.

## 41. A workspace is a second kind of project, from the same template file

> **TLDR.** `majles new --workspace` records `kind: workspace`; its `CLAUDE.md` has workstreams, a decision log in `plan/DECISIONS.md` and built parts in place of the MVP and phases.
> **Your call:** nothing.
> **Next:** one real setup of a workspace, to see the interview hold at four questions.

Problem. A repo that runs ongoing work had to rewrite the MVP section by hand (issue #6).

Choice. One `template/CLAUDE.md` with `PRODUCT` and `WORKSPACE` marker blocks, and a short workspace section in `SETUP.md`; `new` and `adopt` keep the project's kind and drop the markers. The log goes in `plan/`, the developer's folder, never a second `plans/` beside it (issue #3). Rejected: a second `CLAUDE.workspace.md`, which would copy "How we work" and drift.

**Consequence:** sync never changes the kind; a lock without one is a product. `tools/render_decisions.py` renders the log for a workspace.

## 42. A "done" is checked against its evidence, and a second opinion is the developer's call

> **TLDR.** `majles done-check` reports each item `done.md` asks for as present or missing, and exits 1 on a missing one. `majles second-opinion` sends the critic's brief and a diff to another vendor's tool, after a yes.
> **Your call:** nothing.
> **Next:** one real second opinion, on Codex or Gemini.

Problem. A slice could be called done with no planted bug, no try, or a red gate.

Choice. Files come from the tester's folder, which now names them; checks from `gh`. An item it can't check here fails, unless the developer vouches with `--checked-by-hand`. The second opinion shows the prompt and its size, sends nothing without a yes, and runs the tool in an empty temporary folder.

**Consequence:** a prompt over 120,000 bytes is refused, under Linux's one-argument limit.

## 43. A screen starts from a picked direction and a contract, and lint reads the screens

> **TLDR.** The designer offers two or three directions, writes a contract per screen in `design/contracts/`, and drops the habits in `ui-defaults.md`; `majles lint` warns on inert controls and stray colours, and on left or right with i18n on.
> **Your call:** nothing.
> **Next:** one real screen built from a contract, then a look at lint's false alarms.

Problem. Generated screens looked generated: the same cards, charts and gradients, and controls that did nothing.

Choice. Our own rules and checks, written for Majles and checked in both directions. The direction check matters most, since advice on generated screens rarely covers right to left. Rejected: a paid library of reference screens, and a keyword check for generic dashboards. (This choice was reworded on 2 December 2026; the decision did not change.)

**Consequence:** the checks are regexes, so `majles-allow` on a line, or the line above, silences one. Left and right are checked only with the i18n module on, where `i18n.md` asks for start and end.

## 44. The defaults list grows, with Arabic in mind, and lint reads three more of them

> **TLDR.** `ui-defaults.md` names six more habits and a short list to check on the render; `majles lint` warns on a side bar on a rounded card, on glows, and on tight letter-spacing.
> **Your call:** nothing.
> **Next:** run the lint on a real project's screens and count the false alarms.

Problem. Entry 43's seven habits left out several tells that make a screen look generated, and the usual advice on type is written for Latin script. Followed in Arabic, it pulls letters apart at the joins and sets lines too tight.

Choice. Six habits join the list, and the ones that need a render go in their own list for the designer and the critic. Three are checked in source, where a pattern is narrow enough to be wrong rarely: a side bar only on a rounded element, a glow only with no offset and a colour that is not black or grey, and letter-spacing only past -0.04em. With the i18n module on, any letter-spacing below zero is flagged, since Arabic needs 0. Rejected: a list of fonts to avoid (the product's brand owns its fonts), and checks on English marketing words (no Arabic equal).

**Consequence:** each check is a regex, so `majles-allow` silences one line. The rule is under 3 KB, and its test holds it there.

## 45. Autonomous mode lives in its skill, and the team asks one question at a time

> **TLDR.** The mode's rule moved into `/autonomous`'s skill, so the rules every call carries are 4,779 bytes lighter; a one-line pointer in `working-style.md` keeps "be autonomous for 4 hours" working. `asking.md` now asks one question at a time, as `talking.md` does.
> **Your call:** nothing.
> **Next:** one bench run of `/autonomous`, to check the stop list and the report hold.

Problem. `autonomy.md` was 4,984 bytes, about 9% of the rules a default project loads on every call, and only the skill used it. The skill could not start on its own and its first step was to read the rule. The two had drifted: the pull request split and the end report were written twice, in different words. Separately, `asking.md` said "at most two questions at a time" while `talking.md` said one, and both load on every call.

Choice. One file, the skill, holds the whole mode: start, during, the stop list word for word, and the end report, each step written once. Its frontmatter is unchanged, so only the developer starts it. A sibling reference file was rejected: other tools get only `SKILL.md` rendered. The words trigger is a pointer in `working-style.md`, which reaches existing projects by sync, and in the rules list of a new project's `CLAUDE.md`. `asking.md` defers to `talking.md` on how many questions.

**Consequence:** sync removes an unedited `autonomy.md` and reports an edited one as a conflict. A project's `CLAUDE.md` is its own, so its old `autonomy.md` line stays until the developer edits it. A test holds the core rules under 45,000 bytes and keeps the mode out of every rule but the pointer and `done.md`'s citation.

## 47. The screen lint reads screens, not comments, sketches or computed values

> **TLDR.** `majles lint` no longer reads a line that is only a comment, the sketches in a top-level `design/` folder, a colour built in a template literal, or a read of `style.paddingLeft`.
> **Your call:** nothing.
> **Next:** count the false alarms again on the next real project with the ui module.

Problem. Run on two real projects, none of the screen lint's findings outside one video folder was a screen defect. They were comments that named a banned value, the designer's throwaway sketches, colours computed from tokens at run time, and code that measured a box. Each lands in the session notice and fails `--strict`, so a notice that is always wrong teaches everyone to ignore it.

Choice. A line that holds only comments is skipped: `//` (not in plain CSS), and a `/* */` or `<!-- -->` block that starts a line. A block opened after code is not followed, so a glob such as `src/**/*.css` hides nothing below it. Files under a top-level `design/` are not read, since the designer's previews are not screens. `rgb(${...})` is not a hard-coded colour. A camelCase `paddingLeft` counts as a key or an assignment, not a read. The skips cover every check, the side bar, glows and letter-spacing included.

**Consequence:** `design` is skipped in the file filter, not in `SKIP_DIRS`, which would also hide a token file there and so turn the colour check off for a project whose tokens live in `design/`. Rejected: leaving `design/` in and adding `majles-allow` to each sketch line. A code line with a trailing comment is still read whole.

## 48. The modules share a core, and none of them imports the command line

> **TLDR.** What `cli.py` and the feature modules share is now in `majles/core.py`. No module but `cli.py` and `__main__.py` imports `cli`, and a test fails if one does.
> **Your call:** nothing.
> **Next:** move doctor, then lint, out of `cli.py` the same way.

Problem. The feature modules took the template readers, the lock helpers, the settings hooks and the error class from `cli.py`, which imports them. Six imported it back: four at the top, which worked only because `cli` used none of their names while it loaded, and two inside functions to dodge the cycle. A change to one of those helpers meant reading a file of 2,700 lines.

Choice. `core.py` holds them and imports nothing from the package but `__version__`. `cli.py` imports the names it uses from `core`, and every other module and test names `core` for what lives there. Rejected: keeping the old names reachable through `cli` for the modules, which would leave two doors to one name and let the cycle come back.

**Consequence:** a helper that two modules need goes in `core.py`. `core.py` may name the earlier names, since the old lock, manifest and hook names live there. Nothing changes for a user: the same output, exit codes, hook command and lock.

## 49. Work repos get a plugin beside the package, with their state outside the repo

> **TLDR.** A Claude Code plugin in `plugin/`, at the package's version, brings a short rule set into repos Majles did not make. `majles work on` switches a repo on from `~/.majles/repos/`, keyed by its remote, and nothing is written in the repo.
> **Your call:** nothing.
> **Next:** a real try in a work repo, then the plugin's skills.

Problem. Majles copies about thirty files and a whole process into a project, which is right for a project it starts and wrong for a team's repo, where a developer may add nothing. The standing rules are what make Majles useful day to day, and a plugin cannot ship standing rules.

Choice. The plugin lives in this repo, at the same version, and this repo is its marketplace (`majles@majles`). The package stays the engine: the plugin's one hook runs `majles work hook session-start`, which adds `plugin/work/rules.md` as context, under 1.5 KB, only in a repo switched on. A repo is known by its `origin` remote reduced to `owner/repo`, so an HTTPS clone, an SSH alias and every worktree share one folder; with no remote, by its root commit. The repo's own `CLAUDE.md`, `AGENTS.md` and CI come first, and the rules say so in their first line. `majles work setup` reads the marketplace's address from the package's own metadata, so the repository is written once.

Rejected: files in the repo hidden by `.git/info/exclude`, because they are lost on a fresh clone, are per worktree, and still sit in a folder the team owns. Rules at user level alone (`~/.claude`), because they reach every repo, with no way to switch one on or off.

**Consequence:** a release bumps `plugin/.claude-plugin/plugin.json` with `__version__`, and a test holds them equal. Two repos with the same path on different hosts share a folder. A Majles project is refused, since it has the full rules. The hook prints nothing and exits 0 on any problem, so it can never fail a session.

**Still open:** the plugin has no icon, which only a submission to the plugin directory would need.

## 50. The plugin's skill descriptions are tested for free, and the model eval is run by hand

> **TLDR.** `majles/test_plugin_skills.py` checks each skill's frontmatter and scores sample requests against the descriptions with word overlap. `plugin/evals/` holds model cases for `claude plugin eval`, run by hand.
> **Your call:** nothing.
> **Next:** run the eval before a release that changes a description.

Problem. A skill runs only if its description matches what the user types. With twelve skills, a vague description or two that overlap send requests to the wrong one, and nothing fails.

Choice. A test with no model and no new dependency: every skill has a `name` equal to its folder, a description with "Use when", and the typed-only flag the test lists; at least 90% of sample requests rank their own skill first under BM25 over the descriptions; and no two descriptions are closer than a set cosine limit. The "Not for ...; that is X." sentence is left out of the scoring, since word overlap reads it as a match. The four model cases in `plugin/evals/` check that Claude itself picks the skill; they cost money, so the suite never runs them. Rejected: running the eval in CI, which would spend money on every pull request.

**Consequence:** a new skill fails the test until it is added to the test's routes, and to its typed-only list if it starts only when typed.

## 51. A lowered bar is found by one pattern table, and only reported

> **TLDR.** `majles bar` lists added lines that lower the quality bar, from one table of patterns in `majles/bar.py`. It works in any git repo and exits 1 on a find; it blocks nothing by itself.
> **Your call:** nothing.
> **Next:** the git guard (W3a).

Problem. An agent under pressure makes a check pass by weakening it: a `noqa`, a skipped test, `continue-on-error`, a coverage threshold moved down. Each looks small in a diff, and a review that reads for logic misses them.

Choice. One stack-neutral table of patterns (suppressions, skipped or focused tests, loosened CI and scripts, lowered thresholds), read against the added lines of a diff. A threshold counts only when the same key's number went the wrong way, and only in config files, so product code is not flagged. Removed suppressions are listed as good news. It is read-only and exits 1, so `/majles:review` and a CI step can both use it. Rejected: a blocking hook, since some suppressions are right and a person has to judge them.

**Consequence:** a new pattern is one row in the table plus a sample in `test_bar.py`. `majles bar` on this repo flags `bar.py` and its test, since they hold the patterns.

## 52. The git guard is on in every repo with the plugin, and allows what it cannot read

> **TLDR.** A `PreToolUse` hook refuses Claude's git commands that lose work or push to `main` or `master`, in every repo while the plugin is enabled. A command it cannot parse is allowed.
> **Your call:** nothing.
> **Next:** `majles worktrees`, in its own pull request.

Problem. A Majles project refuses a push to `main` with its git hook, but nothing stops an agent's `reset --hard`, `clean -fd`, `branch -D` or force push, and a work repo has no Majles hook at all.

Choice. `plugin/hooks/pre-bash.sh` exits at once for a command without `git`, so most Bash calls never start Python; otherwise `majles/guard.py` splits the command (`;`, `&&`, pipes, `$( )`, `sh -c`, `cd`) and refuses the listed forms, with the reason and "ask the developer to run it". Quoted text is not a command, and a dry run (`clean -n`) is allowed. It runs in every repo, since losing work is as bad in a hobby repo as at work. Rejected: blocking on a parse failure, which would refuse harmless commands; guarding only repos switched on.

**Consequence:** a developer who means one of these commands runs it in their own terminal. `majles work setup` also adds `Read` and `Edit` allow rules for the notes folder to the user's settings, after a backup; a session showed the `Edit` rule alone lets a note be written there without a prompt.

## 53. "Ready to try" waits on a try file that a script checks

> **TLDR.** Before the developer hears a build is ready, the session writes `docs/status/tries/slice-N.md` with screenshots at both sizes in every language, and `majles try-check` exits 1 until every part is there. `done-check` counts it as an item.
> **Your call:** nothing.
> **Next:** nothing.

Problem. `done.md` level 3 asked for "a few honest lines" in prose that nothing checked, so a build could reach the developer untried, and they were the first to use it.

Choice. One file per slice with fixed parts: `By:`, `Languages:`, `## Screens`, `## Against the developer's complaints`, `## How it felt`, `## Would trip over`. The file names its own language codes; reading them from `CLAUDE.md` was rejected as fragile. A screenshot counts for a language and a size by its file name (`home-phone-ar.png`), and every listed one must exist and be non-empty. A complaint line must say `holds` or `fails`, so the section can't be a heading over nothing. The format lives in `docs/status/README.md`, since `done.md` sits near its 5,000-byte limit.

**Consequence:** a product with no screen says so, with its reason (`Screens: none, <why>`). The screenshots are committed beside the file, so `done-check` finds them in any checkout. The check proves the parts exist, not that the try was honest.

## 54. Every agent sets high reasoning effort in its own file

Problem. No agent file set an effort, so each took the effort of the session that started
it. The same critic could judge at medium in one session and at high in another.

Choice. `effort: high` in every agent file and in the plugin's reviewer, the maintainer's
call. The models stay: Opus for the agents that judge or write, Sonnet for the rest.

**Consequence:** calls may cost more and run longer. This was not measured first; the
benchmark's next run gives the numbers. The `CLAUDE_CODE_EFFORT_LEVEL` environment
variable still overrides it.

## 55. A build gets a blind try by an agent that has seen only the screen

Problem. In an earlier project the try was a script by the people who built the screen. It
knew the moves, so it passed, and the developer got stuck where a stranger would.

Choice. A separate `first-user` agent with a clean brief: the address, who it is, one goal.
It reads no code, spec or page source, and `try-check` wants its result in the try file.

**Consequence:** each slice costs one more short agent run. A "no" passes `try-check` when
it names where the agent got stuck: the check asks for honesty, not success. Keeping the
agent blind rests on its instructions, since its context may already hold `CLAUDE.md`.

## 56. Pass marks are merged before the result they judge, and lint compares commits

Problem. In an earlier project the bars were set from the worst of the runs they judged, so
nothing failed. A written date proves nothing, since anyone can type one.

Choice. `majles lint` reads git: on a branch, the bars an eval result names must already be
on a branch it could merge into, unchanged. A result that has merged is only noted, because
a squash merge erases the order inside a branch and nobody can repair it later.

**Consequence:** new bars and their first result take two pull requests.

## 57. The art director judges by the developer's reactions, with two verdicts

Problem. A real project added its own art director. It wrote its own guide and judged by it:
7 of 52 reviews were sent back, 35 passed "with changes", and ten days in the developer still
found the product poor beside what others made.

Choice. An `art-director` agent in the ui module. The bar is a file the judge can't write:
the developer's praise and rejections, quoted, and where a review misjudged them. The verdict
is `Approved` or `Sent back`, since "with changes" let shortfalls through; a fault the
developer may not mind is a `Doubt:` on an approval, for them to answer. Until they name an
example, three the designer proposes let work merge, never be called ready to try. Folding
this into the designer was rejected, because it would judge its own work, and into the
critic, which reviews at gates and has a wider job.

Tried blind on screens a developer had already judged. The first two versions were too harsh:
0 of 1 liked screens approved, then 0 of 2, with every rejected one sent back. Both liked
screens were called close and no rejected one was, so the line moved: a close call is now an
approval with a doubt. The third version matched 8 of 9: 4 of 5 liked, 4 of 4 rejected. Five
of the nine had been used to tune it; on the four new ones it matched 3. The miss was a screen
the developer had accepted from a target picture, sent back for its panels. One rejection
matched for a different fault than the developer's. A small trial, so `## Misjudged` keeps
correcting it in each project.

**Consequence:** each change a user sees costs one more agent run, and some screens wait for
a second pass. `try-check` reads the verdict, the stage and the example; it can't tell
whether the review was honest. A project with its own version is not checked, since its
format is unknown.

## 58. Slice 1 finishes one part the developer likes before anything wider

Problem. Two real projects built engines, modes and a second product before one screen was
good, and in both the developer called the result poor after weeks.

Choice. The plan names slice 1's `Best part:`, built first at its final quality. Going wider
waits for `Liked: d-N`, or `Waived: d-N` when the developer prefers breadth: the order is a
default, and theirs to change. Work no user sees goes on beside it.

**Consequence:** a team may wait on the developer's answer. `done-check slice-1` enforces it
only where the plan has the line, so projects planned before it are not stopped.

## 59. An assumption is a limit that takes something, not every "never"

Problem. Entry 15 registered every limit an agent set, and only the developer could close
one. In a real run that became 485 entries in 26 days: 470 still waiting, half a megabyte,
from "phones are left out" to how often a cache refreshes. The developer had answered 16.
What they would have lifted could not be found among the rest.

Choice. A test decides what waits: the limit leaves someone or something out, overrules what
the user told the product, costs them, rules out a whole kind of tool or look, or binds the
developer. Everything else is the team's call, its reason in the spec, ADR, test or data. A
fourth status, `ours`, closes those without an answer, always with a reason and a date, so the
critic can read the new ones at each gate and the developer can lift one: `majles assumptions
--all` and the decisions page list them. At most ten wait: a warning, since a synced project may
have hundreds. One named with a try, and let stand by the developer who tried it, closes as
`d-N, tried in slice-N`: the try file names it, and the `d-N` is what they said after the
try, since the session writes that file before they try anything. `--tidy` moves
settled entries to `docs/assumptions-settled.md`. Lint stops asking specs for a source, and accepts
`(team's call)` in rules and ADRs.

Tried blind on entries whose answers were hidden. The first wording, "would someone using the
product run into it", failed: it found 4 of 8 lifted limits and asked about 18 of 64 others.
It would also have hidden the limits most often lifted in another project, on how things are built
("no animation on load"), so ruling out a whole kind of thing became a test. The second
wording, on four projects, found 19 of 25 lifted limits and asked about 10 of 64 fresh ones.
Three of the 19 match the rule's own examples and prove nothing. Of the 6 missed, three were
about how the team works, two about one behaviour, and one had gone in a redesign.

Rejected: letting an assumption expire unanswered (silence is not a yes; a try is at least
a look), and deleting the small ones (their reasons are still worth finding).

**Consequence:** the team now decides alone what not to ask, so a wrong `ours` hides a limit.
The critic's check and the open file are the guard. Entry 15 stands for what does wait. A
project over ten sees the notice at every session until it sorts them.

## 60. Work lands as it finishes, and the number of agents fits the machine

Problem. In a real project every agent's branch was merged into one long branch, and each new
unit was built on top. After eleven days it took 75 pull requests, cut by a script, to land
it. The developer also asked three times for more agents at once; then the full checks of six
pushes at once asked 14 cores for about 80 test workers, passed their time limit and were
retried.

Choice. A finished unit merges before anything is built on it. When one can't merge, the team
takes work that doesn't need it, and stacks at most one pull request. The number of agents is
one for every three cores, from two to six: five on that machine, which is where the
developer's last request, one or two more than three, had put it. What broke first was the checks, not the
agents, so `tools/gate_step.py --alone` makes the heavy ones take turns in a clone. That
project wrote a lock like it for itself.

Rejected: remembering a tree that passed, to skip it on a second push. The first version did,
and the critic made it report a pass for a check that failed after a package changed. Also a number the developer must choose at setup (one more question, and they can't know
it); fewer test workers per check (each takes longer, and none waits its turn); a lock in the
shared pre-push hook (it can't know which of a project's steps are heavy).

**Consequence:** a push may wait for another agent's check, up to 15 minutes, and says so.
Whether every git host keeps the connection open that long is not verified; if one drops it,
push again. Existing projects get the tool on sync,
but their own `.githooks/pre-push.local` uses it only once ops changes it.
