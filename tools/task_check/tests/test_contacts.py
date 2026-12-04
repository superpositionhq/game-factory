"""Replay real engine recordings of the contact measure (the Lab's WP5 acceptance plays) through the factory's reader."""
import copy
import gzip
import json
import unittest
from pathlib import Path

from task_check import contacts, probes, tasks

DATA = json.loads(gzip.decompress(Path(__file__).with_name("contact_acceptance.json.gz").read_bytes()))
FAKES = {"sunk": "cargo_depth", "tunnel": "ball_tunnel", "gap": "hit_gap"}


def checks():
    return [c for group in DATA["task"]["milestones"] for c in group["checks"]]


class Contacts(unittest.TestCase):
    def test_the_task_validates_and_contact_out_of_its_rules_is_refused(self):
        self.assertEqual(tasks.problems(DATA["task"]), [])
        gap = next(i for i, c in enumerate(checks()) if c["measure"]["field"] == "gap_at")
        depth = next(i for i, c in enumerate(checks()) if c["measure"]["field"] == "depth")
        for i, change in ((gap, {"since": None}), (gap, {"b": {"static": True}}), (gap, {"window": [0, 1]}),
                          (depth, {"since": checks()[gap]["measure"]["since"]}), (depth, {"window": [3, 1]}),
                          (depth, {"field": "speed"})):
            bad = copy.deepcopy(DATA["task"])
            measure = bad["milestones"][0]["checks"][i]["measure"]
            measure.update(change)
            if measure.get("since") is None:
                measure.pop("since", None)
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

    def test_the_reference_and_second_build_pass_and_each_fake_fails(self):
        for mode in ("reference", "alt"):
            self.assertTrue(all(r["passed"] for r in DATA["readings"][mode].values()), mode)
        for mode, check in FAKES.items():
            self.assertFalse(DATA["readings"][mode][check]["passed"], mode)

    def test_a_malformed_frame_leaves_the_measure_unread(self):
        played = copy.deepcopy(DATA["plays"]["sunk"])
        for samples in played["measures"].values():
            for sample in samples:
                for row in sample.get("rows") or []:
                    if isinstance(row.get("frames"), list) and row["frames"]:
                        row["frames"][0] = row["frames"][0][:3]
        for check in checks():
            value, why = probes.measured(tasks.measure(check["measure"]), played)
            self.assertIsNone(value)
            self.assertTrue(why)

    def test_the_reducers_are_the_labs(self):
        resting = contacts.frames([[i / 30, 0.02, 0.5, None, 0, 0] for i in range(10)], 1.0)
        self.assertEqual(contacts.depth(resting), 0.0)


class LandingIsNoSink(unittest.TestCase):
    def test_a_penetration_must_hold_a_quarter_second(self):
        def track(depth, rate, ticks):
            return contacts.frames([[i / rate, depth if i in ticks else 0.0, 0.5, None, 0, 0] for i in range(rate * 2)],
                                   1.0)
        self.assertEqual(contacts.depth(track(0.05, 30, range(10, 13))), 0.0)  # a landing, pushed out in 3 ticks
        self.assertEqual(contacts.depth(track(0.05, 50, range(10, 15))), 0.0)
        self.assertAlmostEqual(contacts.depth(track(0.1, 30, range(10, 60))), 0.1)  # sunk for good


if __name__ == "__main__":
    unittest.main()
