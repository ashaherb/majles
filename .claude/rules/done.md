# What "done" means

A passing test proves the code does what the test says. It does not prove the
product works. Work is done only with evidence from the real thing, at three
levels.

## 1. The gate passed on the pull request

CI, or the local gate where CI is off, passed on the pull request's last commit,
and that gate runs the end-to-end tests (`.claude/rules/git.md`). A local run
is progress, not verification. Without pull requests (`git.md`), the local
gate on the branch's last commit is the evidence, run before the local merge
and named in its commit message.

## 2. Every external service was called for real

A change that touches a model, a payment provider or any outside API makes one
cheap, real call per route before the gate, with a spending cap. Fakes keep the
suite fast and free; they cannot show a rejected parameter, a rate limit or a
reply that does not parse. Only the main session makes paid calls
(`.claude/rules/agents.md`).

## 3. Someone used it as the user

Before the developer is told a build is ready, a fresh `first-user` agent does the
blind try: it gets the address, who it is and one goal, never the spec or what was
built. Then the main session uses the real app as that person. A scripted run is
an end-to-end test, not a try. The main session covers:

- the core flow end to end, on the real services;
- at a phone and a desktop size, in every language and theme the product has;
- every screenshot, read. Every wait in a script has a time limit.

Then it writes the try file, `docs/status/tries/slice-N.md` (its format is in
`docs/status/README.md`): the screenshots, the blind try, the developer's
complaints held or failed, how it felt, and what that person would trip over,
fixed or reported. `majles try-check slice-N` passes before the developer
hears the build is ready, and that message names the file. A screen that works
but would not make them come back is not done.

## v0 keeps running

Phase 0 ends with v0, the thinnest version that runs (`agents.md`). From then
on the gate runs the tester's **v0 check**: it starts the app with its one
command and opens v0's screen. A pull request that breaks the running version
is not done. **Try it:** in `CLAUDE.md`, and the status page's TLDR, always
name where to try the current version. At v0 the main session sends the
developer a two-line try-it: "open X, you should see Y".

**Why:** until something runs, the developer can judge only plans.

## A slice is done when the developer has tried it

At the end of each slice the tester writes a **try-it checklist**: three to
six steps for the developer on the real thing (their phone, their browser),
each with what they should see, in plain words (`talking.md`). The main
session sends it to them as it is. The slice is done only when the developer
has tried it, or has said to park the try; a parked try stays open on the
slice's card, or under **Next:** in `CLAUDE.md`. Before saying a slice is done
or closing its card, the main session runs `majles done-check <slice or PR>`;
an item it can't check counts as missing until the developer checks it by hand.

## Slice 1 is shipped when it is live and checked

Slice 1 is not shipped while it runs only on the developer's machine. Before
its gate, ops writes the **deploy runbook**, `ops/deploy.md`, from the
deployment-model ADR: the developer's own steps first (an account, a token, an
approval), then the session's, then how to undo a bad deploy and what it costs
a month. For a local-only product, the runbook is how to run it on their
machine and open it from a phone on the same network.

After the first deploy, the tester runs the **live check**: the address
answers, and the must-not-break behaviour works there. The evidence goes in
`live-check.md` in the tester's folder. Only then is slice 1 shipped, and its
`Ships when:` line in `CLAUDE.md` met.

The deploy, and anything on the developer's account, stays theirs
(`agents.md`, the `/autonomous` skill). The runbook, the checklist and a passing local
run are ready first, so their part takes minutes.

## A change to what a user sees

The agent that made it runs the end-to-end tests for that screen and looks at
it in a browser, at phone and desktop size, before it reports. Its report names
the tests it ran. Markup rendered without a layout cannot show a broken screen.

## Before any agent reports

It stops every server, watcher and background command it started, and says so.

**Why:** in an earlier project every test and eval passed on a fake model
while the real one refused nearly every request; 1,885 tests passed while the
screens were visibly broken; its developer found the defects one screen at a
time, as the first person to use the product; and a dev server an agent left
running stopped the next test run from starting. In a real run, slice 1
was parked at the deploy with no runbook, so nothing reached the developer's phone.
