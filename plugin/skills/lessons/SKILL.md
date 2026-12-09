---
name: lessons
description: Turn mistakes that keep happening in this repo into checks that catch them. Reads the history, review comments and the user's past Claude Code sessions here, keeps each kind of mistake made at least twice, proposes the strongest fix for each, and proves every proposed check fails on the real past mistake. Changes nothing until the user picks. Use when the user types /majles:lessons.
argument-hint: "[since: a date, tag or commit; blank means the last 3 months]"
disable-model-invocation: true
---

# Lessons: a mistake made twice becomes a check

The user typed: $ARGUMENTS

Read only until the user picks a fix. Never commit, push, or comment here.

## 1. Gather the evidence

From `$ARGUMENTS`, or the last 3 months. Show counts and short lines, never
whole files or whole transcripts.

- **History:** reverts, fixups and fixes of fixes:
  `git log --since=<date> --format='%h %ad %s' --date=short | grep -iE 'revert|fixup|squash!|\bfix|oops|again|typo|forgot|missed'`.
  Open a commit with `git show --stat <sha>`, then the hunk that matters.
- **Reviews**, if `gh` is installed and signed in: the last 30 merged pull
  requests (`gh pr list --state merged --limit 30 --json number,url`), then
  each one's review comments
  (`gh api repos/{owner}/{repo}/pulls/<n>/comments --jq '.[].body'`).
  Without `gh`, say reviews were not read.
- **Past sessions:** the user's Claude Code transcripts for this repo, in
  `~/.claude/projects/<folder>/`, where `<folder>` is the repo's absolute path
  with each `/` replaced by `-` (list `~/.claude/projects/` if it is not
  there; other characters may be replaced too). Grep the `.jsonl` files for
  the user's corrections, such as
  `grep -ohiE '"(no|again|i said|i told you|not what i asked|wrong|stop)[^"]{0,160}' *.jsonl | sort | uniq -c | sort -rn | head -40`.
  Never read another repo's folder.

Replace tokens, keys, passwords and personal data with `<redacted>` in
anything you show.

## 2. Keep what happened at least twice

Group the evidence into classes: the same kind of mistake, not the same
line. A class counts only with two or more pieces of evidence, each with its
sha, pull request link or session date. Drop the rest and say how many you
dropped.

## 3. Propose the strongest fix for each

Try each level in this order, and stop at the first that works here:

1. **Make it impossible:** a type, a required argument, a structure where the
   wrong thing cannot be written.
2. **A lint rule** whose message names the fix ("use `money()`, never float
   for prices"), in the linter the repo already runs.
3. **A test** that fails on the mistake.
4. **A written rule**, only when none of the above can catch it. Say why not.

Use the repo's own tools and style. A new dependency is the user's call:
name it as a cost.

## 4. Prove each check on the real mistake

For every check from levels 1 to 3, in a temporary worktree:

```bash
git worktree add "$TMPDIR/lesson-<sha>" <sha of the bad version>
```

Put the check there, run it, and show it failing on the old mistake. Then run
it on the current code and show it passing. Remove the worktree after
(`git worktree remove --force "$TMPDIR/lesson-<sha>"`). A check that does not
fail on the old version catches nothing: say so and drop it, or find a
stronger one.

## 5. Present, then wait

```
<n> mistakes happened twice or more; <m> proposals, each proven.

1. <the class, in one line>
   Evidence: <sha> <date>, <PR link>, session <date>
   Fix (level <1-4>): <what, and where it goes>
   Proof: fails on <sha>: `<command>` gives <output>; passes on HEAD
   Cost: <files touched, a new dependency, false alarms seen>

Not kept: <classes seen once, and how many>
Not read: <reviews without gh, sessions not found>
```

Change nothing until the user says which to apply. Then apply only those, on
a branch, each with its check.

## Where the report goes

Show it in the chat. In a repo switched on with `majles work on`, also save
it in the folder `majles work path` prints, as `lessons-<date>.md`. In a work
repo, never add a rule file, a note or a `CLAUDE.md` line to the repo unless
the user asks for that.

## Excuses to refuse

| Excuse | Answer |
| --- | --- |
| "It was a one-off." | Then it will not show up twice, and it is dropped. If it did, it was not. |
| "A rule in `CLAUDE.md` is enough." | A rule is read sometimes. A failing check is read every time. Rules are the last level. |
| "Everyone knows not to do that." | The history shows someone did it twice. |
| "The check is obviously right." | Show it failing on the old commit. A check that never failed proves nothing. |
| "Proving it takes too long." | One worktree and one run. Without it, the proposal is a guess. |
| "Let me just fix them all now." | The user picks first. Some fixes cost more than the mistake. |
| "The transcripts are too big to search." | Grep them. Never read one whole. |
