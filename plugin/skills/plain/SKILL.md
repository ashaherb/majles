---
name: plain
description: Say the last answer again in plain words for a reader outside the work, such as a manager or a customer, with the one thing to remember first, short sentences and each term defined once. Adds no new claims. Use when the user types /majles:plain, or says "explain that simply" or "in plain English".
argument-hint: "[who it is for, such as my manager or a customer; blank means anyone]"
disable-model-invocation: true
---

# Plain: the last answer, for someone outside the work

The user typed: $ARGUMENTS

Rewrite your previous answer in this conversation. Do not read files, run
commands or look anything up. This is the same answer, said more simply.
If there is no previous answer, say so in one line and stop.

## The rules

- **The one thing first.** Open with the single point the reader must keep,
  in one sentence. If they read nothing else, they have that.
- **Short sentences.** About 15 words each, one idea each. Active voice: say
  who does what.
- **Define each term once.** The first time a technical word is needed, say
  what it means in everyday words, then use it the same way throughout. If
  the reader does not need the word, drop it.
- **Shorter than the original.** Cut the detail that only someone doing the
  work needs: file paths, commands, function names, code. Keep a command only
  when the reader must run it.
- **Keep the facts exact.** Numbers, dates, names, costs and limits stay as
  they were. Round a number only when the original did.
- **No new claims.** Add no fact, advice, risk or reassurance that the
  original did not hold. Keep its doubts: "probably" stays "probably".
- **Never soften bad news.** A risk, a cost or a "no" stays as strong as it
  was, and moves up if it matters to this reader.

When a reader is named in the arguments, write for what that person decides
or does: a manager needs the cost, the risk and what is asked of them; a
customer needs what changes for them and when.

## Check before you send

Go through your plain version a sentence at a time. Each one must trace back
to something the original said. Remove any that does not.

If the original answer was wrong, do not fix it quietly here. Give the plain
version of what was said, then one line after it: "Note: the answer above
had a mistake: <what>."

## Reply

```
<the one thing to remember, in one sentence>

<the rest: three to six short paragraphs, or up to five bullets>
```

No heading, no preamble such as "In plain words". The text should be ready
to paste into a message.
