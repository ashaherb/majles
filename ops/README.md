# Ops

Owner: **ops**. Nobody else writes here.

How the system is deployed, watched, backed up and recovered. The ops agent
starts work in the first slice that deploys anywhere. Until then, this directory
holds only this file. Hosting itself is the architect's ADR; ops implements it.

## Layout

```
ops/
  deploy.md         the deploy runbook: how slice 1 gets live, in plain words, before its gate
  environments.md   each environment: what runs where, how it differs, how it is reached
  monitoring.md     what is watched, what alerts, who hears it, and how the one number is measured
  backups.md        what is backed up, how often, where, and the last restore that was run
  runbooks/         one runbook per failure
```

The CI configuration lives where the CI system requires it (for example
`.github/workflows/`), and ops owns that directory too
(`.claude/rules/ownership.md`). So does `.githooks/pre-push.local`, the
project's own pre-push checks; `.githooks/pre-push` is the template's
guard on `main` and is not edited here.

## When CI runs

Once per unit of work, when its pull request is marked ready
(`.claude/rules/git.md`). On GitHub Actions, start from this, with the stack's
own steps in the single job:

```yaml
on:
  pull_request:
    types: [opened, reopened, ready_for_review, synchronize]  # a draft is skipped by the job's `if`, at no cost
  workflow_dispatch:
  workflow_call:
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
jobs:
  ci:
    if: github.event_name != 'pull_request' || !github.event.pull_request.draft
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0  # the scope step diffs against the base branch
      - id: scope  # code=false when only docs changed: the later steps skip, and the check passes
        env:
          BASE: ${{ github.base_ref }}  # empty outside a pull request: run everything
        run: |
          code=true
          if [ -n "$BASE" ]; then
            files=$(git diff --name-only "origin/$BASE...HEAD")  # a failed diff fails the check, never skips it
            [ -n "$(printf '%s\n' "$files" | grep -vE '^(docs|plan)/|\.md$')" ] || code=false
          fi
          echo "code=$code" >> "$GITHUB_OUTPUT"
      # then install once and every check, ending with the end-to-end tests,
      # each with: if: steps.scope.outputs.code == 'true'
```

Never filter the trigger by path (`paths` or `paths-ignore`). A workflow the
filter skips reports no check at all, so a docs-only pull request never turns
green and, where merging waits on green CI, never merges. The scope step skips
the expensive steps instead, inside one job, and the check still passes.

A deploy workflow calls this one (`uses: ./.github/workflows/ci.yml`) rather
than repeating the checks.

## The minutes budget

GitHub Free gives a private repository 2,000 Actions minutes a month, with a
spending limit of zero (checked 2026-10-26). Keep the estimate here: minutes
per run, runs per week, and the month's total against the allowance.

## The deploy runbook

Written from the deployment-model ADR before slice 1's gate, for a developer
who may not write code. Slice 1 is not shipped until it is followed and the
tester's live check passes (`.claude/rules/done.md`).

```markdown
# Deploy

What this puts live, where, and the address it ends up at.

## Your part, by hand

Numbered steps only the developer can do: an account, a plan, a sign-in, a
token pasted into the platform (never into the chat), the yes to deploy. Each
says where to click or what to type, and what they should see.

## What the session does

Numbered steps, exact commands, run after their yes.

## Check it worked

The address to open and what it should show. The tester's live check starts here.

## Undo a bad deploy

The exact rollback, and how to confirm it.

## What it costs a month

From the ADR: the price, the free tier's limits, and what happens past them.
```

For a local-only product, the same file says how to start it with one
command, open it from a phone on the same network, and stop it.

## A runbook

```markdown
# <the failure>

Symptom: what someone sees.
Detected by: the alert or check that notices it, or "nothing yet".

## What the system does on its own

## What a person does

Numbered steps, exact commands.

## How to confirm it recovered
```

Every alert names its runbook. A failure with no runbook is a gap, and goes in
`monitoring.md` as one.
