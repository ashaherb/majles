# The Majles plugin for Claude Code

This plugin brings Majles's working rules to a repo you work in, without adding a file
to it. At the start of each session, its hook asks the `majles` command whether the
repo is switched on. If it is, the session gets the short rule set in `work/rules.md`
and the name of a notes folder outside the repo. If it is not, the hook says nothing.
Its second hook is a git guard, on in every repo while the plugin is enabled.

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

Setup also adds `Read(~/.majles/repos/**)` and `Edit(~/.majles/repos/**)` to
`permissions.allow` in your `~/.claude/settings.json`, so writing a handoff to the notes
folder asks no permission. It adds only what is missing, keeps the rest of the file, saves
the old one as `settings.json.bak` and prints what it added. `--no-allow` skips this step.
`majles work setup --dry-run` prints the two `claude plugin` commands and the rules it would
add without doing either, and `--from <checkout>` installs from a local copy of this repo.

## The git guard

Before each Bash command, `hooks/pre-bash.sh` looks for `git` in it. A command without
`git` goes through at once, without starting Python. The rest go to `majles work hook
pre-bash` (`majles/guard.py`), which blocks the commands that lose work or rewrite what
others share:

- `git reset --hard`, `git clean -f` (not a dry run), `git branch -D`, `git checkout .`
  or `git checkout -- <paths>`, `git restore` without `--staged`, `git stash drop` and
  `git stash clear`;
- a force push (`--force`, `-f`, `--force-with-lease`, `--force-if-includes`, `+branch`),
  a push to `main` or `master` (named, or a plain `git push` while on one), `--all`,
  `--mirror`, and deleting a remote branch (`--delete`, `:branch`).

Pushing any other branch goes through. The guard reads a command the way a shell would,
best effort: `cd x && git reset --hard` is blocked, `echo "git reset --hard"` is not, and a
commit message in a heredoc is never read as a command. Anything it cannot read goes through,
and so does everything when `majles` is missing or fails. A blocked command is refused with
the reason, and Claude is told to ask you to run it yourself if you really want it.

## Worktrees

`majles worktrees` lists every worktree of the repo you are in: its branch, size, last
commit, whether it is clean, whether it is merged, and its pull request when `gh` is there.
`majles worktrees --remove <path> --yes` removes one only when it is clean and merged; it
never touches the main checkout or a branch.

## How it relates to the package

The package is the engine; the plugin is a thin door into it. The hooks in
`hooks/hooks.json` run `hooks/session-start.sh` and `hooks/pre-bash.sh`, which run `majles
work hook session-start` and `majles work hook pre-bash`. Which repos are on, and their notes, live in `~/.majles/repos/`, keyed by
the repo's remote, so every clone and worktree of one repo shares them. `majles work
status` shows the state, and `majles work off` switches a repo off and keeps its notes.

The plugin and the package share one version (`plugin/.claude-plugin/plugin.json`, kept
equal to `majles.__version__` by a test). The plugin never ships into a project made
with `majles new`.
