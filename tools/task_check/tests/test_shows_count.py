"""A ui measure's `shows_count` (the Lab's game grader 1.46.0): whether the UI shows, as a number in any format, how
many actors a select matches in the same sample."""

import unittest

from task_check import probes, tasks

SIDES = [{"class": "TBUnit", "where": [{"prop": "Side", "op": "==", "value": 0}]},
         {"class": "TBUnit", "where": [{"prop": "Side", "op": "==", "value": 1}]}]


def measure(**more):
    return tasks.measure({"probe": "ui", "select": {"kind": "text"}, "field": "shows_count", "count_of": SIDES,
                          "agg": "mean", **more})


def probe_of(m, frames):
    ui, *sides = probes.needs(m)
    measures = {probes.query_id(ui): [{"t": t, "rows": [{"kind": "text", "text": x} for x in texts]}
                                      for t, texts, _ in frames]}
    for i, q in enumerate(sides):
        measures[probes.query_id(q)] = [{"t": t, "rows": [{"name": f"U{k}"} for k in range(c[i])]}
                                        for t, _, c in frames]
    return {"measures": measures}


class ShowsCount(unittest.TestCase):
    def test_counts_in_any_format(self):
        m = measure()
        self.assertEqual(probes.series(m, probe_of(m, [(18.0, ["10 vs 14"], [10, 14])])), [(18.0, 1.0)])
        self.assertEqual(probes.series(m, probe_of(m, [(18.0, ["Heronfolk 10", "Kitefolk 14"], [10, 14]),
                                                       (21.0, ["Food 200"], [9, 13])])), [(18.0, 1.0), (21.0, 0.0)])
        self.assertEqual(probes.series(m, probe_of(m, [(18.0, ["10 chosen", "People 13/5"], [10, 14])])),
                         [(18.0, 0.0)], "every side's count, not one")
        self.assertEqual(probes.series(measure(tolerance=1), probe_of(m, [(18.0, ["10 vs 13"], [10, 14])])),
                         [(18.0, 1.0)])


if __name__ == "__main__":
    unittest.main()
