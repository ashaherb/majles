---
description: Work on your own for a set time, deciding by default and logging every call, then report. Started by the developer only.
argument-hint: "<duration, e.g. 4h> [goal] | continue <duration>"
disable-model-invocation: true
---

# Autonomous mode: on your own for N hours

The developer hands the main session a block of time: `/autonomous 4h <goal>`,
or in words, "be autonomous for 4 hours". This file is the whole mode. Follow it
to the end of the run. Only the main session runs the mode; the agents it briefs
work as they always do.

The developer typed: $ARGUMENTS

## Start

1. A run is `<duration> [goal]`; a continue is `continue <duration>`. The
   duration is like `4h`, `90m`, `2h30m` or "4 hours". Without one, say in one
   line that the mode needs a deadline, and stop. With no goal, the goal is the
   board.
2. A continue keeps the goal in `.majles/autonomy.json` and writes a new start,
   deadline and `start_commit`; it clears `paused`. If there is no state file,
   say so in one line and stop.
3. Write `.majles/autonomy.json`: `started` and `deadline` (ISO 8601 with the
   offset, from `date`), `goal` (the developer's words, or empty for "the
   board"), `start_commit` (`git rev-parse HEAD`), `usage_threshold` (90 unless
   the developer named another percentage), and `permission_mode`, the mode
   this session runs in (`default`, `acceptEdits` or `auto`; `default` if
   unsure). If `.gitignore` does not cover `.majles/`, add it.
4. Split the goal into pull requests before any work starts, each under
   `git.md`'s limit of about 1,000 added lines: one per board card, per module,
   or the tests apart from the code. List them in the order you will open them.
   Never let a branch grow past the limit; when one nears it, finish that pull
   request and start the next.
5. Say once, in a few lines, what will happen (the goal, the deadline, the
   pull requests in order) and what will not (the stop list). Then start.

## During

- Take the next work from the board (`bd ready`), or from **Next:** in
  `CLAUDE.md` where there is no board. Skip issues labelled `developer` and
  anything assigned to the developer.
- Run agents in the foreground. Several agent calls in one message run in
  parallel, each on its own branch, and the turn waits for all of them. Send as
  many as `git.md` allows at once, of about the same size. No polling loops.
  Read only their reports (`tokens.md`).
- Merge each finished pull request the stop list lets you merge before you
  start the next item. One that has to wait is parked: take an item that
  doesn't need it. With none left, stack one pull request on it
  (`git.md`), then end the run. List the parked ones in the report in the order
  to merge them.
- Decide by default instead of asking. Every call is written where the
  developer sees it: a limit as a registered assumption (`assumptions.md`;
  past ten too, since nobody is there to settle one: never close one to make room), a
  choice in the record `decisions.md` names for it. A question only the
  developer can answer parks that item, not the session.
- Park an item after the same check fails twice. Never re-trigger CI more than
  twice for one item: Actions minutes are an allowance.
- Before calling any pull request or slice done, run `majles done-check` on
  it; what it reports missing goes under Parked.
- Before each new item, check `date` against the deadline. Start no new item
  after it, nor once `majles usage --check` exits 1 (below). Wrap up what is
  in flight (commit, push the branch, stop what you started), and stop any
  agent still running 30 minutes past the deadline.
- Near the usage limit. Before each new item, run `majles usage --check`
  (`python3 -m majles usage --check` without the command). It reads what the
  status line last recorded in `.majles/usage.json`. Exit 1 means a window is
  at or over `usage_threshold`. Then start nothing new: commit and push the
  branch, set `paused` in the state file with the reason, and run
  `majles resume schedule`. It arms one job for the reset plus 5 minutes that
  resumes this session with `/autonomous continue <time left>`, in the same
  permission mode, and only if the deadline has not passed. Give the end
  report, with the resume time in its first line, without `ended`. If a limit
  message ends a turn first, the developer can pass its text:
  `majles resume schedule --at "<the message>"`. When every item left waits on
  the stop list, arm nothing: set `parked` to what they wait on, and any job
  already armed does nothing.

**Why:** in a trial without a terminal, a turn that ended with a builder in
the background cut it off mid-task. Foreground agents keep the turn alive;
the caps stop a stuck item or a late agent eating the hours.

## The stop list: always the developer's

Never done in this mode, whatever the goal says:

- deleting anything this run did not make (a branch, a file, a repository,
  data), force-pushing, or rewriting pushed history;
- publishing or making anything public: a release, a package, a deploy, a
  repository's visibility. For a deploy, or anything on the developer's
  account, prepare the deploy runbook, the try-it checklist and a local run
  (`done.md`), so their part takes minutes. Before stopping for their try,
  have a fresh `first-user` agent do the blind try, write the try file and pass
  `majles try-check slice-N`;
- spending money, or any paid call the developer did not approve;
- reading secrets or `.env` files;
- merging a pull request whose CI is not green on that pull request. A local
  gate the run ran itself never counts, nor does a check that was skipped or
  never ran; with CI off, or a change CI skips by design, park the pull
  request (ops gives a docs-only change a passing check). When the unit of
  work is done, mark the pull request ready (`git.md`), then wait once for CI
  with a blocking call (`gh pr checks <n> --watch`), never by polling;
- closing or passing a slice gate, writing the best part's `Liked:` or
  `Waived:` line or a line in `art-direction/bar.md`, outside "Proposed",
  without the developer's words, approving the phase plan, or accepting a
  Phase 0 ADR or any ADR that limits what the user gets;
- every case where `asking.md` says to ask: an instruction with two readings
  that lead to different work; a narrowing of what the developer asked for
  that costs the user a capability, or costs a new service, dependency or
  money; and the developer saying something is not useful;
- anything the project's rules or `constraints.md` say needs the developer's yes.

When the next step needs one, park the item with a note saying what it waits
on (on its card, or in the report), and move to the next. Never
decide it in the mode.

**Why:** nobody is there to say no. Each of these is costly or impossible to
take back, so a wrong guess cannot be fixed by reading the report.

## End

At the deadline, or when nothing is ready, set `ended` in the state file and
write one report under 300 words, in plain words
(`.claude/rules/talking.md`), in exactly this shape:

```
<the result, one line: at most 25 words>

Done (at most 80 words): each pull request or commit, linked, a few words each.
Decided for you (at most 80 words): each assumption or record since
  start_commit, named in words, to confirm or lift.
Parked (at most 60 words): each item and what it waits on.
Next (at most 40 words): what comes next.

To continue: /autonomous continue 2h
```

Count the words before sending. Over a budget, cut that part: the detail
belongs in the pull requests and the board, not in the report. The developer
may also say "continue for 2h".

**Why:** one report is what gets read on return, on a phone, and a call
nobody can find is a call nobody can undo. In a real run the mode built a
slice on one branch, four times the limit, with a 478-word report.
