---
name: handoff
description: Write a dated handoff note so a fresh session can pick up this work, with the goal, what is done and its evidence, what is next, open decisions, and the files and commands that matter. In a work repo the note is saved outside the repo. Use when the user types /majles:handoff.
argument-hint: "[what the next session should focus on]"
disable-model-invocation: true
---

# Handoff: a note for the next session

The user typed: $ARGUMENTS

A fresh session knows nothing of this one. Write the note it needs to start
the next step without asking, and nothing more.

## 1. Find the notes folder

```bash
root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
if dir=$(majles work path 2>/dev/null) && [ -n "$dir" ]; then :   # a work repo: outside it
elif [ -f "$root/.majles.json" ] && git -C "$root" check-ignore -q .majles/notes; then
  dir="$root/.majles/notes"                                       # a Majles project, ignored by git
else dir="${TMPDIR:-/tmp}/majles-notes/$(basename "$root")"; fi
mkdir -p "$dir" && echo "$dir"
```

Never write the note into the repo itself unless the user asks for that.

## 2. Gather

- The goal of this session, from the conversation, and the focus the user
  typed, if any.
- `git branch --show-current`, `git rev-parse --short HEAD`, `git status --short`.
- The commits on this branch: `git log --oneline <default branch>..HEAD`.
- Commits not pushed: `git log --oneline @{upstream}..HEAD` (skip if there is
  no upstream).
- An open pull request, if `gh` is installed and signed in:
  `gh pr view --json number,url,state,statusCheckRollup`.
- The checks you ran in this session and what they showed.

## 3. Write the note

File name: `handoff-<YYYY-MM-DD-HHMM>-<short-slug>.md`, so the newest sorts last.

```markdown
# Handoff: <topic> (<YYYY-MM-DD HH:MM>)

Repo <name>, branch <branch> at <short sha>. <Working tree clean | N files not committed>.

## Goal
<one or two sentences>

## Done
- <item>. Evidence: <commit sha | `command` and its result | PR link>

## Next
1. <the very next step, concrete enough to start without asking>

## Open decisions
- <question>. Leaning: <option>, because <reason>.

## Files and commands
- `path/to/file:line`: why it matters
- `command`: what it shows

## Watch out
- <a trap the next session would fall into>
```

The rules for the note:

- **Point, do not copy.** Paths with line numbers, commit shas, links. No
  pasted code or logs. One quoted error line is fine when it is the thing to
  fix.
- **Evidence or "not verified".** An item with no evidence goes under Next,
  or carries "(not verified)".
- **Strip secrets.** No tokens, keys, passwords, cookies, connection strings,
  `.env` contents, or customer data. Write `<redacted>` instead. Before you
  save, search the note for `key`, `token`, `secret`, `password`, `bearer`
  and long random strings, and fix what you find.
- **Short.** Under about 400 words. Leave out empty sections.
- **Work not committed stays as it is.** Do not commit, stash or push for the
  user. Say in the note, and in your reply, that it lives only in this
  working tree.

## 4. Reply

Two lines: the note's full path, and the line to open the next session with:
"Read <path> and continue from Next." Add a third line only when work is not
committed or not pushed.
