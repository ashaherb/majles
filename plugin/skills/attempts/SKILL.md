---
name: attempts
description: Run several independent attempts at one problem, 3 by default and at most 5, each by a fresh agent in its own git worktree with the same brief and the same success check, then compare them in a table by result, diff size and risk, and keep the best or combine their best parts. Costs about N-fold the tokens of a single try. Use when the user types /majles:attempts, or asks for "several tries" or "best of three".
argument-hint: "<the problem> [N: 2 to 5, default 3]"
disable-model-invocation: true
---

# Attempts: several fresh tries, then keep the best

The user typed: $ARGUMENTS

## 1. Read the arguments, and warn about the cost

The problem is the text; N is a trailing number, 3 when there is none. Above
5, use 5 and say so. N of 1 is ordinary work: say so and stop.

Before anything starts, say in one line: "This runs N agents, each doing the
whole task: about N times the tokens of one try. Go?" Wait for a yes.

This needs a git repo. The worktrees start from the last commit, so work not
committed is not in them; say so if `git status --short` shows any.

## 2. Settle the success check

One command that exits 0 when the problem is solved: a test, a script, a
build. Take it from the user or the repo. If there is none, write a test in
the repo's own style, saved in `$TMPDIR` rather than the repo, and name its
path in the brief: each agent copies it into its worktree first. Run it on
the base commit and show it failing. A check that
already passes cannot tell the attempts apart.

Without any check, ask the user what done looks like, and stop.

## 3. Write one brief

The same for every attempt, word for word. Do not suggest an approach, so
the attempts can differ.

```
Problem: <the problem, as the user put it>
You are in your own git worktree, at base commit <sha>.
Success check: `<command>`. It must exit 0 when you are done.
Follow the repo's CLAUDE.md, AGENTS.md and conventions. Change only what the problem
needs; add or update tests. No new dependency unless there is no other way, and say so.
Never push, never open .env files, nothing paid, nothing sent over the network.
When done: commit on your branch, run the check, and report in under 150 words:
your approach in three lines, the check's summary line, files changed, risks, and
anything you did not do.
```

## 4. Start them

In one message, start N agents with `isolation: "worktree"` and that brief,
so they run at the same time. Note each one's worktree path and branch. If
agents or worktree isolation are not available here, say so and stop; never
run the attempts one after another in the user's working tree.

## 5. Check each one yourself

An agent's report is a claim. For each worktree:

- run the success check, and the tests next to the changed files;
- `git -C <worktree> diff --stat <base sha>` for its size;
- read the diff for risk: shared code or a public API changed, a migration,
  config, a test deleted or loosened, a new dependency, a lowered bar.

## 6. Compare and choose

```
| Attempt | Check | Files | Lines +/- | Risk | Approach |
| --- | --- | --- | --- | --- | --- |
| A | passed | 3 | +42 -10 | low: one module | <one line> |
```

Rank: the check passing first, then lower risk, then the smaller diff. Keep
one, or say which parts of two to combine and why. A combination is new
code: it needs the check run again once it is built.

Then ask: "Say 'take A' or 'combine A and C', and I will bring it to
<branch>." Bring it only on that answer, with `git merge --squash <branch>`
or `git cherry-pick`, then run the check again.

## 7. Clean up

Remove only the worktrees this run made, and only clean ones:

```bash
[ -z "$(git -C <worktree> status --porcelain)" ] && git worktree remove <worktree>
```

A worktree with work not committed stays; list it. Keep the branches, since
they hold the commits, and give one command that deletes them once the user
is done: `git branch -D <branch> <branch> ...`.
