---
description: Work on your own for a set time, deciding by default and logging every call, then report. Started by the developer only.
argument-hint: "<duration, e.g. 4h> [goal] | continue <duration>"
disable-model-invocation: true
disallowed-tools: AskUserQuestion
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
3. Write the state file and give the start message the rule describes, then
   add one line: "Optional: to keep this session taking turns if one ends
   early, type `/goal the autonomous-mode end report has been posted`."
4. Work as the rule says, until the deadline or until nothing is ready, and end
   with its report and the continue phrase.
