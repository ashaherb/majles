---
name: ship-check
description: Give a go or no-go on a branch or pull request before it merges. Runs the repo's own checks and one reviewer pass on the diff, says what was verified by running and what was not, names how to roll it back and any one-way door, and drafts the pull request description. It never merges. Use when the user types /majles:ship-check, or asks "is this ready to merge" or "ship it?".
argument-hint: "[PR number or URL, or a branch; blank means this branch]"
disable-model-invocation: true
---

# Ship-check: go or no-go before a merge

The user typed: $ARGUMENTS

You never merge, approve or push. You open or edit a pull request only when
the user asks, after the reply.

## 1. Settle what ships

| Argument | What ships |
| --- | --- |
| A PR number or URL | `gh pr view <n>` and `gh pr diff <n>`. To run its checks, use a temporary worktree: `git fetch origin pull/<n>/head` then `git worktree add --detach "$TMPDIR/ship-check-<n>" FETCH_HEAD` |
| A branch | `git diff <default branch>...<branch>`, run in a temporary worktree unless it is checked out here |
| Nothing | This branch: `git diff <default branch>...HEAD` |

The default branch: `git symbolic-ref --short refs/remotes/origin/HEAD`.
Work not committed does not ship. Say so in one line if `git status --short`
shows any, and check the committed state only.

## 2. Find the repo's own checks

Look, in this order: the CI config (`.github/workflows/`, `.gitlab-ci.yml`,
`.circleci/`, `Jenkinsfile`, `azure-pipelines.yml`), `CLAUDE.md`, `AGENTS.md`,
CONTRIBUTING, `package.json` scripts, `Makefile`, `justfile`, `pyproject.toml`,
`tox.ini`, `noxfile.py`. Take the commands CI runs on a pull request: test,
lint, format check, type check, build.

Skip any step that deploys, publishes, needs a secret or costs money. List it
under "Not verified".

## 3. Run them

Run each command once, with a time limit. Show only failures and the summary
line. Then:

- `majles bar`, if the command exists (`majles bar --help` exits 0);
- `gh pr checks <n>`, for what CI itself says, when there is a pull request.

## 4. One reviewer pass

Start this plugin's `reviewer` agent (`majles:reviewer`) once. Use the intent
axis when the PR description or an issue states the intent, since the checks
above already cover much of the standards; otherwise the standards axis. Brief
it as the review skill does: the axis, the repo path, the exact diff command,
and the intent quoted. If you cannot start agents here, do the pass yourself
and say so.

## 5. Name the rollback

How to undo it after the merge, usually `git revert <merge commit>`. Then search
the diff for one-way doors, which a revert does not undo:

- a migration that drops, renames or rewrites data;
- code that deletes data or sends something out (emails, webhooks, messages);
- a public API, CLI flag, file format or event others read, changed or removed;
- a version bump, a release or a published package.

For each one found: what a revert leaves behind, and what would undo it.

## 6. Decide

- **Go:** every check you ran passed, no blocking finding, and the rollback is known.
- **No-go:** a check failed, a blocking finding stands, or a one-way door has no plan.

Something you could not run is never a pass. It goes under "Not verified".

## 7. Reply

```
<GO | NO-GO>: <one line: why>

Verified by running
- `<command>`: <passed, 212 tests | failed: the first failing line>
Not verified
- <what>: <why: needs a secret, deploys, no command for it>
Findings
1. [blocking] path:line: <what breaks>. Proof: <one line>
Rollback: <how>. One-way doors: <each, or "none found">

--- PR description (draft) ---
## What and why
<two or three sentences, and the issue it closes>
## Evidence
- Before: `<command>` gave <result>. After: <result>.
- Screenshots: <before and after, for a change a user sees; or "none taken">
## Risk
<what could break, and for whom>
## Rollback
<how, and the one-way doors>
```

End with one line: "Say 'open the PR' or 'update the PR' and I will." Then use
`gh pr create --draft --body-file <file>` or `gh pr edit <n> --body-file <file>`,
with the file in `$TMPDIR`. If the user asks you to merge, say the merge is theirs.

Remove every temporary worktree you made: `git worktree remove <path>`.
