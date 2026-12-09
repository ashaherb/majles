---
name: diagnose
description: Track down a hard bug by first building a fast pass/fail reproduction and showing it fail, then narrowing to the cause, fixing the cause, and showing the same check pass. Use when the user says "debug this", "it's broken", "why does this fail", "this test is flaky", "it worked yesterday", or pastes an error. Not for the history of code that works; that is why.
argument-hint: "[the symptom, the error, or the failing command]"
---

# Diagnose: reproduce first, then fix the cause

The user typed: $ARGUMENTS

No fix before a reproduction. A fix you cannot show failing and then passing
is a guess.

## 1. Pin the symptom

In one line each: what was expected, what happened, and where (branch,
commit, environment). Copy the exact error. Ask only what you cannot find
yourself, such as an input that exists only in production.

## 2. Build a pass/fail check

The smallest command, test or script that exits non-zero while the bug is
there and zero once it is gone. Aim for under 30 seconds. Put scratch
scripts in `$TMPDIR`, not in the repo.

- Run it and show it failing.
- Flaky: run it in a loop and count, for example
  `for i in $(seq 50); do <check> >/dev/null 2>&1 || echo fail; done | wc -l`.
  A failure rate is a reproduction.

**Stop** if three honest attempts do not reproduce it. Report what you
tried, and what you would need: a log, an input, access to the environment.
Do not fix blind. If the user still wants a change, label it "unverified, no
reproduction".

## 3. Narrow to the cause

- **It worked before:** run `git bisect run <check>` between a good and a bad
  commit, in a temporary worktree (`git worktree add "$TMPDIR/bisect" <bad>`)
  so the user's working tree is never touched. Remove the worktree after.
- **A large input:** cut it in half until it stops failing; keep the half
  that fails.
- **Otherwise:** one hypothesis at a time. Before testing it, say what result
  would prove it wrong. Add logging at the boundaries; read the code path
  rather than guess it.

Stop narrowing when you can point at the line and explain how it produces
the symptom, and one change there flips the check.

## 4. Fix the cause

The smallest change at the cause. Not a fix: catching and hiding the error,
a retry, a sleep, a special case for the failing input, or a looser test. If
the real fix is large or risky, stop and give the options, with the cost of
each.

## 5. Show it passing

- The same check passes. For a flaky bug, every run of the loop passes.
- The tests next to the change still pass. Run that file or module, not the
  whole suite, and show only failures and the summary line.

## 6. Keep the check

If the repo has tests, add the reproduction as a test in the repo's own
style. Show it fails without the fix and passes with it. Remove temporary
logging, scratch files and worktrees.

## 7. Report

The cause in one or two sentences with `file:line`; the fix; the proof (the
commands and their results); the test added; anything left open.

## Secrets

When you show logs, config, environment or HTTP traces, replace tokens,
keys, passwords, cookies and connection strings with `<redacted>`. Never
print the whole environment, and never open `.env` files. To check a
variable, show only whether it is set: `[ -n "$NAME" ] && echo set`.

## Excuses to refuse

| Excuse | Answer |
| --- | --- |
| "I can see the bug, no need to reproduce it." | Then the check takes a minute. Without it you cannot show the fix works. |
| "It's flaky, it can't be reproduced." | Loop it. One failure in 20 shows up in 100 runs. |
| "A retry or a longer timeout fixes it." | It hides it. Find out why it needs one. |
| "The tests pass now." | Did they fail before the fix? A test that never failed proves nothing. |
| "It's the environment." | Show it: the same commit passing elsewhere, or the one difference that flips it. |
| "Let me just try this change." | One hypothesis at a time, each with what would prove it wrong. |
| "The fix is too small to need a test." | The bug got through once already. |
