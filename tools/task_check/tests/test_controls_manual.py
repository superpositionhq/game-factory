"""The house rule's controls-manual check, as docs/task-strength.md writes it (section 2), read by the checker."""

import json
import unittest
from pathlib import Path

from helpers import measure_of

from task_check import probes

DOC = Path(__file__).resolve().parents[3] / "docs" / "task-strength.md"


def the_docs_check():
    lines = [line.strip() for line in DOC.read_text(encoding="utf-8").splitlines()
             if line.strip().startswith('{"name": "no_controls_manual"')]
    assert len(lines) == 2 and lines[0] == lines[1].rstrip(","), "section 2 and the example hold the same line"
    return json.loads(lines[0])


def labels(*texts):
    """Text elements side by side along the bottom of the screen, as a probe returns them."""
    return [{"kind": "text", "text": t, "x": 0.02 + i * 0.12, "y": 0.9, "w": 0.11, "h": 0.03}
            for i, t in enumerate(texts)]


MANUAL = labels("[WASD] MOVE [SPACE] JUMP [E] USE [Q] DASH [ESC] PAUSE")


class ControlsManual(unittest.TestCase):
    def setUp(self):
        check = the_docs_check()
        self.measure, self.line = measure_of(check["measure"]), check["expect"]["value"]
        self.qid = probes.query_id(probes.needs(self.measure)[0])

    def share(self, *frames):
        samples = [{"t": 15 + i * 0.5, "rows": rows} for i, rows in enumerate(frames)]
        value, why = probes.measured(self.measure, {"measures": {self.qid: samples}}, "")
        self.assertIsNotNone(value, why)
        return value

    def test_a_manual_drawn_as_one_label_or_in_pieces_is_read_in_every_frame(self):
        split = labels("[WASD] MOVE [", "SPACE] JU", "MP [E] USE [Q", "] DASH [ESC] PAUSE")
        self.assertEqual(self.share(MANUAL, MANUAL), 1.0)
        self.assertEqual(self.share(split, split), 1.0)

    def test_prompts_at_the_point_of_use_and_status_gauges_are_no_manual(self):
        prompts = labels("[E] OPEN", "[ESC] BACK")
        gauges = labels("FUEL [---------]", "HEAT [######]", "SPEED <....|....>")
        self.assertEqual(self.share(prompts, prompts), 0.0)
        self.assertEqual(self.share(gauges, gauges), 0.0)

    def test_the_penalty_fires_on_a_manual_shown_most_of_the_time_and_not_on_one_shown_briefly(self):
        none = labels("[E] OPEN")
        most = self.share(MANUAL, MANUAL, MANUAL, MANUAL, none)
        brief = self.share(MANUAL, MANUAL, MANUAL, none, none)
        self.assertEqual((most, brief), (0.8, 0.6))
        self.assertFalse(most < self.line, "four frames in five: the check fails, so the penalty fires")
        self.assertTrue(brief < self.line)

    def test_only_text_wholly_inside_the_rect_is_joined_and_a_select_without_a_rect_joins_none(self):
        def text(rect):
            select = {"kind": "text", **({"rect": rect} if rect else {})}
            return measure_of({"probe": "ui", "select": select, "field": "text", "match": "ADA 1200"})

        name, score = labels("ADA")[0], {**labels("ADA")[0], "text": "1200", "y": 0.95}
        self.assertTrue({"x", "y", "w", "h"} <= set(probes.needs(text([0, 0, 1, 1]))[0]["fields"]))
        self.assertTrue(probes.ui_rect_text([name, score], text([0, 0, 1, 1])))
        self.assertFalse(probes.ui_rect_text([name, score], text([0, 0, 1, 0.97])), "the score reaches past the rect")
        self.assertFalse(probes.ui_rect_text([name, score], text(None)))


if __name__ == "__main__":
    unittest.main()
