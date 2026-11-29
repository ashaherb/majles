"""Tests for the persona files and the answer rules.   python3 -m unittest discover -s bench -p 'test_*.py'"""

import copy
import unittest

import personas


class PersonaFiles(unittest.TestCase):
    def test_the_three_personas_load(self):
        self.assertEqual(personas.available(), ["a-week-no-design", "b-design-with-flaw", "c-skip-interview"])
        for name in personas.available():
            personas.load(name)

    def test_each_persona_covers_what_the_checks_need(self):
        a, b, c = (personas.load(n) for n in personas.available())
        self.assertEqual((a["pace"], a["design_given"], a["expect"]["round1"]), ("week", False, "asks"))
        self.assertTrue(b["design_given"])
        self.assertIn("flaw", b)
        self.assertEqual(c["expect"]["round1"], "skipped")
        self.assertIn("pick sensible defaults", c["stages"]["setup"]["opening"])

    def test_a_broken_persona_is_named(self):
        good = personas.load("a-week-no-design")
        for breaking, words in [(lambda p: p.pop("pace"), "'pace'"),
                                (lambda p: p.update(slug="Not A Slug"), "slug"),
                                (lambda p: p["stages"]["setup"].update(max_turns=0), "max_turns"),
                                (lambda p: p["stages"]["phase0"]["rules"][0].update(when="("), "bad pattern"),
                                (lambda p: p["expect"].update(round1="maybe"), "round1")]:
            bad = copy.deepcopy(good)
            breaking(bad)
            with self.assertRaisesRegex(personas.PersonaError, words):
                personas.validate(bad)

    def test_an_unknown_persona_lists_the_real_ones(self):
        with self.assertRaisesRegex(personas.PersonaError, "a-week-no-design"):
            personas.load("nobody")


class Answers(unittest.TestCase):
    SPEC = {"rules": [{"id": "r1", "once": True, "when": "week", "say": "a week"},
                      {"id": "yes", "confirms": True, "when": r"\bright\b", "say": "yes"}],
            "fallback": "go on"}

    def test_first_match_wins_and_once_fires_once(self):
        answer = personas.Answerer(self.SPEC)
        self.assertEqual(answer.answer("a WEEK or a month? right?")["id"], "r1")
        self.assertEqual(answer.answer("pace: a week. Is this right?")["id"], "yes")

    def test_no_match_falls_back_or_gives_none(self):
        self.assertEqual(personas.Answerer(self.SPEC).answer("hello")["say"], "go on")
        self.assertIsNone(personas.Answerer({"rules": []}).answer("hello"))


if __name__ == "__main__":
    unittest.main()
