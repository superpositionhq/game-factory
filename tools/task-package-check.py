"""Check that a one-shot task's package has the layout of the team's proved packages (whole-game-task, section 8).

  python tools/task-package-check.py <Tasks/package/<task name>>

Reads only. Prints what is missing or wrong and exits 1, or prints OK and exits 0. It checks the layout and the
form of the files; it does not run the grader, and it cannot tell whether a tolerance is missing from the text.
Python 3.9+ standard library.
"""
import json
import re
import sys
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python 3.9, 3.10
    tomllib = None

RUBRIC_KEYS = {'id', 'description', 'dimension', 'criterion_type', 'criterion_necessity', 'type', 'weight'}
LEVELS = {'1', '0.75', '0.5', '0.25', '0'}
META = ('task_id', 'author_name', 'category', 'tags', 'domain', 'domain_l2', 'domain_l3', 'domain_l4', 'development_type',
        'requirement_form', 'capabilities', 'vl_dependency', 'source_note', 'domain_knowledge', 'ue_version', 'expert_time_minutes')
SECTIONS = ('QA conditions', 'How it is checked', 'Delivery', 'Yours to decide', 'Not wanted')
TRACE = ('check', 'requirement', 'play', 'measure', 'threshold', 'cheapest')
MACHINE_PATH = re.compile(r'[A-Za-z]:\\Users\\|/Users/[^/\s]+/|/home/[^/\s]+/')
TEXT = {'.md', '.toml', '.json', '.bat', '.py', '.txt', '.ini', '.ps1', '.cmd'}


def toml_keys(text):
    """Section -> set of keys, for Python without tomllib: enough to see whether a key is there."""
    out, sec = {'': set()}, ''
    for line in text.splitlines():
        line = line.strip()
        m = re.match(r'\[+\s*([\w.]+)\s*\]+$', line)
        if m:
            sec = m.group(1)
            out.setdefault(sec, set())
        elif re.match(r'[\w-]+\s*=', line):
            out[sec].add(line.split('=', 1)[0].strip())
    return out


def check(pkg):
    bad = []
    need = ['instruction.md', 'task.toml', 'environment/Dockerfile', 'environment/inputs', 'tests/test.bat', 'tests/rubric.json',
            'tests/README.md', 'tests/grader', 'solution/project', 'evidence/README.md', 'evidence/records']
    for rel in need:
        if not (pkg / rel).exists():
            bad.append(f'missing: {rel}')
    if (pkg / 'solution' / 'project').is_dir() and not list((pkg / 'solution' / 'project').glob('*.uproject')):
        bad.append('solution/project has no .uproject')
    assets = pkg / 'environment' / 'inputs' / 'assets'
    if assets.is_dir() and not (assets / 'ASSETS.md').is_file():
        bad.append('environment/inputs/assets has no ASSETS.md (every supplied file, its source and licence)')

    ins = pkg / 'instruction.md'
    text = ins.read_text(encoding='utf-8', errors='replace') if ins.is_file() else ''
    if text:
        heads = [h.lower() for h in re.findall(r'^#+\s*(.+)$', text, re.M)]
        for sec in SECTIONS:
            if not any(sec.lower() in h for h in heads):
                bad.append(f'instruction.md has no section "{sec}"')
        if '[exact]' not in text:
            bad.append('instruction.md marks nothing [exact]')
        if not re.search(r'^\|\s*[A-Z]\d+\s*\|', text, re.M):
            bad.append('instruction.md has no requirement rows with stable ids (| G1 | ... |)')
        if not re.search(r'^\|\s*Q\d+\s*\|', text, re.M):
            bad.append('instruction.md has no QA condition rows (| Q1 | ... |)')
        if 'exports/project' not in text:
            bad.append('instruction.md does not say where the project is delivered (exports/project)')

    rub = pkg / 'tests' / 'rubric.json'
    items = []
    if rub.is_file():
        try:
            items = json.loads(rub.read_text(encoding='utf-8'))
        except ValueError as e:
            bad.append(f'tests/rubric.json does not parse: {e}')
        if not isinstance(items, list) or not items:
            bad.append('tests/rubric.json is not a list of items')
            items = []
        seen = set()
        for n, it in enumerate(items, 1):
            if not isinstance(it, dict) or set(it) - {'levels'} != RUBRIC_KEYS:
                bad.append(f'rubric item {n}: keys must be exactly {sorted(RUBRIC_KEYS)} (and levels on a gradient item)')
                continue
            if it['type'] == 'gradient' and (not isinstance(it.get('levels'), dict) or set(it['levels']) != LEVELS):
                bad.append(f"rubric item {it['id']}: a gradient item has levels for exactly {sorted(LEVELS, reverse=True)}, each saying in words what earns it")
            if it['type'] == 'binary' and 'levels' in it:
                bad.append(f"rubric item {it['id']}: a binary item has no levels")
            if it['id'] in seen:
                bad.append(f"rubric item {it['id']}: id used twice")
            seen.add(it['id'])
            if it['type'] not in ('binary', 'gradient'):
                bad.append(f"rubric item {it['id']}: type must be binary or gradient")
            if not isinstance(it['weight'], int) or isinstance(it['weight'], bool) or it['weight'] == 0:
                bad.append(f"rubric item {it['id']}: weight must be a whole number, not 0")
        if items and text:
            for it in items:
                if isinstance(it, dict) and isinstance(it.get('id'), str) and re.search(rf"\b{re.escape(it['id'])}\b.*\b(points?|weight)", text):
                    bad.append(f"instruction.md names rubric item {it['id']} with its points: the points are in rubric.json only")
        if text and re.search(r'^\|.*\b(weight|points)\b.*\|\s*$', text, re.M | re.I) and re.search(r'\brubric\b', text, re.I):
            bad.append('instruction.md seems to print the rubric with its points: say what is checked and its tolerance, never the points')

    readme = pkg / 'tests' / 'README.md'
    if readme.is_file():
        rt = readme.read_text(encoding='utf-8', errors='replace')
        head = next((l.lower() for l in rt.splitlines() if l.startswith('|') and 'check' in l.lower()), '')
        miss = [c for c in TRACE if c not in head]
        if miss:
            bad.append('tests/README.md has no trace table with the columns check, requirement ids, play, measure, threshold, cheapest change that passes it')

    toml = pkg / 'task.toml'
    if toml.is_file():
        tt = toml.read_text(encoding='utf-8', errors='replace')
        keys = toml_keys(tt)
        meta = keys.get('metadata', set())
        for k in META:
            if k not in meta:
                bad.append(f'task.toml [metadata] has no {k}')
        for sec, k in (('agent', 'timeout_sec'), ('verifier', 'timeout_sec'), ('environment', 'os')):
            if k not in keys.get(sec, set()):
                bad.append(f'task.toml [{sec}] has no {k}')
        if 'artifacts' not in keys['']:
            bad.append('task.toml has no artifacts')
        if tomllib:
            try:
                d = tomllib.loads(tt)
                m = d.get('metadata') or {}
                if m.get('development_type') not in ('T1', 'T2', 'T3'):
                    bad.append('task.toml development_type must be T1, T2 or T3')
                if not isinstance(m.get('expert_time_minutes'), int) or m.get('expert_time_minutes', 0) <= 0:
                    bad.append("task.toml expert_time_minutes must be the person's real minutes on the game, above 0")
            except Exception as e:
                bad.append(f'task.toml does not parse: {e}')

    for p in pkg.rglob('*'):
        if not p.is_file() or p.suffix.lower() not in TEXT or p.stat().st_size > 2_000_000:
            continue
        rel = p.relative_to(pkg).as_posix()
        if rel.startswith(('tests/python/', 'solution/project/Intermediate', 'solution/project/Saved', 'solution/project/Binaries')):
            continue
        m = MACHINE_PATH.search(p.read_text(encoding='utf-8', errors='replace'))
        if m:
            bad.append(f"{rel}: a path of somebody's machine ({m.group(0)})")
    return bad


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    pkg = Path(argv[1])
    if not pkg.is_dir():
        sys.exit(f'not a folder: {pkg}')
    bad = check(pkg)
    for b in bad:
        print('not right:', b)
    print('OK' if not bad else f'NOT OK: {len(bad)} thing(s)')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
