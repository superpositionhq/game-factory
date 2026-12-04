"""The worked scene composition task of docs/pilots/scene-composition.md keeps every task rule (the task strength rules,
the rubric, the semantic and no-op rules, the schema), and every scene composition example of docs/task-probes.md
section 2.25 is a valid probe. Run:
    python -m unittest discover -s tools/tests -p "test_scene_composition.py" -v"""

import importlib.util, json, os, re, sys, unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vg = _load('validate_game_scene', 'validate-game.py')
import task_rubric  # noqa: E402
import task_strength as ts  # noqa: E402

SEED = {'game': 'market', 'kind': 'feature', 'commit': '1' * 40, 'reference': '2' * 40}


def _blocks(name):
    with open(os.path.join(REPO, 'docs', name), encoding='utf-8') as f:
        return re.findall(r'```json\n(.*?)```', f.read(), re.S)


class SceneExample(unittest.TestCase):
    def test_scene_guidance_is_pilot_only_until_wp8(self):
        with open(os.path.join(REPO, 'docs/pilots/scene-composition.md'), encoding='utf-8') as f:
            guide = f.read()
        self.assertIn('Pilot only — Researcher tasks', guide)
        self.assertIn('WP8', guide)
        with open(os.path.join(REPO, 'skills/write-tasks/SKILL.md'), encoding='utf-8') as f:
            default = f.read()
        self.assertIn('Do not use the new `frame`', default)
        self.assertNotIn('### Scene composition checks', default)
        self.assertNotIn('scene-market.json', default)

    def test_the_complete_example_spec_is_valid(self):
        with open(os.path.join(REPO, 'docs/pilots/examples/scene-market.json'), encoding='utf-8') as f:
            task = json.load(f)
        self.assertEqual(list(vg.check_schema(task, vg.SCHEMAS['game-task'])), [])
        self.assertEqual(vg.task_semantic_errors(task), [])
        self.assertEqual(vg.noop_errors(task), [])
        self.assertEqual(task_rubric.errors(task), [])
        self.assertEqual(ts.errors(task), [])
        kinds = {c['measure']['probe'] for m in task['milestones'] for c in m['checks'] if c['kind'] == 'probe'}
        self.assertLessEqual({'frame', 'sight', 'clearance', 'overlap', 'spacing', 'coverage', 'silhouette'}, kinds)

    def test_the_worked_task_keeps_every_rule(self):
        t = dict(json.loads(_blocks('pilots/scene-composition.md')[-1]), name='market-feat-square-layout', seed=dict(SEED))
        self.assertEqual(ts.lead(t), 'scene')
        self.assertEqual(ts.errors(t), [])
        self.assertEqual(task_rubric.errors(t), [])
        self.assertEqual(vg.task_semantic_errors(t), [])
        self.assertEqual(vg.noop_errors(t), [])
        schema = list(vg.check_schema(dict(t, title='x'), vg.SCHEMAS['game-task']))
        self.assertEqual([p for p in schema if 'missing' not in p], [])
        probes = {c['measure']['probe'] for m in t['milestones'] for c in m['checks'] if c['kind'] == 'probe'}
        self.assertLessEqual({'frame', 'sight', 'clearance', 'overlap', 'spacing', 'coverage'}, probes)

    def test_the_probe_reference_examples_are_valid(self):
        with open(os.path.join(REPO, 'docs', 'pilots', 'scene-probes.md'), encoding='utf-8') as f:
            section = f.read()
        part = section
        for block in re.findall(r'```json\n(.*?)```', part, re.S):
            c = json.loads(block)
            self.assertEqual(vg.probe_errors(c, SEED, SEED['reference'], {}), [], c['name'])

    def test_the_scene_rules(self):
        def errs(measure):
            return vg.scene_errors('a', measure['probe'], measure['field'], measure)
        self.assertEqual(errs({'probe': 'spacing', 'field': 'mirror', 'plane': {'axis': 'x', 'at': 0}}), [])
        self.assertTrue(errs({'probe': 'spacing', 'field': 'mirror'}))
        self.assertTrue(errs({'probe': 'coverage', 'field': 'share'}))
        self.assertTrue(errs({'probe': 'coverage', 'field': 'min', 'box': [1, 0, 0, 1]}))
        self.assertTrue(vg.captures({'probe': 'silhouette'}))


if __name__ == '__main__':
    unittest.main()
