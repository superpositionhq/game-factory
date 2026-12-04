"""Hidden seeded rounds (tools/task_rounds.py, docs/task-probes.md): a play's `rounds` and its "$name" values, the
writer's eight rounds played each from a fresh launch with its seed sent first, the reference held to passing all of
them and the start to failing all of them; and a game that handles only those eight rounds passes here, which is why
the independent verification pass and every grade draw rounds of their own."""

import copy
import unittest

from helpers import FakeProject, probe, side, task_with

import task_rounds
from task_check import check, tasks, verdict

VARY = {"x": [-550, 550], "depth": [-250, 250]}
WRITER = set(task_rounds.WRITER_SEEDS)


def drop(**more):
    return {"name": "drop", "seconds": 6, "every": 0.1, "rounds": {"count": 8, "vary": dict(VARY)},
            "inputs": [{"t": 1, "pin": {"tag": "Crate"}, "hold": 0.2, "at": {"xyz": ["$x", "$depth", 200]}}], **more}


def rests(**more):
    return probe(name="rests", play=drop(**more), measure={"probe": "actors", "select": {"tag": "Crate"},
                                                           "field": "z", "of": "first", "agg": "last"},
                 expect={"op": ">=", "value": 10})


def seed_of(inputs):
    return next((r["seed"] for r in inputs or [] if "seed" in r), None)


class Game(FakeProject):
    """A game whose crate rests on the deck (z 25) in the rounds `kind` handles: every one (the reference), the
    writer's alone (a build that hard-codes their spots), none (the start)."""

    def __init__(self, kind):
        super().__init__()
        self.kind = kind

    def play(self, seconds, shots, timeout, inputs=None, queries=None, **kwargs):
        seed = seed_of(inputs)
        z = 25.0 if self.kind == "reference" or (self.kind == "hardcoded" and seed in WRITER) else -1000.0
        self.answer = lambda s, sh, q: ({"format": "game-probe/1", "ended": "time", "seconds": float(s),
                                         "inputs_sent": len(inputs or []), "inputs_missed": [], "screenshots": [],
                                         "track": [], "camera": [], "seed": seed, "measures": {
                                             x["id"]: [{"t": 6.0, "rows": [{"name": "Crate", "z": z}]}]
                                             for x in (q or {}).get("queries", [])}}, "")
        return super().play(seconds, shots, timeout, inputs=inputs, queries=queries, **kwargs)


def graded(task, reference, start, mode="reference"):
    sides = {"reference": side("reference", reference, task), "start": side("start", start, task)}
    return check.Grade(task, mode, sides["start"], sides["reference"], {}).run(), sides


class Rules(unittest.TestCase):
    def test_a_play_with_rounds_and_its_values_is_valid(self):
        task_with(rests())

    def test_its_values_and_its_ranges_name_each_other_and_every_round_is_a_valid_play(self):
        bad = copy.deepcopy(rests())
        bad["play"]["inputs"][0]["at"]["xyz"][0] = "$y"
        found = tasks.problems({"name": "probe-task", "title": "T", "instruction": "x", "seed": {
            "game": "metro-runner", "commit": "a" * 40, "reference": "b" * 40, "kind": "feature"},
            "milestones": [{"name": "graded", "checks": [bad]}]})
        self.assertTrue(any("names no range" in e for e in found), found)
        self.assertTrue(any("is named by no input" in e for e in found), found)
        turn = rests()
        turn["play"]["rounds"]["vary"]["turn"] = [0, 400]
        turn["play"]["inputs"].append({"t": 2, "teleport": [0, 0, 0], "yaw": "$turn"})
        with self.assertRaisesRegex(ValueError, "a round of play drop"):
            task_with(turn)
        with self.assertRaisesRegex(ValueError, "the play has no rounds"):
            task_with(probe(play={"name": "p", "seconds": 6, "inputs": [{"t": 1, "teleport": ["$x", 0, 0]}]}))
        with self.assertRaisesRegex(ValueError, "expected number"):  # a line is a number, never a round's value
            task_with(probe(name="r", play=drop(), measure={"probe": "actors", "select": {"tag": "Crate"},
                                                            "field": "z", "agg": "last"},
                            expect={"op": ">=", "value": "$x"}))

    def test_the_draws_are_the_labs_and_stay_in_their_ranges(self):
        self.assertEqual(task_rounds.values(VARY, 0), {"depth": -217.9956, "x": 346.2601})  # the grader's seed 0, to the digit
        for seed in range(100):
            drawn = task_rounds.values(VARY, seed)
            self.assertTrue(-550 <= drawn["x"] <= 550 and -250 <= drawn["depth"] <= 250)
        self.assertNotIn(task_rounds.redraw(3, 1), WRITER)


class Rounds(unittest.TestCase):
    def test_each_round_is_its_own_launch_its_seed_sent_first(self):
        task = task_with(rests())
        game = Game("reference")
        rows, _ = graded(task, game, Game("start"))
        self.assertEqual([seed_of(p["inputs"]) for p in game.plays], list(task_rounds.WRITER_SEEDS))
        for p in game.plays:
            drawn = task_rounds.values(VARY, seed_of(p["inputs"]))
            self.assertEqual(p["inputs"][0], {"t": 0, "seed": seed_of(p["inputs"])})
            self.assertEqual(p["inputs"][1]["at"]["xyz"], [drawn["x"], drawn["depth"], 200.0])
        row = rows["checks"][0]
        self.assertTrue(row["passed"], row)
        self.assertIn("(8 of 8 rounds passed)", row["detail"])

    def test_the_reference_passes_every_round_and_the_start_fails_every_one(self):
        task = task_with(rests())
        reference, _ = graded(task, Game("reference"), Game("start"))
        start, _ = graded(task, Game("reference"), Game("start"), mode="start")
        self.assertFalse(start["checks"][0]["passed"])
        self.assertTrue(verdict.verdict(task, reference, start)[0])

    def test_a_start_that_passes_some_rounds_already_passes_the_check(self):
        task = task_with(rests())
        start, _ = graded(task, Game("reference"), Game("hardcoded"), mode="start")
        self.assertTrue(start["checks"][0]["passed"], "it must fail every one of the writer's rounds")

    def test_a_build_that_handles_only_the_writers_rounds_passes_here(self):
        task = task_with(rests())
        rows, _ = graded(task, Game("hardcoded"), Game("start"))
        self.assertTrue(rows["checks"][0]["passed"], "the grader's own rounds are what fail it")


if __name__ == "__main__":
    unittest.main()


class SolutionRule(unittest.TestCase):
    """A solution's grade passes a rounds check at the grader's GRADE_SHARE (80 %); a task's reference is held to SHARE
    (95 %: every one of the writer's 8). A pilot's model build that failed 1 round in 8 scored 0.765 here and 1.00 in the
    grader before the two were one rule."""

    def tearDown(self):
        check.AS_SOLUTION = False

    def one_short(self):
        task = task_with(rests())
        game = Game("hardcoded")
        writer = set(task_rounds.WRITER_SEEDS)
        game_seeds = sorted(writer)[:7]  # passes 7 of the 8 rounds
        original = Game.play

        def play(self_, *a, **k):
            seed = seed_of(k.get("inputs"))
            self_.kind = "reference" if seed in game_seeds else "start"
            return original(self_, *a, **k)
        game.play = play.__get__(game)
        return task, game

    def test_a_solution_passing_7_of_8_rounds_passes_and_a_reference_does_not(self):
        task, game = self.one_short()
        held, _ = graded(task, game, Game("start"))
        self.assertFalse(held["checks"][0]["passed"], held["checks"][0])
        self.assertIn("(7 of 8 rounds passed)", held["checks"][0]["detail"])
        task, game = self.one_short()
        sides = {"reference": side("reference", Game("reference"), task), "start": side("start", Game("start"), task),
                 "tried": side("tried", game, task)}
        tried = check.Grade(task, "reference", sides["start"], sides["reference"], {}, side=sides["tried"]).run()
        self.assertTrue(tried["checks"][0]["passed"], tried["checks"][0])
        task, game = self.one_short()
        check.AS_SOLUTION = True
        self.assertTrue(graded(task, game, Game("start"))[0]["checks"][0]["passed"])
