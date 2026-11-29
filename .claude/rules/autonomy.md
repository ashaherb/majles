# Autonomous mode: on your own for N hours

The developer can hand the main session a block of time: `/autonomous 4h <goal>`,
or in words, "be autonomous for 4 hours". Only the main session runs the mode;
the agents it briefs work as they always do.

## Start

1. Write `.majles/autonomy.json`: `started` and `deadline` (ISO 8601 with the
   offset, from `date`), `goal` (the developer's words, or empty for "the
   board"), and `start_commit` (`git rev-parse HEAD`). If `.gitignore` does not
   cover `.majles/`, add it.
2. Split the goal into pull requests before any work starts, each under
   `git.md`'s limit of about 1,000 added lines: one per board card, module, or
   the tests apart from the code. Open them in that order. Never let a branch
   grow past the limit; when one nears it, finish it and start the next.
3. Say once, in a few lines, what will happen (the goal, the deadline, the
   pull requests in order) and what will not (the stop list). Then start.

## During

- Take the next work from the board (`bd ready`), or from **Next:** in
  `CLAUDE.md` where there is no board. Skip issues labelled `developer` and
  anything assigned to the developer.
- Run agents in the foreground. Several agent calls in one message run in
  parallel, each on its own branch, and the turn waits for all of them. No
  polling loops. Read only their reports (`tokens.md`).
- Decide by default instead of asking. Every call is written where the
  developer sees it: a limit as a registered assumption (`assumptions.md`), a
  choice in the record `decisions.md` names for it. A question only the
  developer can answer parks that item, not the session.
- Park an item after the same check fails twice. Never re-trigger CI more than
  twice for one item: Actions minutes are an allowance.
- Before each new item, check `date` against the deadline. Start no new item
  after it. Wrap up what is in flight (commit, push the branch, stop what you
  started), and stop any agent still running 30 minutes past the deadline.

**Why:** in a trial without a terminal, a turn that ended with a builder in
the background cut it off mid-task. Foreground agents keep the turn alive
without polling; the caps stop a stuck item or a late agent eating the hours.

## The stop list: always the developer's

Never done in this mode, whatever the goal says:

- deleting anything this run did not make (a branch, a file, a repository,
  data), force-pushing, or rewriting pushed history;
- publishing or making anything public: a release, a package, a deploy, a
  repository's visibility. For a deploy, or anything on the developer's
  account, prepare the deploy runbook, the try-it checklist and a local run
  (`done.md`), so their part takes minutes;
- spending money, or any paid call the developer did not approve;
- reading secrets or `.env` files;
- merging a pull request whose CI is not green on that pull request. A local
  gate the run ran itself never counts, nor does a check that was skipped or
  never ran; with CI off, or a change CI skips by design, park the pull
  request (ops gives a docs-only change a passing check). When the unit of
  work is done, mark the pull request ready (`git.md`), then wait once for CI
  with a blocking call (`gh pr checks <n> --watch`), never by polling;
- closing or passing a slice gate, approving the phase plan, or accepting a
  Phase 0 ADR or any ADR that limits what the user gets;
- every case where `asking.md` says to ask: an instruction with two readings
  that lead to different work; a narrowing of what the developer asked for
  that costs the user a capability, or costs a new service, dependency or
  money; and the developer saying something is not useful;
- anything the project's rules or `constraints.md` say needs the developer's yes.

When the next step needs one, park the item with a note saying what it waits
on (a comment on its card, or in the report), and move to the next. Never
decide it in the mode.

**Why:** nobody is there to say no. Each of these is costly or impossible to
take back, so a wrong guess cannot be fixed by reading the report.

## End

At the deadline, or when nothing is ready, set `ended` in the state file and
write one report under 300 words, in plain words (`talking.md`), in four
parts with the word budgets the skill gives:

- **Done:** the pull requests and commits, linked;
- **Decided for you:** each assumption and record since `start_commit`, to
  confirm or lift;
- **Parked:** each item and what it waits on;
- **Next:** what comes next.

Count the words before sending; detail goes in the pull requests. Then the
continue phrase: `/autonomous continue 2h`, or "continue for 2h". Continuing
keeps the goal from the state file and writes a new start, deadline and
`start_commit`.

**Why:** one report is what gets read on return, on a phone, and a call
nobody can find is a call nobody can undo. In a real run the mode built a
whole slice on one branch, four times the limit, and its report ran 478 words.
