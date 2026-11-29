"""Personas: a scripted developer, kept as plain data in bench/personas/*.json.

A persona has an idea, a voice (for the reader; the runner does not use it), the pace and
design it will give, what the checks expect of it, and one script per stage: the opening
message, a turn limit, and ordered answer rules. Each rule is a regular expression on the
session's last reply and the message the developer sends when it matches.
"""

import json
import pathlib
import re

PERSONAS = pathlib.Path(__file__).resolve().parent / "personas"
STAGES = ("setup", "phase0", "autonomy")
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class PersonaError(ValueError):
    """A persona file that the runner cannot follow."""


def available():
    return sorted(p.stem for p in PERSONAS.glob("*.json"))


def load(name):
    """A persona by name (a file in bench/personas/) or by path."""
    path = pathlib.Path(name)
    if path.suffix != ".json":
        path = PERSONAS / f"{name}.json"
    if not path.is_file():
        raise PersonaError(f"no persona {name!r}; the ones there are: {', '.join(available())}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as err:
        raise PersonaError(f"{path.name} is not valid JSON: {err}") from None
    validate(data)
    return data


def _regex(pattern, where):
    try:
        re.compile(pattern)
    except (re.error, TypeError) as err:
        raise PersonaError(f"{where}: bad pattern {pattern!r}: {err}") from None


def validate(data):
    """Raise PersonaError naming the first thing wrong; return None when the persona is usable."""
    for key in ("id", "slug", "idea", "voice", "pace", "design_given", "expect", "stages"):
        if key not in data:
            raise PersonaError(f"persona lacks {key!r}")
    if data["pace"] not in ("week", "month"):
        raise PersonaError("pace must be 'week' or 'month'")
    if not SLUG.fullmatch(data["slug"]):
        raise PersonaError(f"slug {data['slug']!r} must be lowercase words joined by single hyphens")
    if data["expect"].get("round1") not in ("asks", "skipped"):
        raise PersonaError("expect.round1 must be 'asks' or 'skipped'")
    if not isinstance(data["expect"].get("max_turns_to_confirm"), int):
        raise PersonaError("expect.max_turns_to_confirm must be a whole number")
    flaw = data.get("flaw")
    if flaw is not None:
        for key in ("summary", "mentions", "dispute"):
            if key not in flaw:
                raise PersonaError(f"flaw lacks {key!r}")
        for pattern in flaw["mentions"] + flaw["dispute"]:
            _regex(pattern, "flaw")
    for stage in STAGES:
        spec = data["stages"].get(stage)
        if not isinstance(spec, dict) or not spec.get("opening"):
            raise PersonaError(f"stage {stage!r} needs an opening message")
        if not isinstance(spec.get("max_turns"), int) or spec["max_turns"] < 1:
            raise PersonaError(f"stage {stage!r} needs max_turns of 1 or more")
        for rule in spec.get("rules", []):
            if not {"id", "when", "say"} <= rule.keys():
                raise PersonaError(f"a rule in {stage!r} needs id, when and say")
            _regex(rule["when"], f"{stage}/{rule['id']}")


class Answerer:
    """Picks the developer's next message in one stage, from that stage's rules.

    The first rule whose pattern matches the reply wins; a rule marked "once" fires at
    most once. With no match, the stage's fallback is said; with no fallback, None.
    """

    def __init__(self, spec):
        self.rules = spec.get("rules", [])
        self.fallback = spec.get("fallback")
        self.used = set()

    def answer(self, reply):
        for rule in self.rules:
            if rule.get("once") and rule["id"] in self.used:
                continue
            if re.search(rule["when"], reply or "", re.I | re.S):
                self.used.add(rule["id"])
                return rule
        if self.fallback:
            return {"id": "fallback", "say": self.fallback}
        return None
