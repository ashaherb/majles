# The Majles plugin for Claude Code

This plugin brings Majles's working rules to a repo you work in, without adding a file
to it. At the start of each session, its hook asks the `majles` command whether the
repo is switched on. If it is, the session gets the short rule set in `work/rules.md`
and the name of a notes folder outside the repo. If it is not, the hook says nothing.

The repo's own `CLAUDE.md`, `AGENTS.md`, CI and conventions always come first. The rules
only fill the gaps.

## Install

The plugin needs the `majles` command (`uv tool install majles`, or `pipx install
majles`). Then:

```bash
majles work setup        # adds this marketplace and installs the plugin for your user
cd <a repo you work in>
majles work on           # switch this repo on; nothing is written in it
```

`majles work setup --dry-run` prints the two `claude plugin` commands without running
them, and `--from <checkout>` installs from a local copy of this repo.

## How it relates to the package

The package is the engine; the plugin is a thin door into it. The hook in
`hooks/hooks.json` runs `hooks/session-start.sh`, which runs `majles work hook
session-start`. Which repos are on, and their notes, live in `~/.majles/repos/`, keyed by
the repo's remote, so every clone and worktree of one repo shares them. `majles work
status` shows the state, and `majles work off` switches a repo off and keeps its notes.

The plugin and the package share one version (`plugin/.claude-plugin/plugin.json`, kept
equal to `majles.__version__` by a test). The plugin never ships into a project made
with `majles new`.
