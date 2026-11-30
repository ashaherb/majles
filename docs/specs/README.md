# Specs

Owner: **product**. Nobody else writes here.

One file per user flow, named as the user would say it (`sign-up.md`), written
per slice for that slice's flows only. Specs are living: what the user gets is
decided here and edited in place as the product is tried
(`.claude/rules/decisions.md`). They describe behaviour, never implementation:
a spec that names a framework or a table has crossed into the architect's.

## Shape

```markdown
# <The flow, as the user says it>

Research: docs/research/<task>/ | none

> **TLDR.** What the user can do, and what makes it good.
> **Your call:** each choice the developer must make, yes/no or pick one; or "nothing".
> **Next:** who builds it, or what waits.
```

Then, in at most **600 words** after the block (`.claude/rules/writing.md`):

1. **The job**, in the user's words.
2. **The experience**: what they should feel and notice, and what the product
   does on its own initiative.
3. **Happy path**, step by step.
4. **Empty, error and loading states**, with exact copy in every supported
   language, and what the user can still do after an error.
5. **Acceptance criteria** the tester can test against.
6. Where the flow touches it, how "The one number" in `CLAUDE.md` is measured:
   the event, when it fires, what counts. Ops wires it.

A spec missing the empty, error or loading state is unfinished. A claim about
how users behave that no research supports is labelled an assumption.
