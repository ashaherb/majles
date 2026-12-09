---
name: prototype
description: Answer one design question with throwaway code before deciding. States the question and the answer that would change the decision, builds the smallest thing that answers it on a prototype branch or in a temporary folder, runs it, and reports the answer with evidence and how to delete it. Use when the user says "prototype this", "spike", "quick experiment to see if", "try it before we decide" or "would this approach be fast enough". Not for a bug in code that exists; that is diagnose.
argument-hint: "[the design question, or the approach to try]"
---

# Prototype: throwaway code that answers one question

The user typed: $ARGUMENTS

A prototype exists to answer a question, not to become the feature. It is
never merged. When it has answered, it is deleted.

## 1. State the question

Write, before any code:

- **The question,** answerable with yes, no or a number. "Can the parser
  stream a 2 GB file in under 1 GB of memory?", not "explore streaming".
- **The decision it feeds,** and which answer changes it: "If no, we keep the
  batch job."

Several questions: pick the one that decides the most, and list the rest.
If the docs, the code or one command already answer it, answer that way,
say so, and stop. No prototype is needed.

## 2. Make a place outside the user's work

In a git repo, a worktree on a new branch, so the user's files are never
touched:

```bash
slug=<short-slug>
git worktree add -b "prototype/$slug" "${TMPDIR:-/tmp}/prototype-$slug" HEAD
```

Outside git: `mktemp -d "${TMPDIR:-/tmp}/prototype-$slug.XXXX"`.

If the code needs installed dependencies, install them in that folder only.
Ask first when an install needs an account, a paid service or a new
dependency in the project.

## 3. Build the smallest thing

- Only what the question needs. Hardcode inputs, skip error handling, tests
  and polish, unless the question is about them.
- Fake what does not affect the answer. Never fake what does: a question
  about speed needs real data sizes; a question about an API needs the real
  API, read-only.
- Start each new file with one comment: `PROTOTYPE: throwaway. Answers: <question>`.
- Commit on the prototype branch, so the answer has a commit to point at.

Stop when it can answer. If it grows past an hour of work, or past about
200 lines, stop and tell the user: the question is too big, or it is two.

## 4. Run it

Run it, and keep the exact command and its output. For a number, run it at
least three times and give the range. Show what you measured, not what you
expected.

## 5. Report

```
Question: <the question>
Answer: <yes | no | the number>. Evidence: `<command>` gave <output>.
What it does not show: <each shortcut that could change the answer>
So: <what the answer means for the decision>
Where: branch prototype/<slug> at <short sha>, in <folder>
Delete it: git worktree remove <folder> && git branch -D prototype/<slug>
```

## The rules it never breaks

- **Never merged,** cherry-picked or copied into a real branch. If the answer
  is "build it", the real work starts fresh from the default branch, with
  tests, using the prototype only as a reference.
- **Never pushed** unless the user asks. In a work repo (`majles work path`
  succeeds) a pushed branch is visible to the whole team.
- **No secrets** in the code. Read a credential from an environment variable
  the user already set, and never print it.
