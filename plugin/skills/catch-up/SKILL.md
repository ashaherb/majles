---
name: catch-up
description: Answer "what changed since X, and what waits on me" from git history, the branch's diff, open pull requests and the newest handoff note, with the items waiting on the user listed first. Use when the user types /majles:catch-up.
argument-hint: "[since: a date, commit, tag or branch; blank means the last handoff]"
disable-model-invocation: true
---

# Catch-up: what changed, and what waits on you

The user typed: $ARGUMENTS

Read only. Never commit, push, check out, stash, or comment on anything here.

## 1. Find the notes folder and the newest handoff

```bash
root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
if dir=$(majles work path 2>/dev/null) && [ -n "$dir" ]; then :
elif [ -f "$root/.majles.json" ]; then dir="$root/.majles/notes"
else dir="${TMPDIR:-/tmp}/majles-notes/$(basename "$root")"; fi
ls "$dir"/handoff-*.md 2>/dev/null | tail -1
```

## 2. Settle "since"

Use the first that applies, and name it in your first line:

1. The argument: a date or "3 days" goes to `--since`; a commit, tag or
   branch becomes `<ref>..HEAD`.
2. The newest handoff note: its date and the commit it names.
3. Where this branch left the default branch: `git merge-base HEAD origin/HEAD`.
4. The last 7 days.

## 3. Gather

- `git log --oneline --since=<X>` (or `<ref>..HEAD`) on this branch, and on
  the default branch, with authors. Do not fetch; say the remote state is as
  of the last fetch.
- `git diff --stat <base>...HEAD` for this branch's own changes.
- `git status --short`, `git stash list`, and commits not pushed:
  `git log --oneline @{upstream}..HEAD`.
- With `gh` installed and signed in:
  - `gh pr status` for this branch and the user's own pull requests;
  - `gh pr list --search "review-requested:@me" --state open`;
  - `gh pr checks` on this branch's pull request.

  Without `gh`, say so in one line and go on.
- From the handoff note: its Next and its Open decisions.

## 4. Decide what waits on the user

Something waits on them when it cannot move until they act:

- a pull request that asks for their review;
- their own pull request with changes requested, failing checks, unanswered
  comments, or a merge conflict;
- an open decision in the handoff that is still open;
- a Next item from the handoff that no commit since has done (say "looks
  done" or "looks open", with the commit, because this is an inference);
- work not committed, not pushed, or stashed.

## 5. Reply

Under about 250 words, in this order:

```
Since <X> (<how you chose it>): <one line: the gist>

Waits on you
1. <item>: <link or command to act on it>

Changed
- On this branch: <commits, in a few words each>
- By others, on <default branch>: <the ones that touch this branch's files first>

Next, from the handoff: <its first step, or "no handoff found">
```

When nothing waits, the section says "Nothing waits on you." Never paste a
diff. Mark every guess as a guess.
