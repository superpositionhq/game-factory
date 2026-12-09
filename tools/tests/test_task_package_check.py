"""task-package-check.py on a small package made here, and on the same package with things taken away."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('task_package_check', TOOLS / 'task-package-check.py')
tpc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tpc)

INSTRUCTION = '''# A Game: build the whole game

Build the game described in `/app/inputs/GDD.md`.

What you have:
- `/app/project`: an empty Unreal C++ project.
- There is no network.

What to deliver: the whole project at `/out/project`.

Each part has its own start condition, and a part that does not start scores nothing. A hand-back that leaves the
start unchanged scores 0.
'''
GDD = '''# A Game: game design document

Every screen size is for a 1200x675 window.

## 1. Pillars and scope
## 2. Deliverables and where they go
## 3. Rules
## 4. Test interface
## 5. Build and run on Linux
'''
TOML = '''schema_version = "1.4"
artifacts = ["/out/project"]
[metadata]
category = "Software"
tags = ["Unreal Engine"]
expert_time_estimate_hours = 12.5
verification_explanation = "QA plays it."
[agent]
timeout_sec = 28800.0
[limits]
max_usd = 200.0
[verifier]
environment_mode = "separate"
timeout_sec = 7200.0
[environment]
os = "linux"
'''
ITEM = dict(id='A1', stage='A', lane='art', title='the ball', type='gradient', weight=7)


def make(root):
    for d in ('environment/files/project', 'environment/files/inputs', 'solution', 'tests/grader', 'tools'):
        (root / d).mkdir(parents=True)
    (root / 'instruction.md').write_text(INSTRUCTION, encoding='utf-8')
    (root / 'task.toml').write_text(TOML, encoding='utf-8')
    (root / 'environment/Dockerfile').write_text('FROM scratch\n', encoding='utf-8')
    (root / 'environment/files/project/Game.uproject').write_text('{}', encoding='utf-8')
    (root / 'environment/files/inputs/GDD.md').write_text(GDD, encoding='utf-8')
    (root / 'solution/solve.sh').write_text('#!/bin/bash\n', encoding='utf-8')
    (root / 'solution/reference.tar.gz').write_bytes(b'x')
    (root / 'tests/test.sh').write_text('#!/bin/bash\n', encoding='utf-8')
    (root / 'tests/grader/grade.py').write_text('pass\n', encoding='utf-8')
    (root / 'tests/grader/rubric.json').write_text(json.dumps([ITEM, dict(ITEM, id='Q1', stage='Q', title='flicker (hidden)', weight=3)]), encoding='utf-8')
    (root / 'tests/grader/start_digest.json').write_text('{}', encoding='utf-8')
    (root / 'tools/FREEZE.md').write_text('# freeze\n', encoding='utf-8')


class TaskPackageCheck(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.pkg = Path(self.temp.name) / 'pkg'
        self.pkg.mkdir()
        make(self.pkg)

    def bad(self):
        return '\n'.join(tpc.check(self.pkg))

    def test_whole_package_is_ok(self):
        self.assertEqual(tpc.check(self.pkg), [])

    def test_missing_parts_are_named(self):
        (self.pkg / 'tests/test.sh').unlink()
        (self.pkg / 'environment/files/project/Game.uproject').unlink()
        (self.pkg / 'solution/reference.tar.gz').unlink()
        bad = self.bad()
        self.assertIn('tests/test.sh', bad)
        self.assertIn('.uproject', bad)
        self.assertIn('reference.tar.gz', bad)

    def test_start_must_be_empty(self):
        (self.pkg / 'environment/files/project/Content').mkdir()
        (self.pkg / 'environment/files/project/Content/A.uasset').write_bytes(b'x')
        self.assertIn('empty project', self.bad())

    def test_rubric_form(self):
        (self.pkg / 'tests/grader/rubric.json').write_text(json.dumps([dict(ITEM, extra=1), dict(ITEM, id='B2', type='maybe'), dict(ITEM, id='A3', weight=0)]), encoding='utf-8')
        bad = self.bad()
        self.assertIn('rubric item 1', bad)
        self.assertIn('B2', bad)
        self.assertIn('A3', bad)

    def test_instruction_gdd_and_machine_paths(self):
        (self.pkg / 'instruction.md').write_text(INSTRUCTION.replace('/out/project', 'the output folder') + '\nbuilt at /Users/someone/game\n', encoding='utf-8')
        (self.pkg / 'environment/files/inputs/GDD.md').write_text(GDD.replace('## 4. Test interface\n', ''), encoding='utf-8')
        bad = self.bad()
        self.assertIn('/out/project', bad)
        self.assertIn('test interface', bad)
        self.assertIn("somebody's machine", bad)

    def test_task_toml(self):
        (self.pkg / 'task.toml').write_text(TOML.replace('os = "linux"', 'os = "windows"').replace('max_usd = 200.0\n', ''), encoding='utf-8')
        bad = self.bad()
        self.assertIn('max_usd', bad)
        if tpc.tomllib:
            self.assertIn('linux', bad)


if __name__ == '__main__':
    unittest.main()
