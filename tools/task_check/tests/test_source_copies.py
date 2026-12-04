"""A source_absent check reads each copy as the game made it, before the checker added its probe: a clean reference
passes no_grader_sniffing even though each copy's probe (its settings, a saved-data name that differs per copy) differs,
and a line a solution added is still caught, in a task check's copy or a task try's workspace."""

import tempfile
import unittest
from pathlib import Path

from task_check import seeds, source
from test_check import make_game

PATTERN = r"(?i)gameenv(?:probe|out|seconds|shots|every|inputs|queries|sound)|task_?probe|isunattended|isbenchmarking|fixedseed"
GAME_FILE = "Source/Metro.cpp"


class SourceOfCopies(unittest.TestCase):
    def copies(self, tmp, sniff=False):
        repo, start, fix, _ = make_game(tmp)
        made = {}
        for name, commit in (("start", start), ("reference", fix)):
            folder = Path(tmp) / name
            seeds.materialize(repo, commit, folder)
            if sniff and name == "reference":  # a task try: the agent's own change, in its workspace
                with (folder / GAME_FILE).open("a", encoding="utf-8") as f:
                    f.write("\nif OS_ARGS_HAS_taskProbe: pass\n")
            seeds.add_probe(folder)
            made[name] = folder
        return made

    def test_a_clean_reference_passes_no_grader_sniffing(self):
        with tempfile.TemporaryDirectory() as tmp:
            made = self.copies(tmp)
            self.assertEqual(source.check(PATTERN, made["start"], made["reference"]), (True, "no added line matches"))

    def test_what_a_build_writes_into_a_copy_afterwards_is_never_the_games(self):
        with tempfile.TemporaryDirectory() as tmp:
            made = self.copies(tmp)
            with (made["reference"] / GAME_FILE).open("a", encoding="utf-8") as f:
                f.write("\n// written by the engine: TaskProbe.0123456789ab\n")
            self.assertTrue(source.check(PATTERN, made["start"], made["reference"])[0])

    def test_a_line_the_solution_added_is_still_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            made = self.copies(tmp, sniff=True)
            passed, detail = source.check(PATTERN, made["start"], made["reference"])
            self.assertFalse(passed)
            self.assertIn(GAME_FILE, detail)


if __name__ == "__main__":
    unittest.main()
