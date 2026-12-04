"""task-check.py --seeds: a play with rounds played on a fresh pool of seeds instead of the writer's 0 to 7."""
import unittest

import task_rounds
from task_check import cli
from test_rounds import Game, graded, rests, seed_of, task_with


class Seeds(unittest.TestCase):
    def tearDown(self):
        task_rounds.SEEDS = task_rounds.WRITER_SEEDS

    def test_ranges_and_lists(self):
        self.assertEqual(task_rounds.parse_seeds("8-11"), (8, 9, 10, 11))
        self.assertEqual(task_rounds.parse_seeds("0-2,100,1"), (0, 1, 2, 100))
        for bad in ("", "a", "9-3", "1-500", "-4"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                task_rounds.parse_seeds(bad)

    def test_the_writers_seeds_by_default_and_the_pool_the_flag_names(self):
        self.assertEqual(task_rounds.SEEDS, tuple(range(8)))
        with self.assertRaises(SystemExit):
            cli.main(["somewhere", "--seeds", "9-3"])
        self.assertEqual(task_rounds.SEEDS, tuple(range(8)))

    def test_a_fresh_pool_is_played_and_counted(self):
        task_rounds.SEEDS = task_rounds.parse_seeds("8-39")
        task = task_with(rests())
        game = Game("reference")
        rows, _ = graded(task, game, Game("start"))
        self.assertEqual([seed_of(p["inputs"]) for p in game.plays], list(range(8, 40)))
        row = rows["checks"][0]
        self.assertTrue(row["passed"], row)
        self.assertIn("(32 of 32 rounds passed)", row["detail"])


if __name__ == "__main__":
    unittest.main()
