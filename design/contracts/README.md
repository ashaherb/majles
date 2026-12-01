# Design contracts

Owner: **designer**. One file per screen, `design/contracts/<screen>.md`,
written after the developer picks a direction and before the screen is built
(`.claude/agents/designer.md`). The builder builds from it; the critic reviews
the screen against it. Edit it in place when the design changes.

Copy this shape. Keep it under 400 words after the block.

```markdown
# <Screen>

Spec: docs/specs/<flow>.md
Direction: <the one the developer picked, and when>. Rejected: <the others, one line each>.

> **TLDR.** What the screen is for, and the direction in one sentence.
> **Your call:** each choice still open, or "nothing".
> **Next:** who builds it.

## Purpose
Persuade, operate, read or experience, and the one task the user comes for.

## Composition
What leads, what follows, and what is left out on purpose.

## Type and colour roles
Which token does which job. Name roles, not values.

## Phone and desktop
What changes between 360px wide and a desktop.

## Languages and direction
What changes in each language and right to left: longer lines, what mirrors,
what never does.

## States
Each state a user can reach, how they reach it, and its copy in each language.

## Finished when
The checks on the rendered screen that say it is done.
```
