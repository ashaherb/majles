#!/bin/sh
# Majles work rules, at session start. Claude Code runs this with the event's JSON on
# stdin; `majles work hook session-start` decides whether this repo is switched on and
# prints the rules if it is. This script never fails a session: when majles is missing,
# too old to know `work`, or fails, it prints nothing and exits 0.

bin=$(command -v majles 2>/dev/null)
if [ -z "$bin" ] && [ -x "$HOME/.local/bin/majles" ]; then
  bin="$HOME/.local/bin/majles"
fi
[ -n "$bin" ] || exit 0

out=$("$bin" work hook session-start 2>/dev/null) || exit 0
[ -n "$out" ] && printf '%s\n' "$out"
exit 0
