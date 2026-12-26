# Art direction

Owner: **art director** (`.claude/agents/art-director.md`), except `bar.md`,
which only the **main session** writes. The rule is
`.claude/rules/quality-bar.md`.

```
art-direction/
  bar.md        what the developer praised and rejected, in their words
  examples/     the pictures bar.md points at
  guide.md      how to reach the bar, in steps the designer can follow
  reviews/      YYYY-MM-DD-<screen>-<stage>.md, one per review; -2 for a second look
```

An example's picture is a screenshot the developer gave, or one of our own
screens they praised. Another product's picture is for looking at while
judging: nothing in the product uses it, and its look is never copied.

## The guide

At most 600 words after the TLDR block (`.claude/rules/writing.md`):

- **Pillars:** three to five words the whole look serves, each with the example
  in `bar.md` it comes from.
- **What each thing looks like:** type, colour by role, shape, density,
  pictures and characters where there are any, and what each must never be.
- **How it moves and sounds:** what answers a tap, a wait, a success, an error.
- **What draws the eye first,** at rest and at its busiest.
- **Changes:** dated lines, newest first.

## A review

At most 400 words after the block:

```markdown
# <Screen>, <design or built>

Verdict: Approved | Sent back
Stage: design | built
Reviewed: <the commit, and how it was opened>
Beside: <the example in bar.md, or "proposed, <which>">
Doubt: none | <the one fault the developer may not mind, for them to answer>

> **TLDR.** The verdict, and what decides it.
> **Your call:** nothing, the doubt, or the one question after two send-backs.
> **Next:** who does what.

## The first five seconds
What a user notices in the whole screen, good and bad.

## Beside the bar
The closest thing praised and the closest rejected, and which it is nearer to.

## What the developer would say
One sentence, the way they talk in the bar.

## To be approved
The fault that spoils it, and at most three exact steps, each with who does it.
Left out when approved.

## Later
What would make it better and would not change their answer, as cards.
```

`majles try-check` reads `Verdict:` and `Stage:`: only `Approved` at `built`,
beside an example the developer gave, lets a build be called ready to try.
It prints each `Doubt:`, to ask the developer with the try.
