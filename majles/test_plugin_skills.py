"""Tests for the plugin's skills and agents.   python3 -m unittest majles/test_plugin_skills.py

Claude picks a skill from its `description`, so a description that misses the words a user
types, or reads like another skill's, sends a request to the wrong skill. These tests are
a free, deterministic stand-in for that choice: they score sample requests against every
description with TF-IDF over stemmed words, and check the right skill comes first. They
call no model. The real check is `claude plugin eval` on `plugin/evals/`, which does, and
so runs only by hand.

A new skill needs a line in TYPED_ONLY or not, and its samples in ROUTES.
"""

import math
import pathlib
import re
import sys
import unittest
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles.tools import frontmatter, value  # noqa: E402

PLUGIN = pathlib.Path(__file__).resolve().parent.parent / "plugin"

# Skills that start only when typed: their SKILL.md sets `disable-model-invocation: true`.
TYPED_ONLY = {"attempts", "catch-up", "handoff", "help", "lessons", "plain", "ship-check", "wizard"}

# What a user might type, and the skill it should reach. At least 3 per skill, and 6 for a
# skill the model may start on its own, since only those are routed by the description.
ROUTES = {
    "edit": [
        "unslop this draft",
        "this PR description sounds like AI, fix it",
        "make this post sound human",
        "de-AI this paragraph and cut the filler",
        "tighten the writing in docs/setup.md",
        "deslop my release notes",
    ],
    "lessons": [
        "we keep making the same mistake, turn it into a check",
        "find mistakes the agent repeats and add a lint rule for them",
        "make this recurring bug impossible to reintroduce with a test",
    ],
    "interview": [
        "interview me about this migration plan before I start",
        "grill this plan and ask me questions first",
        "before we start, ask me what you need to know",
        "help me pin down what this feature should do",
        "I have a vague request for a cache layer, sharpen it with questions",
        "what questions should I answer before work starts on this",
    ],
    "review": [
        "review my changes",
        "check this PR for problems",
        "is this right? review the diff",
        "review the plan before I build it",
        "find what is wrong in this branch",
        "look over pull request 42 and tell me what is wrong",
    ],
    "diagnose": [
        "debug this, the build is broken",
        "why does this test fail",
        "this test is flaky, it fails one run in ten",
        "it worked yesterday and now the login returns 500",
        "here is the error: TypeError undefined is not a function",
        "track down the bug that crashes the nightly job",
    ],
    "why": [
        "why is this function like this",
        "who decided to retry three times here",
        "what's the history of this file",
        "why was this flag added",
        "is this check safe to remove",
        "explain why this code takes a lock, from the git history",
    ],
    "prototype": [
        "prototype this before we commit to it",
        "do a quick spike on websockets",
        "quick experiment to see if sqlite can handle our write load",
        "try it before we decide between the two libraries",
        "would this approach be fast enough for a million rows",
        "build some throwaway code to answer whether streaming works",
    ],
    "handoff": [
        "write a handoff note for the next session",
        "I'm stopping for today, leave a note so a fresh session can pick this up",
        "save what is done and what is next so I can continue tomorrow",
    ],
    "catch-up": [
        "what changed since Monday",
        "what waits on me",
        "catch me up on this repo since the last handoff",
    ],
    "help": [
        "which majles skill should I use",
        "show me the guide to the majles work commands",
        "which skill fits this situation",
    ],
    "ship-check": [
        "is this ready to merge",
        "go or no-go on this branch before it merges",
        "ship it? draft the pull request description too",
        "how would we roll this back, is there a one-way door",
    ],
    "plain": [
        "explain that simply",
        "say that again in plain English for my manager",
        "rewrite your last answer for a reader outside the work",
    ],
    "wizard": [
        "walk me through the manual setup",
        "write me a script for setting the CI secret myself",
        "I need to create a credential in the dashboard, guide me step by step",
    ],
    "attempts": [
        "best of three on this refactor",
        "give me several tries at the parser fix and compare them",
        "run independent attempts in separate worktrees and keep the best",
    ],
}

# The share of samples whose skill must rank first. Word overlap is a crude reader, so a
# few borderline samples may miss (51 of 52 hit in December 2026); a skill that loses most
# of its samples fails anyway, because those misses add up past 10%.
MIN_ROUTED = 0.90

# The most two descriptions may share, as the cosine of their TF-IDF vectors. Measured in
# December 2026: the closest pair of the twelve is catch-up and handoff at 0.28 (one reads
# the note the other writes), the median pair 0.07, and a copy of one description with
# three words changed 0.96. 0.35 leaves room above the closest honest pair for small
# rewording, and fails a description that repeats another's wording, the overlap that
# sends a request to the wrong skill.
MAX_SIMILARITY = 0.35

# Words too common to tell skills apart. "Who", "what" and "how" stay: "who decided" and
# "what changed" point at skills.
STOP = set("""a an and are as at be before but by can do does for from has have here i if in
into is it its it's me my no not of on one or our so than that the their them then there
these this those to up us was we when where which will with would you your""".split())


def stem(word):
    """A small suffix stripper: enough to make "fails", "failing" and "failed" one word."""
    for suffix, repl in (("ies", "y"), ("ied", "y"), ("ing", ""), ("ed", ""), ("es", ""),
                         ("s", ""), ("ly", "")):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)] + repl
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


def words(text):
    return [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]


class Index:
    """TF-IDF vectors of the descriptions, and cosine similarity against them."""

    def __init__(self, docs):
        self.docs = docs
        df = Counter(t for text in docs.values() for t in set(words(text)))
        self.idf = {t: math.log((1 + len(docs)) / (1 + n)) + 1 for t, n in df.items()}
        self.vectors = {name: self.vector(text) for name, text in docs.items()}

    def vector(self, text):
        tf = Counter(t for t in words(text) if t in self.idf)
        vec = {t: n * self.idf[t] for t, n in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    @staticmethod
    def cosine(a, b):
        return sum(v * b.get(t, 0.0) for t, v in a.items())

    def rank(self, request):
        q = self.vector(request)
        return sorted(self.vectors, key=lambda name: (-self.cosine(q, self.vectors[name]), name))


def skills():
    """{folder name: frontmatter fields} for every plugin/skills/*/SKILL.md."""
    return {p.parent.name: frontmatter(p.read_text())[0] for p in sorted(PLUGIN.glob("skills/*/SKILL.md"))}


def descriptions():
    """The descriptions as scored. A "Not for ...; that is <skill>." sentence is dropped:
    it names the other skill to steer away from it, and word overlap would read it as a match."""
    return {name: re.sub(r"\s*Not for [^.]*\.", "", value(fields, "description"))
            for name, fields in skills().items()}


class Frontmatter(unittest.TestCase):
    def test_every_skill_is_named_for_its_folder_and_says_when_to_use_it(self):
        found = skills()
        self.assertGreaterEqual(len(found), 12)
        for name, fields in found.items():
            with self.subTest(skill=name):
                self.assertEqual(value(fields, "name"), name)
                self.assertIn("Use when", value(fields, "description"))

    def test_only_the_typed_skills_turn_off_model_invocation(self):
        found = skills()
        self.assertLessEqual(TYPED_ONLY, set(found), "TYPED_ONLY names a skill that does not exist")
        for name, fields in found.items():
            with self.subTest(skill=name):
                flag = value(fields, "disable-model-invocation")
                self.assertEqual(flag == "true", name in TYPED_ONLY, f"disable-model-invocation: {flag!r}")
                self.assertIn(flag, ("true", ""), "set it to true, or leave it out")

    def test_every_agent_has_a_name_and_a_description(self):
        agents = sorted(PLUGIN.glob("agents/*.md"))
        self.assertTrue(agents)
        for path in agents:
            with self.subTest(agent=path.name):
                fields = frontmatter(path.read_text())[0]
                self.assertEqual(value(fields, "name"), path.stem)
                self.assertTrue(value(fields, "description"))

    def test_no_plugin_file_has_an_em_dash(self):
        hits = []
        for path in sorted(PLUGIN.rglob("*")):
            if path.is_file() and "results" not in path.relative_to(PLUGIN).parts:
                for n, line in enumerate(path.read_text(errors="ignore").splitlines(), 1):
                    if "\u2014" in line:
                        hits.append(f"{path.relative_to(PLUGIN)}:{n}")
        self.assertFalse(hits, "em dashes in:\n" + "\n".join(hits))


class Routing(unittest.TestCase):
    def setUp(self):
        self.docs = descriptions()
        self.index = Index(self.docs)

    def test_the_stemmer_joins_forms_of_one_word(self):
        self.assertEqual({stem(w) for w in ("fails", "failing", "failed", "fail")}, {"fail"})
        self.assertEqual({stem(w) for w in ("change", "changes", "changed", "changing")}, {"chang"})
        self.assertEqual(words("Why is THIS like this?"), ["why", "lik"])

    def test_every_skill_has_samples(self):
        self.assertEqual(set(ROUTES), set(self.docs), "add samples to ROUTES for a new skill")
        for name, samples in ROUTES.items():
            with self.subTest(skill=name):
                self.assertGreaterEqual(len(samples), 3 if name in TYPED_ONLY else 6)

    def test_each_sample_reaches_its_skill_first(self):
        misses, total = [], 0
        for expected, samples in ROUTES.items():
            for request in samples:
                total += 1
                got = self.index.rank(request)[0]
                if got != expected:
                    misses.append(f"{request!r}: {got}, expected {expected}")
        share = 1 - len(misses) / total
        self.assertGreaterEqual(share, MIN_ROUTED, f"{share:.0%} routed; misses:\n" + "\n".join(misses))

    def test_no_two_descriptions_read_alike(self):
        names = sorted(self.docs)
        close = []
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                sim = Index.cosine(self.index.vectors[a], self.index.vectors[b])
                if sim > MAX_SIMILARITY:
                    close.append(f"{a} and {b}: {sim:.2f}")
        self.assertFalse(close, f"descriptions above {MAX_SIMILARITY}:\n" + "\n".join(close))

    def test_the_index_tells_a_copy_from_a_neighbour(self):
        # Guards the threshold: a reworded copy is over it, two real skills are under it.
        copy = self.docs["review"].replace("Find what is wrong", "Find the faults")
        index = Index({**self.docs, "copy": copy})
        self.assertGreater(Index.cosine(index.vectors["review"], index.vectors["copy"]), MAX_SIMILARITY)
        self.assertLess(Index.cosine(index.vectors["review"], index.vectors["interview"]), MAX_SIMILARITY)


class Evals(unittest.TestCase):
    def test_each_eval_case_has_a_prompt_and_a_skill_grader_for_a_model_invoked_skill(self):
        cases = sorted(p for p in (PLUGIN / "evals").iterdir() if p.is_dir() and p.name != "results")
        self.assertGreaterEqual(len(cases), 4)
        for case in cases:
            with self.subTest(case=case.name):
                self.assertTrue((case / "prompt.md").read_text().strip())
                grader = frontmatter((case / "graders/skill.md").read_text())[0]
                self.assertEqual(value(grader, "type"), "tool_used")
                self.assertEqual(value(grader, "tool"), "Skill")
                skill = re.search(r"\)\?([a-z-]+)\W*$", value(grader, "input_match")).group(1)
                self.assertIn(skill, set(skills()) - TYPED_ONLY)


if __name__ == "__main__":
    unittest.main()
