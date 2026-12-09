"""Check that a one-shot task's package has the layout of the team's newest T2 packages (whole-game-task, section 8).

  python tools/task-package-check.py <Tasks/package/<task name>>

Reads only. Prints what is missing or wrong and exits 1, or prints OK and exits 0. It checks the layout and the
form of the files; it does not run the grader, and it cannot tell whether a tolerance is missing from the text.
Where the newest proved package differs from this check, the package is right: say so and fix this file.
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

RUBRIC_KEYS = {'id', 'stage', 'lane', 'title', 'type', 'weight'}
NEED = ('instruction.md', 'task.toml', 'environment/Dockerfile', 'environment/files/project', 'environment/files/inputs/GDD.md',
        'solution/solve.sh', 'tests/test.sh', 'tests/grader/grade.py', 'tests/grader/rubric.json', 'tests/grader/start_digest.json',
        'tools/FREEZE.md')
GDD_SECTIONS = ('scope', 'deliverables', 'test interface', 'build and run')
INSTRUCTION_SAYS = (('/app/inputs/GDD.md', 'where the design document is'), ('/app/project', 'the start project'),
                    ('/out/project', 'where the project is delivered'), ('no network', 'that there is no network'))
MACHINE_PATH = re.compile(r'[A-Za-z]:\\Users\\|/Users/[^/\s]+/|/home/[^/\s]+/')
TEXT = {'.md', '.toml', '.json', '.sh', '.py', '.txt', '.ini', '.svg'}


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


def read(p):
    return p.read_text(encoding='utf-8', errors='replace') if p.is_file() else ''


def check(pkg):
    bad = [f'missing: {rel}' for rel in NEED if not (pkg / rel).exists()]
    start = pkg / 'environment' / 'files' / 'project'
    if start.is_dir():
        if not list(start.glob('*.uproject')):
            bad.append('environment/files/project (the start) has no .uproject')
        if (start / 'Content').is_dir() and any((start / 'Content').rglob('*.uasset')):
            bad.append('environment/files/project (the start) has content: the start of a one-shot task is an empty project')
    if not (pkg / 'solution' / 'reference.tar.gz').is_file() and not (pkg / 'solution' / 'art').is_dir():
        bad.append('solution has neither reference.tar.gz nor the art scripts solve.sh needs')

    ins = read(pkg / 'instruction.md')
    if ins:
        low = ins.lower()
        for needle, what in INSTRUCTION_SAYS:
            if needle.lower() not in low:
                bad.append(f'instruction.md does not say {what} ({needle})')
        for head in ('what you have', 'what to deliver'):
            if head not in low:
                bad.append(f'instruction.md has no "{head.capitalize()}" part')
        if 'scores nothing' not in low and 'scores 0' not in low:
            bad.append("instruction.md does not give each part's start condition (a part that does not start scores nothing; an unchanged start scores 0)")
        if len(ins.splitlines()) > 90:
            bad.append('instruction.md is long: the design document is GDD.md, and instruction.md says what there is, what to deliver and how it is checked')
    gdd = read(pkg / 'environment' / 'files' / 'inputs' / 'GDD.md')
    if gdd:
        heads = [h.lower() for h in re.findall(r'^##\s*(.+)$', gdd, re.M)]
        for sec in GDD_SECTIONS:
            if not any(sec in h for h in heads):
                bad.append(f'GDD.md has no section on "{sec}"')
        if '1200' not in gdd or '675' not in gdd:
            bad.append('GDD.md does not give the window size (1200 by 675)')

    items = []
    rub = pkg / 'tests' / 'grader' / 'rubric.json'
    if rub.is_file():
        try:
            items = json.loads(rub.read_text(encoding='utf-8'))
        except ValueError as e:
            bad.append(f'tests/grader/rubric.json does not parse: {e}')
        if not isinstance(items, list) or not items:
            bad.append('tests/grader/rubric.json is not a list of items')
            items = []
        seen = set()
        for n, it in enumerate(items, 1):
            if not isinstance(it, dict) or set(it) != RUBRIC_KEYS:
                bad.append(f'rubric item {n}: keys must be exactly {sorted(RUBRIC_KEYS)}')
                continue
            if it['id'] in seen:
                bad.append(f"rubric item {it['id']}: id used twice")
            seen.add(it['id'])
            if not str(it['id']).startswith(str(it['stage'])):
                bad.append(f"rubric item {it['id']}: the id begins with its stage ({it['stage']})")
            if it['type'] not in ('binary', 'gradient'):
                bad.append(f"rubric item {it['id']}: type must be binary or gradient")
            if not isinstance(it['weight'], int) or isinstance(it['weight'], bool) or it['weight'] == 0:
                bad.append(f"rubric item {it['id']}: weight must be a whole number, not 0")
    for name, text in (('instruction.md', ins), ('GDD.md', gdd)):
        if text and re.search(r'^\|.*\b(weight|points)\b.*\|\s*$', text, re.M | re.I) and re.search(r'\brubric\b', text, re.I):
            bad.append(f'{name} seems to print the rubric with its points: say what is checked and its tolerance, never the points')

    tt = read(pkg / 'task.toml')
    if tt:
        keys = toml_keys(tt)
        for sec, k in (('', 'schema_version'), ('', 'artifacts'), ('metadata', 'category'), ('metadata', 'tags'),
                       ('metadata', 'expert_time_estimate_hours'), ('metadata', 'verification_explanation'),
                       ('agent', 'timeout_sec'), ('limits', 'max_usd'), ('verifier', 'timeout_sec'), ('environment', 'os')):
            if k not in keys.get(sec, set()):
                bad.append(f"task.toml {'[' + sec + '] ' if sec else ''}has no {k}")
        if tomllib:
            try:
                d = tomllib.loads(tt)
                if (d.get('environment') or {}).get('os') != 'linux':
                    bad.append('task.toml [environment] os is not linux: the newest packages run on Linux')
                h = (d.get('metadata') or {}).get('expert_time_estimate_hours')
                if not isinstance(h, (int, float)) or isinstance(h, bool) or h <= 0:
                    bad.append("task.toml expert_time_estimate_hours must be the person's real hours on the game, above 0")
            except Exception as e:
                bad.append(f'task.toml does not parse: {e}')

    for p in pkg.rglob('*'):
        if not p.is_file() or p.suffix.lower() not in TEXT or p.stat().st_size > 2_000_000:
            continue
        m = MACHINE_PATH.search(p.read_text(encoding='utf-8', errors='replace'))
        if m:
            bad.append(f"{p.relative_to(pkg).as_posix()}: a path of somebody's machine ({m.group(0)})")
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
