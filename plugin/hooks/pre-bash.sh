#!/bin/sh
# Majles git guard, before each Bash command and each MCP tool call (another plugin's tool
# can run shell too). Claude Code runs this with the event's JSON on stdin. Most calls never
# mention git, so they leave here at once, without starting Python; the rest go to `majles work hook pre-bash`, which prints a deny decision when the
# command would lose work or push to main (majles/guard.py). This script never fails a
# command on its own: when majles is missing, too old to know the guard, or fails, it
# prints nothing and exits 0, and the command goes through.

input=$(cat)
case "$input" in
  *git*) ;;
  *) exit 0 ;;
esac

bin=$(command -v majles 2>/dev/null)
if [ -z "$bin" ] && [ -x "$HOME/.local/bin/majles" ]; then
  bin="$HOME/.local/bin/majles"
fi
[ -n "$bin" ] || exit 0

out=$(printf '%s' "$input" | "$bin" work hook pre-bash 2>/dev/null) || exit 0
[ -n "$out" ] && printf '%s\n' "$out"
exit 0
