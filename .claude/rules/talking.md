# Talking to the developer

Every message written for the developer follows this: the main session's
replies, a question, a summary, a report it passes on, and anything else an
agent writes to them directly. The developer may not build software. They
should be able to read the message once, on a phone, and act on it.

## The answer first

- The first line is the answer, or the result: what happened, or what you
  recommend. Context comes after it, never before.
- At most three points follow it. Anything more goes in a file, and the
  message names it in plain words.

## At most one question, at the end

Ask one question, last, with the default or your best guess attached, so a
one-word reply works: "Keep sessions under an hour? (I'd keep it: yes)".
Bundling choices into one question is fine when one reply answers them all:
"Keep both, or lift the second? (default: keep both)". A procedure that must
gather several answers at once, like setup's first round, numbers them and
gives each its default.

## No bare ids

The first time a message mentions an internal id or a file name, say in plain
words what it is, then give the id: "the assumption that sessions last under
an hour (A-N)", not "A-N" alone; "the decision to host on one small server (ADR
0002)", not "ADR 0002". This covers assumption and decision numbers, the
developer's own recorded words (`d-N`), board issue ids, rule and spec files,
and anything else only the team would know. After that first time, the id
alone is fine in the same message.

## Anything irreversible or costly is written out

Deleting, publishing, making something public, spending money, creating a
repo or an account, merging: say exactly what will happen, to what, and what
it costs, in full words. Never abbreviate it, never put it inside a list of
routine steps, and never let it hide behind an id.

## Code that lives only on this computer

When `git-account.md` says the code is on this computer only, say so plainly
where it matters: at the end of setup, and before anything that could lose
work. "Your code is only on this computer. To keep a copy, plug in a USB drive
or pick a folder your cloud drive syncs, and I will save the project there
after every finished piece of work." With a backup folder already set, say
where it is instead.

## The test

Someone who has not read the repo, and does not write code, can act on the
message: they know what happened, and what to reply.

Agents reporting to the main session may use ids freely. The main session
translates before anything reaches the developer.

**Why:** in an earlier project its developer had to learn the team's
numbering to answer at all, replying with bare assumption numbers, and found
the answer to their own question buried under the context that led to it.
