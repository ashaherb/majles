# Architecture decision records

Owner: **architect**. Nobody else writes here.

Why the system is built the way it is: architecture only, meaning a decision
that is expensive to reverse *and* that later work builds on
(`.claude/rules/decisions.md`): the stack, the data store, the content model,
hosting, auth, the i18n architecture. Expect a handful per slice; `majles lint`
flags more than five. What the user sees or can do is a spec in `docs/specs/`.
A fix found by review is never an ADR; it goes in the commit message, unless it
changes which option an ADR chose, and then a new ADR supersedes it.

## Rules

- Named `NNNN-short-slug.md`, numbered from 0001.
- **Append only.** A changed decision is a new ADR with `Supersedes: NNNN`;
  the old one's status becomes `superseded by NNNN`, its only edit. When the
  developer lifts a limit inside an ADR, add a `## Lifted` section at its end
  that names the limit and their words (`d-N`).
- An ADR starts `proposed`. A Phase 0 ADR becomes `accepted` only with the
  developer's yes, recorded in `docs/direction.md` (`.claude/rules/agents.md`).
- Commit it with the code it explains, or alone if the decision comes first.
- Keep to the Markdown subset `tools/render_decisions.py` documents.
- **350 words** after the TLDR block (`.claude/rules/writing.md`). Over that,
  cut, or split into two decisions.

## Template

```markdown
# NNNN. The decision, stated as a claim

Status: proposed | accepted | superseded by NNNN
Date: YYYY-MM-DD
Needed by: slice N

> **TLDR.** What we chose and why, in one or two sentences.
> **Your call:** accept this, yes or no; or "nothing".
> **Next:** what happens next, and who does it.

## Context

What was actually hard, in a few sentences.
Research: docs/research/<task>/

## Options considered

| Option | For | Against |
|---|---|---|
| **A.** Chosen. | ... | ... |
| **B.** | ... | why it lost |

Build or adopt, for infrastructure: the maintained tool we adopt, or why we
build. What the user loses, only when the decision limits what the product may
say, show or do, with the developer's yes (`docs/direction.md` entry).

## Decision

What we settled on, and how confident we are.

## Consequences

What this now forces, forbids or deletes.

## What would make us revisit this

The observation that should reopen it.
```

`majles lint` checks the `Status:`, `Research:` and `Needed by:` lines, the
TLDR block and the word budget. An ADR without `Research:` is a blocking
finding for the critic. `Needed by:` names the first slice in `CLAUDE.md`'s
phase plan that needs the decision (Phase 0's say `slice 1`).
