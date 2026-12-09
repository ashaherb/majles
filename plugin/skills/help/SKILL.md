---
name: help
description: A short guide to which Majles skill fits which situation, and the majles work commands that switch Majles on for a repo. Use when the user types /majles:help.
disable-model-invocation: true
---

# Majles help

Show the user the guide below as it is. If the conversation so far points
at one skill, add one line at the end recommending it.

## Which skill

| When you want to | Type |
| --- | --- |
| Pin down a vague plan or request, with questions before work starts | `/majles:interview` |
| Leave a note so a fresh session can carry on | `/majles:handoff` |
| Know what changed since you were last here, and what waits on you | `/majles:catch-up` |
| Have your changes, a pull request or a plan checked, with proven findings only | `/majles:review` |
| Find out why something fails, and fix the cause | `/majles:diagnose` |
| Know why code is the way it is before you change it | `/majles:why` |
| Get a go or no-go before a merge, with a drafted PR description | `/majles:ship-check` |
| Hear the last answer again in plain words | `/majles:plain` |
| Take the AI habits out of a draft, a doc or a PR description, keeping every fact | `/majles:edit` |
| Answer one design question with throwaway code | `/majles:prototype` |
| Get a script for steps only you can do | `/majles:wizard` |
| Several fresh tries at one problem, keeping the best | `/majles:attempts` |
| Turn a mistake made twice into a check that catches it | `/majles:lessons` |
| See this guide | `/majles:help` |

Interview, review, diagnose, why, prototype and edit also start when you ask in
your own words: "interview me", "review this", "why does this fail", "why is
this like this", "prototype this", "unslop this". The others start only when typed.

## Where notes go

Handoffs, and reviews you ask to keep, go to a notes folder:

- in a repo switched on with `majles work on`: the folder
  `majles work path` prints, outside the repo;
- in a project made with Majles: `.majles/notes/`, which git ignores;
- anywhere else: a folder under your system's temporary directory.

Nothing is written into a work repo unless you ask for it.

## The majles work commands

Run these in a terminal, inside the repo.

| Command | What it does |
| --- | --- |
| `majles work setup` | Installs this plugin for your user, once per machine |
| `majles work on` | Switches Majles on for this repo. Its notes folder lives outside the repo; nothing is written in it |
| `majles work off` | Switches it off. The notes stay until you delete the folder |
| `majles work status` | Shows whether it is on, the notes folder, the last session start, and whether the plugin is installed |
| `majles work path` | Prints the notes folder; exits with 1 when the repo is off |
| `majles bar` | Lists added lines that lower the quality bar: suppressions, skipped tests, loosened CI, lowered thresholds. Works in any git repo |
| `majles worktrees` | Lists every worktree with its size and state; `--remove <path> --yes` removes one that is clean and merged |

While the plugin is enabled, a git guard stops Claude from running git
commands that lose work or push to main or master: `reset --hard`, forced
cleans and branch deletes, discarding checkouts, dropped stashes, force
pushes. If one is blocked and you really mean it, run it yourself.

A project made with Majles already has the full rules, so it is never
switched on this way.
