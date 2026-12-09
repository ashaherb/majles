---
name: review
description: Find what is wrong in a diff, branch, pull request, plan or single decision, with two fresh reviewer agents in parallel, one against the repo's own standards and one against the intent; only findings that are proven count. Use when the user says "review this", "review my changes", "check this PR", "is this right" or "review the plan before I build it". Not for asking the user questions before work starts; that is interview.
argument-hint: "[PR number or URL, branch, commit range, or a file holding a plan]"
---

# Review: two fresh reviewers, proven findings only

The user typed: $ARGUMENTS

You do not edit anything during a review. The fix is a separate step, after
the user has read the findings.

## 1. Settle what is under review

| Argument | What to review |
| --- | --- |
| A PR number or URL | `gh pr diff <n>`, and `gh pr view <n>` for its description |
| A branch | `git diff <default branch>...<branch>` |
| A commit range | `git diff <range>` |
| A file, or "the plan" | The plan's text |
| A decision, mid-task | The decision as stated in the conversation |
| Nothing | `git diff HEAD` plus untracked files; if that is empty, the branch against the default branch |

If there is nothing to review, say so and stop. Otherwise say in one line
what you are reviewing.

## 2. Find the intent

The issue the work is for (`gh issue view <n>`), the PR description, the
user's own words in this conversation, or the plan. Quote it. With none of
these, ask for the goal in one line. If the user says to skip it, run the
standards review alone and say the intent was not checked.

## 3. Start two reviewers in parallel

Start this plugin's `reviewer` agent (`majles:reviewer`) twice, in one message, so they run at
the same time. They are fresh and see nothing of this conversation, so each
brief carries everything:

```
Axis: <standards | intent>
Repo: <absolute path>
Under review: <the exact command that shows it, or the plan's path, or the decision quoted>
Standards: check against the repo's CLAUDE.md, AGENTS.md, CONTRIBUTING, lint, format and
  type config, test conventions, and the code next to each change.
Intent, quoted: "<the issue, PR description, or the user's words>". Check the work does all
  of it, and nothing it should not.
Prove each finding. Return findings worst first, then a short "Unproven" list.
```

Give the standards reviewer the standards line, and the intent reviewer the
intent line. If you cannot start agents here, do the two passes yourself,
one after the other, and say so.

**On a plan or a decision,** proof is a quoted line of the plan plus the
concrete case it fails on, or a fact from the repo (`file:line`) that
contradicts it.

## 4. Merge and check

- Drop duplicates. Rerun each proof that is cheap to rerun. A proof that
  does not reproduce moves the finding to Unproven.
- When `majles` is installed, run `majles bar` on the same diff (the base
  branch as its argument, or `--worktree` for uncommitted changes) and treat
  each flagged line as a finding to justify or remove.
- Rank: breaks behaviour, data or security; then misses the intent; then
  breaks a written standard; then the rest.

## 5. Reply in the chat

```
<one line: how many findings, and the worst>

Findings
1. [blocking] path:line: what breaks, and for whom.
   Proof: `command` gives <output> | input <x> gives <y>
   Fix: <one line>

Unproven
- <suspicion>: what would prove it

Not checked: <what, and why>
```

No praise and no summary of the change. If nothing was found, say so
plainly, and say what was checked. Save the review only if the user asks, in
the notes folder: `majles work path` when it succeeds; otherwise
`.majles/notes/` in a Majles project when git ignores it; otherwise
`$TMPDIR/majles-notes/<repo name>/`. Never into a work repo unless asked.

## Excuses to refuse

| Excuse | Answer |
| --- | --- |
| "It's only a small change." | One changed line in a shared function reaches every caller. Check the callers. |
| "The tests pass." | Tests prove what they test. Check whether any test runs the changed lines. |
| "CI is green." | Same answer. And check whether CI runs the tests that matter here at all. |
| "It's how the rest of the code does it." | That settles the standards axis. The intent axis still asks whether it does what was asked. |
| "I can't run it here." | Then quote the line and name the input that breaks it. Without the input, it is unproven. |
| "Nothing looks wrong." | Look at what the diff does not touch: callers, config, migrations, docs it made wrong. |
| "It's a nitpick, but." | Leave it out, or put it last and mark it minor. |
