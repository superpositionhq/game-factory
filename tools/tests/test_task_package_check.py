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

INSTRUCTION = '''# A Game

Requirement numbers are stable. Everything marked **[exact]** is the contract. Create the project at
`C:/workspace/exports/project/`.

## 1. What to build
## 2. Rules
| ID | Requirement |
|---|---|
| G1 | The ball rolls. |
## 3. QA conditions [exact]
| ID | Requirement |
|---|---|
| Q1 | QA allows 10% either way on every speed. |
## 4. How it is checked
The grader plays matches on fixed seeds.
## 5. Delivery
`C:/workspace/exports/project/UEGame.uproject`
## 6. Yours to decide
## 7. Not wanted
'''
TOML = '''version = "1.3"
artifacts = ["/workspace/exports"]
[metadata]
task_id = "X"
author_name = "A"
category = "unreal-engine"
tags = ["ue5.8"]
domain = "d"
domain_l2 = "d"
domain_l3 = "d"
domain_l4 = "d"
development_type = "T2"
requirement_form = "detailed"
capabilities = "c"
vl_dependency = "y"
source_note = "s"
domain_knowledge = "k"
ue_version = "5.8.2"
expert_time_minutes = 450
[agent]
timeout_sec = 1.0
[verifier]
environment_mode = "shared"
timeout_sec = 1.0
[environment]
os = "windows"
'''
ITEM = dict(id='R01', description='d', dimension='x', criterion_type='Objective', criterion_necessity='Explicit', type='binary', weight=10)


def make(root):
    for d in ('environment/inputs/assets', 'tests/grader', 'solution/project', 'evidence/records'):
        (root / d).mkdir(parents=True)
    (root / 'instruction.md').write_text(INSTRUCTION, encoding='utf-8')
    (root / 'task.toml').write_text(TOML, encoding='utf-8')
    (root / 'environment/Dockerfile').write_text('FROM scratch\n', encoding='utf-8')
    (root / 'environment/inputs/assets/ASSETS.md').write_text('# assets\n', encoding='utf-8')
    (root / 'tests/test.bat').write_text('rem\n', encoding='utf-8')
    (root / 'tests/rubric.json').write_text(json.dumps([ITEM]), encoding='utf-8')
    (root / 'tests/README.md').write_text('| Check | Requirement IDs | Play | Measure | Threshold | Cheapest change that passes it |\n|---|---|---|---|---|---|\n', encoding='utf-8')
    (root / 'solution/project/UEGame.uproject').write_text('{}', encoding='utf-8')
    (root / 'evidence/README.md').write_text('# proof\n', encoding='utf-8')


class TaskPackageCheck(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.pkg = Path(self.temp.name) / 'pkg'
        self.pkg.mkdir()
        make(self.pkg)

    def test_whole_package_is_ok(self):
        self.assertEqual(tpc.check(self.pkg), [])

    def test_missing_parts_are_named(self):
        (self.pkg / 'tests/test.bat').unlink()
        (self.pkg / 'solution/project/UEGame.uproject').unlink()
        bad = '\n'.join(tpc.check(self.pkg))
        self.assertIn('tests/test.bat', bad)
        self.assertIn('.uproject', bad)

    def test_rubric_form(self):
        (self.pkg / 'tests/rubric.json').write_text(json.dumps([dict(ITEM, extra=1), dict(ITEM, id='R02', type='maybe'), dict(ITEM, id='R03', weight=0)]), encoding='utf-8')
        bad = '\n'.join(tpc.check(self.pkg))
        self.assertIn('rubric item 1', bad)
        self.assertIn('R02', bad)
        self.assertIn('R03', bad)

    def test_instruction_form_and_machine_paths(self):
        text = INSTRUCTION.replace('## 4. How it is checked', '## 4. Notes') + '\nbuilt at C:\\Users\\someone\\game\n'
        (self.pkg / 'instruction.md').write_text(text, encoding='utf-8')
        bad = '\n'.join(tpc.check(self.pkg))
        self.assertIn('How it is checked', bad)
        self.assertIn("somebody's machine", bad)

    def test_gradient_levels(self):
        levels = {'1': 'all', '0.75': 'most', '0.5': 'half', '0.25': 'some', '0': 'few'}
        good = dict(ITEM, id='R02', type='gradient', levels=levels)
        (self.pkg / 'tests/rubric.json').write_text(json.dumps([ITEM, good]), encoding='utf-8')
        self.assertEqual(tpc.check(self.pkg), [])
        (self.pkg / 'tests/rubric.json').write_text(json.dumps([dict(good, levels={'1': 'all'}), dict(ITEM, id='R03', levels=levels)]), encoding='utf-8')
        bad = '\n'.join(tpc.check(self.pkg))
        self.assertIn('R02', bad)
        self.assertIn('R03', bad)

    def test_expert_minutes(self):
        (self.pkg / 'task.toml').write_text(TOML.replace('expert_time_minutes = 450', 'expert_time_minutes = 0'), encoding='utf-8')
        if tpc.tomllib:
            self.assertIn('expert_time_minutes', '\n'.join(tpc.check(self.pkg)))


if __name__ == '__main__':
    unittest.main()
