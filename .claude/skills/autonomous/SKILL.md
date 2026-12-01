---
description: Work on your own for a set time, deciding by default and logging every call, then report. Started by the developer only.
argument-hint: "<duration, e.g. 4h> [goal] | continue <duration>"
disable-model-invocation: true
---

Start autonomous mode, as `.claude/rules/autonomy.md` defines it. Read that rule
now and follow it to the end of the run.

The developer typed: $ARGUMENTS

1. A run is `<duration> [goal]`; a continue is `continue <duration>`. The
   duration is like `4h`, `90m`, `2h30m` or "4 hours". Without one, say in one
   line that the mode needs a deadline, and stop. With no goal, the goal is the
   board.
2. A continue keeps the goal in `.majles/autonomy.json`. If there is no state
   file, say so in one line and stop.
3. Write the state file, with `usage_threshold` besides the rule's fields: 90
   unless the developer named another percentage; and `permission_mode`, the
   mode this session runs in (`default`, `acceptEdits` or `auto`; `default` if
   unsure). Split the goal into pull requests before any work starts, each
   under about 1,000 added lines (`.claude/rules/git.md`): one per board card,
   per module, or the tests apart from the code. List them in the order you
   will open them. Never let one branch grow past the limit; when it nears it,
   finish that pull request and start the next.
4. Give the start message the rule describes, with that list.
5. Work as the rule says, until the deadline or until nothing is ready.
6. Near the usage limit. Before each new item, run `majles usage --check`
   (`python3 -m majles usage --check` without the command). It reads what the
   status line last recorded in `.majles/usage.json`. Exit 1 means a window is
   at or over `usage_threshold`. Then start nothing new: commit and push the
   branch, set `paused` in the state file with the reason, and run
   `majles resume schedule`. It arms one job for the reset plus 5 minutes that
   resumes this session with `/autonomous continue <time left>`, in the same
   permission mode, and only if the deadline has not passed. Give the end
   report below, with the resume time in its first line, without `ended`. If a
   limit message ends a turn first, the developer can pass its text:
   `majles resume schedule --at "<the message>"`. A continue clears `paused`.
   When every item left waits on the stop list, arm nothing: set `parked` to
   what they wait on, and any job already armed does nothing.
7. Before calling any pull request or slice done, run `majles done-check` on
   it; what it reports missing goes under Parked. End with one report under 300 words, in plain words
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

   Count the words before you send it. Over a budget, cut that part: the detail
   belongs in the pull requests and the board, not in the report.
