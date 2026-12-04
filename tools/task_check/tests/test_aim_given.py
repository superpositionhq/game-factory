"""The Lab's game grader 1.51.0: an `aim` measure reads the crosshair's line of sight (the camera's centre line) against
the guns a select picks, and a probe check's `given` is a precondition its play must establish before its measure says
anything. Both read here as the Lab reads them."""

import unittest

from helpers import probe, task_with
from task_check import probes, tasks

GUNS = {"class": "Turret"}
DRONE = {"class": "Drone"}
# a gun at the origin heading +x: its side arcs are abeam, along +y and -y
GUN = [{"x": 0, "y": 0, "yaw": 0, "z": 0}]
LOOKING_ABEAM = [1.0, 0, -100, 100, 0, 90, 90]  # [t, x, y, z, pitch, yaw, fov]: behind the gun, looking along +y
LOOKING_AHEAD = [1.0, -100, 0, 100, 0, 0, 90]


def aim(field, **more):
    return tasks.measure({"probe": "aim", "field": field, "guns": GUNS,
                          **({"target": DRONE} if field != "out_of_arc" else {}), **more})


def play(camera, guns, targets=()):
    t = camera[0]
    return {"camera": [camera], "measures": {
        probes.query_id({"kind": "actors", "select": GUNS}): [{"t": t, "rows": guns}],
        probes.query_id({"kind": "actors", "select": DRONE}): [{"t": t, "rows": list(targets)}]}}


class Aim(unittest.TestCase):
    def test_in_arc_and_on_target(self):
        abeam = play(LOOKING_ABEAM, GUN, [{"x": 0, "y": 3000, "z": 0}])
        self.assertEqual(probes.series(aim("in_arc"), abeam), [(1.0, 1.0)])
        self.assertEqual(probes.series(aim("on_target"), abeam), [(1.0, 1.0)])
        ahead = play(LOOKING_AHEAD, GUN, [{"x": 3000, "y": 0, "z": 0}])
        self.assertEqual(probes.series(aim("in_arc"), ahead), [(1.0, 0.0)], "dead ahead is out of the side arcs")
        self.assertEqual(probes.series(aim("on_target"), ahead), [(1.0, 1.0)], "on_target asks reach alone")
        self.assertEqual(probes.series(aim("in_arc"), play(LOOKING_ABEAM, GUN, [{"x": 0, "y": 12000, "z": 0}])),
                         [(1.0, 0.0)], "past the reach")

    def test_out_of_arc_and_no_gun(self):
        self.assertEqual(probes.series(aim("out_of_arc"), play(LOOKING_AHEAD, GUN)), [(1.0, 1.0)])
        self.assertEqual(probes.series(aim("out_of_arc"), play(LOOKING_ABEAM, GUN)), [(1.0, 0.0)])
        self.assertEqual(probes.series(aim("out_of_arc"), play(LOOKING_ABEAM, [])), [(1.0, None)])

    def test_defaults_needs_and_rules(self):
        m = aim("in_arc")
        self.assertEqual((m["beam"], m["clear"], m["reach"], m["rise"], m["hit"]), (35.0, 50.0, [800.0, 9000.0], 10.0, 300.0))
        self.assertEqual([q["select"] for q in probes.needs(m)], [GUNS, DRONE])
        self.assertIn("aim", tasks.RUNTIME)
        bad = probe(measure={"probe": "aim", "field": "in_arc", "guns": GUNS, "window": [0, 10], "agg": "max"},
                    expect={"op": ">=", "value": 1})
        with self.assertRaisesRegex(ValueError, "takes a `target` exactly when"):
            task_with(bad)

    def test_an_aim_event_that_never_comes_is_not_established(self):
        event = {"measure": aim("in_arc"), "expect": {"op": ">=", "value": 1.0}, "within": None}
        found = probes.event_time(event, play(LOOKING_AHEAD, GUN, [{"x": 3000, "y": 0, "z": 0}]))
        self.assertTrue(found[1].startswith("not established: the crosshair's line of sight held"))

    def test_above_and_lift(self):
        body_level = play([1.0, 0, -100, 500, 0, 90, 90], GUN, [{"x": 0, "y": 3000, "z": 0}])
        self.assertEqual(probes.series(aim("in_arc"), body_level), [(1.0, 0.0)], "the foot is 5 m below the sight")
        self.assertEqual(probes.series(aim("in_arc", above=500), body_level), [(1.0, 1.0)])
        raised = play(LOOKING_ABEAM, GUN, [{"x": 0, "y": 3000, "z": 50}])
        self.assertEqual(probes.series(aim("in_arc"), raised), [(1.0, 1.0)])
        self.assertEqual(probes.series(aim("in_arc", lift=20), raised), [(1.0, 0.0)], "50 cm above the guns")


class Given(unittest.TestCase):
    def test_a_given_is_planned_with_its_check_and_checked_by_the_validator(self):
        given = {"describe": "the crosshair holds a drone in a turret's arc",
                 "measure": {"probe": "aim", "field": "in_arc", "guns": GUNS, "target": DRONE},
                 "expect": {"op": ">=", "value": 1}}
        check = probe(measure={"probe": "actors", "select": DRONE, "field": "count", "window": [0, 10], "agg": "max"},
                      expect={"op": ">=", "value": 1}, given=given)
        task = task_with(check)
        (c,) = [c for _, c in tasks.checks(task)]
        self.assertEqual(c["given"]["expect"], {"op": ">=", "value": 1.0})
        asked = {q["select"]["class"]: q.get("fields") for q in probes.plan(task)["look"]}
        self.assertEqual(asked, {"Turret": ["x", "y", "yaw", "z"], "Drone": ["x", "y", "z"]})
        with self.assertRaisesRegex(ValueError, "a given is read from the check's play"):
            task_with(probe(given={**given, "measure": {"probe": "files", "select": {"glob": "Saved/SaveGames/*.sav"}, "field": "count"}}))
        plain = task_with(probe())
        self.assertIsNone(tasks.checks(plain)[0][1]["given"])


if __name__ == "__main__":
    unittest.main()
