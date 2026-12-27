# Majles maintainer notes

This repo is the source of Majles, not a project made with it. Majles gives a
Claude Code project an agent team, working rules and a decision log, and keeps
them current with `majles sync`.

**Never fill a `{{PLACEHOLDER}}` here, and never run setup on this repo.** The
template is what ships to projects:

- The shared files sit at their shipped paths: `.claude/agents/`,
  `.claude/rules/`, `docs/*/README.md`, `tools/`. Editing one changes every
  project at its next sync, so keep them product-neutral.
- The files a project owns ship from `template/` (its `CLAUDE.md` and
  `README.md`) or from their own paths (`.claude/settings.json`,
  `.claude/rules/constraints.md`, `docs/direction.md`, `docs/research/backlog.md`).
- Modules are in `optional/`. `majles/manifest.txt` is the full list.
- `template/CLAUDE.md` and `template/SETUP.md` hold `<!-- PRODUCT -->` and
  `<!-- WORKSPACE -->` blocks. `majles new` keeps the blocks of the project's kind
  and drops the markers (`variant` in `majles/cli.py`); a product stays the default.
- This file, `README.md`, `LICENSE`, `DECISIONS.md`, `CHANGELOG.md`, the
  packaging files and `.github/` belong to this repo and never ship.
  `majles/test_template.py` keeps that list.

The agents and rules in `.claude/` load here too, because the template is
dogfooded. Where one of them gives a per-project instruction (Phase 0, slices,
ADRs), it does not apply to this repo.

## Working here

- Read `MAINTAINING.md` (the maintainer guide) and `DECISIONS.md` first.
- One change is one branch and one pull request, under about 1,000 added lines.
  Open it as a draft, mark it ready when done, and squash-merge on green CI
  (`.claude/rules/git.md`). Turn on the guard once per clone:
  `git config core.hooksPath .githooks`.
- Tests, about two minutes, nearly all of it the first line (495 tests in 111 to 115 s
  on a Mac, December 2026):

  ```bash
  python3 -m unittest discover -s majles -p 'test_*.py'
  python3 -m unittest tools/test_render_decisions.py tools/test_render_status.py tools/test_statusline.py tools/test_gate_step.py
  python3 -m unittest discover -s bench -p 'test_*.py'
  ```

- `bench/` drives a scripted developer through a fresh project in headless Claude Code
  and scores it (`bench/README.md`). A real run spends Claude usage: run one only when
  asked, never in CI.

- A change that reaches projects gets a line in `CHANGELOG.md` saying what
  changes in a user's project after `sync`.
- Record every settled decision in `DECISIONS.md` in the same commit as the
  code it explains.
- The logo in `.github/` is a copy. Its source lives with the project's brand,
  outside this repo; replace the copy, never edit it here.
