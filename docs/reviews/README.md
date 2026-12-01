# Reviews

Owner: **critic**. Nobody else writes here.

The critic runs at the end of every phase and before any decision that would be
expensive to reverse; between those, only fix checks. Its findings live here so
they are not re-argued next session.

`NNNN-what-was-reviewed.md`, numbered in the order the reviews happened. The one
exception: `second-opinion-<date>.md`, another vendor's model's reply to the critic's
brief, which `majles second-opinion` saves only when the developer asks for it.

## Shape

At most **400 words** after the block (`.claude/rules/writing.md`).

```markdown
# NNNN. Review of <what>

Date: YYYY-MM-DD
Reviewed: <the files or decisions, by path>

> **TLDR.** Ready or not, and the most serious problem.
> **Your call:** each decision the developer must make, yes/no or pick one; or "nothing".
> **Next:** who fixes what, or "ready for the developer's try".

## Blocking

Numbered. What is wrong, why it matters, what to do instead.

## Non-blocking

Same shape, labelled as opinions.

## What I checked and found sound

One line each, so the next reviewer does not repeat it.
```

Keep "this is wrong" apart from "I would have done it differently". A review
that finds nothing serious says so; padding it is a failed review.

## Resolution, and the fix check

When blocking findings are addressed, the critic runs a **fix check**: it reads
only those fixes and appends `## Resolved` to the same review, naming the commit
for each. The finding stays. A fix check is not a new numbered review.

- **At most two fix checks per review.** Then the main session brings what
  remains to the developer.
- **What the fix did not cause is non-blocking,** unless it breaks a
  non-negotiable.
- **A new numbered review** comes only at a phase gate, before a decision that
  is expensive to reverse, or when a fix broke a non-negotiable.

Without this exit, a review of the last review's fixes always finds something.
