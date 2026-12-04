"""Check strength and the task mix (owner, 2026-12-03; docs/task-strength.md). Standard library only; the same file in
game-factory, godot-game-factory and unity-game-factory.

These rules hold a task written under docs/task-strength.md: a task that carries a `lead:<kind>` tag. A task without
one (every task written before 2026-12-03) is left as it was, so no task that exists can fail on them; a task first
written at or after SINCE must carry one (lead_missing).

errors(t) is what a tagged task breaks; mix_errors(leads, genre) what a game whose every task is tagged breaks;
widget_text_share(t) the share of a task's positive weight that reads UI text or rectangles; held(started) whether a
game's findings are errors or only warnings; lead_missing(leads, first_written(...)) the new tasks that carry no lead."""

import json
import math
from datetime import datetime, timezone

LEAD = 'lead:'
# The task kinds a task can be led by (docs/task-strength.md, section 1).
LEADS = ('hud', 'physics', 'scene', 'ai', 'animation', 'procgen', 'save', 'perf', 'audio', 'rules')
GENRE = 'genre:'
# The game's category, as a tag on each of its tasks (the rubric's eight categories).
GENRES = ('action-combat', 'movement', 'racing-sports', 'casual-puzzle', 'board-card-strategy', 'management-simulation',
          'survival-building', 'narrative-adventure')
# Genres with little physics (owner, 2026-12-03): tasks led by rules, ai or procgen count toward their floor of 2.
LIGHT_PHYSICS = ('casual-puzzle', 'board-card-strategy', 'narrative-adventure')
MECHANISM_STANDINS = ('rules', 'ai', 'procgen')
UI_PROBES = ('ui', 'widgets', 'seen')                  # measures that read UI text or UI rectangles
NO_OUTCOME = ('builds', 'boots', 'still_works', 'quality')
EXERCISED = '_exercised'                               # the name ending of an exercise-minimum probe
MAX_WIDGET_SHARE = 0.25                                # of the positive weight, in a task not led by the HUD
MIN_INVARIANTS = 2                                     # whole-play invariant probes, on at least 2 plays
INVARIANT_EVERY = 0.2                                  # a play samples at least this often to read "never" or "always"
INVARIANT_SPAN = 0.8                                   # and the window covers at least this share of the play
INVARIANT_AGGS = ('min', 'max', 'all', 'any')
UP, DOWN = ('>', '>='), ('<', '<=')


def lead(t):
    """The task's lead kind, '' when it carries no lead tag, or None when its lead tags are wrong."""
    tags = [x for x in (t.get('tags') or []) if isinstance(x, str) and x.startswith(LEAD)]
    if not tags:
        return ''
    if len(tags) != 1 or tags[0][len(LEAD):] not in LEADS:
        return None
    return tags[0][len(LEAD):]


def genre(t):
    """The task's genre tag, '' when it has none, or None when its genre tags are wrong."""
    tags = [x for x in (t.get('tags') or []) if isinstance(x, str) and x.startswith(GENRE)]
    if not tags:
        return ''
    if len(tags) != 1 or tags[0][len(GENRE):] not in GENRES:
        return None
    return tags[0][len(GENRE):]


def game_genre(tags):
    """The genre of a game from its tasks' tags ({name: tags}): the one genre its tasks name, else ''."""
    found = {genre({'tags': v}) for v in tags.values()} - {''}
    return found.pop() if len(found) == 1 and None not in found else ''


def _checks(t):
    return [(m.get('name'), c) for m in t.get('milestones') or [] if isinstance(m, dict)
            for c in m.get('checks') or [] if isinstance(c, dict)]


def _play_name(c):
    p = c.get('play')
    return p.get('name') if isinstance(p, dict) else p


def _required_probe(c):
    return c.get('kind') == 'probe' and c.get('required', True)


def _outcome(group, c):
    return group not in NO_OUTCOME and _required_probe(c) and (c.get('weight', 1) or 0) > 0


def check_weights(t):
    """{check name: the positive weight it carries}: from the rubric when the task has one (each positive item's weight
    shared evenly by its checks), else from the checks' own weights in the outcome milestones."""
    found = t.get('rubric')
    out = {}
    if isinstance(found, list) and found:
        for i in found:
            if not isinstance(i, dict) or not isinstance(i.get('weight'), (int, float)) or i['weight'] <= 0:
                continue
            names = [n for n in i.get('checks') or [] if isinstance(n, str)]
            for n in names:
                out[n] = out.get(n, 0) + i['weight'] / len(names)
        return out
    for group, c in _checks(t):
        w = c.get('weight', 1)
        if group not in NO_OUTCOME and isinstance(w, (int, float)) and w > 0:
            out[c.get('name')] = out.get(c.get('name'), 0) + w
    return out


def reads_ui(c):
    m = c.get('measure') if isinstance(c.get('measure'), dict) else {}
    return c.get('kind') == 'probe' and m.get('probe') in UI_PROBES


def widget_text_share(t):
    """The share of the task's positive weight on checks that read UI text or UI rectangles (ui, widgets, seen)."""
    weights = check_weights(t)
    total = sum(weights.values())
    if not total:
        return 0.0
    ui = sum(w for n, w in weights.items() for _, c in _checks(t) if c.get('name') == n and reads_ui(c))
    return ui / total


def _direction(c):
    op = (c.get('expect') or {}).get('op') if isinstance(c.get('expect'), dict) else None
    return 'up' if op in UP else 'down' if op in DOWN else None


def two_sided_pairs(t):
    """Pairs of required probes that read the same quantity (probe and field) on different plays, one bounded from
    below and one from above: "a gentle play never does X" beside "a hard play always does X"."""
    probes = [c for _, c in _checks(t) if _required_probe(c) and isinstance(c.get('measure'), dict)]
    pairs = []
    for i, a in enumerate(probes):
        for b in probes[i + 1:]:
            ma, mb = a['measure'], b['measure']
            if (ma.get('probe'), ma.get('field')) != (mb.get('probe'), mb.get('field')):
                continue
            if _play_name(a) == _play_name(b) or {_direction(a), _direction(b)} != {'up', 'down'}:
                continue
            pairs.append((a.get('name'), b.get('name')))
    return pairs


def is_invariant(c):
    """A whole-play "never" or "always": min, max, all or any over a task play sampled every 0.2 s or more often,
    over a window that covers most of the play (no `at`, no `since`)."""
    if not _required_probe(c):
        return False
    m, p = c.get('measure') if isinstance(c.get('measure'), dict) else {}, c.get('play')
    if not isinstance(p, dict) or m.get('agg') not in INVARIANT_AGGS or 'at' in m or 'since' in m:
        return False
    every, seconds = p.get('every', 0.5), p.get('seconds')
    if not isinstance(every, (int, float)) or every > INVARIANT_EVERY or not isinstance(seconds, (int, float)):
        return False
    w = m.get('window')
    if w is None:
        return True
    return isinstance(w, list) and len(w) == 2 and all(isinstance(x, (int, float)) for x in w) \
        and (min(w[1], seconds) - w[0]) >= INVARIANT_SPAN * seconds


def invariants(t):
    return [c for _, c in _checks(t) if is_invariant(c)]


def unexercised_plays(t):
    """The task plays an outcome probe reads that no required `*_exercised` probe reads too: a play that skipped the
    behaviour would pass its outcome vacuously (docs/task-strength.md, rule 2)."""
    outcome_plays, exercised = [], set()
    for group, c in _checks(t):
        if not isinstance(c.get('play'), dict):
            continue
        name = _play_name(c)
        if _required_probe(c) and str(c.get('name', '')).endswith(EXERCISED):
            exercised.add(name)
        elif _outcome(group, c) and name not in outcome_plays:
            outcome_plays.append(name)
    return [p for p in outcome_plays if p not in exercised]


def probe_penalties(t):
    """The rubric's penalty items that name at least one probe check (a measured counter-check, not a judge alone)."""
    kinds = {c.get('name'): c.get('kind') for _, c in _checks(t)}
    return [i.get('id') for i in t.get('rubric') or [] if isinstance(i, dict)
            and isinstance(i.get('weight'), (int, float)) and i['weight'] < 0
            and any(kinds.get(n) == 'probe' for n in i.get('checks') or [])]


SELECT_WORDS = ('tag', 'name')  # what a select names a group, tag or name by


def _words(value):
    """(key, word) of every tag or name any select inside `value` (a measure: its select, a and b, a since event's
    measure, a near point's object) names; a wildcard name by its longest plain run of 3 or more characters."""
    found = []
    if isinstance(value, dict):
        for key in SELECT_WORDS:
            word = value.get(key)
            if isinstance(word, str) and word:
                if key == 'name':
                    runs = sorted((r for r in word.replace('?', '*').split('*') if len(r) >= 3), key=len)
                    word = runs[-1] if runs else None
                if word:
                    found.append((key, word))
        for v in value.values():
            found += _words(v)
    elif isinstance(value, list):
        for v in value:
            found += _words(v)
    return found


def unstated_selects(t, in_start=None):
    """[(check, key, word)] of the probe selects naming a group, tag or name that neither the instruction states nor
    the start already has (`in_start`, word -> bool: the start commit's files hold it; none when the validator can't
    tell, and then none is listed): a solution can't know to make it (a pilot of 2026-12-04 graded a correct build 0.105
    because its checks selected a group named only in the writer's reference)."""
    if in_start is None:
        return []
    text = str(t.get('instruction') or '').lower()
    out, seen = [], set()
    for _, c in _checks(t):
        if c.get('kind') != 'probe':
            continue
        for key, word in _words(c.get('measure')):
            if (key, word) in seen or word.lower() in text or in_start(word):
                continue
            seen.add((key, word))
            out.append((c.get('name'), key, word))
    return out


def errors(t, in_start=None):
    """What a task that carries a lead tag breaks of docs/task-strength.md; [] for a task without one. `in_start` (word
    -> bool): whether the start commit's files hold a word, when the validator has the game's repository."""
    if not isinstance(t, dict):
        return []
    kind = lead(t)
    if kind == '':
        return []
    if kind is None:
        return [f'its tags hold more than one lead, or a lead not one of {", ".join(LEAD + k for k in LEADS)}']
    errs = []
    if genre(t) is None:
        errs.append(f'its tags hold more than one genre, or a genre not one of {", ".join(GENRE + g for g in GENRES)}')
    if not t.get('rubric'):
        errs.append("a led task carries the rubric's rubric (weights 10, 7, 3 and penalties)")
    if kind != 'hud':
        share = widget_text_share(t)
        if share > MAX_WIDGET_SHARE + 1e-9:
            errs.append(f'checks that read UI text or UI rectangles (ui, widgets, seen) carry {round(100 * share)}% of '
                        f'the positive weight; a task led by {kind} keeps them at {round(100 * MAX_WIDGET_SHARE)}% or '
                        'less: read the world state the HUD reports, not the HUD')
    if not two_sided_pairs(t):
        errs.append('no two-sided pair: two required probes of the same probe and field on different plays, one '
                    '">"/">=" and one "<"/"<=" (a gentle play never does X, a hard play always does X)')
    for p in unexercised_plays(t):
        errs.append(f'task play {p} holds an outcome probe but no required probe named *{EXERCISED} on the same play '
                    '(an exercise minimum: the behaviour happened enough to be judged)')
    inv = invariants(t)
    plays = {_play_name(c) for c in inv}
    if len(inv) < MIN_INVARIANTS or len(plays) < 2:
        errs.append(f'{len(inv)} whole-play invariant probe(s) on {len(plays)} play(s): at least {MIN_INVARIANTS}, on '
                    f'at least 2 task plays (agg min, max, all or any; every {INVARIANT_EVERY} s or less; a window of '
                    f'at least {round(100 * INVARIANT_SPAN)}% of the play)')
    for name, key, word in unstated_selects(t, in_start):
        errs.append(f'check {name} selects by {key} "{word}", which the instruction never states and the start '
                    'doesn\'t have: a solution can\'t know to make it. Say it in the instruction ("the crates are in the '
                    'group cargo") or select by what the instruction says')
    if t.get('rubric') and not probe_penalties(t):
        errs.append('no penalty item names a probe: each shortcut the task invites gets a measured counter-check')
    return errs


def mix_errors(leads, genre_of_game=''):
    """What a game's tasks ({name: lead kind}) break of the mix rule, when every task carries a lead tag: at most one
    task in five led by the HUD, at least two in five by physics or a mechanism, at least one in five by scene
    composition. In a casual-puzzle, board-card-strategy or narrative-adventure game (`genre_of_game`, from the tasks'
    genre: tags), tasks led by rules, ai or procgen count toward the two. Untagged tasks (None or '') leave the rule
    unchecked."""
    if not leads or any(not k for k in leads.values()):
        return []
    n, errs = len(leads), []
    count = {k: sum(v == k for v in leads.values()) for k in LEADS}
    most_hud, least_physics, least_scene = max(1, n // 5), max(2, math.floor(2 * n / 5)), max(1, n // 5)
    if count['hud'] > most_hud:
        errs.append(f'{count["hud"]} of {n} tasks led by the HUD, menus or text (lead:hud): at most {most_hud}')
    light = genre_of_game in LIGHT_PHYSICS
    hard = count['physics'] + (sum(count[k] for k in MECHANISM_STANDINS) if light else 0)
    if hard < least_physics:
        kinds = 'lead:physics, lead:rules, lead:ai or lead:procgen' if light else 'lead:physics'
        errs.append(f'{hard} of {n} tasks led by physics or a mechanism ({kinds}): at least {least_physics}')
    if count['scene'] < least_scene:
        errs.append(f'{count["scene"]} of {n} tasks led by scene composition (lead:scene): at least {least_scene}')
    return errs


def second_solution_missing(rows, names):
    """The led tasks of `names` with no task.write row in tasks-workflow.jsonl (`rows`, parsed) that names a second,
    different correct solution in params.second_solution."""
    said = {str(r.get('target', '')).rsplit('/', 1)[-1][:-len('.json')] for r in rows if isinstance(r, dict)
            and r.get('op') == 'task.write' and str(r.get('target', '')).endswith('.json')
            and isinstance(r.get('params'), dict) and str(r['params'].get('second_solution', '')).strip()}
    return [n for n in names if n not in said]


# A game started before these rules were merged (its workflow.jsonl's first row) may be finished under them by a session
# that pulled the new skill mid-game: its findings are warnings, so no game in progress meets new errors. A game started
# from this moment on is held to them. --strength-bar reject|warn overrides the choice for one run.
SINCE = datetime.fromisoformat('2026-12-04T06:00:00+00:00')


def _when(value):
    """A time with its offset (ISO 8601, `Z` allowed), None for anything else."""
    try:
        at = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (ValueError, TypeError):
        return None
    return at if at.tzinfo is not None else None


def started(lines):
    """When a game was started: the earliest `time` of its workflow.jsonl rows (`lines`, text), None when no row
    gives one."""
    first = None
    for line in lines:
        try:
            row = json.loads(line)
        except (ValueError, TypeError):
            continue
        at = _when(row.get('time')) if isinstance(row, dict) else None
        if at is not None and (first is None or at < first):
            first = at
    return first


def held(started_at):
    """Whether a game started at `started_at` (started()) is held to these rules: one started at SINCE or later, or one
    whose start no row gives."""
    return started_at is None or started_at >= SINCE


def _task_name(path):
    path = str(path).strip()
    return path.rsplit('/', 1)[-1][:-len('.json')] if path.startswith('Tasks/') and path.endswith('.json') else None


def first_written(rows, added=''):
    """{task name: when it was first written}: the earliest `time` of its task.write rows in tasks-workflow.jsonl
    (`rows`, parsed), else the first commit that added Tasks/<name>.json on the tasks branch (`added`, the text of
    `git log --diff-filter=A --format=@%cI --name-only <tasks branch> -- Tasks`). A task neither gives is left out."""
    out, from_git = {}, {}
    for r in rows:
        if not isinstance(r, dict) or r.get('op') != 'task.write':
            continue
        name, at = _task_name(r.get('target', '')), _when(r.get('time'))
        if name and at is not None and (name not in out or at < out[name]):
            out[name] = at
    at = None
    for line in added.splitlines():
        if line.startswith('@'):
            at = _when(line[1:].strip())
            continue
        name = _task_name(line)
        if name and at is not None and (name not in from_git or at < from_git[name]):
            from_git[name] = at
    for name, when in from_git.items():
        out.setdefault(name, when)
    return out


def lead_missing(leads, written):
    """[(name, finding)] for the tasks of `leads` ({name: lead kind}) that carry no lead tag though first written at
    or after SINCE (`written`, first_written()): a task written under these rules is led. A task first written
    earlier, or whose first writing nothing gives, is never held to it (a returned or shipped task stays untagged)."""
    return [(n, f'first written {written[n].astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC, on or after '
                f'{SINCE:%Y-%m-%d %H:%M} UTC, and it carries no lead: tag: a task written under these rules carries '
                f'exactly one ({", ".join(LEAD + k for k in LEADS)})')
            for n in sorted(leads) if leads[n] == '' and n in written and written[n] >= SINCE]
