---
name: why
description: Explain why a piece of code is the way it is, from git history, commit messages, linked pull requests and issues, and nearby comments and tests, with every guess marked as an inference. Use when the user asks "why is this like this", "who decided this", "what's the history of this file", "why was this added" or "is this safe to remove". Not for finding why something fails; that is diagnose.
argument-hint: "<file, file:line, line range, or function name>"
---

# Why: the reasons behind the code, from the record

The user typed: $ARGUMENTS

Read only. Quote the record where it gives a reason. Mark everything else
as an inference. When the history does not say, say so.

## 1. Find the code

Turn the argument into a file and a line range. A function name: search for
its definition. Several matches: list them and ask which. No argument: the
code under discussion in this conversation, or ask.

## 2. Dig

- The history of those lines:
  `git log -L <start>,<end>:<file> --oneline -s`, or `git log -L :<function>:<file> --oneline -s`.
  Show the list first; open only the commits that changed the lines' meaning.
- Who changed each line last, past whitespace and moved code:
  `git blame -w -M -C -C -L <start>,<end> <file>`. Add
  `--ignore-revs-file .git-blame-ignore-revs` when the repo has that file.
- Each commit that matters: `git show --stat <sha>`, and its full message.
- Its pull request, with `gh` installed and signed in:
  `gh pr list --state merged --search <sha>`, then `gh pr view <n> --comments`.
  Issues it names (`#123`, `Fixes #123`): `gh issue view <n>`.
- Comments next to the code, and docs or decision records in the repo that
  name the file or function.
- Tests that pin the behaviour. A test asserting the odd behaviour is strong
  evidence it is deliberate.

A reformat or a squash merge hides the real change. Step past it: run
`git log -L` again from that commit's parent, or `git log --follow` for a
renamed file.

**Stop** when a record states the reason, or when you reach the commit that
introduced the lines and have read its pull request and issue. Do not dig
past that.

## 3. Answer

```
<one or two sentences: the answer, or "The history doesn't say why.">

Evidence
- <sha> (<date>, <author>): "<quoted commit subject or line>"
- PR #<n>: "<quoted line>"
- `<test path:line>` pins this behaviour

Inference
- <what you conclude that no record states>, because <evidence>

Not found: <what you looked for and did not find, such as no PR for the commit>
```

- Quote, never paraphrase, a reason the record gives.
- Every claim no record states goes under Inference.
- When the only commit is "initial import" or "wip", say "The history doesn't
  say why", then give what is known: when, by whom, and what else changed in
  that commit.
- Name authors as the record does, and judge no one.
- Asked "is this safe to remove?": list what depends on it (callers, tests,
  config), and what you would check first. The decision stays the user's.
