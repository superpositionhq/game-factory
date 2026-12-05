"""The buyer's rubric as validate-game and the task check hold it (tools/task_rubric.py), as the Lab's game grader
1.45.0 does: the item and task rules, the 20% warning, and a side's score from its check rows."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

import task_rubric  # noqa: E402
from helpers import checked, probe, record, task_with  # noqa: E402

from task_check import verdict  # noqa: E402

LEVELS = {"1": "All hold.", "0.75": "Three hold.", "0.5": "Two hold.", "0.25": "One holds.", "0": "None holds."}


def item(n, weight, checks, type_="binary", criterion="Objective", levels=None):
    found = {"id": f"R{n:02d}", "description": f"Standard {n}.", "dimension": "需求对齐", "criterion_type": criterion,
             "criterion_necessity": "Explicit", "type": type_, "weight": weight, "checks": checks}
    if type_ == "gradient":
        found["levels"] = levels or LEVELS
    return found


def task(rubric):
    names = ["a", "b", "c", "d", "e", "f", "looks", "no_manual"]
    return {"milestones": [{"name": "m", "checks": [{"name": n, "kind": "judge" if n == "looks" else "probe"}
                                                    for n in names]}], "rubric": rubric}


GOOD = [item(1, 10, ["a"]), item(2, 10, ["b"]), item(3, 7, ["c", "d", "e", "f"], "gradient"),
        item(4, 3, ["looks"], "gradient", "Subjective"), item(5, -7, ["no_manual"])]



def test_opt_in_progress_gate_for_a_task_without_a_rubric():
    task = task_with(milestones=[
        {"name": "graded", "checks": [probe("fix")]},
        {"name": "still_works", "checks": [probe("regression", weight=1)]},
    ])
    start = record({**checked("fix", "probe", False), "group": "graded"},
                   {**checked("regression", "probe", True), "group": "still_works"})
    reference = record({**start["checks"][0], "passed": True}, start["checks"][1])
    assert verdict.noop_score(task, start)[0] == 0.5

    gated = {**task, "progress_gate": True}
    assert verdict.noop_score(gated, start)[0] == 0.0
    assert verdict.verdict(gated, reference, start)[0]
    start["checks"][0]["passed"] = True
    assert any("progress gate" in reason for reason in verdict.verdict(gated, reference, start)[1])



class Rubric(unittest.TestCase):
    def test_a_valid_rubric_and_none(self):
        self.assertEqual(task_rubric.errors(task(GOOD)), [])
        self.assertEqual(task_rubric.errors({"milestones": []}), [])
        self.assertEqual(task_rubric.warnings(task(GOOD)), [])

    def test_the_rules(self):
        self.assertIn("rubric item 1: weight is one of 10, 7, 3, -3, -7, -10",
                      task_rubric.errors(task([item(1, 5, ["a"])])))
        self.assertIn("rubric: at least 2 items of weight 10",
                      task_rubric.errors(task([item(1, 10, ["a", "b", "c", "d", "e", "f"]), item(2, 3, ["looks"],
                                                "gradient", "Subjective"), item(3, -3, ["no_manual"])])))
        two = [item(1, 10, ["a", "b"], "gradient")] + GOOD[1:]
        self.assertTrue(any("with 2 checks" in e for e in task_rubric.errors(task(two))))
        marked = {**LEVELS, "0.75": "Not used: 2 checks.", "0.25": "Not used: 2 checks."}
        ok = [item(1, 10, ["a", "b"], "gradient", levels=marked), item(2, 10, ["c"]), item(3, 7, ["d", "e", "f"],
              "gradient", levels={**LEVELS, "0.75": "Not used: 3 checks."}), GOOD[3], GOOD[4]]
        self.assertEqual(task_rubric.errors(task(ok)), [])
        judged = [GOOD[0], GOOD[1], item(3, 7, ["c", "d", "e", "f", "looks"], "gradient"), GOOD[4]]
        self.assertTrue(any("judge check looks" in e for e in task_rubric.errors(task(judged))))
        self.assertTrue(any("b no item names" in e for e in task_rubric.errors(task([GOOD[0], GOOD[2], GOOD[3],
                                                                                    GOOD[4]]))))

    def test_judged_items_over_a_fifth_warn(self):
        heavy = GOOD[:3] + [item(4, 7, ["looks"], "gradient", "Subjective"), GOOD[4]]
        self.assertEqual(task_rubric.warnings(task(heavy)),
                         ["rubric: judged (Subjective) items carry 7 of 34 positive weight, over 20%"])

    def test_a_sides_score_is_the_buyers_formula(self):
        rows = [{"name": n, "passed": n not in ("b", "c"), "detail": "measured"} for n in
                ("a", "b", "c", "d", "e", "f", "no_manual")]
        rows.append({"name": "looks", "passed": True, "detail": "not asked: judges never decide a task check"})
        score, levels = task_rubric.score(GOOD, rows, {"looks": 0.5})
        self.assertEqual(levels, {"R01": 1.0, "R02": 0.0, "R03": 0.75, "R04": 0.5, "R05": 0.0})
        self.assertEqual(score, round((10 + 7 * 0.75 + 3 * 0.5) / 30, 3))
        rows[-2] = {"name": "no_manual", "passed": False, "detail": "measured 1"}
        self.assertEqual(task_rubric.score(GOOD, rows)[0], round((10 + 7 * 0.75 - 7) / 30, 3))
        nothing = [{"name": r["name"], "passed": False, "detail": "x"} for r in rows]
        self.assertEqual(task_rubric.score(GOOD, nothing)[0], 0.0, "never below 0")

    def test_a_side_that_changes_no_feature_check_scores_0(self):
        groups = {"a": "done", "b": "done", "c": "still_works", "d": "still_works", "e": "still_works",
                  "f": "still_works", "looks": "done", "no_manual": "done"}
        start = [{"name": n, "group": g, "kind": "probe", "passed": n not in ("a", "b"), "detail": "measured"}
                 for n, g in groups.items() if n != "looks"]
        self.assertEqual(task_rubric.progress(GOOD, start), (False, ["a", "b"], []))
        self.assertEqual(task_rubric.score(GOOD, start)[0], 0.0, "its regression item alone would give 7 of 30")
        part = [dict(r, passed=r["passed"] or r["name"] == "a") for r in start]
        self.assertGreater(task_rubric.score(GOOD, part)[0], 0.0)


if __name__ == "__main__":
    unittest.main()


class ProgressRules(unittest.TestCase):
    def test_a_task_with_nothing_to_compare_and_a_start_that_fails_nothing(self):
        bare = {"milestones": [{"name": "still_works", "checks": [{"name": "keeps", "kind": "probe"}]},
                               {"name": "done", "checks": [{"name": "no_manual", "kind": "probe"}]}],
                "rubric": [item(1, 10, ["keeps"]), item(2, 10, ["keeps"]), item(3, -3, ["no_manual"])]}
        self.assertTrue(any(e.startswith("rubric: no check the progress gate can compare")
                            for e in task_rubric.errors(bare)))
        start = [{"name": "a", "group": "done", "kind": "probe", "passed": True, "detail": "x"},
                 {"name": "b", "group": "done", "kind": "probe", "passed": False, "detail": "x"}]
        self.assertEqual(task_rubric.start_shows_no_progress(GOOD, start), ["a"],
                         "a compared check the start passes: an untouched start would score (Lab 1.47.0)")
        start[0]["passed"] = False
        self.assertIsNone(task_rubric.start_shows_no_progress(GOOD, start))
        start[0]["passed"] = start[1]["passed"] = True
        self.assertEqual(task_rubric.start_shows_no_progress(GOOD, start), ["a", "b"])
