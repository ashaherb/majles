# Writing for the reader

Every ADR, spec, research request, findings, research decision, critic or
security review, engineering spec and agent report opens with this block, right
after its title and header lines:

```markdown
> **TLDR.** One or two sentences: what this is and what it concludes.
> **Your call:** each decision the developer must make, answerable yes/no or by picking one; or "nothing".
> **Next:** what happens next, and who does it.
```

Then only what the decision needs:

- no restating the request, and no background the reader already has;
- evidence as links to the file, source or commit, not quotes;
- a table, not paragraphs, wherever options are compared.

A report, or any message that says something works, separates "A machine
checked:" from "Someone looked:" (who, at what, or "nobody yet").

## Word budgets

Counted after the block; code blocks do not count.

| Document | Words |
|---|---|
| ADR | 350 |
| Spec | 600 per flow |
| Critic or security review | 400 |
| Research findings | 500 Shallow, 900 Medium, 1,500 Deep |
| Research request | 250 |
| Research decision | 200 |
| Engineering spec | 600 |
| Agent report | 300 (`tokens.md`) |

Over budget means cut, or split it into two documents. A budget is a ceiling,
not a target.

`majles lint` reports a document with no block in its first 15 lines, or over
its budget; `--strict` fails on both. One first committed before this rule
reached the project is info only.

**Why:** a developer found a real run's ADRs, research and specs tedious to
review, and asked for clear asks at the top and only the data a decision needs.
