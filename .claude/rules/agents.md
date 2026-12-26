# Running the agents

## Phase 0 is the foundation only

The architect decides only what is expensive to reverse *and* needed by
slice 1. First the deployment model: where it runs, how it ships and updates,
its monthly cost, its backups. Then the stack and core data model, which
follow. It names the riskiest unknown and how slice 1 retires it early, and
the one behaviour that must never break, in the user's words. It drafts the
phase plan in `CLAUDE.md` for the developer to approve.
Phase 0's gate is the critic, then the developer's yes on each ADR, after
reading its rejected options in plain words (`talking.md`). Only that yes
moves an ADR from proposed to accepted. No feature code until all are.
Phase 0 ends with **v0** (`CLAUDE.md`): the thinnest version that runs, one
real screen and the must-not-break test.

## Phase 0's depth follows the pace

`**Pace.**` in `CLAUDE.md` is a week or a month. With none, it is a week,
labelled as a default.

- **A week:** Shallow research only, at most one request unless the riskiest
  unknown needs more; the deployment-model ADR and at most one more; a light
  slice 1 that ships something real within the week: one spec, the designer
  once and only for a screen, the must-not-break test with its planted bug,
  the critic once at the gate (fix checks only if blocking), the developer's
  try. The rest moves to slice 2, named.
- **A month:** the full Phase 0 brief, and slice 1 runs in full.

**Why:** in an earlier project a full Phase 0 was most of the cost.

## Every later phase is one slice

A slice is something a user could try. Slice 1 is the core loop
for the person in "Who this is for", end to end, on the real services, and good
enough to come back to. It opens with its best part (`best-part.md`).
Infrastructure (admin, observability, billing) comes with the slice that
needs it. Within a slice, in order:

1. the architect, for only the decisions this slice needs;
2. product, and the designer if there is a UI, in parallel, for this slice's
   flows only; each screen designed whole, every state, phone and desktop,
   before it is built (`quality-bar.md`);
3. the builder, with the tester writing the acceptance tests and the exit test
   alongside, and the editor (content module) writing content;
4. the gate.

Alongside, each when triggered: ops from v0;
security at the gate of a slice that touched auth, sessions, personal data,
payments, secrets, external input or file handling; the ai agent whenever a
prompt, model or guardrail changes (ai module); legal before a slice collects
personal data, takes payment or serves a new country (legal module).

Each slice iterates on v0, keeps it running (`done.md`), and names what a
user can then do, its exit test and its needs.

**Why:** in an earlier project operator pages and tracing came before one
good screen.

## Every decision names when it is needed

Each ADR carries `Needed by: slice N`. One the current slice does not need
waits under its slice, its research in `docs/research/backlog.md`.

## The gate

A slice is done when the three levels of `.claude/rules/done.md` hold, its exit
test passes, the critic has reviewed it, any security review it triggered has
no open blocking finding, and then the developer has tried it; never first, but for
the best part (`best-part.md`).
In slice 1, the tester has shown the must-not-break test failing on a
planted bug, then passing without it, and the critic has checked both runs.
The critic also reviews a decision expensive to reverse, before it is
made. An enthusiastic review fails.

## A review loop has an exit

- Once blocking findings are fixed, the critic's **fix check** reads only
  those fixes and appends to the same review under `## Resolved`.
- A new numbered review comes only at a phase gate, before a decision
  expensive to reverse, or when a fix broke a non-negotiable.
- At most two fix checks per review. If blocking findings remain, the main
  session brings them to the developer.
- What a fix check sees that the fix did not cause goes under
  `## Non-blocking`, unless it breaks a non-negotiable.

**Why:** in an earlier project nine reviews in a row reviewed fixes.

## Only the main session spends money or reads secrets

Only the main session reads `.env` files or other secrets, or runs a
command that costs money (a paid API call, a deploy). An agent that
needs one says so. Deny rules in `.claude/settings.json` stop
the Read tool, not a shell command; this rule is the guard.

**Why:** in an earlier project an agent loaded `.env` and ran a paid test.

## Models

Agents that judge, decide or write the product run on Opus; the researcher,
legal, tester, first-user, ops on Sonnet; all at high effort. To change one,
`majles detach` its file. The `fallbackModel` (Opus) covers a model that is
overloaded or unavailable, **not rate limits**.
Agents load at session start; restart after editing one. One never picked
for its plain job needs a better `description`, not "use proactively".
