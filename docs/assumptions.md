# What we assumed for you

Owner: **main session**; any agent adds an entry before it relies on a limit the
developer did not state, of a kind `.claude/rules/assumptions.md` lists. A tuning
number, or how something is built, is not one. One entry per limit, newest last;
`majles assumptions` prints the next free `A-N`. At most ten wait at once. An
entry is never deleted: settled ones move to `docs/assumptions-settled.md` with
`majles assumptions --tidy`, so the history stays and every `A-N` still resolves.

Format, one entry per limit:

```markdown
## A-N. The limit, as one sentence

Status: assumed
Assumed by: the agent or session, YYYY-MM-DD
Why: what made it seem needed, and what it protects.
Costs the user: what they cannot do, or wait for, while it holds.
Enforced in: `path/to/rule.md`, `path/to/test_x.py`, every place that applies it
To lift: what to remove or change, and what replaces it, if anything.
Decided: d-N, once the developer confirms or lifts it
```

`Status:` is `assumed` (it waits for the developer), `confirmed` (they kept it),
`lifted` (they removed it, and every place in `Enforced in:` went with it) or
`ours`, which `majles assumptions --ours` writes. `Decided:` cites their words in
`docs/direction.md`; for `ours` it is `team's call, YYYY-MM-DD: why`, or
`d-N, tried in slice-N, YYYY-MM-DD` for one they saw in that try and let stand. `majles lint` checks
each entry has these lines, and `majles assumptions` lists them by status.
