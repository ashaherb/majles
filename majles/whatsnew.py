"""What changed for a project since its last sync, told from CHANGELOG.md.

`majles sync` opens with the CHANGELOG sections between the project's Majles version
and this one, each entry condensed to its bold lead sentence, then lists the steps
those entries leave to the developer, then the files. It also offers the one fix sync
can make safely in a file the project owns: the session-start hook, merged the way
`adopt` merges it (DECISIONS.md, entries 23 and 30).

How a CHANGELOG entry is read (MAINTAINING.md, "Writing a CHANGELOG entry"):

    - **The lead sentence, in bold.** The detail, wrapped over as many lines as it needs.
      Your step: what the developer does by hand, last in the entry, on its own line.

`## Unreleased` counts only when sync runs from a git checkout, whose HEAD may be ahead
of the last release; an installed package holds released versions only.
"""

import dataclasses
import re
import textwrap

CHANGELOG = "CHANGELOG.md"
STEP = "Your step:"
VERSION_FILE = "majles/__init__.py"  # at a commit before the rename it is missing: version not known
VERSION_LINE = re.compile(r"""^__version__\s*=\s*["']([^"']+)["']""", re.M)
RELEASE = re.compile(r"(\d+(?:\.\d+)*)(.*)")
SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
WIDTH = 92  # the width sync's output wraps at
NOT_RELEASED = "Not released yet"


@dataclasses.dataclass
class Entry:
    lead: str  # the bold lead, finished as a sentence
    steps: list  # the text after each `Your step:`, exactly as written


@dataclasses.dataclass
class Section:
    version: object  # a release number, or None for `## Unreleased`
    entries: list


@dataclasses.dataclass
class News:
    since: object  # the project's version, or None when it is not known
    sections: list  # the sections after `since`, newest first, each with entries

    @property
    def releases(self):
        """How many released versions the project has not synced to yet."""
        return sum(1 for s in self.sections if s.version is not None)


def release_key(version):
    """A sortable key for a release number such as 0.2.1 or 0.1.0rc2, or None. A
    pre-release sorts before its release: 0.1.0rc2 < 0.1.0."""
    m = RELEASE.fullmatch(version or "")
    if not m:
        return None
    numbers = tuple(int(n) for n in m.group(1).split("."))
    numbers += (0,) * (3 - len(numbers))
    return numbers, m.group(2) == "", m.group(2)


def lead_of(text):
    """The bold lead of an entry without its asterisks. A lead that ends in a colon ends
    there (`**Adopt sums up what X lacks:**` reads "Adopt sums up what X lacks."); any other
    lead that is not a whole sentence runs on to the end of the first sentence."""
    m = re.match(r"\*\*(.+?)\*\*", text)
    if not m:
        end = SENTENCE_END.search(text)
        return text[: end.end()] if end else text
    lead = m.group(1).strip()
    if lead.endswith((".", "!", "?")):
        return lead
    if lead.endswith(":"):
        return lead[:-1].rstrip() + "."
    rest = text[m.end():]
    end = SENTENCE_END.search(rest)
    return (lead + (rest[: end.end()] if end else rest)).strip()


def entry_of(lines):
    """An Entry from a list item's lines. Each `Your step:` line starts a step that runs to
    the next step or the end of the entry."""
    body, steps = [], []
    for line in lines:
        if line.startswith(STEP):
            steps.append(line[len(STEP):].strip())
        elif steps:
            steps[-1] += " " + line
        else:
            body.append(line)
    return Entry(lead_of(" ".join(body)), steps)


def parse(text):
    """The `## ` sections of a CHANGELOG, in file order, with their list entries. Prose and
    `###` headings end an entry and are not read; a heading that is neither `Unreleased`
    nor a release number is skipped with its entries."""
    sections, item, current = [], None, None

    def finish():
        if item is not None and current is not None:
            current.entries.append(entry_of(item))

    for line in text.splitlines():
        if line.startswith("## "):
            finish()
            item, title = None, line[3:].strip()
            if title.lower().startswith("unreleased"):
                current = Section(None, [])
            else:
                number = title.split(":")[0].split()[0] if title else ""
                current = Section(number, []) if release_key(number) else None
            if current is not None:
                sections.append(current)
        elif line.startswith("- "):
            finish()
            item = [line[2:].strip()]
        elif item is not None and line.startswith("  ") and line.strip():
            item.append(line.strip())
        else:
            finish()
            item = None
    finish()
    return sections


def between(sections, old, new, unreleased):
    """The sections later than release `old` and no later than `new`, with entries, plus
    `## Unreleased` when `unreleased` is true."""
    low, high = release_key(old), release_key(new)
    picked = []
    for s in sections:
        if s.version is None:
            keep = unreleased
        else:
            key = release_key(s.version)
            keep = low is not None and high is not None and low < key <= high
        if keep and s.entries:
            picked.append(s)
    return picked


def read(source, ref, path):
    """A file from the template source as text, or None. A file the source cannot give
    (an older commit, a package built without it) means "not known", never a failed sync."""
    try:
        return source.read(ref, path).decode("utf-8", errors="replace")
    except Exception:
        return None


def version_at(source, ref):
    """The Majles release number at `ref`: the package's own, or `__version__` at a commit."""
    if source.kind == "version":
        return ref
    m = VERSION_LINE.search(read(source, ref, VERSION_FILE) or "")
    return m.group(1) if m else None


def recorded_version(source, lock):
    """The release the project last synced to, or None when this source cannot tell."""
    if isinstance(lock.get("version"), str):
        return lock["version"]
    commit = lock.get("commit")
    if commit and source.kind == "commit" and source.has(commit):
        return version_at(source, commit)
    return None


def news(source, lock):
    """News for a project, or None when there is nothing to tell it from: this Majles has no
    CHANGELOG, or does not know its own version. Callers validate the lock first."""
    ref = source.current()
    text, installed = read(source, ref, CHANGELOG), version_at(source, ref)
    if text is None or installed is None or release_key(installed) is None:
        return None
    since = recorded_version(source, lock)
    if since is None or release_key(since) is None:
        return News(None, [])
    unreleased = source.kind == "commit" and lock.get("commit") != ref
    return News(since, between(parse(text), since, installed, unreleased))


def wrapped(text, first, rest):
    return textwrap.wrap(text, WIDTH, initial_indent=first, subsequent_indent=rest,
                         break_on_hyphens=False, break_long_words=False)


def told(found, heading, steps=()):
    """The lines sync prints under `heading`: each section's leads, then every step. Empty
    when there is nothing new and no step."""
    lines = []
    if found is not None and found.since is None:
        lines += wrapped(f"{heading}: not known, because this project's Majles version is not "
                         "recorded where this Majles can read it. CHANGELOG.md in the Majles "
                         "repository lists every release.", "  ", "    ")
    elif found is not None and found.sections:
        lines.append(f"  {heading}, since {found.since}:")
        for s in found.sections:
            lines.append(f"    {s.version or NOT_RELEASED}")
            for e in s.entries:
                lines += wrapped(f"- {e.lead}", "      ", "        ")
    steps = [st for s in (found.sections if found else []) for e in s.entries for st in e.steps] + list(steps)
    if steps:
        lines.append("  Steps only you can do:")
        for st in steps:
            lines += wrapped(f"- {st}", "    ", "      ")
    return lines


def done(found, steps=()):
    """The lines sync prints once more after --apply: the news and the steps, if any."""
    if (found is None or not found.sections) and not steps:
        return []
    return told(found, "Done. Here's what changed for you", steps)


def hook_offer(project, source, ref, actions):
    """(merged settings bytes or None, a step or None) for the session-start hook.

    When the project's own `.claude/settings.json` lacks the hook, sync offers adopt's
    merge, written only with --apply. A file it cannot merge safely becomes a step. A
    project still on an old name's hook is left to `majles migrate`."""
    from . import cli  # imported here: cli imports this module

    if any(action[1] == cli.SETTINGS for action in actions):
        return None, None  # sync already adds the template's copy
    src = next((s for _, kind, s, dest in source.manifest(ref) if dest == cli.SETTINGS), None)
    template = read(source, ref, src) if src else None
    if template is None:
        return None, None
    path = project / cli.SETTINGS
    ours = path.read_bytes() if path.is_file() else b"{}"
    if any(mark.encode() in ours for mark in cli.LEGACY_HOOK_MARKS):
        return None, None
    try:
        return cli.merge_session_hook(ours, template.encode("utf-8")), None
    except ValueError as e:
        return None, (f"Add Majles's hooks to `{cli.SETTINGS}` by hand: {e}, so sync left it alone. "
                      f"Copy the `SessionStart` and `UserPromptSubmit` entries from a new project's "
                      f"`{cli.SETTINGS}`.")
