"""The plugin's git guard: `majles work hook pre-bash`.

Where to start: `cmd_hook`, which Claude Code runs before every Bash command and every MCP
tool call that mentions git, then `check`, which says why a command is blocked or returns
None. The plugin's `hooks/pre-bash.sh` calls it only when the event contains `git`, so most
calls never start Python.

Other plugins' tools can run shell too (a tool that takes `language: shell` and `code`, or a
list of `commands`), and the Bash hook never sees them. `shell_texts` finds the shell text in
any tool's input by its usual field names. What no hook sees: a git button in another app,
and code in another language that calls git; `.githooks/pre-push` still refuses a push to
main from any of them in a Majles project.

It blocks the git commands that lose work or rewrite what others share: a hard reset, a
forced clean, a forced branch delete, a checkout or restore that discards changes, dropping
a stash, a force push, a push to main or master, and deleting a remote branch. Pushes of any
other branch go through. The guard is on in every repo while the plugin is enabled, switched
on with `majles work on` or not.

How it reads a command: `simple_commands` splits the text the way a shell would, best
effort: on `;`, `&&`, `||`, `|`, `&`, newlines, `( )`, `$( )` and backticks, keeping quoted
text as one word, so `echo "git reset --hard"` is only an echo. Heredoc bodies are skipped,
so a commit message that names a command is never read as one. `sh -c` and `eval` are read
inside; `cd` moves the folder the next command runs in.

Invariants, each guarded by a test in test_guard.py:
- Anything it cannot parse is allowed: the guard never blocks on its own failure.
- The hook always exits 0, and prints only the deny decision or nothing.
- A push to any branch but main or master is allowed.
- In an MCP tool's input, only shell text is read: a field named command, cmd, script, shell
  or commands, or code whose language is a shell. Code in other languages is not judged.
"""

import json
import os
import pathlib
import re
import subprocess

PROTECTED = ("main", "master")
SHELL_FIELDS = {"command", "cmd", "script", "shell", "commands"}
SHELL_LANGUAGES = {"shell", "bash", "sh", "zsh"}
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# Words that may come before the command itself: shell keywords and wrappers.
PREFIXES = {"if", "then", "elif", "else", "while", "until", "do", "!", "{", "}", "time", "command",
            "builtin", "exec", "nohup", "sudo", "env"}
SHELLS = {"sh", "bash", "zsh", "dash"}
# git's own options that take the next word as their value.
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
PUSH_VALUE_OPTIONS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
DYNAMIC = "\x00"  # stands for the value of a $( ) or a backtick, which the guard cannot know
MAX_DEPTH = 3  # how deep `sh -c` and `eval` are read

LOSES_CHANGES = "it overwrites uncommitted changes, which git cannot bring back"
WHY = {
    "reset": "it throws away uncommitted changes, which git cannot bring back",
    "clean": "it deletes untracked files, which git cannot bring back",
    "branch": "it deletes a branch even when its commits are merged nowhere",
    "checkout": LOSES_CHANGES,
    "restore": LOSES_CHANGES + " (only `git restore --staged` is allowed)",
    "stash": "it deletes stashed work",
    "force": "a force push rewrites history on the remote, which others may have built on",
    "protected": "it pushes straight to {branch}; that is the developer's call, not the session's",
    "all": "it pushes every branch, main included",
    "delete": "it deletes a branch on the remote",
}


class Unparsable(ValueError):
    """The command is not shell the guard can read; it is then allowed."""


# ---------------------------------------------------------------- reading the shell text


class _Reader:
    """Splits shell text into simple commands, each a list of words. Best effort, not bash."""

    def __init__(self, text):
        self.text, self.i = text, 0
        self.commands, self.words, self.word = [], [], None
        self.quote, self.stack, self.heredocs, self.redirect = None, [], [], None

    def add(self, text):
        self.start_word()
        self.word.append(text)

    def start_word(self):
        if self.word is None:
            self.word = []

    def end_word(self):
        if self.word is None:
            return
        word, self.word = "".join(self.word), None
        if self.redirect == "heredoc" or self.redirect == "heredoc-tabs":
            self.heredocs.append((word, self.redirect == "heredoc-tabs"))
        elif self.redirect is None:
            self.words.append(word)
        self.redirect = None

    def end_command(self):
        self.end_word()
        self.redirect = None
        if self.words:
            self.commands.append(self.words)
        self.words = []

    def push(self, kind):
        self.stack.append((kind, self.words, self.word, self.quote, self.redirect))
        self.words, self.word, self.quote, self.redirect = [], None, None, None

    def pop(self):
        self.end_command()
        kind, self.words, self.word, self.quote, self.redirect = self.stack.pop()
        if kind != "group":
            self.add(DYNAMIC)
        return kind

    def skip_heredocs(self):
        lines = self.text[self.i:].split("\n")
        used = 0
        for delimiter, tabs in self.heredocs:
            while True:
                if used >= len(lines):
                    raise Unparsable("a heredoc never ends")
                line, used = lines[used], used + 1
                if (line.lstrip("\t") if tabs else line) == delimiter:
                    break
        self.heredocs = []
        self.i += sum(len(line) + 1 for line in lines[:used])

    def read(self):
        text, n = self.text, len(self.text)
        while self.i < n:
            c, nxt = text[self.i], text[self.i + 1:self.i + 2]
            if self.quote == "'":
                if c == "'":
                    self.quote = None
                else:
                    self.add(c)
                self.i += 1
            elif self.quote == '"':
                self.read_double_quoted(c, nxt)
            else:
                self.read_bare(c, nxt)
        if self.quote or self.stack:
            raise Unparsable("an unclosed quote, bracket or backtick")
        self.end_command()
        return self.commands

    def read_double_quoted(self, c, nxt):
        if c == "\\" and nxt and nxt in '$`"\\\n':
            if nxt != "\n":
                self.add(nxt)
            self.i += 2
        elif c == '"':
            self.quote = None
            self.i += 1
        elif c == "$" and nxt == "(":
            self.push("substitution")
            self.i += 2
        elif c == "`":
            self.backtick()
        else:
            self.add(c)
            self.i += 1

    def read_bare(self, c, nxt):
        text = self.text
        if c == "\\":
            if nxt and nxt != "\n":
                self.add(nxt)
            self.i += 2
            return
        self.i += 1
        if c in "'\"":
            self.quote = c
            self.start_word()
        elif c in " \t":
            self.end_word()
        elif c == "\n":
            self.end_command()
            if self.heredocs:
                self.skip_heredocs()
        elif c == "&" and nxt == ">":  # &> and &>>: a redirect, not a separator
            self.end_word()
            self.i += 2 if text[self.i + 1:self.i + 2] == ">" else 1
            self.redirect = "file"
        elif c in ";&|":
            self.end_command()
        elif c in "<>":
            self.read_redirect(c)
        elif c == "#" and self.word is None:
            end = text.find("\n", self.i)
            self.i = len(text) if end < 0 else end
        elif c == "$" and nxt == "(":
            self.push("substitution")
            self.i += 1
        elif c == "(":
            self.end_command()
            self.push("group")
        elif c == ")":
            if self.stack:
                self.pop()
            else:
                self.end_command()
        elif c == "`":
            self.i -= 1
            self.backtick()
        else:
            self.add(c)

    def read_redirect(self, c):
        """At `<` or `>`, already past it: drop a file descriptor number before it, and mark
        the next word as the redirect's target (or a heredoc's delimiter)."""
        if self.word is not None and "".join(self.word).isdigit():
            self.word = None
        else:
            self.end_word()
        rest = self.text[self.i:]
        if c == "<" and rest.startswith("<<"):
            self.i += 2
            self.redirect = "file"
        elif c == "<" and rest.startswith("<-"):
            self.i += 2
            self.redirect = "heredoc-tabs"
        elif c == "<" and rest.startswith("<"):
            self.i += 1
            self.redirect = "heredoc"
        else:
            if rest[:1] in (">", "&", "|"):
                self.i += 1
            self.redirect = "file"

    def backtick(self):
        if self.stack and self.stack[-1][0] == "backtick":
            self.pop()
        else:
            self.push("backtick")
        self.i += 1


def simple_commands(text):
    """Each simple command in `text` as a list of words. Raises Unparsable."""
    return _Reader(text).read()


# ---------------------------------------------------------------- judging one command


def short_flags(args):
    """Every letter of the short options in `args`, so `-xdf` gives x, d and f."""
    return {ch for a in args if re.fullmatch(r"-[A-Za-z]+", a) for ch in a[1:]}


def git_words(words):
    """(git's arguments, the -C folders) when `words` runs git, else None. Wrappers,
    assignments and git's own options such as `-C <dir>` and `-c k=v` are skipped."""
    i = 0
    while i < len(words) and (words[i] in PREFIXES or ASSIGNMENT.match(words[i])):
        i += 1
    if i >= len(words) or os.path.basename(words[i]) != "git":
        return None
    i, folders = i + 1, []
    while i < len(words) and words[i].startswith("-"):
        if words[i] in GIT_VALUE_OPTIONS:
            if words[i] == "-C" and i + 1 < len(words):
                folders.append(words[i + 1])
            i += 2
        else:
            i += 1
    return words[i:], folders


def inner_shell(words):
    """The text a `sh -c '...'` or `eval ...` runs, or None."""
    i = 0
    while i < len(words) and (words[i] in PREFIXES or ASSIGNMENT.match(words[i])):
        i += 1
    if i >= len(words):
        return None
    if words[i] == "eval":
        return " ".join(words[i + 1:])
    if os.path.basename(words[i]) in SHELLS:
        for j in range(i + 1, len(words) - 1):
            if re.fullmatch(r"-[a-z]*c[a-z]*", words[j]):
                return words[j + 1]
    return None


def judge_git(args, cwd, branch_of):
    """Why the git command `args` (after `git` and its options) is blocked, or None."""
    if not args:
        return None
    sub, rest = args[0], args[1:]
    letters = short_flags(rest)
    if sub == "reset" and "--hard" in rest:
        return WHY["reset"]
    if sub == "clean" and ("--force" in rest or "f" in letters) and not (
            "--dry-run" in rest or "n" in letters):
        return WHY["clean"]
    if sub == "branch" and ("D" in letters or (("--delete" in rest or "d" in letters)
                                               and ("--force" in rest or "f" in letters))):
        return WHY["branch"]
    if sub == "checkout" and ("." in rest or ("--" in rest and rest.index("--") < len(rest) - 1)):
        return WHY["checkout"]
    if sub == "restore":
        staged = "--staged" in rest or "S" in letters
        worktree = "--worktree" in rest or "W" in letters
        if not staged or worktree:
            return WHY["restore"]
    if sub == "stash" and next((a for a in rest if not a.startswith("-")), None) in ("drop", "clear"):
        return WHY["stash"]
    if sub == "push":
        return judge_push(rest, cwd, branch_of)
    return None


def judge_push(args, cwd, branch_of):
    letters, positional, i = short_flags(args), [], 0
    while i < len(args):
        a = args[i]
        if a in PUSH_VALUE_OPTIONS:
            i += 2
            continue
        if not a.startswith("-"):
            positional.append(a)
        i += 1
    if ("f" in letters or any(a == "--force" or a.startswith("--force-with-lease") or a == "--force-if-includes"
                              for a in args)):
        return WHY["force"]
    if "--delete" in args or "d" in letters:
        return WHY["delete"]
    if "--all" in args or "--mirror" in args or "--branches" in args:
        return WHY["all"]
    refspecs = positional[1:]
    for spec in refspecs:
        if spec.startswith("+"):
            return WHY["force"]
        if spec.startswith(":"):
            return WHY["delete"]
        if DYNAMIC in spec:
            continue  # a $( ) the guard cannot know: allowed
        target = spec.rsplit(":", 1)[-1].removeprefix("refs/heads/")
        if target in ("HEAD", "@"):
            target = branch_of(cwd) if cwd else None
        if target in PROTECTED:
            return WHY["protected"].format(branch=target)
    if not refspecs and cwd and "--tags" not in args:  # --tags alone pushes only tags
        current = branch_of(cwd)
        if current in PROTECTED:
            return WHY["protected"].format(branch=current)
    return None


def moved(cwd, words):
    """The folder after a `cd` or `pushd`; None when it cannot be known."""
    if cwd is None:
        return None
    target = words[1] if len(words) > 1 else "~"
    if DYNAMIC in target or "$" in target or target == "-":
        return None
    return cwd / os.path.expanduser(target)


def check(command, cwd=None, branch_of=None, depth=0):
    """Why `command` is blocked, as (the simple command, the reason), or None to allow it.
    `cwd` is the folder the command runs in; `branch_of(folder)` names the branch checked
    out there. Raises Unparsable when the text cannot be read."""
    branch_of = branch_of or current_branch
    cwd = pathlib.Path(cwd) if cwd else None
    for words in simple_commands(command):
        if words[0] in ("cd", "pushd"):
            cwd = moved(cwd, words)
            continue
        inner = inner_shell(words)
        if inner is not None and depth < MAX_DEPTH:
            found = check(inner, cwd, branch_of, depth + 1)
            if found:
                return found
            continue
        parsed = git_words(words)
        if parsed is None:
            continue
        args, folders = parsed
        where = cwd
        for folder in folders:
            where = where / os.path.expanduser(folder) if where and DYNAMIC not in folder else None
        reason = judge_git(args, where, branch_of)
        if reason:
            return " ".join(words).replace(DYNAMIC, "$(...)"), reason
    return None


def current_branch(folder):
    """The branch checked out in `folder`, or None (detached, not a repo, no git)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        r = subprocess.run(["git", "-C", str(folder), "symbolic-ref", "--short", "-q", "HEAD"],
                           capture_output=True, text=True, env=env, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return (r.stdout.strip() or None) if r.returncode == 0 else None


# ---------------------------------------------------------------- the hook


def deny_reason(command, why):
    shown = command if len(command) <= 200 else command[:197] + "..."
    return (f"Majles git guard blocked `{shown}`: {why}. If this is really wanted, ask the developer "
            "to run it themselves; do not look for another way around the guard.")


def shell_texts(value, depth=0):
    """Every piece of shell text in a tool's input: Bash's `command`, or another tool's
    shell field, a list of them, or `code` whose `language` is a shell. Searched four deep."""
    if depth > 4:
        return []
    if isinstance(value, list):
        return [t for item in value for t in shell_texts(item, depth + 1)]
    if not isinstance(value, dict):
        return []
    found = []
    for key, item in value.items():
        if key in SHELL_FIELDS and isinstance(item, str):
            found.append(item)
        elif key in SHELL_FIELDS and isinstance(item, list) and all(isinstance(i, str) for i in item):
            found.extend(item)
        elif key == "code" and isinstance(item, str) and str(value.get("language", "")).lower() in SHELL_LANGUAGES:
            found.append(item)
        else:
            found.extend(shell_texts(item, depth + 1))
    return found


def cmd_hook(stdin, branch_of=None):
    """The PreToolUse hook on Bash and on MCP tools. Prints a deny decision when a command is
    blocked; otherwise, and on any problem at all, prints nothing. Always returns 0."""
    try:
        event = json.loads(stdin.read() or "null")
        found = None
        for command in shell_texts(event["tool_input"]):
            if "git" in command:
                found = check(command, event.get("cwd"), branch_of)
                if found:
                    break
        if not found:
            return 0
    except Exception:  # noqa: BLE001  the guard never blocks on its own failure
        return 0
    if found:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": deny_reason(*found)}}))
    return 0
