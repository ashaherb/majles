<!-- SETUP: this whole block is deleted once the project is set up. -->
# Setup: delete this section when done

**If this directory is the Majles repository itself (it has `MAINTAINING.md`
at its root), you are maintaining the template. Fill nothing in, and follow
`MAINTAINING.md`.**

Otherwise, this project was just created from the Majles template and is not set
up yet. Before any other work, follow `SETUP.md` in this project. In short:

1. Get the project description from the developer.
2. Interview them in two rounds. Round 1: what you understood, and at most
   four questions, always the pace (a week or a month), whether they already
   know how it should be built, and where the code lives (GitHub, another host,
   or this computer only). Round 2: one summary, with the account setup
   (owner, remote, email, visibility) read from this machine, and their yes
   before writing any file or creating the repo. If they skip the questions,
   draft labelled defaults instead; the summary and its yes still come. Then
   fill every `{{PLACEHOLDER}}`.
3. Turn modules on or off with `majles`.
4. Create the repo, unless the project was adopted and has one.
5. Publish the decision log.
6. Delete this section, the template line in `README.md`, and `SETUP.md`.
<!-- WORKSPACE -->

This project is a workspace: the interview and the board follow "A workspace
instead of a product" in `SETUP.md`.
<!-- /WORKSPACE -->
<!-- /SETUP -->

# {{PROJECT_NAME}}

{{ONE_PARAGRAPH_DESCRIPTION}}

Working name: **{{PROJECT_NAME}}**. {{NAME_STATUS}}

## The thesis, in one line

{{THESIS}}

## Who this is for

{{WHO_IT_IS_FOR}}

Every decision gets checked against that person.

## Non-negotiables

{{NON_NEGOTIABLES}}

Each line is marked as the developer's words, with its entry in
`docs/direction.md`, or as drafted. A drafted line never becomes a gate without
the developer's yes (`.claude/rules/asking.md`).

<!-- PRODUCT -->
## The MVP

**The core loop.** {{CORE_LOOP}}

**It must do this:**
{{MVP_MUST_DO}}

**Out of scope for the MVP, but the design must not make impossible:**
{{OUT_OF_SCOPE_BUT_KEEP_POSSIBLE}}

**Constraints.** {{CONSTRAINTS}}

**Pace.** {{PACE}}

**The developer's design.** {{DEVELOPER_DESIGN}}

**Languages.** {{LANGUAGES}}

**The one number.** {{SUCCESS_METRIC}}

<!-- /PRODUCT -->
<!-- WORKSPACE -->
## The workstreams

This workspace runs ongoing work, not one product. Each workstream is a standing
epic on the board, with its recurring work as tasks. Only the ones under "Built
parts" are built as slices. For the agents: this section stands where a
product's "The MVP" does, and "Built parts" where its "Phases" do.

| Workstream | What it is | Cadence | Where its files live |
|---|---|---|---|
{{WORKSTREAMS}}

**Constraints.** {{CONSTRAINTS}}

**Pace.** {{PACE}} It applies to the built parts only.

**The developer's design.** {{DEVELOPER_DESIGN}}

**Languages.** {{LANGUAGES}}

**The one number.** {{SUCCESS_METRIC}}

## The decision log

Decisions about running this workspace (a workstream, its cadence, what goes in
a release, the brand) go in `plan/DECISIONS.md`: numbered, newest last, each
opening with the TLDR block (`.claude/rules/writing.md`), and committed with the
work they explain. An entry is superseded by a new one, never rewritten. This
log is a fifth place beside the four in `.claude/rules/decisions.md`, not an
orientation document, and the published decision log shows it. A built part's architecture still goes in `docs/adr/`,
and what its users get in `docs/specs/`.

<!-- /WORKSPACE -->
## Current phase

<!-- PRODUCT -->
**Phase 0, the foundation.** The team is configured: agents, a research
protocol and working rules. Nothing has been researched yet, there are no ADRs,
and there is no phase plan.

**Try it:** nothing runs yet; v0 is Phase 0's last step.

**Next:** the architect's foundation pass. Start it with "run the architect on
the Phase 0 brief in CLAUDE.md".

<!-- /PRODUCT -->
<!-- WORKSPACE -->
**Set up.** The team is configured, and each workstream is an epic on the
board. Nothing is built yet.

**Try it:** nothing runs yet; each built part's v0 is its first step.

**Next:** the work of the workstream that is due soonest. A built part starts
with "run the architect on Built parts in CLAUDE.md".

<!-- /WORKSPACE -->
This section is the project's status: the phase, what exists, **Try it:**
(where to open the current version, and what it should show), and one
**Next:** line, which points at the current slice once there are slices. Change
**Next:** in the same commit as the work that makes it wrong. **Next:** holds
only what is next; finished work is in git. This file goes with every call of
every agent, so it stays under 16 KB (`.claude/rules/tokens.md`).

<!-- PRODUCT -->
## Phases

Phase 0 is the foundation. Every phase after it is one slice of the product
that a user could try: slice 1 is the core loop for the person in "Who this is
for", end to end, on the real services, and good enough to come back to; each
later slice adds to it, and infrastructure comes in the slice that needs it
(`.claude/rules/agents.md`). Slices beyond the next two live in
`docs/phases.md`, read when needed. The flows the
slices are cut from: {{CORE_FLOWS}}.

The architect drafts this plan in Phase 0 and the developer approves it. One
`v0:` line, then one short block per slice:

```markdown
v0: the one screen of the core flow it shows, where the must-not-break
behaviour happens; the one command that starts it; and where it runs.

### Slice N. <name>

What a user can do at the end of it.

Exit test: one observable check.

Best part: (slice 1) the one screen, minute or answer a user would show a
friend, in their words; built first and liked before anything wider
(`.claude/rules/best-part.md`).

Riskiest unknown: (slice 1) what is most likely to sink the plan, and the two
or three questions this slice answers first to retire it.

Must not break: (slice 1) the one behaviour, in the user's words. The tester
shows its test failing on a planted bug, then passing.

Ships when: where the developer tries it at the end (an address, a store
build, or their own network for a local-only product). Slice 1: ops's deploy
runbook is followed, the tester's live check passes there, and the developer
has tried the try-it checklist or parked it (`.claude/rules/done.md`).

Needs: the decisions (with `Needed by: slice N`) and the research it depends on.

Left for later: (at a week) what this slice leaves to slice 2.
```

Not drafted yet.

## Phase 0 brief

The architect decides only what is expensive to reverse *and* needed by slice
1: the deployment model first, then the stack and the core data model, which
follow from it. Anything else becomes a decision under the slice that needs it.
How deep Phase 0 goes follows **Pace.** above: a week unless it says a month
(`.claude/rules/agents.md`).

**At either pace:**

- **The deployment model is the first ADR:** where the product runs, who runs
  it, how it ships and is updated, what it costs a month, and how it is backed
  up. Hosting is decided here, never inside the stack ADR.
- **The developer's design** above is the starting point when there is one,
  argued with in writing where it is wrong, never silently replaced or ignored;
  with none, the architect decides and explains it in plain words
  (`.claude/agents/architect.md`).
- **The hardest part to build,** {{HARDEST_TECHNICAL_QUESTION}}, is weighed as
  far as it constrains the stack. If it is the riskiest unknown, the research
  goes to it first.
- **The phase plan**, in `## Phases` above, for the developer to approve, with
  slice 1's `Riskiest unknown:`, `Must not break:` and `Ships when:`, which
  follows from the deployment model. Decisions not needed by
  slice 1 go under the slice that needs them.
- **v0, the last step:** once the ADRs are accepted, the builder makes the
  thinnest version that runs: one command starts it, it shows one real screen
  of the core flow (hard-coded data is fine), and it runs where the deployment
  model says, or on the developer's machine when deploying needs their
  account (then the deploy is their minutes-long step in `ops/deploy.md`). The
  tester adds the must-not-break test against it, shown failing on a planted
  bug, and the v0 check the gate runs from then on. Every slice iterates on
  v0 and keeps it running (`.claude/rules/done.md`).
- **`docs/open-questions.md`:** everything the architect was not confident
  about. Ten honest open questions beat a plan that pretends to be certain.
- **Only the scaffolding the stack itself needs**, inside the layout in
  `.claude/rules/ownership.md`, with `README.md` updated to say how to run it:
  the formatter, the lint and module-README checks
  (`.claude/rules/code-organization.md`), the local pre-push checks in
  `.githooks/pre-push.local`, and CI that runs once per ready pull request
  (`.claude/rules/git.md`, `ops/README.md`). No feature code.

Every ADR is numbered from the next free number in `docs/adr/`, cites its
research and is marked `Needed by: slice 1`. Questions that do not block go to
`docs/research/backlog.md`. Write a `decision.md` for each research task before
the ADR that depends on it.

**A week:**

1. **Research:** Shallow only, at most one request, on the riskiest unknown.
   More only if that unknown needs it.
2. **Two ADRs at most:** the deployment model, and one for the stack and the
   core data model together (the entities slice 1 needs, and one sentence per
   out-of-scope feature on where it would attach later).
3. **Slice 1 is the light slice** in `.claude/rules/agents.md`, and ships
   something real within the week: deployed and checked live, or run on the
   developer's network for a local-only product. Its `Left for later:` names what moves to
   slice 2.

**A month:**

1. **Research:**
   - **Deep:** the deployment model and its hosting, at current versions and
     prices.
   - **Deep:** the hardest part to build, above.
   - **Medium:** how the data model can carry the out-of-scope features above
     later, without a migration that rewrites everything.
2. **Three ADRs:**
   - **The deployment model.**
   - **The stack:** framework, language and data layer, with the rejected
     options written down. It cites the deployment model for hosting.
   - **The core data model:** the entities slice 1 needs, and one sentence per
     out-of-scope feature on where it would attach later. Not a design of them.
3. **Slice 1 is a full slice** (`.claude/rules/agents.md`).

Stop there. The critic then reviews, including whether the research went deep
enough for the pace and whether the decisions follow from it. Then the
developer reads each ADR with the options it rejected, explained in plain
words (`.claude/rules/talking.md`), and says yes to it or argues. An ADR moves
from proposed to accepted only with that yes. No feature code is written until
every ADR Phase 0 rests on is accepted and the critic has reviewed. Then
comes v0; at a week's pace it lands on day 1 or 2. Phase 0 closes when v0
runs and the developer has a two-line try-it: "open X, you should see Y".

When Phase 0 closes, delete this Phase 0 brief section, set **Try it:** to
v0's address, and rewrite **Next:** to point at slice 1.

<!-- /PRODUCT -->
<!-- WORKSPACE -->
## Built parts

Only these workstreams ship something built: {{BUILT_WORKSTREAMS}}. With none,
this section stays as it is and the architect has nothing to plan.

**Their foundation.** Before a built part's first slice, the architect decides
only what that part needs and is expensive to reverse: its deployment model
first, then its stack and core data model, at the pace above, each ADR with the
developer's yes (`.claude/rules/agents.md`). It ends with a running v0.

**Their plan.** The architect drafts it here and the developer approves it.
Each built part gets one `v0:` line, then one short block per slice:

```markdown
### <workstream>

v0: the one screen it shows, the one command that starts it, and where it runs.

#### Slice N. <name>

What a user can do at the end of it.

Exit test: one observable check.

Best part: (slice 1) the one screen, minute or answer a user would show a
friend, in their words; built first and liked before anything wider
(`.claude/rules/best-part.md`).

Must not break: (slice 1) the one behaviour, in the user's words.

Ships when: where the developer tries it at the end (an address, a store
build, or their own network for a local-only part).

Needs: the decisions and the research it depends on.
```

Not drafted yet.

<!-- /WORKSPACE -->
---

# How we work

The working rules are in `.claude/rules/`. They load into every session and
every agent automatically, and each rule is short and carries its reason:

- `decisions.md`: where each kind of decision is recorded. ADRs are for
  architecture only; what the user gets is a spec.
- `done.md`: what counts as done: the gate on the pull request, real calls,
  and a try as the user.
- `asking.md`: the developer's words, verbatim; when to ask, and when to decide.
- `best-part.md`: slice 1's best part, finished and liked before anything
  wider.
- `assumptions.md`: a limit that takes something from the user is registered and
  brought to the developer to confirm or lift.
- `tokens.md`: short-lived agents, short reports, short standing text.
- `writing.md`: every document opens with a TLDR and your call, within a word
  budget.
- `code-organization.md`: code a person can maintain.
- `ownership.md`: which agent writes in which directory.
- `research.md`: research only what blocks, how deep, the budget and the
  backlog.
- `agents.md`: phase order, models, and how agents load.
- `constraints.md`: this project's standing constraints.
- `working-style.md`: disagree out loud, and give the tradeoff.
- `talking.md`: messages to the developer: the answer first, one question at
  most, no bare ids.
- `/autonomous 4h <goal>`, or "be autonomous for 4 hours": read
  `.claude/skills/autonomous/SKILL.md` first and follow it to the end of the run.
- `git.md`: branches and pull requests; nothing is pushed to `main`.
- `git-account.md`: this project's remote, commit identity and `gh` account.
- `majles.md`: which files come from the Majles template, and how they update.
- `quality-bar.md`: the developer's praise and rejections are the bar; the art
  director approves each screen or sends it back.
- `ui-defaults.md`: the habits generated screens fall into, and the two that
  are always defects.
- `beads.md`: the work queue: only the main session writes to it; every
  agent's report ends with the `bd` commands it needs.

Where the reasoning lives: architecture in `docs/adr/`, what the user gets in
`docs/specs/`, choices made from research in `docs/research/`, the developer's
own words in `docs/direction.md`, the limits the team assumed in
`docs/assumptions.md`, and everything above in the rules. The
rendered decision log:
{{DECISION_LOG_URL}}

Where we are, with the real screens (`python3 tools/render_status.py`):
{{STATUS_PAGE_URL}}
