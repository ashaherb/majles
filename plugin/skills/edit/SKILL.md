---
name: edit
description: Edit a draft, document, commit or pull request description, message or post so it reads as written by a careful person, by cutting the habits of machine-written text (filler, stock words, empty contrasts, lists of three, needless headings and bullets, hedges, em dashes) while keeping every fact. Shows what it cut. Use when the user says "unslop this", "deslop", "de-AI this", "this sounds like AI", "make it sound human", "tighten this writing" or "edit this draft". Not for explaining an earlier answer to someone outside the work; that is plain.
argument-hint: "[a file path, or blank for the text just pasted or your last reply]"
---

# Edit: writing that reads as a person wrote it

The user typed: $ARGUMENTS

## 1. Find the text

- A file path: edit that file in place. The user named it, so that is the
  request. Touch no other file.
- Text pasted in the message: edit that, and reply with the edited text.
- Nothing given: edit your own last reply, and reply with the edited text.

If the repo has its own style guide (`CONTRIBUTING.md`, a docs style page, a
`writing` rule), read it first. Where it disagrees with this skill, it wins.

## 2. What must not change

Every fact, number, name, date, link, quote, code span and command stays as
it is. Add no claim, example or detail the text did not have. Keep the
author's language and register: Arabic stays Arabic in its own register, with
technical terms as the author wrote them. Keep the length class: a short
message stays short. If the meaning is unclear, keep it unclear and say so.

## 3. The passes, in this order

1. **Cut.** Throat-clearing openers ("In today's...", "It's worth noting
   that", "Let's dive in"), restating the question, praise of the question,
   summaries that repeat the paragraph above, closing offers ("I hope this
   helps", "Let me know if..."), and sentences that say nothing.
2. **Replace stock words** with the plain, specific word: delve, leverage,
   robust, seamless, crucial, pivotal, landscape, realm, tapestry, testament,
   unlock, elevate, empower, foster, navigate, journey, game-changer,
   cutting-edge, "plays a key role". If no specific word exists, the sentence
   was empty: cut it.
3. **Undo the patterns.**
   - "It's not X, it's Y" and "not just X but Y" contrasts the reader never
     believed: state Y.
   - Lists of three where the third item is padding: keep what is real.
   - Every paragraph closing on a one-line moral: drop the moral.
   - Rhetorical questions answered at once ("The result? ..."): say it.
   - Colon reveals ("Here's the thing:"): say the thing.
4. **Fix the shape.** Reasoning written as bullets goes back to sentences.
   A real list (steps, items, options) stays a list. Remove a heading over a
   short section, bold scattered for emphasis, and emoji used as markers.
5. **Fix the hedges and intensifiers.** "Might potentially", "arguably",
   "it could be said": keep one hedge where the doubt is real, cut the rest.
   Cut "very", "truly", "incredibly", "extremely" unless removing one changes
   the meaning.
6. **Punctuation.** No em dashes: use a comma, a period, a colon or
   parentheses. No exclamation marks in technical writing. Prefer two
   sentences to one sentence joined by a semicolon.
7. **Read it aloud, in your head.** Vary sentence length. Each sentence says
   one thing. If a sentence still sounds generated, rewrite it from what it
   means, not from its words.

## 4. Check before you reply

- Compare the numbers, names, links and code spans in the old and new text:
  the same set, none lost, none added.
- The meaning of every sentence that stayed is the same.
- For a file: show the diff summary (`git diff --stat` or the line counts).

## 5. Reply

The edited text (or "Edited `<path>`"), then at most five lines:

- **Cut:** what kinds of thing went, with counts where easy (for example
  "4 stock words, 2 closing summaries, 6 em dashes").
- **Kept on purpose:** any pattern left because it was right (a quoted
  phrase, a list that really is three things).
- **Unclear:** any sentence whose meaning you could not tell, quoted.

## Excuses, and the answer

| Excuse | Answer |
| --- | --- |
| "It reads fine to me." | Run the passes anyway. Generated habits are invisible to whoever wrote them. |
| "A heading and bullets make it scannable." | Only for real lists and long documents. Reasoning needs sentences. |
| "Removing the hedge overstates it." | Keep one hedge where the doubt is real. Three hedges are not more honest than one. |
| "I'll add an example to make it clearer." | Add nothing. Say the example is missing in **Unclear** instead. |
| "The em dash is the natural punctuation here." | A comma, a colon, a period or parentheses always works. |
