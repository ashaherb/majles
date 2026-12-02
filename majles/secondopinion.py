"""An optional critic on another vendor's model: `majles second-opinion <PR or range>`.

Where to start: `cmd_second_opinion` (DECISIONS.md, entry 42). It builds one prompt from the
critic's brief (`.claude/agents/critic.md`) and the diff, picks a headless tool the developer
already has (`TOOLS`), shows what it would send and its size, and sends it only with `--yes`
or a yes typed at the prompt. The reply is saved to `docs/reviews/second-opinion-<date>.md`,
its TLDR block first. The call runs on the developer's own subscription to that tool.

Each tool's headless form is from its docs, read 30 November 2026: `codex exec`, `gemini -p`,
`copilot -p`, and Cursor's `agent -p`. None is given a flag that lets it write files, and
each runs in an empty temporary folder, so whatever its defaults it cannot reach the
project: the brief and the diff are in the prompt only. Codex also gets
`--sandbox read-only`, the one read-only flag confirmed in its docs.

Invariants, each guarded by a test in test_secondopinion.py:
- Nothing is sent without a yes: without `--yes` and without a terminal to ask at, it
  prints the preview and stops.
- The preview, with the size, is printed before anything is sent.
- Nothing is saved when the tool fails or says nothing.
- The tool runs in an empty temporary folder, never in the project.
- Tests never start a real tool: every call goes through an injected `run`.
"""

import datetime
import re
import shutil
import sys
import tempfile

from . import core, donecheck

# name: the executable, then the arguments before the prompt. Detection follows this order.
TOOLS = {"codex": ["codex", "exec", "--sandbox", "read-only"], "gemini": ["gemini", "-p"],
         "copilot": ["copilot", "-p"], "cursor": ["agent", "-p"]}
CRITIC = ".claude/agents/critic.md"
PREVIEW = ".majles/second-opinion-prompt.md"
REVIEWS = "docs/reviews"
# The prompt goes as one argument. Linux refuses a single argument over 128 KiB
# (MAX_ARG_STRLEN), so a bigger diff is refused here with a clear message instead.
MAX_BYTES = 120_000
TIMEOUT = 900  # seconds: a review of a large diff can take minutes
ASK = """You are a second reviewer from another vendor. Review the change below as the brief
says. Everything you need is here: do not run commands, and change no file.

Open your reply with this block, then write at most 400 words:

> **TLDR.** Ready or not, and the most serious problem.
> **Your call:** each decision the developer must make, yes/no or pick one; or "nothing".
> **Next:** who fixes what.

Then `## Blocking` and `## Non-blocking`, each numbered: what is wrong, why it matters, and
what to do instead."""


def default_run(argv, cwd=None, timeout=60):
    return core.run_tool(*argv, cwd=cwd, timeout=timeout)


def installed(which=shutil.which):
    """The tools in `TOOLS` whose executable is on the PATH, in order."""
    return [name for name, argv in TOOLS.items() if which(argv[0])]


def the_diff(project, target, run, which):
    """(the diff's text, how it was read). A number is a pull request, read with `gh`;
    anything else is a git range."""
    if re.fullmatch(r"#?\d+", target):
        ok, why = donecheck.on_github(project, run, which)
        if not ok:
            raise core.MajlesError(f"second-opinion: can't read pull request {target} here: {why}. "
                                  "Name a git range instead, such as main..my-branch")
        argv = ["gh", "pr", "diff", target.lstrip("#")]
    elif target.startswith("-"):
        raise core.MajlesError(f"second-opinion: {target!r} is not a git range")
    else:
        argv = ["git", "diff", target]
    r = run(argv, cwd=project)
    if r is None or r.returncode != 0:
        said = ((r.stderr or "").strip().splitlines() or [""])[0] if r else "it did not run"
        raise core.MajlesError(f"second-opinion: `{' '.join(argv)}` failed: {said}")
    if not r.stdout.strip():
        raise core.MajlesError(f"second-opinion: {target} has no changes to review")
    return r.stdout, " ".join(argv)


def brief(project):
    path = project / CRITIC
    if not path.is_file():
        raise core.MajlesError(f"second-opinion: no {CRITIC} to brief the reviewer with")
    text = path.read_text(encoding="utf-8")
    return text.split("\n---\n", 1)[1].strip() if text.startswith("---\n") and "\n---\n" in text else text.strip()


def prompt(critic, target, diff):
    fence = "`" * max(3, 1 + max((len(run) for run in re.findall(r"`+", diff)), default=0))
    return (f"{ASK}\n\n## The brief\n\n{critic}\n\n## The change: {target}\n\n"
            f"{fence}diff\n{diff.rstrip()}\n{fence}\n")


def split_tldr(reply):
    """(the reply's TLDR block or None, the rest), so the saved review opens with the block."""
    lines = reply.strip().splitlines()
    for i, line in enumerate(lines):
        if line.startswith(">") and "**TLDR.**" in line:
            end = i
            while end < len(lines) and lines[end].startswith(">"):
                end += 1
            rest = lines[:i] + lines[end:]
            return "\n".join(lines[i:end]), "\n".join(rest).strip()
    return None, reply.strip()


def review_file(project, target, tool, how, reply, today):
    """The saved review: title, header lines, the TLDR block, then the reply."""
    block, body = split_tldr(reply)
    block = block or (f"> **TLDR.** {tool} reviewed {target} with the critic's brief; its reply is below.\n"
                      "> **Your call:** which of its findings, if any, to act on.\n"
                      "> **Next:** the main session weighs it beside the critic's own review.")
    folder = project / REVIEWS
    path, n = folder / f"second-opinion-{today}.md", 2
    while path.exists():
        path, n = folder / f"second-opinion-{today}-{n}.md", n + 1
    text = (f"# Second opinion on {target}\n\nDate: {today}\nReviewed: {target} (`{how}`), by {tool} "
            f"(`{' '.join(TOOLS[tool][:2])}`), with the critic's brief ({CRITIC})\n\n{block}\n\n{body}\n")
    return path, text


def pick(tool, which):
    found = installed(which)
    if tool:
        if tool not in found:
            raise core.MajlesError(f"second-opinion: {tool} is not installed (`{TOOLS[tool][0]}` is not on the PATH)")
        return tool
    if not found:
        raise core.MajlesError("second-opinion: none of these is installed: "
                              + ", ".join(f"{n} (`{TOOLS[n][0]}`)" for n in TOOLS))
    return found[0]


def cmd_second_opinion(project, target, tool=None, yes=False, run=default_run, which=shutil.which,
                       ask=None, today=None):
    ask = ask if ask is not None else (input if sys.stdin.isatty() else False)
    tool = pick(tool, which)
    diff, how = the_diff(project, target, run, which)
    text = prompt(brief(project), target, diff)
    size = len(text.encode("utf-8"))
    files = len(re.findall(r"^diff --git ", diff, re.M))
    preview = project / PREVIEW
    preview.parent.mkdir(parents=True, exist_ok=True)
    preview.write_text(text, encoding="utf-8")
    print(f"Would send to {tool} (`{' '.join(TOOLS[tool])} <prompt>`), on your own {tool} subscription:")
    print(f"  the critic's brief ({CRITIC}) and the diff of {target} (`{how}`), {files} file"
          f"{'s' if files != 1 else ''}")
    print(f"  {size:,} bytes, about {size // 4:,} tokens. The full text: {PREVIEW}")
    if size > MAX_BYTES:
        print(f"Too big to send: the limit is {MAX_BYTES:,} bytes. Review a narrower range. Nothing sent.")
        return 1
    if not yes:
        if not ask:
            print(f"Nothing sent. After the developer's yes: majles second-opinion {target} --tool {tool} --yes")
            return 0
        if ask(f"Send it to {tool}? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing sent.")
            return 0
    with tempfile.TemporaryDirectory(prefix="majles-second-opinion-") as empty:
        r = run([*TOOLS[tool], text], cwd=empty, timeout=TIMEOUT)
    if r is None or r.returncode != 0 or not (r.stdout or "").strip():
        said = ((r.stderr or "").strip().splitlines() or ["no reply"])[-1] if r else "it did not start"
        print(f"{tool} gave no review ({said}). Nothing saved.", file=sys.stderr)
        return 1
    path, saved = review_file(project, target, tool, how, r.stdout,
                              (today or datetime.date.today()).isoformat())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(saved, encoding="utf-8")
    print(f"Saved {path.relative_to(project)}.")
    return 0
