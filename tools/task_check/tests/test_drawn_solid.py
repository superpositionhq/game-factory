"""A body the game makes solid by its own code, with no collision (a pilot of 2026-12-04), recorded on this engine with
the Lab's probe before its fix and after it (the Lab's backend/tests/game_grader/drawn_fixtures): a long box drawn only,
turned 45 degrees, beside a post it never touches. Clearance read nothing for it before; it reads its drawn box now.
This checker reads the after play as the Lab's grader does."""
import gzip
import json
import unittest
from pathlib import Path

from task_check import probes, tasks

DATA = json.loads(gzip.decompress(Path(__file__).with_name("drawn_acceptance.json.gz").read_bytes()))
CHECK = DATA["task"]["milestones"][0]["checks"][0]


class DrawnSolid(unittest.TestCase):
    def test_the_task_validates(self):
        self.assertEqual(tasks.problems(DATA["task"]), [])

    def test_clearance_read_nothing_before_and_the_drawn_box_after(self):
        self.assertIsNone(DATA["readings"]["before"][CHECK["name"]]["value"])
        value, why = probes.measured(tasks.measure(CHECK["measure"]), DATA["plays"]["after"])
        self.assertEqual(value, DATA["readings"]["after"][CHECK["name"]]["value"])
        self.assertTrue(DATA["readings"]["after"][CHECK["name"]]["passed"])


if __name__ == "__main__":
    unittest.main()
