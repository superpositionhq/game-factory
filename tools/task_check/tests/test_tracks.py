"""Replay actual engine acceptance recordings through the factory's production task reader."""
import copy
import gzip
import json
import unittest
from pathlib import Path

from task_check import probes, tasks

DATA = json.loads(gzip.decompress(Path(__file__).with_name("track_acceptance.json.gz").read_bytes()))


class Tracks(unittest.TestCase):
    def test_new_task_validates_and_invalid_relation_is_refused(self):
        self.assertEqual(tasks.problems(DATA["task"]), [])
        bad = copy.deepcopy(DATA["task"])
        bad["milestones"][0]["checks"][-1]["measure"]["a"]["agg"] = "last"
        self.assertTrue(tasks.problems(bad))

    def test_recorded_values_and_decisions_match_the_shared_grader(self):
        for group in DATA["task"]["milestones"]:
            for check in group["checks"]:
                measure = tasks.measure(check["measure"])
                for mode, played in DATA["plays"].items():
                    with self.subTest(check=check["name"], mode=mode):
                        value, why = probes.measured(measure, played)
                        want = DATA["readings"][mode][check["name"]]
                        self.assertEqual(value, want["value"])
                        self.assertEqual(value is None, bool(why))

    def test_partly_unread_body_does_not_pass(self):
        played = copy.deepcopy(DATA["plays"]["reference"])
        for samples in played["measures"].values():
            for sample in samples:
                if "gravity" in sample and sample.get("rows"):
                    sample["rows"].append({"name": "unread", "frames": [[0, 1]]})
                    break
        for check in DATA["task"]["milestones"][0]["checks"][:4]:
            value, why = probes.measured(tasks.measure(check["measure"]), played)
            self.assertIsNone(value)
            self.assertTrue(why)


if __name__ == "__main__":
    unittest.main()
