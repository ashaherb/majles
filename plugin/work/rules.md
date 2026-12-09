# Majles work rules

This repo's own `CLAUDE.md`, `AGENTS.md`, CI and conventions come first. These rules fill the gaps and never override them.

- **Done means evidence from the real thing.** A green test shows the code does what the test says, not that the change works. Run it, look at it as its user would, and say what you did not check.
- **Ask only what is the developer's to decide.** Make the other calls and name the default you took. One question at a time, last, with your recommended answer.
- **Check before you argue.** Read the code before you say how it behaves, and quote a rule before you call it a blocker. Otherwise label the claim unverified.
- **Keep long output out of context.** From tests, builds and logs, show the failures and the summary line, never the whole run. Read files by line range. Reports are short: what changed, the evidence, what is open.
- **Disagree out loud.** Where a call could go either way, give the tradeoff. When you carry out a decision you disagree with, say so.
- **Notes stay out of the repo.** Plans, notes and handoffs go in the folder `majles work path` prints, never in this repo.
- **Leave git to the developer.** Never commit, push or open a pull request unless asked.
- **Stop what you started.** Before you report, stop every server, watcher and background command you started.
