"""The measure faults two pilots of 2026-12-04 found, recorded on this engine with the Lab's probe before its fix and
after it (the Lab's backend/tests/game_grader/fault_fixtures): a plank that turns beside the floor (contact tunnel), two
touching crates slid down by script (track free_fall, a fake that must fail), a crate with no collision lying still
(free_fall), a crate struck by another (energy_gain) and a turned body with no collision beside a post (contact depth).
This checker reads the after play as the Lab's grader does."""
import gzip
import json
import unittest
from pathlib import Path

from task_check import probes, tasks

DATA = json.loads(gzip.decompress(Path(__file__).with_name("fault_acceptance.json.gz").read_bytes()))


def checks():
    return [c for group in DATA["task"]["milestones"] for c in group["checks"]]


class PilotFaults(unittest.TestCase):
    def test_the_task_validates(self):
        self.assertEqual(tasks.problems(DATA["task"]), [])

    def test_the_after_play_reads_as_the_labs_grader_reads_it(self):
        for check in checks():
            with self.subTest(check=check["name"]):
                value, why = probes.measured(tasks.measure(check["measure"]), DATA["plays"]["after"])
                self.assertEqual(value, DATA["readings"]["after"][check["name"]]["value"])

    def test_every_fault_is_gone_after_the_fix_and_the_fake_fails(self):
        passed = {n: r["passed"] for n, r in DATA["readings"]["after"].items()}
        self.assertEqual(passed, {"plank_never_tunnels": True, "glide_falls_true": False, "ghost_lies_still": True,
                                  "struck_gains_nothing": True, "solid_never_sinks": True})
        self.assertFalse(all(r["passed"] for r in DATA["readings"]["before"].values()))


if __name__ == "__main__":
    unittest.main()
