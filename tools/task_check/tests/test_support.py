"""Replay real engine recordings of a track measure's unsupported_at_rest (the Lab's acceptance plays: a tower and a
gem at rest, a second build, a gem on a narrow edge, and four fakes) through the factory's reader."""
import copy
import gzip
import json
import unittest
from pathlib import Path

from task_check import probes, tasks, tracks

DATA = json.loads(gzip.decompress(Path(__file__).with_name("support_acceptance.json.gz").read_bytes()))
CORRECT = ("reference", "alt", "edge")
FAKES = ("floating", "frozen", "pinned", "sunk")


def checks():
    return [c for group in DATA["task"]["milestones"] for c in group["checks"]]


class Support(unittest.TestCase):
    def test_the_task_validates_and_allow_or_depth_on_another_reducer_is_refused(self):
        self.assertEqual(tasks.problems(DATA["task"]), [])
        for change in ({"reduce": "still_after", "allow": ["held"]}, {"reduce": "jitter", "depth": 1},
                       {"allow": ["glued"]}):
            bad = copy.deepcopy(DATA["task"])
            bad["milestones"][0]["checks"][0]["measure"].update(change)
            with self.subTest(change=change):
                self.assertTrue(tasks.problems(bad))

    def test_recorded_values_match_the_labs_grader(self):
        for check in checks():
            measure = tasks.measure(check["measure"])
            for mode, played in DATA["plays"].items():
                with self.subTest(check=check["name"], mode=mode):
                    value, why = probes.measured(measure, played)
                    self.assertEqual(value, DATA["readings"][mode][check["name"]]["value"])
                    self.assertEqual(value is None, bool(why))

    def test_the_correct_builds_pass_and_each_fake_fails(self):
        for mode in CORRECT:
            self.assertTrue(DATA["readings"][mode]["rests_supported"]["passed"], mode)
        for mode in FAKES:
            self.assertFalse(DATA["readings"][mode]["rests_supported"]["passed"], mode)

    def test_a_play_without_support_fields_is_not_measured(self):
        played = copy.deepcopy(DATA["plays"]["reference"])
        for samples in played["measures"].values():
            for sample in samples:
                for row in sample.get("rows") or []:
                    row["frames"] = [frame[:13] for frame in row["frames"]]
        value, why = probes.measured(tasks.measure(checks()[0]["measure"]), played)
        self.assertIsNone(value)
        self.assertIn("support", why)

    def test_the_reducer_is_the_labs(self):
        rest = {"held": False, "pinned": False, "support": None, "sink": 0.0}
        track = [{"t": i / 30, "pos": [0, 0, 1], "vel": [0, 0, 0], "contacts": 0, "input": False, "rest": rest}
                 for i in range(30)]
        self.assertGreater(tracks.reduce("unsupported_at_rest", track, 9.8), 0.9)


if __name__ == "__main__":
    unittest.main()
