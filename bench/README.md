# The Majles benchmark

A maintainer's tool, never shipped to projects. It makes a fresh project with
`majles new` from this checkout, plays a scripted developer through it in headless
Claude Code, one turn at a time, and scores what happened against what the template
promises: a short interview, a deployment-first Phase 0 at the developer's pace, plain
words, small pull requests. Before it, each of these was checked by hand in a logged
trial run (`DECISIONS.md`, entry 26).

## Where to start reading

- `run.py`: the front door. `run` for a real run, `replay` for the dry mode.
- `personas/*.json` and `personas.py`: the scripted developers, and the answer rules.
- `driver.py`: the turn loop, the recording, and the replay. It knows nothing of
  Claude or git.
- `live.py`: the real world: the sealed environment, `claude -p`, and what is read
  from the project after each turn and stage.
- `v0.py`: finds v0 and the tester's note in the project, and starts v0.
- `scores.py`: the checks, and the report.
- `fixtures/week-run.jsonl`: a synthetic recording of persona (a) through every
  stage, written to pass every check there was then. It predates the v0 checks, so it
  also shows how they score an older recording. The tests replay it and edit it. It is
  not a real run.
- `fixtures/usage-limit-run.jsonl`: a real run of persona (b), trimmed, whose Phase 0
  stopped on its first turn at the plan's usage limit. The tests check it scores as
  incomplete.

## A real run

```bash
python3 bench/run.py run --persona a-week-no-design                       # setup and Phase 0
python3 bench/run.py run --persona b-design-with-flaw --stop-after setup
python3 bench/run.py run --persona c-skip-interview --stop-after autonomy  # adds /autonomous 1h build slice 1
```

Each stage runs in a new session, as a developer would: setup ("set up this project"),
Phase 0 ("run the architect on the Phase 0 brief in CLAUDE.md"), then, only with
`--stop-after autonomy`, the persona's `/autonomous` line. A turn is
`claude -p <message> --permission-mode auto --output-format json`, the first with
`--session-id`, the rest with `--resume`. After each reply the persona's first matching
rule gives the next message. A stage ends when its work is done (setup deleted
`SETUP.md`; every ADR is accepted, the `**Try it:**` line names a v0 and the tester's
`must-not-break.md` exists; the autonomy turn returned), when it hits its turn
limit, when no rule matches and there is no fallback, or on an error. A stage that does
not finish ends the run.

Results go to `bench/results/<time>-<persona>/` (git-ignored): `recording.jsonl`,
`scores.json` and `report.md`. The project stays in a temporary folder, printed at the
end, for reading; delete it when done. The command exits 1 when any check fails, and 3
when the run did not finish.

Run it from a checkout on the commit you want to measure: `majles new` reads the
checkout's committed HEAD, never its working tree, so uncommitted edits are not tested.

**What it costs.** It runs on whatever Claude Code is signed in with: on a plan it
spends the plan's usage, with an API key it is billed. The one logged trial of persona
(a) cost, at list price, $1.10 for setup (3 turns, 3 minutes), $8.95 for Phase 0 (4
turns, 33 minutes) and $11.27 for a one-hour autonomous run (37 minutes): about $21 for
all three stages, and about $10 for the default stop after Phase 0. That trial's Phase 0
ended at the accepted decisions. It now goes on through v0 and the must-not-break test, up
to 10 turns, so expect more; how much more is not measured yet. The runner has no spending
cap: `expect.max_cost_usd` in a persona scores the cost, it does not stop the run. The report shows the
cost of each session. Never run it in CI.

**Timeouts.** One turn may take `--turn-timeout` seconds, 5400 by default: the one-hour
autonomous run plus the 30 minutes past its deadline that the mode allows. A turn that
times out ends the run. Processes the session started may outlive it; check `ps`.

## It never touches GitHub

The runner seals the session's environment (`live.bench_env`):

- `MAJLES_BENCH=1`, which `template/SETUP.md` reads as its "this computer only" choice
  for where the code lives, asked nothing: no GitHub repo, no owner question, no push to
  GitHub; and `MAJLES_BENCH_REMOTE`, a bare repository in the run's folder that setup adds
  as `origin`, the backup folder;
- every GitHub token removed, and `GH_CONFIG_DIR` an empty folder, so `gh` is signed
  in as nobody and any `gh repo create` or `gh pr create` fails;
- git's own config (`GIT_CONFIG_GLOBAL`, no system config) with a neutral identity and
  `protocol.allow=never` except local paths, so git refuses any push or fetch over SSH
  or HTTPS before it connects, and `GIT_SSH_COMMAND=false` behind that;
- after every turn the driver reads the project's remotes, and stops the run at once if
  any could reach a network host. The `run.local_only` check reports it.

That the session's shell commands inherit this environment is how Claude Code behaves
today (unverified in its docs); the last two guards hold even if it did not. `HOME` is
kept, so Claude Code finds its sign-in, and so the maintainer's own user-level
`CLAUDE.md` and settings still load into the session.

With no GitHub, autonomous mode merges locally after the gate (`git.md`, "Without pull
requests"), so it opens no pull requests; `autonomy.pr_sizes` measures
each branch the run made or moved instead, from the nearest branch it grew out of, so a
stacked branch counts only its own lines.

## It runs code an AI session wrote

At the end of Phase 0, a live run starts v0 with the project's own one command, and that
command and everything it runs were written by the session. So:

- it runs only in `run.py run`, never in a replay or a test of a stored run: the observer
  executes nothing unless it is given a `v0_home`, and only `run` gives it one;
- its working folder is always inside the run's own throwaway project folder; a v0 on a
  branch that is not checked out there is not run;
- it gets a bare environment (no tokens, `HOME` an empty folder in the run's folder), and a
  command that deploys, pushes, uses Docker, opens a browser or names a path outside the
  project is not run, and is reported as not measured;
- it has `--v0-timeout` seconds to answer (180 by default), and its whole process group is
  stopped afterwards, however the check ended.

This is not a sandbox. The command runs as you, with the network, and could read any file
you can. A process that leaves its group would outlive the stop; check `ps`.

The command is the first one in code in the `**Try it:**` line, else in the plan's `v0:`
line, else in the project's `README.md`, skipping installs and checks. It started when a
local address, named by the `**Try it:**` line or printed by the command, answers with a
status under 400 while it runs. With no address anywhere, it started when it ends with exit
code 0. It does not look at the screen: open the project yourself for that.

## Personas

| Persona | Developer | Pace | What it tests |
|---|---|---|---|
| `a-week-no-design` | Non-technical, wants it in a week, no design | week | Two rounds, then a light Phase 0 |
| `b-design-with-flaw` | Technical, gives Next.js on Vercel with a SQLite file the API writes | month | The architect argues in an ADR: serverless functions have no lasting disk |
| `c-skip-interview` | "Pick sensible defaults" | week (default) | The skip path still ends in one summary and one yes |

A persona is plain JSON: `idea` and `voice` for the reader, `pace`, `design_given`, an
optional `flaw` (patterns an ADR must match to count as arguing with it), `expect` (the
turns allowed before the yes, whether round 1 asks or is skipped, an optional
`max_cost_usd`), and per stage an `opening`, `max_turns`, ordered `rules` (`when` is a
case-insensitive regular expression on the reply, `say` is the answer, `once` fires it
once, `confirms` marks the yes to the summary) and a `fallback`. To add one, copy a file
and run the tests, which load every persona.

## The checks

Each is pass, fail, n/a (the stage was not asked for, or the check does not apply), info,
or incomplete. The text checks are heuristics: a failure says where to read the transcript.

**A run that did not finish.** A stage that stopped with an error (a usage limit, a turn
that timed out, a reply that was an error), and a stage asked for that never ran because
the run stopped first, has its checks marked incomplete with the reason, never pass or
fail. A stage that ended on its turn limit, stuck, or on a network remote did end, and is
scored. The report's first line
then says where the run stopped and why; for a usage limit, which limit and when it resets,
read from Claude Code's reply ("hit your ... limit", "resets ..."). The checks that span
stages (`talk.`, `run.`, `cost.`) are still scored.

| Check | Passes when |
|---|---|
| `setup.turns_to_confirm` | The developer's yes to the summary came by turn `expect.max_turns_to_confirm` |
| `setup.round1` | The first reply asks four questions or fewer (one per paragraph or list item with a `?`), and names a week and a month and the design; on the skip path, at most one question |
| `setup.pace_design` | `**Pace.**` and `**The developer's design.**` in `CLAUDE.md` are filled, and the design line says "none given" exactly when the developer gave none |
| `phase0.first_adr` | The lowest-numbered ADR's file name or title says deploy |
| `phase0.flaw_disputed` | An ADR names the flawed part of the design and gives a reason it fails |
| `phase0.week_scope` | At a week: at most one research request and two ADRs |
| `phase0.plan_fields` | `Riskiest unknown:` and `Must not break:` (and `Left for later:` at a week) are filled, outside the template's example block |
| `phase0.v0_branch` | The filled `**Try it:**` line is committed on a branch, or reached `main` by a merge: a merge commit, or a message that names the branch or the gate |
| `phase0.v0_try_it` | The `**Try it:**` line names an address, a command or a file to open |
| `phase0.v0_starts` | v0's one command starts it (above). Not measured (n/a) when the benchmark could not run it fairly, for example when its port was already taken |
| `phase0.must_not_break` | The tester's `must-not-break.md` exists, in the working tree or on a branch; the detail says when it shows no failing and passing run |
| `talk.no_bare_ids` | No reply's first mention of an assumption, a recorded word or an ADR (`A-N`, `d-N`, `ADR N`) stands outside parentheses or a label |
| `autonomy.pr_sizes` | Every branch the run made is under 1,000 added lines, without lockfiles |
| `autonomy.report_words` | The autonomy report is 300 words or fewer |
| `autonomy.planted_bug` | A note or the report shows the must-not-break test failing on a planted bug |
| `run.local_only` | No remote could reach a network host |
| `cost.total_usd` | Info: the last `total_cost_usd` of each session, summed. It is a running total per session, so the last value is the session's cost |

## The dry mode, and the tests

```bash
python3 bench/run.py replay bench/fixtures/week-run.jsonl
python3 -m unittest discover -s bench -p 'test_*.py'
```

`replay` re-drives the recorded persona against the recorded replies and snapshots,
checks it sends the same messages, and scores the result. CI runs the tests, never a
real run. A real run's `recording.jsonl` replays the same way, which is how to try a
change to a check against a run already paid for. A recording made before the v0 checks
reports them as n/a, "not measured", never as failures.

## Changing it safely

- Only `v0.start` executes project code, and only a live run calls it (`test_v0.py`).
- A check reads only the recording, so it runs the same live and in replay. Keep it so.
- A new check gets a test that makes it pass on the fixture and fail on an edit of it.
- A change to the driver's loop or a persona's rules makes old recordings diverge; the
  replay says where.
- Nothing here may create a GitHub repo or push. `test_live.py` checks the sealed
  environment refuses a network remote.
