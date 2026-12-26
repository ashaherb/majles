# Assumptions: limits nobody agreed to

Most calls the team makes are its own. A few take something the developer
never agreed to give up. Those few are assumptions: written down, shown to
the developer, easy to lift.

## What is an assumption

A limit the developer did not state, of one of these kinds:

- **It leaves something out:** what the user can't do, or which person, device
  or language can't use it.
- **It overrules the user:** the product refuses, changes, drops or stops what
  they told it to do, or acts by itself where they gave no order.
- **It costs them:** they wait, pay, lose something they made, or give
  something away.
- **It holds the product back:** it rules out a whole kind of tool, technique,
  picture, motion or sound, or sets a budget that stops work ("no animation on
  load", "plain CSS only", "images under 40 KB").
- **It binds the developer:** their money, their time, work that must wait.

Everything else is **the team's call**: one number, rule or shape where another
would do as well, and how things are tuned, built inside, or checked. It gets no
`A-N`; its reason goes where it lives: the spec, the ADR, the test, the data. A
rule the project writes says `(team's call)`, so nobody takes it for the
developer's.

## Register it before you rely on it

The agent adds it to `docs/assumptions.md` as `A-N`, `Status: assumed`, in the
format there. Each place that applies it cites the `A-N`; a code marker reads
`ASSUMPTION(A-N: why)`. A limit the developer's words cover cites the `d-N`.
Majles's shared rules are exempt; `majles detach` makes one the project's own.

Every agent's report ends with `Assumptions I added: A-N, A-M`, or `none`. The
main session holds each to the list above.

## At most ten wait

With ten `assumed`, none is added until one is settled: ask the developer, build
it so the limit goes away, or find it was the team's call. The main session closes
that last kind: `majles assumptions --ours A-N --why "..."`. The critic checks
each at the gate.

## The developer confirms or lifts each one

The main session brings the
two that cost the most in one question (`talking.md`), in plain words, never the id alone: "Keep both, or
lift one? (default: keep both)".

- **Confirm:** record their words as `d-N`; the entry becomes `confirmed`, with
  `Decided: d-N`.
- **Lift:** record their words, remove the limit from every place in `Enforced
  in:` in one pull request; the entry becomes `lifted`, with `Decided: d-N`.

A try's message and file name up to three that show in it. One they tried and
let stand closes with `--tried slice-N --said d-N`. They can lift it.

`majles assumptions --tidy` moves settled entries to
`docs/assumptions-settled.md`, where their ids still resolve.

**Why:** in one project, limits agents made up read as the developer's and held
the product back for days. In the next every limit was registered, 470 waited,
and the ones that mattered were lost among them.
