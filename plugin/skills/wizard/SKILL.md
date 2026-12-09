---
name: wizard
description: Write a short interactive shell script for the steps only a person can do, such as creating a credential, setting a CI secret or clicking through a dashboard. Each step explains, waits for Enter, and checks what it can without printing a secret. Saved in the notes folder, outside the repo, for the user to run; Claude never runs it. Use when the user types /majles:wizard, or says "walk me through the manual setup".
argument-hint: "[the setup to walk through, such as the deploy token and its CI secret]"
disable-model-invocation: true
---

# Wizard: a script for the steps only you can do

The user typed: $ARGUMENTS

You write the script. The user runs it. You never run it, and you never read,
ask for or print a secret: not in the chat, not in the script's output.

## 1. List the steps

From the arguments and the conversation, each step a person must do: where
(a URL, a menu path), what to do there, and how a command could tell it is
done. Look up the repo's own names rather than guess: secret names in the CI
config (`secrets.NAME`), variable names in `.env.example` or the docs. Never
open `.env` or any file that may hold a secret.

Keep it to the steps a person must do. Anything a command can do alone is a
command you give the user, not a wizard step.

## 2. Find the notes folder

```bash
root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
if dir=$(majles work path 2>/dev/null) && [ -n "$dir" ]; then :
elif [ -f "$root/.majles.json" ] && git -C "$root" check-ignore -q .majles/notes; then
  dir="$root/.majles/notes"
else dir="${TMPDIR:-/tmp}/majles-notes/$(basename "$root")"; fi
mkdir -p "$dir" && echo "$dir"
```

The script is `wizard-<short-slug>.sh` in that folder, never in the repo.

## 3. Write the script

POSIX `sh`, under about 120 lines, in this shape:

```sh
#!/bin/sh
# Wizard: <goal>. Written by Claude for you to run. It never prints a secret.
set -u
trap 'stty echo 2>/dev/null' EXIT INT
TOTAL=2; SKIPPED=""
step()  { printf '\n== Step %s of %s: %s\n' "$1" "$TOTAL" "$2"; }
pause() { printf 'Press Enter when done, or Ctrl-C to stop. '; read -r _; }
check() { # check "<what>" <command...>: retry until it passes, or skip
  what=$1; shift
  until "$@" >/dev/null 2>&1; do
    printf '  Not yet: %s. Enter to check again, s to skip: ' "$what"; read -r a
    [ "$a" = s ] && { SKIPPED="$SKIPPED $what;"; return; }
  done; printf '  Done: %s\n' "$what"; }

step 1 "Create the deploy token"
cat <<'EOF'
  Open <URL>, then Settings > Tokens > New. Give it <scope> only.
EOF
pause

step 2 "Save it as a CI secret"
printf '  Paste the token (it will not show): '; stty -echo 2>/dev/null; read -r tok; stty echo 2>/dev/null; echo
printf '%s' "$tok" | gh secret set DEPLOY_TOKEN; unset tok
check "DEPLOY_TOKEN is set in CI" sh -c 'gh secret list | grep -q "^DEPLOY_TOKEN"'

[ -n "$SKIPPED" ] && echo "Skipped:$SKIPPED" || echo "All steps done."
```

- Each step says why, in one line, before what to click.
- A check is a command that exits 0: a CLI query, `[ -n "${NAME:-}" ]` for a
  variable, `[ -f <path> ]` for a file. Never print a value, only "set" or
  "not set". No `set -x`, `env` or `printenv`.
- A secret the user types goes in with echo off, straight into the command
  on its standard input. Never on a command line, never in a file, never
  in a log.
- A step nothing can check says so: "Can't check this one; Enter when done."

## 4. Check it without running it

`sh -n <path>` for syntax, and `shellcheck <path>` if it is installed. Fix
what they report. Then `chmod +x <path>`.

## 5. Reply

```
<one line per step: what the user will do>

Run it: sh <full path>
```

Then: "Tell me when it finishes and paste its last line. Never paste a
secret here."
