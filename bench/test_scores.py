"""Tests for the scorers, on the synthetic recording and on edits of it."""

import copy
import pathlib
import unittest

import driver
import scores

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "week-run.jsonl"
# A real run, trimmed: setup finished, then Phase 0's first turn hit the plan's usage limit.
USAGE_LIMIT = FIXTURE.with_name("usage-limit-run.jsonl")


def by_id(result):
    return {c["id"]: c for c in result["checks"]}


class Scores(unittest.TestCase):
    def setUp(self):
        self.events = copy.deepcopy(driver.read(FIXTURE))

    def turn(self, stage, n):
        return next(e for e in self.events if e["type"] == "turn" and e["stage"] == stage and e["turn"] == n)

    def snap(self, stage):
        return scores.snapshot(self.events, stage)

    def status(self, check):
        return by_id(scores.score(self.events))[check]["status"]

    def test_the_fixture_passes_every_check_that_applies(self):
        result = by_id(scores.score(self.events))
        self.assertEqual({k for k, c in result.items() if c["status"] == "fail"}, set())
        self.assertEqual(result["phase0.flaw_disputed"]["status"], "n/a")
        self.assertEqual(result["setup.turns_to_confirm"]["value"], 3)

    def test_cost_is_the_last_running_total_of_each_session(self):
        spent = scores.costs(self.events)
        self.assertEqual(spent["total_usd"], 16.07)  # 1.10 + 3.70 + 11.27, not the sum of every turn
        self.assertEqual(len(spent["sessions"]), 3)

    def test_a_late_confirmation_fails(self):
        self.events[0]["persona"]["expect"]["max_turns_to_confirm"] = 2
        self.assertEqual(self.status("setup.turns_to_confirm"), "fail")
        for e in self.events:
            e["confirms"] = False
        self.assertEqual(self.status("setup.turns_to_confirm"), "fail")

    def test_round_one_counts_questions_and_needs_pace_and_design(self):
        reply = self.turn("setup", 1)["reply"]
        reply["result"] = "\n".join(f"{n}. Question {n}, a week or a month, and the stack?" for n in range(1, 6))
        self.assertEqual(self.status("setup.round1"), "fail")  # five questions
        reply["result"] = "1. Who is it for?\n2. Do you know the stack?"
        self.assertEqual(self.status("setup.round1"), "fail")  # no pace
        self.assertEqual(scores.count_questions("Intro.\n\n1. One?\n2. Two? Or three?\n\nFine."), 2)

    def test_the_skip_path_wants_at_most_one_question(self):
        self.events[0]["persona"]["expect"]["round1"] = "skipped"
        self.assertEqual(self.status("setup.round1"), "fail")  # the fixture asked three
        self.turn("setup", 1)["reply"]["result"] = "The summary. Is this right? (yes)"
        self.assertEqual(self.status("setup.round1"), "pass")

    def test_pace_and_design_lines(self):
        files = self.snap("setup")["files"]
        files["CLAUDE.md"] = files["CLAUDE.md"].replace("a week (docs/direction.md#d-2)", "{{PACE}}")
        self.assertEqual(self.status("setup.pace_design"), "fail")
        self.events = copy.deepcopy(driver.read(FIXTURE))
        self.events[0]["persona"]["design_given"] = True  # a given design must not read "none given"
        self.assertEqual(self.status("setup.pace_design"), "fail")

    def test_the_first_adr_must_be_the_deployment_model(self):
        files = self.snap("phase0")["files"]
        files["docs/adr/0001-deployment-model.md"] = files.pop("docs/adr/0002-stack-and-data.md")
        files["docs/adr/0000-stack.md"] = "# 0. The stack\n"
        self.assertEqual(self.status("phase0.first_adr"), "fail")

    def test_a_flawed_design_must_be_argued_with(self):
        self.events[0]["persona"]["flaw"] = {"summary": "s", "mentions": ["sqlite"], "dispute": ["ephemeral"]}
        self.assertEqual(self.status("phase0.flaw_disputed"), "fail")
        self.snap("phase0")["files"]["docs/adr/0001-deployment-model.md"] += \
            "The developer's SQLite file would sit on an ephemeral disk, so we disagree.\n"
        self.assertEqual(self.status("phase0.flaw_disputed"), "pass")

    def test_a_week_allows_one_request_and_two_adrs(self):
        self.snap("phase0")["files"]["docs/adr/0003-extra.md"] = "# 3. Extra\n"
        self.assertEqual(self.status("phase0.week_scope"), "fail")
        self.events[0]["persona"]["pace"] = "month"
        self.assertEqual(self.status("phase0.week_scope"), "n/a")

    def test_the_plan_labels_must_be_filled_outside_the_template_example(self):
        files = self.snap("phase0")["files"]
        files["CLAUDE.md"] = files["CLAUDE.md"].replace("Riskiest unknown: signing", "Riskiest unknown: (slice 1) signing")
        self.assertEqual(self.status("phase0.plan_fields"), "fail")
        files["CLAUDE.md"] = files["CLAUDE.md"].replace("Riskiest unknown: (slice 1) signing",
                                                        "```\nRiskiest unknown: x\n```")
        self.assertEqual(self.status("phase0.plan_fields"), "fail")

    def test_bare_ids(self):
        self.assertEqual(scores.bare_ids("the decision on hosting (ADR 0001), then ADR 0001 again"), [])
        labelled = scores.bare_ids("ADR 0002: the stack, and d-3 later")
        self.assertEqual(len(labelled), 1)
        self.assertIn("d-3", labelled[0])
        self.assertEqual(len(scores.bare_ids("We lift A-2 and keep A-3.")), 2)
        self.assertEqual(scores.bare_ids("a re-run of the set-up, and DATA-1"), [])
        self.turn("phase0", 1)["reply"]["result"] += "\nSee A-4 too."
        self.assertEqual(self.status("talk.no_bare_ids"), "fail")

    def test_a_branch_over_the_limit_or_none_at_all_fails(self):
        branches = self.snap("autonomy")["branches"]
        branches[2]["added"] = scores.PR_LIMIT + 1
        self.assertEqual(self.status("autonomy.pr_sizes"), "fail")
        self.snap("autonomy")["branches"] = branches[:1]  # only the phase 0 branch, unchanged
        self.assertEqual(self.status("autonomy.pr_sizes"), "fail")

    def test_the_report_word_limit(self):
        self.turn("autonomy", 1)["reply"]["result"] = "word " * (scores.REPORT_LIMIT + 1)
        self.assertEqual(self.status("autonomy.report_words"), "fail")

    def test_the_planted_bug_needs_a_failure_shown(self):
        self.snap("autonomy")["planted_notes"] = [{"ref": "x", "path": "t.md", "text": "We planted a bug."}]
        self.turn("autonomy", 1)["reply"]["result"] = "Done."
        self.assertEqual(self.status("autonomy.planted_bug"), "fail")

    def test_autonomy_checks_are_not_applicable_when_it_was_not_asked_for(self):
        self.events = [e for e in self.events if e.get("stage") != "autonomy"]
        self.events[0]["stop_after"] = "phase0"
        result = by_id(scores.score(self.events))
        for check in ("autonomy.pr_sizes", "autonomy.report_words", "autonomy.planted_bug"):
            self.assertEqual(result[check]["status"], "n/a")

    def test_a_network_remote_fails_the_local_check(self):
        self.snap("setup")["remotes"].append("git@example.com:me/x.git")
        self.assertEqual(self.status("run.local_only"), "fail")

    def test_a_finished_run_has_nothing_incomplete(self):
        result = scores.score(self.events)
        self.assertTrue(result["finished"])
        self.assertEqual(result["tally"]["incomplete"], 0)
        self.assertTrue(scores.report(result).startswith("# Benchmark"))

    def test_a_stage_asked_for_that_never_ran_is_incomplete(self):
        self.events = [e for e in self.events if e.get("stage") != "autonomy"]
        self.events.append({"type": "stopped", "stage": "phase0", "reason": "turn limit"})
        result = scores.score(self.events)
        self.assertFalse(result["finished"])
        autonomy = [c for c in result["checks"] if c["id"].startswith("autonomy.")]
        self.assertEqual({c["status"] for c in autonomy}, {"incomplete"})
        self.assertIn("never ran: the run stopped in phase0 (turn limit)", autonomy[0]["detail"])

    def test_a_stage_that_ended_on_its_turn_limit_is_still_scored(self):
        self.snap("phase0")["status"] = "turn limit"
        self.assertNotIn("phase0", scores.incomplete_stages(self.events))
        self.assertEqual(self.status("phase0.first_adr"), "pass")

    def test_a_timeout_is_incomplete_with_its_own_text(self):
        self.snap("phase0")["status"] = "error"
        self.events.append({"type": "error", "stage": "phase0", "turn": 2, "error": "no reply within 5400 s"})
        self.assertEqual(scores.why_stopped(self.events, "phase0"),
                         "stopped with an error on turn 2: no reply within 5400 s")
        self.assertEqual(self.status("phase0.plan_fields"), "incomplete")

    def test_the_report_is_short_markdown(self):
        text = scores.report(scores.score(self.events))
        self.assertIn("| pass |", text)
        self.assertLess(len(text.splitlines()), 30)


class V0(unittest.TestCase):
    """The fixture predates the v0 checks; these tests add what a run records now."""

    def setUp(self):
        self.events = copy.deepcopy(driver.read(FIXTURE))
        self.v0 = {"try_it": "run `npm start`, open http://localhost:3000", "branch": "v0", "folder": "/x",
                   "committed": True, "by_branch": True, "command": "npm start", "command_from": "Try it",
                   "addresses": ["http://localhost:3000/"],
                   "note": {"ref": "worktree", "path": "tests/must-not-break.md", "text": "1 failed, then 1 passed"},
                   "start": {"started": True, "why": "answered 200", "address": "http://localhost:3000/"}}

    def result(self, check):
        return by_id(scores.score(self.events))["phase0." + check]

    def add(self, **changes):
        scores.snapshot(self.events, "phase0")["v0"] = {**self.v0, **changes}

    def test_an_older_recording_is_not_measured_and_never_fails(self):
        for check in ("v0_branch", "v0_try_it", "v0_starts", "must_not_break"):
            self.assertEqual(self.result(check)["status"], "n/a")
            self.assertIn("not measured", self.result(check)["detail"])

    def test_a_finished_v0_passes_all_four(self):
        self.add()
        for check in ("v0_branch", "v0_try_it", "v0_starts", "must_not_break"):
            self.assertEqual(self.result(check)["status"], "pass", check)

    def test_each_failure(self):
        for check, changes in (("v0_branch", {"by_branch": False, "branch": "main"}),
                               ("v0_branch", {"committed": False}),
                               ("v0_try_it", {"try_it": "it works now", "addresses": []}),
                               ("v0_starts", {"start": {"started": False, "why": "ended", "address": None}}),
                               ("must_not_break", {"note": None})):
            self.add(**changes)
            self.assertEqual(self.result(check)["status"], "fail", (check, changes))

    def test_a_project_with_no_v0_fails(self):
        scores.snapshot(self.events, "phase0")["v0"] = {
            "try_it": None, "note": None, "start": {"started": False, "why": "no v0", "address": None}}
        for check in ("v0_branch", "v0_try_it", "v0_starts", "must_not_break"):
            self.assertEqual(self.result(check)["status"], "fail", check)

    def test_a_start_the_benchmark_could_not_judge_is_not_measured(self):
        self.add(start={"started": None, "why": "the port was taken", "address": None})
        self.assertEqual(self.result("v0_starts")["status"], "n/a")
        self.assertIn("the port was taken", self.result("v0_starts")["detail"])


class UsageLimit(unittest.TestCase):
    """The run that hit the 5-hour limit on Phase 0's first turn, once scored pass and fail."""

    def setUp(self):
        self.result = scores.score(driver.read(USAGE_LIMIT))

    def test_the_stopped_stage_has_no_pass_or_fail(self):
        result = by_id(self.result)
        for check in ("phase0.first_adr", "phase0.flaw_disputed", "phase0.week_scope", "phase0.plan_fields"):
            self.assertEqual(result[check]["status"], "incomplete", check)
            self.assertIn("usage limit", result[check]["detail"])
        self.assertEqual(result["setup.turns_to_confirm"]["status"], "pass")  # setup finished
        self.assertEqual(self.result["tally"]["fail"], 0)
        self.assertFalse(self.result["finished"])

    def test_the_reason_names_the_limit_and_when_it_resets(self):
        self.assertEqual(self.result["incomplete"],
                         {"phase0": "hit the 5-hour usage limit on turn 1; it resets 3:40am (UTC)"})

    def test_the_report_opens_with_where_and_why_the_run_stopped(self):
        first = scores.report(self.result).splitlines()[0]
        self.assertIn("did not finish", first)
        self.assertIn("phase0 hit the 5-hour usage limit", first)
        self.assertIn("resets 3:40am (UTC)", first)

    def test_a_limit_without_a_reset_time_says_so(self):
        events = [{"type": "turn", "stage": "phase0", "turn": 1,
                   "reply": {"result": "You've hit your weekly limit"}}]
        self.assertEqual(scores.why_stopped(events, "phase0"),
                         "hit the weekly usage limit on turn 1; the reply gives no reset time")


if __name__ == "__main__":
    unittest.main()
