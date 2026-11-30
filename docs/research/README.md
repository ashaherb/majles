# Research

Research runs only when its answer can change a decision the next step waits
on, and every choice made from it is written down. The rules and their reasons
are in `.claude/rules/research.md`; every file here follows
`.claude/rules/writing.md`: the TLDR block first, then its word budget.

Before research, the requesting agent writes a request; after it, a decision,
and only then starts the work it feeds. Reading the repo, reading one
documentation page (label the behaviour "unverified"), following an ADR, bug
fixes and copy edits are not research.

**The budget:** at most 4 open requests per project, at most 4 questions each.
A request is open until its `findings.md` is saved. Going over needs the
developer's yes, asked once, with the requests ranked by what they block.
`majles lint` checks it.

## One directory per research task

```
docs/research/
  backlog.md       questions that do not block yet; any agent appends
  2026-09-28-designer-type-and-colour/
    request.md     the requesting agent      250 words
    findings.md    the researcher's reply, saved unedited by the main session
                                             500 Shallow, 900 Medium, 1,500 Deep
    decision.md    the requesting agent      200 words
```

Named `YYYY-MM-DD-<requester>-<slug>`. Each file has one writer, by role, so the
question, the evidence and the reasoning sit side by side without two agents
writing one file. `backlog.md` is append-only, and any agent may append.

## Depth

One depth per request, chosen by the cost of being wrong. **Shallow is the
default.** The word budget is for the whole findings, and it is a ceiling.

| Depth | Use it for | The researcher | Findings |
|---|---|---|---|
| **Shallow** | One fact the decision hinges on | Primary sources only, confirmed current | 500 words |
| **Medium** | Choosing between options the request names | The named options against the stated constraints, with real-world use | 900 words |
| **Deep** | A decision that will become an ADR, or the developer asks | Beyond the named options; counter-evidence, failure reports, production examples | 1,500 words |

The researcher answers each question's `Changes:` bar first and stops there. If
a depth was too shallow, it answers at that depth and says why in a depth note.

## Reuse before research

The main session runs `majles research-find <words...>` first. A match from
another project within 90 days goes to the researcher as prior findings to
confirm, not redo, and the findings name it.

## How the loop runs

1. The requesting agent writes `request.md` and hands back the path, with any
   questions for the developer.
2. The main session asks the developer first. A request those answers could
   change waits; the agent adds them under **The developer's answers**.
3. The main session runs `majles lint` and `majles research-find`, starts a
   `researcher` per request, and saves each reply, unedited, as `findings.md`.
4. The requesting agent reads it, writes `decision.md`, and then does the work,
   citing the research directory.

Answers that arrive after research started are added to `request.md`, dated
and labelled late, and weighed in `decision.md`. Nobody reverts them or reruns
the research because of the timing.

## The backlog

Questions that do not block the next step go to `backlog.md`, one line each:

```markdown
- YYYY-MM-DD, <agent>: <the question>. Needed before: <phase or event>. Depth when it runs: <depth>.
```

At each phase gate the main session shows the developer the entries now due;
they become requests under the normal budget, and the line gets
` (run: docs/research/<task>/)`.

## request.md

```markdown
# Research request: <the decision this feeds>

Requested by: <agent>
Date: YYYY-MM-DD
Depth: Shallow | Medium | Deep
Blocks: <the next step that waits for this>
Feeds: <ADR, spec, design file, content>

> **TLDR.** The decision, and what we believe now.
> **Your call:** anything the developer should answer before research runs; or "nothing".
> **Next:** the main session starts the researcher.

## Constraints

The non-negotiables and ADRs that bear on it, as links.

## Questions

### Q1. <the question>

Changes: <the decision it feeds, and the answer that would flip it>.
For Medium, the options to compare.
```

`Depth:` holds one word. A question that cannot fill `Changes:` goes to the
backlog.

## findings.md

```markdown
# Findings: <title>

Researched by: researcher
Date: YYYY-MM-DD
Prior findings: <path> | none

> **TLDR.** Q1 flips | holds | not determined, and the one thing the requester most needs.
> **Your call:** anything only the developer can settle; or "nothing".
> **Next:** the requester writes decision.md.

## Q1. <the question>

Answer, then sources as links with version and date accessed, confidence,
counter-evidence, and what was not determined. Medium and Deep compare in a
table.

## Researcher's reading

Opinion, kept apart from the evidence so the requester can disagree.
```

## decision.md

```markdown
# Decision: <what was decided, as a claim>

Decided by: <agent>
Date: YYYY-MM-DD

> **TLDR.** What we chose, from which findings.
> **Your call:** each decision left to the developer, yes/no or pick one; or "nothing".
> **Next:** the ADR, spec or work this feeds, and who writes it.

## Used and rejected

What I took from the findings, what I rejected, and why. Where I went against
the evidence, say so and why: allowed, but never hidden. Late answers, each
weighed here.
```
