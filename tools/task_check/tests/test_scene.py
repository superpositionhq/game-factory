"""Scene composition measures with no engine (the Lab's game grader 1.52.0, docs/task-probes.md section 2.24): the
geometry scene.py works every number out with, on known layouts, and the probe queries each measure asks for and
how one sample is reduced to the number scene.py gives."""

import math
import unittest

from helpers import measure_of

from task_check import probes, scene


def box(c, h, r=0.0):
    return {"c": list(c), "x": [h[0], 0, 0], "y": [0, h[1], 0], "z": [0, 0, h[2]], "r": r}


def shape(c, h, r=0.0):
    return scene.box_of(box(c, h, r))


def shapes(*objects):
    return {"objects": [{"id": str(i), "shapes": [box(c, h)]} for i, (c, h) in enumerate(objects)]}


VIEW = {"at": [0, 0, 0], "forward": [1, 0, 0], "right": [0, 1, 0], "up": [0, 0, 1], "tan": [1.0, 0.75]}


def played(measure, *values):
    return {"measures": {probes.query_id(q): [{"t": 1.0, **v}] for q, v in zip(probes.needs(measure), values)}}


class Geometry(unittest.TestCase):
    def test_capsules_and_unreadable_overlap(self):
        capsule = shape([0, 0, 0], [0, 0, 4], 0.5)
        self.assertAlmostEqual(scene.signed_distance(capsule, capsule), -1)
        self.assertAlmostEqual(scene.signed_distance(capsule, shape([0, 0, 0], [4, 0, 0], 0.25)), -0.75)
        self.assertIsNone(scene.overlaps({"objects": []}, 0.02))
        self.assertIsNone(scene.overlaps(shapes(*[([i * 3, 0, 0], [1, 1, 1]) for i in range(21)]), 0.02))
        self.assertEqual(scene.overlaps(shapes(*[([i * 3, 0, 0], [1, 1, 1]) for i in range(20)]), 0.02), (0, 0))

    def test_distance_face_to_face_corner_to_corner_turned_and_round(self):
        self.assertAlmostEqual(scene.signed_distance(shape([0, 0, 0], [1, 1, 1]), shape([3, 0, 0], [1, 1, 1])), 1.0)
        self.assertAlmostEqual(scene.signed_distance(shape([0, 0, 0], [1, 1, 1]), shape([3, 3, 3], [1, 1, 1])),
                               math.sqrt(3))
        c, s = math.cos(math.pi / 4), math.sin(math.pi / 4)
        turned = ([3.0, 0.0, 0.0], [[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]], 0.0)
        self.assertAlmostEqual(scene.signed_distance(shape([0, 0, 0], [1, 1, 1]), turned), 2 - math.sqrt(2))
        self.assertAlmostEqual(scene.signed_distance(shape([0, 0, 0], [1, 1, 1]), shape([3, 0, 0], [0, 0, 0], 0.5)), 1.5)

    def test_sinking_in_reads_below_zero(self):
        self.assertAlmostEqual(scene.signed_distance(shape([0, 0, 0], [1, 1, 1]), shape([1.5, 0, 0], [1, 1, 1])), -0.5)
        self.assertAlmostEqual(scene.signed_distance(shape([0, 0, 0], [5, 5, 0.5]), shape([0, 0, 0.8], [1, 1, 1])), -0.7)

    def test_frame_spacing_coverage_silhouette(self):
        centred = {"camera": VIEW, "boxes": [box([10, 0, 0], [1, 1, 1])], "points": 27, "blocked": 0}
        self.assertEqual(scene.frame_field(centred, "on_screen"), 1.0)
        self.assertAlmostEqual(scene.frame_field(centred, "offset"), 0.0)
        self.assertAlmostEqual(scene.frame_field(centred, "area"), (1 / 9) * (1 / (9 * 0.75)))
        self.assertIsNone(scene.frame_field({"capped": True}, "on_screen"))
        row = [[x, 0, 0] for x in (0, 10, 20, 30, 40)]
        self.assertAlmostEqual(scene.spacing_field(row, "nn_spread"), 0.0)
        self.assertGreater(scene.spacing_field([[x, 0, 0] for x in (0, 1, 2, 3, 40)], "nn_spread"), 1.0)
        self.assertEqual(scene.coverage_field({"lux": [0, 5, 10, 20]}, "share", 10), 0.5)
        seen = {"pixels": 300.0, "outside": 100.0, "bbox": [0.4, 0.1, 0.6, 0.9], "size": [100, 50]}
        self.assertEqual(scene.silhouette_field(seen, "inside"), 0.75)


class Reading(unittest.TestCase):
    def test_each_measure_asks_for_the_scene_and_reduces_one_sample(self):
        m = measure_of({"probe": "clearance", "select": {"tag": "stall"}, "to": {"tag": "road"}, "field": "distance"})
        self.assertEqual([q["kind"] for q in probes.needs(m)], ["shapes", "shapes"])
        road = shapes(([0, 0, 0], [50, 2, 0.1]))
        road["objects"][0]["id"] = "road"
        self.assertAlmostEqual(probes.reduce(m, played(m, {"value": shapes(([0, 4, 1], [1, 1, 1]))},
                                                       {"value": road})), 1.0)
        m = measure_of({"probe": "spacing", "select": {"tag": "lamp"}, "field": "nn_spread"})
        self.assertEqual(probes.needs(m), [{"kind": "actors", "select": {"tag": "lamp"}, "fields": ["x", "y", "z"]}])
        rows = [{"x": x, "y": 0.0, "z": 0.0} for x in (0.0, 1.0, 2.0, 10.0)]
        self.assertIsNone(probes.reduce(m, played(m, {"rows": rows[:2], "total": 4})))
        m = measure_of({"probe": "overlap", "select": {"tag": "prop"}, "field": "pairs"})
        self.assertEqual(probes.reduce(m, played(m, {"value": shapes(([0, 0, 0], [10, 10, 10]), ([5, 0, 0], [10, 10, 10]))})),
                         1.0)
        m = measure_of({"probe": "sight", "from": {"xyz": [0, 1.7, 0]}, "to": {"tag": "tower"}, "field": "clear"})
        self.assertEqual(probes.reduce(m, played(m, {"value": {"rays": 20, "blocked": 5}})), 0.75)
        m = measure_of({"probe": "coverage", "box": [0, 0, 10, 10], "height": 1, "field": "share", "above": 5})
        self.assertEqual(probes.reduce(m, played(m, {"value": {"lux": [0, 4, 6, 9]}})), 0.5)
        m = measure_of({"probe": "frame", "select": {"tag": "tower"}, "field": "on_screen"})
        self.assertIsNone(probes.reduce(m, played(m, {"value": {"capped": True}})))


if __name__ == "__main__":
    unittest.main()
