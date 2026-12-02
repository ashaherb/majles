"""Other agent tools: the files Majles renders for them from the Claude files.

Majles is written for Claude Code. A project can also be worked on in other agent tools
(Codex CLI, Cursor, GitHub Copilot, Gemini CLI), which read other files. The Claude files
stay the one source (DECISIONS.md, entry 29): for each tool a project names, `majles`
renders the files that tool reads, and `majles sync` keeps them current.

Where to start: `ADAPTERS`, the table of tools and what each renders. A tool's own files
arrive as a renderer named in that tool's row. Each tool's file formats were checked against
its official docs page on 30 November 2026; README.md, "Using Majles with other tools", says
what each tool loses.

Invariants, each guarded by a test in test_tools.py:
- The project's tools live in the lock under "tools"; no key means Claude Code only, so a
  project made before this module sees no change.
- Every rendered file is recorded in the lock under "generated" with its digest, apart
  from the shared files under "files", so sync's handling of those is untouched.
- A rendered file that was edited, or existed before Majles rendered it, is a conflict:
  it is reported and never overwritten or removed, unless `--take` names it.
- A merged file (`MERGED`, Gemini's settings) is the project's own: sync adds Majles's
  entries to it and takes them out again, and never touches the rest.
- Rendered `AGENTS.md` stays under Codex's 32 KiB read limit.
"""

import collections
import json
import re

from . import core

TOOLS_KEY = "tools"  # lock key: the tools the project uses, "claude" always first
GENERATED = "generated"  # lock key: {path: digest} of every file rendered here
DEFAULT_TOOLS = ["claude"]
AGENTS_MD = "AGENTS.md"
# Codex stops reading the AGENTS.md chain at `project_doc_max_bytes`, 32 KiB by default
# (checked 29 November 2026; DECISIONS.md, entry 29).
CODEX_AGENTS_MD_MAX = 32 * 1024
SKILL_FILE = re.compile(r"\.claude/skills/([a-z0-9-]+)/SKILL\.md")
# The Agent Skills fields other tools read. Claude-only ones (`disable-model-invocation`,
# `argument-hint`, `context`, `hooks`, `model`, `allowed-tools`) are dropped.
PORTABLE_SKILL_FIELDS = ("name", "description", "license", "compatibility", "metadata")
AGENT_FILE = re.compile(r"\.claude/agents/([a-z0-9-]+)\.md")
CURSOR_RULE = ".cursor/rules/majles.mdc"
CURSOR_HOOKS = ".cursor/hooks.json"
COPILOT_INSTRUCTIONS = ".github/copilot-instructions.md"
COPILOT_HOOKS = ".github/hooks/majles.json"
# Claude Code's tool names and Copilot's alias for each, from the "Tool aliases" table of
# docs.github.com/en/copilot/reference/custom-agents-configuration (checked 30 November 2026).
# A Claude tool missing here is left out of the agent's list and named in its body instead.
COPILOT_TOOLS = {"Read": "read", "NotebookRead": "read", "Edit": "edit", "MultiEdit": "edit",
                 "Write": "edit", "NotebookEdit": "edit", "Glob": "search", "Grep": "search",
                 "Bash": "execute", "Task": "agent", "Agent": "agent", "WebSearch": "web",
                 "WebFetch": "web", "TodoWrite": "todo"}
# The key each tool's session-start hook reads its added context from (Cursor: cursor.com/docs/
# agent/hooks; Copilot: docs.github.com/en/copilot/reference/hooks-reference; both checked
# 30 November 2026). `majles check --for <tool>` prints it.
# Codex (developers.openai.com/codex/hooks) and Gemini CLI (geminicli.com/docs/hooks/reference),
# both checked 30 November 2026, read Claude Code's nested shape instead.
NESTED = "hookSpecificOutput"
HOOK_CONTEXT_KEY = {"cursor": "additional_context", "copilot": "additionalContext", "codex": NESTED,
                    "gemini": NESTED}
# Seconds, as the Claude Code hook in .claude/settings.json: enough for auto-update to upgrade
# majles and sync inside the hook. Codex allows up to its 600-second default; Gemini takes ms.
HOOK_TIMEOUT = 60
CODEX_AGENTS = ".codex/agents"
CODEX_HOOKS = ".codex/hooks.json"
# Codex runs a hook in the session's directory, which may be below the project root.
CODEX_PROJECT_DIR = '"$(git rev-parse --show-toplevel 2>/dev/null || pwd)"'
GEMINI_AGENTS = ".gemini/agents"
GEMINI_SETTINGS = ".gemini/settings.json"
GEMINI_DEFAULT_CONTEXT = "GEMINI.md"  # what Gemini reads when `context.fileName` is unset
# Claude Code's tool names and Gemini CLI's, from geminicli.com/docs/reference/tools (checked
# 30 November 2026). Agent and Task have none: a Gemini subagent cannot start another.
GEMINI_TOOLS = {"Read": ["read_file", "read_many_files"], "NotebookRead": ["read_file"],
                "Edit": ["replace"], "MultiEdit": ["replace"], "Write": ["write_file"],
                "Glob": ["glob", "list_directory"], "Grep": ["grep_search"],
                "Bash": ["run_shell_command"], "WebSearch": ["google_web_search"],
                "WebFetch": ["web_fetch"], "TodoWrite": ["write_todos"], "AskUserQuestion": ["ask_user"],
                "Skill": ["activate_skill"]}

Template = collections.namedtuple("Template", "source ref entries")  # entries: the modules that are on


# ---------------------------------------------------------------- reading the source


def frontmatter(text):
    """(fields, body) of a Markdown file with a `---` block: fields maps each top-level key
    to its raw lines, continuation lines included, so a value is copied exactly as written."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---\n", 3)
    if end < 0:
        return {}, text
    fields, key = {}, None
    for line in text[4:end].splitlines():
        match = re.match(r"([A-Za-z][\w-]*):", line)
        if match:
            key = match.group(1)
            fields[key] = [line]
        elif key is not None:
            fields[key].append(line)
    return fields, text[end + 5:]


def value(fields, key):
    lines = fields.get(key)
    return lines[0].split(":", 1)[1].strip().strip("\"'") if lines else ""


def title(text):
    return next((line[2:].strip() for line in text.splitlines() if line.startswith("# ")), "")


def read(t, src):
    return t.source.read(t.ref, src).decode("utf-8")


def generated_line(sources):
    return (f"Generated by Majles from {sources}. Edit the source, not this file: `majles sync` "
            "rewrites it, and reports an edit here as a conflict it leaves alone. To keep your "
            "own version instead, run `majles detach <this file>`.")


def header(sources):
    return f"<!-- {generated_line(sources)} -->\n"


def team(t):
    """(name, dest, fields, body) of each role that is on, by name."""
    for _, _, src, dest in sorted(t.entries, key=lambda e: e[3]):
        match = AGENT_FILE.fullmatch(dest)
        if match:
            yield (match.group(1), dest, *frontmatter(read(t, src)))


def claude_tools(fields):
    return [n.strip() for n in value(fields, "tools").split(",") if n.strip()]


# ---------------------------------------------------------------- renderers
#
# Each takes a Template and returns {project path: bytes}.


def rule_list(t):
    """One line per rule that is on: its path and its title."""
    rules = sorted((dest, src) for _, _, src, dest in t.entries
                   if dest.startswith(".claude/rules/") and dest.endswith(".md"))
    return "\n".join(f"- `{dest}`: {title(read(t, src))}" for dest, src in rules) + "\n"


def check_command(tool, project_dir):
    """The shell command a tool's session-start hook runs: `majles check` in that tool's output
    format, quiet and exit 0 whatever happens, so a missing or old majles never breaks a session."""
    check = f"check --for {tool} {project_dir} 2>/dev/null"
    return (f"if command -v majles >/dev/null 2>&1; then majles {check}; "
            f"elif python3 -c 'import majles' >/dev/null 2>&1; then python3 -m majles {check}; fi; exit 0")


def as_json(data):
    return (json.dumps(data, indent=2) + "\n").encode("utf-8")


def render_agents_md(t):
    """AGENTS.md, which every tool reads: where to start, the rules, the team and its limits,
    and the skills. It points to CLAUDE.md rather than copying it: the status there changes
    with every milestone, and a copy would go stale until the next sync."""
    agents, skills = [], []
    for _, _, src, dest in sorted(t.entries, key=lambda e: e[3]):
        if dest.startswith(".claude/agents/") and dest.endswith(".md"):
            fields, _ = frontmatter(read(t, src))
            agents.append(f"- `{value(fields, 'name')}` (`{dest}`): {value(fields, 'tools')}")
        elif SKILL_FILE.fullmatch(dest):
            fields, _ = frontmatter(read(t, src))
            skills.append(f"- `{SKILL_FILE.fullmatch(dest).group(1)}`: {value(fields, 'description')}")
    parts = [header("`.claude/rules/`, `.claude/agents/` and `.claude/skills/`") + "# Working in this project\n",
             "This project runs on Majles: an agent team, working rules and a decision log, written "
             "for Claude Code. This file carries them to other agent tools that read `AGENTS.md`. "
             "Claude Code reads `CLAUDE.md` instead.\n",
             "## Start here\n",
             "1. Read `CLAUDE.md` in full before any work. It is the project's orientation and status: "
             "the product, who it is for, the non-negotiables, the current phase and the one **Next:** "
             "line. It is not copied here, so the two never disagree.\n"
             "2. Read every rule below before your first change. Claude Code loads them into every "
             "session by itself; your tool does not, so read them yourself. They bind you exactly as "
             "they bind Claude Code.\n"
             "3. Where a rule names a Claude Code feature (the `Agent` tool, a subagent, a question "
             "tool, a session-start hook), use your tool's equivalent, or do the step by hand and say so.\n",
             "## The rules\n", rule_list(t)]
    if agents:
        parts += ["## The team\n",
                  "The roles are in `.claude/agents/`. When you act as one, or hand work to one, read "
                  "its file and work as it says. Each role may use only the tools listed after it. "
                  "Claude Code enforces that list; your tool may not, so keep to it yourself.\n",
                  "\n".join(agents) + "\n"]
    if skills:
        parts += ["## Skills\n", "Mirrored in `.agents/skills/`, from `.claude/skills/`.\n",
                  "\n".join(skills) + "\n"]
    return {AGENTS_MD: "\n".join(parts).encode("utf-8")}


def render_skills(t):
    """Each skill at `.agents/skills/<name>/SKILL.md`, the path other tools read, with only
    the portable frontmatter. A skill Claude Code keeps from starting itself says so in words."""
    out = {}
    for _, _, src, dest in t.entries:
        match = SKILL_FILE.fullmatch(dest)
        if not match:
            continue
        name = match.group(1)
        fields, body = frontmatter(read(t, src))
        kept = {k: fields[k] for k in PORTABLE_SKILL_FIELDS if k in fields}
        kept.setdefault("name", [f"name: {name}"])  # the standard requires it; Claude reads the folder
        front = "\n".join(line for k in PORTABLE_SKILL_FIELDS if k in kept for line in kept[k])
        note = ""
        if value(fields, "disable-model-invocation") == "true":
            note = ("**Started by the developer only.** Never start this skill on your own. Claude "
                    "Code enforces that; here it rests on these words.\n\n")
        out[f".agents/skills/{name}/SKILL.md"] = (
            f"---\n{front}\n---\n{header(f'`{dest}`')}\n{note}{body.lstrip(chr(10))}").encode("utf-8")
    return out


def render_cursor_rule(t):
    """`.cursor/rules/majles.mdc`, always applied: Cursor reads `CLAUDE.md`, `AGENTS.md` and
    `.claude/agents/` itself, but not `.claude/rules/`, so this puts the rules in every chat."""
    text = ("---\nalwaysApply: true\n---\n" + header("`.claude/rules/`") + "\n# The project's rules\n\n"
            "Read `CLAUDE.md` before any work. Before your first change, read every rule below: Cursor "
            "does not load `.claude/rules/` by itself, and they bind you as they bind Claude Code. "
            "`AGENTS.md` lists the team and the skills.\n\n" + rule_list(t))
    return {CURSOR_RULE: text.encode("utf-8")}


def render_cursor_hook(t):
    """`.cursor/hooks.json`: the session-start notice. Cursor runs project hooks from the project
    root and fires `sessionStart` without waiting for it, so a slow check never holds a chat."""
    hook = {"command": check_command("cursor", '"${CURSOR_PROJECT_DIR:-.}"'), "timeout": HOOK_TIMEOUT}
    return {CURSOR_HOOKS: as_json({"version": 1, "hooks": {"sessionStart": [hook]}})}


def render_copilot_agents(t):
    """Each role at `.github/agents/<name>.agent.md`. Copilot enforces a `tools` list, so the
    Claude names are mapped to its aliases. `model` is left out: Copilot takes its own model
    names, and which of them matches Claude Code's `opus` or `sonnet` is not confirmed, so the
    agent inherits the default model and the body names the one Claude Code uses."""
    out = {}
    for name, dest, fields, body in team(t):
        front = [f"name: {name}", *fields.get("description", [f"description: The {name} role."])]
        claude, notes = claude_tools(fields), []
        if claude:
            mapped = list(dict.fromkeys(COPILOT_TOOLS[n] for n in claude if n in COPILOT_TOOLS))
            front.append(f"tools: {json.dumps(mapped)}")
            notes.append(f"In Claude Code this role may use only {', '.join(claude)}; here that is "
                         f"{', '.join(mapped) or 'no tools'}.")
            unknown = [n for n in claude if n not in COPILOT_TOOLS]
            if unknown:
                notes.append(f"Copilot has no tool matching {', '.join(unknown)}; do that step by hand.")
        if value(fields, "model"):
            notes.append(f"Claude Code runs it on `{value(fields, 'model')}`; pick the closest model in Copilot.")
        note = f"**{' '.join(notes)}**\n\n" if notes else ""
        text = f"---\n{chr(10).join(front)}\n---\n{header(f'`{dest}`')}\n{note}{body.lstrip(chr(10))}"
        out[f".github/agents/{name}.agent.md"] = text.encode("utf-8")
    return out


def render_copilot_instructions(t):
    """`.github/copilot-instructions.md`, which every Copilot surface reads: a pointer to
    `AGENTS.md`, so the two never disagree."""
    text = (header("`AGENTS.md`") + "\n# Working in this project\n\n"
            "Read `AGENTS.md` at the project root before any work, and do what it says: read `CLAUDE.md`, "
            "then every rule it lists in `.claude/rules/`. The team's roles are in `.github/agents/`.\n")
    return {COPILOT_INSTRUCTIONS: text.encode("utf-8")}


def render_copilot_hook(t):
    """`.github/hooks/majles.json`: the session-start notice, for Copilot CLI and the cloud
    agent. Unix only: a Windows entry would need a `powershell` command, not written yet."""
    hook = {"type": "command", "bash": check_command("copilot", "."), "cwd": ".", "timeoutSec": HOOK_TIMEOUT}
    return {COPILOT_HOOKS: as_json({"version": 1, "hooks": {"sessionStart": [hook]}})}


def toml_string(text, multiline=False):
    """`text` as a TOML basic string, with each backslash and each control character escaped.
    Multi-line keeps its newlines and plain quotes, for a reader of the file, and escapes only the
    quotes that could close it: all but two of any run of three or more, and any at the end."""
    keep = "\n\t" if multiline else "\t"
    out = "".join(c if c in keep or (c >= " " and c != "\x7f") else f"\\u{ord(c):04x}"
                  for c in text.replace("\\", "\\\\"))
    if not multiline:
        return '"' + out.replace('"', '\\"') + '"'
    out = re.sub(r'"(?="")', r'\\"', out)
    out = re.sub(r'"+$', lambda m: '\\"' * len(m.group()), out)
    return f'"""\n{out}"""'


def limits_in_words(claude):
    """What a role must not do, said in words, for a tool that cannot hold it to `claude`."""
    words = []
    if not {"Write", "Edit", "MultiEdit"} & set(claude):
        words.append("Do not create or change files.")
    if "Bash" not in claude:
        words.append("Run shell commands only to read and search, never to change anything.")
    if not {"WebSearch", "WebFetch"} & set(claude):
        words.append("Do not search or fetch from the web.")
    return " ".join(words)


def render_codex_agents(t):
    """Each role at `.codex/agents/<name>.toml`, with the three fields Codex requires. Codex has
    no per-agent tool list, so the role's limit is said in words. `model` is left out: Claude
    is reachable in Codex only through a gateway the user sets up, so the agent inherits the
    session's model and the instructions name the one Claude Code uses. The docs' examples
    name agents with underscores and never say a hyphen works, so hyphens become underscores
    (`100x-engineer` is `100x_engineer` here)."""
    out = {}
    for role, dest, fields, body in team(t):
        name = role.replace("-", "_")
        claude, notes = claude_tools(fields), []
        if claude:
            notes.append(f"In Claude Code this role may use only {', '.join(claude)}. Codex cannot hold "
                         f"a custom agent to a tool list, so keep to it yourself. {limits_in_words(claude)}")
        if value(fields, "model"):
            notes.append(f"Claude Code runs it on `{value(fields, 'model')}`; here it runs on the session's model.")
        note = f"**{' '.join(notes).strip()}**\n\n" if notes else ""
        text = (f"# {generated_line(f'`{dest}`')}\n"
                f"name = {toml_string(name)}\n"
                f"description = {toml_string(value(fields, 'description') or f'The {role} role.')}\n"
                f"developer_instructions = {toml_string(note + body.lstrip(chr(10)), multiline=True)}\n")
        out[f"{CODEX_AGENTS}/{name}.toml"] = text.encode("utf-8")
    return out


def render_codex_hook(t):
    """`.codex/hooks.json`: the session-start notice. Codex skips a project hook until the user
    trusts it in `/hooks`, and again after it changes."""
    hook = {"type": "command", "command": check_command("codex", CODEX_PROJECT_DIR),
            "timeout": HOOK_TIMEOUT, "statusMessage": "Checking for Majles updates"}
    return {CODEX_HOOKS: as_json({"hooks": {"SessionStart": [{"hooks": [hook]}]}})}


def render_gemini_agents(t):
    """Each role at `.gemini/agents/<name>.md`. Gemini enforces a `tools` list, so the Claude
    names are mapped to its tool names. `model` is left out: Gemini CLI runs Gemini models only."""
    out = {}
    for name, dest, fields, body in team(t):
        description = value(fields, "description") or f"The {name} role."
        front = [f"name: {name}", f"description: {json.dumps(description, ensure_ascii=False)}"]
        claude, notes = claude_tools(fields), []
        if claude:
            mapped = list(dict.fromkeys(g for n in claude for g in GEMINI_TOOLS.get(n, [])))
            front.append(f"tools: {json.dumps(mapped)}")
            notes.append(f"In Claude Code this role may use only {', '.join(claude)}; here that is "
                         f"{', '.join(mapped) or 'no tools'}.")
            unknown = [n for n in claude if n not in GEMINI_TOOLS]
            if unknown:
                notes.append(f"Gemini CLI has no tool matching {', '.join(unknown)}; do that step by hand.")
        if value(fields, "model"):
            notes.append(f"Claude Code runs it on `{value(fields, 'model')}`; here it runs on the session's model.")
        note = f"**{' '.join(notes)}**\n\n" if notes else ""
        text = f"---\n{chr(10).join(front)}\n---\n{header(f'`{dest}`')}\n{note}{body.lstrip(chr(10))}"
        out[f"{GEMINI_AGENTS}/{name}.md"] = text.encode("utf-8")
    return out


def gemini_hook():
    """The session-start hook in `.gemini/settings.json`. Gemini's timeout is in milliseconds,
    and `name` lets the developer turn it off with `/hooks disable majles-check`."""
    return {"name": "majles-check", "type": "command", "timeout": HOOK_TIMEOUT * 1000,
            "command": check_command("gemini", '"${GEMINI_PROJECT_DIR:-.}"')}


def is_ours(hook):
    return core.HOOK_MARK in str(hook.get("command", ""))


def load_settings(data):
    try:
        settings = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("it is not valid JSON") from None
    core.session_hooks(settings)  # ValueError unless an object with hooks in the usual shape
    context = settings.get("context", {})
    if not isinstance(context, dict):
        raise ValueError("its `context` is not an object")
    names = context.get("fileName", [])
    if not (isinstance(names, str) or isinstance(names, list) and all(isinstance(n, str) for n in names)):
        raise ValueError("its `context.fileName` is not a name or a list of names")
    return settings


def take_out_hook(settings):
    """Remove Majles's session-start hook, and any group or key that leaves empty."""
    hooks = settings.get("hooks", {})
    kept = []
    for group in hooks.get("SessionStart", []):
        rest = [h for h in group.get("hooks", []) if not is_ours(h)]
        if len(rest) == len(group.get("hooks", [])):
            kept.append(group)
        elif rest:
            kept.append({**group, "hooks": rest})
    if kept:
        hooks["SessionStart"] = kept
    else:
        hooks.pop("SessionStart", None)
        if not hooks:
            settings.pop("hooks", None)


def dump_settings(settings):
    return (json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def merge_gemini_settings(data, replace=False):
    """The project's `.gemini/settings.json` (bytes) with Majles's two entries added: `AGENTS.md`
    among the files Gemini reads (`context.fileName`, keeping the ones there, or Gemini's default
    `GEMINI.md`), and the session-start hook. Every other entry stays. `replace` swaps an older
    hook of Majles's for the current one; without it, one already there is left as it is.
    ValueError when the file cannot be merged safely (geminicli.com/docs/reference/configuration,
    checked 30 November 2026)."""
    settings = load_settings(data)
    context = settings.setdefault("context", {})
    names = context.get("fileName", GEMINI_DEFAULT_CONTEXT)
    names = [names] if isinstance(names, str) else names
    if AGENTS_MD not in names:
        context["fileName"] = [AGENTS_MD, *names]
    if replace:
        take_out_hook(settings)
    if not any(is_ours(h) for g in core.session_hooks(settings) for h in g.get("hooks", [])):
        # Gemini matches a lifecycle event by exact string; "*" matches every way a session starts.
        group = {"matcher": "*", "hooks": [gemini_hook()]}
        settings.setdefault("hooks", {}).setdefault("SessionStart", []).append(group)
    return dump_settings(settings)


def unmerge_gemini_settings(data):
    """The project's `.gemini/settings.json` with Majles's entries taken out, or None when
    nothing else is left in it. ValueError when the file cannot be read safely."""
    settings = load_settings(data)
    take_out_hook(settings)
    context = settings.get("context")
    if context is not None:
        names = context.get("fileName")
        if isinstance(names, list) and AGENTS_MD in names:
            names = [n for n in names if n != AGENTS_MD]
            if names in ([], [GEMINI_DEFAULT_CONTEXT]):
                context.pop("fileName")
            else:  # one name left goes back to a plain string, the form merge found it in
                context["fileName"] = names[0] if len(names) == 1 else names
        if not context:
            settings.pop("context")
    return dump_settings(settings) if settings else None


def render_gemini_settings(t):
    """`.gemini/settings.json` for a project that has none; `plan` merges into one that does."""
    return {GEMINI_SETTINGS: merge_gemini_settings(b"{}")}


# Rendered files that are the project's own, with Majles's entries merged in: path -> (merge,
# unmerge). Sync adds and takes out only those entries, so an edit elsewhere is never a conflict.
MERGED = {GEMINI_SETTINGS: (merge_gemini_settings, unmerge_gemini_settings)}
UNMERGE = "unmerge"  # the note on an "update" that takes Majles's entries out of a merged file


def session_notice(tool, context):
    """The JSON `majles check --for <tool>` prints: `context` under the key that tool reads, or
    in Claude Code's nested shape for the tools that read that."""
    if not context:
        return {}
    if HOOK_CONTEXT_KEY[tool] == NESTED:
        return {NESTED: {"hookEventName": "SessionStart", "additionalContext": context}}
    return {HOOK_CONTEXT_KEY[tool]: context}


# ---------------------------------------------------------------- the table

Tool = collections.namedtuple("Tool", "title renders pending")
SHARED = (render_agents_md, render_skills)  # the cross-tool files, rendered once for any tool that needs them

# The name a project uses, then the tool's name, its renderers, and why its own files are
# not built yet ("" once they are).
ADAPTERS = {
    "claude": Tool("Claude Code", (), ""),  # the source: renders nothing
    "codex": Tool("OpenAI Codex CLI", SHARED + (render_codex_agents, render_codex_hook), ""),
    # Cursor reads CLAUDE.md, AGENTS.md and .claude/agents/ itself: it needs only the rules and the hook.
    "cursor": Tool("Cursor", SHARED + (render_cursor_rule, render_cursor_hook), ""),
    "copilot": Tool("GitHub Copilot", SHARED + (render_copilot_agents, render_copilot_instructions,
                                                render_copilot_hook), ""),
    # Gemini CLI, not Antigravity CLI, which Google moved individual plans to in June 2026
    # (DECISIONS.md, entry 38; Antigravity is issue #46).
    "gemini": Tool("Gemini CLI", SHARED + (render_gemini_agents, render_gemini_settings), ""),
}


# ---------------------------------------------------------------- the project's list


def parse(names):
    """The tools named in `names` (a comma-separated string or a list), checked, deduplicated,
    with claude first: its files are the source the others are rendered from."""
    if isinstance(names, str):
        names = names.split(",")
    chosen = []
    for name in (n.strip().lower() for n in names):
        if name and name not in ADAPTERS:
            raise core.MajlesError(f"no tool named {name!r}. Choose from: {', '.join(ADAPTERS)}")
        if name and name not in chosen:
            chosen.append(name)
    return ["claude"] + [n for n in chosen if n != "claude"]


def of(lock):
    return list(lock.get(TOOLS_KEY, DEFAULT_TOOLS))


def notes(names):
    return [f"{n}: accepted, but {ADAPTERS[n].pending}. It gets the shared files only."
            for n in names if ADAPTERS[n].pending]


def template(source, ref, lock):
    return Template(source, ref, [e for e in source.manifest(ref) if e[0] in lock["modules"]])


def rendered(t, names):
    """{path: bytes} of every file the named tools need, each rendered once."""
    out = {}
    for render in dict.fromkeys(r for n in names for r in ADAPTERS[n].renders):
        out.update(render(t))
    return out


# ---------------------------------------------------------------- new and sync


def render_new(source, ref, project, lock):
    """Write the rendered files into a new project and record them in the lock."""
    files = rendered(template(source, ref, lock), of(lock))
    for dest, data in files.items():
        core.inside(project, dest)
        core.write(project, dest, data)
        lock.setdefault(GENERATED, {})[dest] = core.digest(data)


def plan(source, project, lock, ref, take=()):
    """(actions, conflicts) for the rendered files, in the shape cli.plan_sync returns."""
    recorded, names = lock.get(GENERATED, {}), of(lock)
    if not recorded and names == DEFAULT_TOOLS:
        return [], []  # Claude Code only, and nothing rendered before: nothing to read
    detached = set(lock.get("detached", []))
    wanted = {d: v for d, v in rendered(template(source, ref, lock), names).items() if d not in detached}
    for dest in [*wanted, *recorded]:
        core.inside(project, dest)  # refuse an unsafe path before anything is read or written
    actions, conflicts = [], []
    for dest, new in wanted.items():
        p, was = project / dest, recorded.get(dest)
        if not p.exists():
            if was is None or dest in take:
                actions.append(("add", dest, new, None))
            else:
                conflicts.append((dest, core.DELETED_HERE))
            continue
        data = p.read_bytes()
        current = core.digest(data)
        if dest in MERGED:
            merged = merge_into(dest, data, new, replace=current == was, take=dest in take, conflicts=conflicts)
            if merged is None:
                continue
            if merged != data:
                actions.append(("update", dest, merged, None))
            elif was != current:
                actions.append(("track", dest, data, None))
            continue
        if current == core.digest(new):
            if was != current:
                actions.append(("track", dest, new, None))
        elif dest in take or (was is not None and current == was):
            actions.append(("update", dest, new, None))
        else:
            why = "exists here but was not made by Majles" if was is None else "edited in this project"
            conflicts.append((dest, why))
    for dest, was in recorded.items():
        if dest in wanted or dest in detached:
            continue
        p = project / dest
        if not p.exists():
            actions.append(("forget", dest, None, None))
        elif dest in MERGED:
            actions += take_out_of(dest, p.read_bytes(), dest in take, conflicts)
        elif core.digest(p.read_bytes()) == was or dest in take:
            actions.append(("remove", dest, None, None))
        else:
            conflicts.append((dest, "no tool needs it any more, but it was edited here"))
    return actions, conflicts


def merge_into(dest, data, new, replace, take, conflicts):
    """A merged file's next content: Majles's entries merged into the project's `data`, replacing
    an older hook of Majles's only when the file is as Majles last wrote it. None, with a
    conflict, when it cannot be merged; `--take` then puts Majles's own file (`new`) in its place."""
    try:
        return MERGED[dest][0](data, replace=replace or take)
    except ValueError as e:
        if take:
            return new
        conflicts.append((dest, f"Majles's entries cannot be merged into it, because {e}"))
        return None


def take_out_of(dest, data, take, conflicts):
    """The actions that take Majles's entries out of a merged file no tool needs any more."""
    try:
        rest = MERGED[dest][1](data)
    except ValueError as e:
        if take:
            return [("remove", dest, None, None)]
        conflicts.append((dest, f"no tool needs it any more, but Majles's entries cannot be taken out, because {e}"))
        return []
    if rest is None:
        return [("remove", dest, None, None)]  # nothing of the project's own was in it
    if rest == data:
        return [("forget", dest, None, None)]  # Majles's entries are already gone: keep the file
    return [("update", dest, rest, UNMERGE)]


def apply(project, lock, actions):
    """Carry out plan()'s actions and record them in the lock. An "update" noted UNMERGE writes
    the file and stops recording it: what is left is the project's own."""
    generated = lock.setdefault(GENERATED, {})
    for action, dest, data, note in actions:
        if action in ("add", "update", "track"):
            if action != "track":
                core.write(project, dest, data)
            if note == UNMERGE:
                generated.pop(dest, None)
            else:
                generated[dest] = core.digest(data)
        elif action in ("remove", "forget"):
            (project / dest).unlink(missing_ok=True)
            generated.pop(dest, None)
            prune(project, (project / dest).parent)
    if not generated:
        lock.pop(GENERATED)


def prune(project, folder):
    """Remove folders a removal left empty, up to the project."""
    while folder != project and project in folder.parents and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


# ---------------------------------------------------------------- `majles tools`


def cmd_tools(bp, project, action=None, name=None):
    lock = core.load_lock(project)
    names = of(lock)
    if action is None:
        source = core.as_source(bp)
        t = template(source, source.current(), lock)
        print(f"{project.name} uses: {', '.join(names)}")
        for n in names:
            files = sorted(rendered(t, [n]))
            shown = ", ".join(files) if files else "the source; renders nothing"
            print(f"  {n:<8} {ADAPTERS[n].title}: {shown}")
        for note in notes(names):
            print(f"  {note}")
        print(f"Change it with `{core.SELF} tools add|remove <name>`. Choose from: {', '.join(ADAPTERS)}")
        return 0
    if not name:
        raise core.MajlesError(f"name the tool to {action}: {', '.join(ADAPTERS)}")
    name = parse([name])[-1]
    if name == "claude":
        raise core.MajlesError("claude cannot be added or removed: its files are the source "
                              "the other tools' files are rendered from")
    if (name in names) == (action == "add"):
        print(f"{name} is already {'on' if action == 'add' else 'off'}.")
        return 0
    lock[TOOLS_KEY] = names + [name] if action == "add" else [n for n in names if n != name]
    core.save_lock(project, lock)
    print(f"{name} is {'on' if action == 'add' else 'off'}.")
    for note in notes([name] if action == "add" else []):
        print(f"  {note}")
    print(f"Preview its files with `{core.SELF} sync`, then write them with `{core.SELF} sync --apply`.")
    return 0
