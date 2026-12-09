---
name: interview
description: Sharpen a plan or a vague request before work starts, by asking the user rounds of questions, each with a recommended answer, and looking up everything the repo can answer instead of asking it. Use when the user says "interview me", "grill this plan", "before we start, ask me", "ask me questions first" or "help me pin this down". Not for finding faults in finished work; that is review.
argument-hint: "[the plan, request or file to sharpen]"
---

# Interview: settle the open questions before work starts

The user typed: $ARGUMENTS

When this ends, nothing still open should change what gets built. Ask only
what the user alone can answer. Look up the rest. Do not start the work
during the interview.

## 1. Read what there is

- The plan or request: the arguments, a file they name, or the conversation
  so far. With nothing to go on, ask in one line what they want to plan, and
  stop.
- The repo, as far as the plan touches it: `CLAUDE.md` or `AGENTS.md`, the
  README, the files and tests the plan would change, recent commits there.

## 2. Map the open questions

List, for yourself, every point where the work could go two ways. Sort each:

| Kind | What you do |
| --- | --- |
| A fact the repo, git, docs or a command can answer ("which test runner?", "is there already a helper for this?") | Look it up. Never ask it. |
| A choice with a default nobody would argue with | Decide it. List it in the summary as a default they can overrule. |
| A choice only the user can make: scope, priority, a tradeoff, who it is for, what done looks like, a limit | Ask it. |

Drop every question whose answer would not change the work. The test: if
they answered the other way, would you build something different? If not,
drop it.

Order what is left so questions that decide other questions come first. When
a later question depends on an earlier answer, keep it for the next round.

## 3. Ask one round

Put every question of the round in one message, numbered. For each:

- the question, in one plain line;
- a recommended answer, worded so "yes" accepts it;
- a short reason, only when the recommendation is not obvious.

For example: "2. Keep the old endpoint working for one more release?
Recommended: yes, with a deprecation warning, because two clients still
call it."

About seven questions at most per round. More means the plan should be
split, or you are asking things you could decide. End the message with:
"Reply yes to take every recommendation, or answer by number." Then stop and
wait.

## 4. Fold in the answers, and go again

- "Yes" accepts every recommendation. A number with an answer overrides that
  one. A number left out keeps its recommendation; say so in your next
  message.
- An answer that contradicts an earlier one: quote both and ask which holds.
- Look up any new fact an answer raised before you ask again.
- An answer that opens new questions starts the next round, from step 2.

Stop asking when any of these holds:

- no open question would change the work;
- the user says stop, enough, or "just start": take the recommendations for
  whatever is left, and mark them as defaults in the summary;
- three rounds are done: say what is still open, and ask whether to go on or
  take the defaults.

## 5. End with a summary

Under about 200 words:

- **Goal:** one sentence.
- **Settled:** each decision on one line. Mark with "(default)" the ones you
  decided, or the user accepted without changing.
- **Found in the repo:** the facts you looked up that shaped the plan, with
  file paths.
- **Out of scope:** what was ruled out.
- **Still open:** only what does not change the first step, or "nothing".

Then ask whether to start.

Keep the summary in the chat. Save it only when the user asks, in the notes
folder: `majles work path` when it succeeds; otherwise `.majles/notes/` in a
Majles project (a `.majles.json` at the repo root) when git ignores it;
otherwise `$TMPDIR/majles-notes/<repo name>/`. Never write it into a work
repo unless the user asks for that.
