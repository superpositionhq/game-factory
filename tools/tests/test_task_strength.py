"""Check strength and the task mix (docs/task-strength.md, tools/task_strength.py). Run:
    python -m unittest discover -s tools/tests -p "test_task_strength.py" -v
The same file in game-factory, godot-game-factory and unity-game-factory."""

import copy, importlib.util, json, os, re, shutil, subprocess, sys, tempfile, unittest, unittest.mock

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vg = _load('validate_game_strength', 'validate-game.py')
import task_rubric  # noqa: E402
import task_strength as ts  # noqa: E402

with open(os.path.join(REPO, 'docs', 'task-strength.md'), encoding='utf-8') as _f:
    DOC = _f.read()
BLOCKS = re.findall(r'```json\n(.*?)```', DOC, re.S)
SEED = {'game': 'crate-yard', 'kind': 'feature', 'commit': '1' * 40, 'reference': '2' * 40}


def full_example():
    """The doc's section 8 example, made a task the validator reads (it carries no brief or seeds of its own)."""
    t = json.loads(BLOCKS[-1])
    return dict(t, name='crate-yard-feat-cargo-rides', seed=dict(SEED))


def single_checks():
    """Every one-check example of sections 2 and 3 (one JSON object a line)."""
    out = []
    for b in BLOCKS[:-1]:
        for line in b.strip().splitlines():
            out.append(json.loads(line))
    return out


class DocExamples(unittest.TestCase):
    def test_full_example_meets_every_rule(self):
        t = full_example()
        self.assertEqual(ts.errors(t), [])
        self.assertEqual(task_rubric.errors(t), [])
        self.assertEqual(vg.task_semantic_errors(t), [])
        self.assertEqual(vg.noop_errors(t), [])

    def test_every_check_example_parses_under_the_probe_rules(self):
        checks = single_checks()
        self.assertGreaterEqual(len(checks), 8)
        plays = {}
        for c in checks:
            if c.get('kind') == 'probe':
                self.assertEqual(vg.probe_errors(c, SEED, SEED['reference'], plays), [], c['name'])
            elif 'weight' in c and 'checks' in c:
                self.assertEqual(task_rubric.item_errors(c, 1), [], c.get('id'))


class Rules(unittest.TestCase):
    def test_a_task_without_a_lead_tag_is_never_held(self):
        t = full_example()
        t['tags'] = ['long-thread']
        t['milestones'] = t['milestones'][:2]
        t.pop('rubric')
        self.assertEqual(ts.errors(t), [])

    def test_lead_tags(self):
        t = full_example()
        t['tags'] = ['long-thread', 'lead:physics', 'lead:scene']
        self.assertIn('more than one lead', ts.errors(t)[0])
        t['tags'] = ['lead:explosions']
        self.assertIn('more than one lead', ts.errors(t)[0])
        t['tags'] = ['lead:hud']
        self.assertEqual(ts.lead(t), 'hud')

    def test_rubric_required(self):
        t = full_example()
        t.pop('rubric')
        self.assertTrue(any('rubric' in e for e in ts.errors(t)))

    def test_widget_text_share(self):
        t = full_example()
        ui = {'name': 'crash_banner_shows', 'kind': 'probe', 'required': True, 'weight': 2, 'needs': ['boots_clean'],
              'describe': 'A banner shows after the crash.', 'play': 'look',
              'measure': {'probe': 'ui', 'select': {'kind': 'text'}, 'field': 'text', 'match': 'CRASH', 'of': 'any',
                          'agg': 'max'}, 'expect': {'op': '>=', 'value': 1}}
        t['milestones'][2]['checks'].append(ui)
        t['rubric'].insert(2, dict(t['rubric'][1], id='R03', description='A banner shows.', checks=['crash_banner_shows']))
        for n, i in enumerate(t['rubric'], 1):
            i['id'] = f'R{n:02d}'
        self.assertAlmostEqual(ts.widget_text_share(t), 10 / 40)
        self.assertEqual(ts.errors(t), [])
        t['rubric'][0]['weight'] = 3
        self.assertGreater(ts.widget_text_share(t), 0.25)
        self.assertTrue(any('UI text' in e for e in ts.errors(t)))
        t['tags'] = ['lead:hud']
        self.assertFalse(any('UI text' in e for e in ts.errors(t)))

    def test_share_without_a_rubric_reads_check_weights(self):
        t = full_example()
        t.pop('rubric')
        self.assertEqual(ts.widget_text_share(t), 0.0)

    def test_two_sided_pair(self):
        t = full_example()
        self.assertEqual(ts.two_sided_pairs(t)[0], ('crash_throws_cargo', 'cargo_stays_on_gentle_drive'))
        hard = t['milestones'][2]['checks'][0]
        hard['expect'] = {'op': '>=', 'start_plus': 0}
        self.assertTrue(any('two-sided' in e for e in ts.errors(t)))

    def test_exercise_minimum(self):
        t = full_example()
        t['milestones'][3]['checks'] = [c for c in t['milestones'][3]['checks'] if c['name'] != 'hard_crash_exercised']
        for i in t['rubric']:
            i['checks'] = [n for n in i['checks'] if n != 'hard_crash_exercised']
        self.assertEqual(ts.unexercised_plays(t), ['hard_crash'])
        self.assertTrue(any('hard_crash' in e and 'exercised' in e for e in ts.errors(t)))

    def test_invariants(self):
        t = full_example()
        self.assertEqual(len(ts.invariants(t)), 4)
        for c in t['milestones'][3]['checks']:
            if isinstance(c.get('play'), dict):
                c['play'] = dict(c['play'], every=0.5)
        self.assertTrue(any('invariant' in e for e in ts.errors(t)))

    def test_an_end_reading_is_no_invariant(self):
        c = copy.deepcopy(full_example()['milestones'][3]['checks'][0])
        self.assertTrue(ts.is_invariant(c))
        c['measure']['window'] = [18, 20]
        self.assertFalse(ts.is_invariant(c))
        c['measure'].pop('window')
        c['measure']['at'] = 'end'
        self.assertFalse(ts.is_invariant(c))

    def test_penalty_names_a_probe(self):
        t = full_example()
        self.assertEqual(ts.probe_penalties(t), ['R05', 'R06'])

    def test_mix(self):
        self.assertEqual(ts.mix_errors({'a': 'physics', 'b': 'physics', 'c': 'scene', 'd': 'hud', 'e': 'ai'}), [])
        errs = ts.mix_errors({'a': 'hud', 'b': 'hud', 'c': 'scene', 'd': 'rules', 'e': 'physics'})
        self.assertEqual(len(errs), 2)
        self.assertIn('lead:hud', errs[0])
        self.assertIn('lead:physics', errs[1])
        self.assertEqual(ts.mix_errors({'a': 'hud', 'b': 'hud', 'c': ''}), [])
        ten = {str(n): k for n, k in enumerate(['physics'] * 4 + ['scene'] * 2 + ['hud'] * 2 + ['ai'] * 2)}
        self.assertEqual(ts.mix_errors(ten), [])

    def test_mix_in_genres_with_little_physics(self):
        five = {'a': 'rules', 'b': 'ai', 'c': 'scene', 'd': 'hud', 'e': 'save'}
        self.assertEqual(len(ts.mix_errors(five)), 1)
        self.assertEqual(len(ts.mix_errors(five, 'action-combat')), 1)
        for g in ('casual-puzzle', 'board-card-strategy', 'narrative-adventure'):
            self.assertEqual(ts.mix_errors(five, g), [])
        two_hud = dict(five, e='hud')
        self.assertTrue(any('lead:hud' in e for e in ts.mix_errors(two_hud, 'casual-puzzle')))
        no_scene = dict(five, c='procgen')
        self.assertTrue(any('lead:scene' in e for e in ts.mix_errors(no_scene, 'board-card-strategy')))

    def test_genre_tags(self):
        self.assertEqual(ts.game_genre({'a': ['genre:casual-puzzle'], 'b': ['genre:casual-puzzle', 'lead:ai']}),
                         'casual-puzzle')
        self.assertEqual(ts.game_genre({'a': ['genre:casual-puzzle'], 'b': ['genre:movement']}), '')
        self.assertEqual(ts.game_genre({'a': ['lead:ai']}), '')
        t = full_example()
        self.assertEqual(ts.genre(t), 'racing-sports')
        t['tags'] = t['tags'] + ['genre:chess']
        self.assertTrue(any('genre' in e for e in ts.errors(t)))

    def test_first_written_from_the_row_else_the_commit(self):
        rows = [{'op': 'task.write', 'target': 'Tasks/a.json', 'time': '2026-12-05T10:00:00Z'},
                {'op': 'task.write', 'target': 'Tasks/a.json', 'time': '2026-12-04T09:00:00+02:00'},
                {'op': 'task.open', 'target': 'Tasks/b.json', 'time': '2026-12-01T00:00:00Z'},
                {'op': 'task.write', 'target': 'Tasks/c.json'}, 'not a row']
        added = '@2026-12-06T00:00:00-05:00\n\nTasks/b.json\nTasks/a.json\n@2026-11-30T00:00:00Z\n\nTasks/b.json\n'
        found = ts.first_written(rows, added)
        self.assertEqual(found['a'].isoformat(), '2026-12-04T09:00:00+02:00')   # the earliest row, not the commit
        self.assertEqual(found['b'].isoformat(), '2026-11-30T00:00:00+00:00')   # no task.write row: the first commit
        self.assertNotIn('c', found)                                              # no time and no commit
        self.assertEqual(ts.first_written([], ''), {})

    def test_a_new_task_carries_a_lead(self):
        after, before = ts.SINCE, ts.SINCE.replace(year=2025)
        written = {'new': after, 'led': after, 'old': before, 'bad': after}
        leads = {'new': '', 'led': 'physics', 'old': '', 'bad': None, 'unknown': ''}
        found = ts.lead_missing(leads, written)
        self.assertEqual([n for n, _ in found], ['new'])
        self.assertIn('lead:', found[0][1])

    def test_second_solution_note(self):
        rows = [{'op': 'task.write', 'target': 'Tasks/a.json', 'params': {'second_solution': 'joints that break'}},
                {'op': 'task.write', 'target': 'Tasks/b.json', 'params': {}}]
        self.assertEqual(ts.second_solution_missing(rows, ['a', 'b', 'c']), ['b', 'c'])


class Validator(unittest.TestCase):
    def report(self, t, bar='reject'):
        rep = vg.Report() if hasattr(vg, 'Report') else None
        if rep is None:
            self.skipTest('no Report class')
        old = vg.OPTS.get('strength_bar')
        vg.OPTS['strength_bar'] = bar
        try:
            vg.report_strength(rep, 'repo: Tasks', 'x', ts.errors(t))
        finally:
            vg.OPTS['strength_bar'] = old
        return rep

    def test_a_game_started_before_the_rules_only_warns(self):
        before = ['{"time": "2026-11-20T10:00:00-05:00"}', '{"time": "2026-12-05T10:00:00Z"}', 'not json']
        after = ['{"time": "2026-12-05T10:00:00Z"}']
        self.assertFalse(ts.held(ts.started(before)))
        self.assertTrue(ts.held(ts.started(after)))
        self.assertTrue(ts.held(ts.started([])))   # no start given: held
        t = full_example()
        t['tags'] = ['lead:physics']
        t.pop('rubric')
        old = vg.OPTS.get('started')
        try:
            vg.OPTS['started'] = ts.started(before)
            self.assertEqual(self.report(t, None).count('error'), 0)
            self.assertGreater(self.report(t, 'reject').count('error'), 0)
            vg.OPTS['started'] = ts.started(after)
            self.assertGreater(self.report(t, None).count('error'), 0)
        finally:
            vg.OPTS['started'] = old

    def test_a_new_task_without_a_lead_on_the_tasks_branch(self):
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)

        def commit(name, when):
            os.makedirs(os.path.join(repo, 'Tasks'), exist_ok=True)
            with open(os.path.join(repo, 'Tasks', name + '.json'), 'w', encoding='utf-8') as f:
                json.dump({'name': name, 'tags': ['long-thread']}, f)
            env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
            for args in (('add', 'Tasks'), ('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', name)):
                subprocess.run(['git', '-C', repo, *args], check=True, env=env, capture_output=True)
        subprocess.run(['git', 'init', '-q', '-b', 'tasks', repo], check=True, capture_output=True)
        commit('old', '2026-11-20T10:00:00Z')
        commit('new', '2026-12-04T06:00:00Z')  # the boundary itself requires a lead
        commit('noted', '2026-12-05T11:00:00Z')
        rows = [{'op': 'task.write', 'target': 'Tasks/noted.json', 'time': '2026-12-01T00:00:00Z'}]
        written = vg.tasks_first_written(repo, 'tasks', rows)
        self.assertEqual(sorted(written), ['new', 'noted', 'old'])
        found = ts.lead_missing({'old': '', 'new': '', 'noted': ''}, written)
        self.assertEqual([n for n, _ in found], ['new'])   # 'noted' was first written, by its row, before SINCE
        with open(os.path.join(repo, 'tasks-workflow.jsonl'), 'w', encoding='utf-8') as f:
            f.write(json.dumps(rows[0]) + '\n')
        subprocess.run(['git', '-C', repo, 'add', 'tasks-workflow.jsonl'], check=True, capture_output=True)
        subprocess.run(['git', '-C', repo, '-c', 'user.name=t', '-c', 'user.email=t@t',
                        'commit', '-qm', 'Record the earlier writing'], check=True, capture_output=True)
        # Read the committed workflow and git fallback through the real validator, including origin/tasks.
        cases = [('2026-11-20T10:00:00Z', None, 'warning'), ('2026-12-05T10:00:00Z', None, 'error'),
                 ('2026-11-20T10:00:00Z', 'reject', 'error'), ('2026-12-05T10:00:00Z', 'warn', 'warning')]
        for ref in ('tasks', 'origin/tasks'):
            if ref == 'origin/tasks':
                subprocess.run(['git', '-C', repo, 'update-ref', 'refs/remotes/origin/tasks', 'tasks'],
                               check=True, capture_output=True)
                subprocess.run(['git', '-C', repo, 'checkout', '--detach'], check=True, capture_output=True)
                subprocess.run(['git', '-C', repo, 'branch', '-D', 'tasks'], check=True, capture_output=True)
            for start, bar, severity in cases:
                with self.subTest(ref=ref, start=start, bar=bar), unittest.mock.patch.dict(
                        vg.OPTS, started=ts.started([json.dumps({'time': start})]), strength_bar=bar):
                    rep = vg.Report()
                    vg.check_repo_tasks(rep, repo)
                    findings = [(sev, m) for sev, _a, m in rep.items if 'carries no lead: tag' in m]
                    self.assertEqual([sev for sev, _m in findings], [severity])
                    self.assertIn(f'{ref}:Tasks/new.json:', findings[0][1])

    def test_errors_by_default_warnings_on_request(self):
        t = full_example()
        t['tags'] = ['lead:physics']
        t.pop('rubric')
        self.assertGreater(self.report(t).count('error'), 0)
        rep = self.report(t, 'warn')
        self.assertEqual(rep.count('error'), 0)
        self.assertGreater(rep.count('warning'), 0)

    def test_skill_example_is_untouched(self):
        skill = [d for d in os.listdir(os.path.join(REPO, 'skills')) if d.endswith('write-tasks')][0]
        with open(os.path.join(REPO, "skills", skill, "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        example = json.loads(re.findall(r'```json\n(.*?)```', text[text.index('## 9.'):], re.S)[0])
        self.assertEqual(ts.lead(example), '')
        self.assertEqual(ts.errors(example), [])
        self.assertLessEqual(ts.widget_text_share(example), ts.MAX_WIDGET_SHARE)


if __name__ == '__main__':
    unittest.main()


class UnstatedSelects(unittest.TestCase):
    """A probe that selects by a group, tag or name the instruction never states and the start doesn't have can't be
    met by a solution that never heard of it (a pilot of 2026-12-04: its checks selected a group named only in the
    writer's reference, and a correct build scored 0.105)."""

    TASK = {'instruction': 'The truck carries three loose crates, in the group cargo.',
            'milestones': [{'name': 'done', 'checks': [
                {'kind': 'probe', 'name': 'stack_thrown', 'measure': {'probe': 'objects', 'select': {
                    'tag': 'loose_crates'}, 'field': 'count'}},
                {'kind': 'probe', 'name': 'never_sink', 'measure': {'probe': 'contact', 'a': {'tag': 'cargo'},
                                                                     'b': {'name': 'Platform*'}, 'field': 'depth'}}]}]}

    def test_a_group_only_the_reference_has_is_refused(self):
        self.assertEqual(ts.unstated_selects(self.TASK, lambda w: False), [('stack_thrown', 'tag', 'loose_crates'),
                                                                     ('never_sink', 'name', 'Platform')])

    def test_a_name_the_start_already_has_or_the_instruction_states_is_fine(self):
        self.assertEqual(ts.unstated_selects(self.TASK, lambda w: w == 'Platform'),
                         [('stack_thrown', 'tag', 'loose_crates')])

    def test_only_a_task_with_a_lead_is_held_to_it(self):
        self.assertEqual(ts.errors(self.TASK, lambda w: False), [])
        led = dict(self.TASK, tags=['lead:physics', 'genre:action-combat'])
        self.assertTrue(any('loose_crates' in e for e in ts.errors(led, lambda w: False)))
        self.assertFalse(any('loose_crates' in e for e in ts.errors(led)))  # no repository: the validator can't tell
