#!/usr/bin/env python3
"""Validate a game against the final game format (docs/game-format-v1.json, prose docs/game-format.md).

    python tools/validate-game.py <games>/<slug>                 # the repo, its Dataset/ and Dataset.zip if present
    python tools/validate-game.py --dataset <Dataset.zip|folder>  # a dataset alone (what a consumer receives)
    options: --no-layout (skip tools/validate-dataset.ps1), --no-zip, --json <file>, --quiet,
             --checks-mode warn|reject (writer checks default to warnings during rollout),
             --task-bar reject|warn (the task bar of 2026-11-26 rejects a game made from now on),
             --strength-bar reject|warn (docs/task-strength.md holds every task with a lead: tag; without it, a game
             started before task_strength.SINCE only warns)

Checks the repo (required files, engine, .gitignore, Git LFS for binaries, README images, banned names,
assets.manifest.json in the one unified format with every listed file committed under Content/ or RawAssets/,
workflow.jsonl rows) and the dataset contents (manifest.json, workflow.jsonl, git.log,
ReplayScripts/Verification/report.json against docs/schemas/, cross-file rules, and in Dataset.zip every asset file
inside UEProject/). The dataset layout (entries, video format, hashes, README sections) is
tools/validate-dataset.ps1, which this script runs too on Windows unless --no-layout.

Verdict: VALID (no errors), INVALID (errors). Exit code 0 / 2. Warnings never change the verdict.
Standard library only (Python 3.10+).
"""
import argparse, datetime, io, json, os, re, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
SPEC = json.load(open(os.path.join(REPO, 'docs', 'game-format-v1.json'), encoding='utf-8'))
SCHEMAS = {n: json.load(open(os.path.join(REPO, 'docs', 'schemas', n + '.schema.json'), encoding='utf-8'))
           for n in ('workflow-row', 'dataset-manifest', 'replay-report', 'assets-manifest', 'game-task', 'task-check', 'writer-task-scores')}


class Report:
    def __init__(self):
        self.items = []  # (severity, area, message)

    def error(self, area, msg): self.items.append(('error', area, msg))
    def warn(self, area, msg): self.items.append(('warning', area, msg))
    def note(self, area, msg): self.items.append(('note', area, msg))

    def count(self, sev): return sum(1 for s, _, _ in self.items if s == sev)


# ---- a small JSON Schema subset validator (type, required, properties, additionalProperties: false, minProperties,
# ---- enum, const, pattern, minLength, minimum, items, minItems, $ref "#/$defs/...") --------------------------------
import task_rounds  # noqa: E402  (tools/task_rounds.py, beside this file)
import task_rubric  # noqa: E402
import task_strength  # noqa: E402  (tools/task_strength.py, beside this file)
from writer_checks import _is, check_schema, check_errors, score_errors, task_checks


def schema_errors(rep, area, value, name, limit=20):
    problems = list(check_schema(value, SCHEMAS[name]))
    for p in problems[:limit]:
        rep.error(area, p)
    if len(problems) > limit:
        rep.error(area, f'... and {len(problems) - limit} more schema problems')
    return not problems


# ---- shared content checks ---------------------------------------------------------------------------------------------
def check_workflow(rep, area, lines, allow_schema=None):
    """lines: iterable of text lines of a workflow.jsonl. Returns ids of user.direction rows."""
    seen, directions, prev_seq, bad_rows, n, empty_reason = set(), set(), None, 0, 0, 0
    problems = []
    grouped = {}  # schema problem (row-independent text) -> [count, first line]
    for i, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
        n += 1
        try:
            row = json.loads(line)
        except ValueError as e:
            problems.append(f'line {i}: not JSON ({e})')
            continue
        if allow_schema and isinstance(row, dict) and row.get('schema') in allow_schema:
            row = dict(row, schema='ue-workflow/v0')
        errs = list(check_schema(row, SCHEMAS['workflow-row']))
        if errs:
            bad_rows += 1
            for e in errs:
                g = grouped.setdefault(e, [0, i])
                g[0] += 1
            continue
        if not row['reason'].strip():
            empty_reason += 1
        if row['id'] in seen:
            problems.append(f'line {i}: duplicate id {row["id"]}')
        seen.add(row['id'])
        if prev_seq is not None and row['seq'] <= prev_seq:
            problems.append(f'line {i}: seq {row["seq"]} not after {prev_seq}')
        prev_seq = row['seq']
        if row['op'] == 'user.direction':
            if row['actor'] != 'user' or row['reason_source'] != 'user_direction' or not str(row['params'].get('direction', '')).strip():
                problems.append(f'line {i}: user.direction row needs actor user, reason_source user_direction, params.direction')
            directions.add(row['id'])
        if 'direction' in row and row['direction'] not in directions:
            problems.append(f'line {i}: direction {row["direction"]} is not an earlier user.direction row')
    for e, (count, first) in sorted(grouped.items(), key=lambda kv: -kv[1][0])[:15]:
        rep.error(area, f'{count} row(s), first at line {first}: {e}')
    for p in problems[:25]:
        rep.error(area, p)
    if len(problems) > 25:
        rep.error(area, f'... {len(problems) - 25} more')
    if empty_reason:
        rep.warn(area, f'{empty_reason} row(s) with an empty reason')
    if n == 0:
        rep.error(area, 'no rows')
    else:
        rep.note(area, f'{n} rows, {bad_rows} not matching the row schema, {len(directions)} user.direction rows')
    return directions


def check_git_log(rep, area, stream):
    g = SPEC['dataset']['git_log']
    first = stream.readline().rstrip('\r\n')
    if first != g['first_line']:
        rep.error(area, f'first line must be "{g["first_line"]}", got {first[:40]!r}')
    shas, expect, problems = [], None, []
    commit_rx, author_rx, date_rx = re.compile(g['commit_line']), re.compile(g['author_pattern']), re.compile(g['date_pattern'])
    for i, line in enumerate(stream, 2):
        line = line.rstrip('\r\n')
        if expect is None:
            if line.startswith('commit ') and not line.startswith(' '):
                if not commit_rx.match(line):
                    problems.append(f'line {i}: bad commit line {line[:60]!r}')
                    continue
                shas.append(line[7:])
                expect = list(g['fields_in_order'])
            continue
        field = expect.pop(0)
        if not line.startswith(field + ':'):
            problems.append(f'line {i}: expected "{field}:" after commit {shas[-1][:8]}, got {line[:40]!r}')
            expect = None
            continue
        value = line[len(field) + 1:].strip()
        if field in ('Author', 'Committer') and not author_rx.match(value):
            problems.append(f'line {i}: {field} "{value[:40]}" is not anonymised (dev_NN)')
        if field in ('AuthorDate', 'CommitDate') and not date_rx.match(value):
            problems.append(f'line {i}: {field} "{value}" is not ISO 8601')
        if not expect:
            expect = None
    if len(set(shas)) != len(shas):
        problems.append('a commit appears twice')
    for p in problems[:20]:
        rep.error(area, p)
    if not shas:
        rep.error(area, 'no commits')
    else:
        rep.note(area, f'{len(shas)} commits')
    return shas[-1] if shas else None


def git_ls(repo):
    out = subprocess.run(['git', '-C', repo, '-c', 'core.quotepath=off', 'ls-files', '-z'], capture_output=True)
    return [p for p in out.stdout.decode('utf-8', 'replace').split('\0') if p]


def check_assets_manifest(rep, area, data, present):
    """data: parsed assets.manifest.json; present(path) -> True when the file (or, for a path ending in /, any file
    under the folder) is there."""
    if not isinstance(data, dict) or data.get('schema') != 'assets-manifest/v1':
        rep.error(area, 'not in the unified format (schema "assets-manifest/v1"): convert with tools/migrate-assets-manifest.py')
        return
    schema_ok = schema_errors(rep, area, data, 'assets-manifest')
    # the schema's if/then/else (the small validator above does not evaluate it): in-house assets (origin "studio")
    # carry a description instead of a url; every other asset needs an https url
    for i, a in enumerate(data.get('assets') if isinstance(data.get('assets'), list) else []):
        if not isinstance(a, dict):
            continue
        if a.get('origin') == 'studio':
            if not str(a.get('description', '')).strip():
                rep.error(area, f'$.assets[{i}] ({a.get("name")}): origin studio needs a "description"')
        elif not str(a.get('url', '')).startswith('https://'):
            rep.error(area, f'$.assets[{i}] ({a.get("name")}): needs an https "url" (or origin "studio" with a description, for in-house assets)')
    if not schema_ok:
        return
    missing, outside, n = [], [], 0
    for a in data['assets']:
        for f in a['files']:
            n += 1
            if not re.match(r'^(Content|RawAssets)/', f):
                outside.append(f'{a["name"]}: {f}')
            if not present(f):
                missing.append(f'{a["name"]}: {f}')
    for m in outside[:10]:
        rep.error(area, f'asset path outside Content/ or RawAssets/: {m}')
    for m in missing[:15]:
        rep.error(area, f'listed asset file not present: {m}')
    if len(missing) > 15:
        rep.error(area, f'... {len(missing) - 15} more listed files not present')
    rep.note(area, f'{len(data["assets"])} assets, {n} listed paths, {len(missing)} missing')


# ---- dataset (folder or zip) -------------------------------------------------------------------------------------------
# What a dataset's files may unpack to in all: four times the largest dataset upload (64 GiB). A bigger dataset is
# refused before any file in it is read, so every check can read a whole dataset in its time.
MAX_UNPACKED = 256 << 30


class DatasetView:
    def __init__(self, path):
        self.path = path
        self.zip = None
        if path.lower().endswith('.zip'):
            self.zip = zipfile.ZipFile(path)
            names = [n for n in self.zip.namelist() if not n.endswith('/')]
            tops = sorted({n.split('/')[0] for n in names})
            self.top = tops[0] if len(tops) == 1 else None
            self.names = {n[len(self.top) + 1:]: n for n in names} if self.top else {}
            self.sizes = {n[len(self.top) + 1:]: self.zip.getinfo(n).file_size for n in names} if self.top else {}
        else:
            self.top = os.path.basename(os.path.normpath(path))
            self.names, self.sizes = {}, {}
            for d, _, fs in os.walk(path):
                for f in fs:
                    full = os.path.join(d, f)
                    rel = os.path.relpath(full, path).replace('\\', '/')
                    self.names[rel] = full
                    self.sizes[rel] = os.path.getsize(full)
        # what its files unpack to: a zip's sizes as its directory says them, or a folder's files
        self.unpacked = sum(i.file_size for i in self.zip.infolist()) if self.zip else sum(self.sizes.values())

    def has(self, rel): return rel in self.names
    def has_dir(self, rel): return any(n.startswith(rel.rstrip('/') + '/') for n in self.names)

    def open_text(self, rel):
        if self.zip:
            return io.TextIOWrapper(self.zip.open(self.names[rel]), encoding='utf-8-sig', errors='replace')
        return open(self.names[rel], encoding='utf-8-sig', errors='replace')

    def json(self, rel):
        with self.open_text(rel) as f:
            return json.load(f)


def dataset_platform_errors(m, v):
    """A dataset's platform (manifest `m`, view `v`): the manifest's platform and the project's Platform.json say the
    same (a full dataset holds the project; a desktop game has neither), and a mobile game's full dataset names its
    APK in build.apk, which is in Build/ (the repo Dataset/ has no Build/). The videos' size is the layout check's
    (tools/validate-dataset.ps1)."""
    errs = []
    said = m.get('platform')
    build = m.get('build') if isinstance(m.get('build'), dict) else {}
    if m['variant'] != 'repo-dataset':
        held = None
        if v.has('UEProject/' + PLATFORM_FILE):
            try:
                with v.open_text('UEProject/' + PLATFORM_FILE) as f:
                    held = platform_said(f.read())
            except ValueError as e:
                return [f'UEProject/{e}']
        if held != (said or {}).get('orientation'):
            errs.append(f'platform {json.dumps(said)} differs from UEProject/{PLATFORM_FILE} '
                        f'({"a mobile game held in " + held if held else "none: a desktop game"})')
    if said and m['variant'] == 'full' and build.get('apk') is None:
        errs.append("build.apk is null or missing on a mobile game. A mobile game's dataset carries its APK, "
                    "Build/Android/<name>.apk: make the release on a machine with the Android toolchain "
                    "(machine/check.ps1; docs/new-machine.md, Android)")
    if build.get('apk') is not None:
        if not said:
            errs.append('build.apk on a desktop game (no platform)')
        elif not v.has('Build/' + build['apk']):
            errs.append(f"build.apk Build/{build['apk']} is not in the dataset")
    return errs


def check_dataset(rep, path, area='dataset'):
    v = DatasetView(path)
    if v.unpacked > MAX_UNPACKED:
        rep.error(area, f'the files unpack to {v.unpacked / (1 << 30):.1f} GiB in all, more than {MAX_UNPACKED >> 30} '
                        'GiB: a dataset this large is refused before any file in it is read')
        return
    if v.zip and not v.top:
        rep.error(area, 'the zip must hold exactly one top folder (<game>/)')
        return
    if not v.has('manifest.json'):
        rep.error(area, 'no manifest.json')
        return
    try:
        m = v.json('manifest.json')
    except ValueError as e:
        rep.error(area, f'manifest.json is not JSON: {e}')
        return
    ok = schema_errors(rep, f'{area}: manifest.json', m, 'dataset-manifest')
    if not ok:
        return
    a = f'{area}: manifest.json'
    if v.zip and m['game'] != v.top:
        rep.error(a, f'game "{m["game"]}" differs from the zip top folder "{v.top}"')
    listed = {f['path']: f for f in m['files']}
    for p, f in listed.items():
        if p not in v.sizes:
            rep.error(a, f'files[] lists {p}, not in the dataset')
        elif v.sizes[p] != f['bytes']:
            rep.error(a, f'{p}: {v.sizes[p]} bytes, manifest says {f["bytes"]}')
    if m['totals']['files'] != len(m['files']) or m['totals']['bytes'] != sum(f['bytes'] for f in m['files']):
        rep.error(a, 'totals do not match files[]')
    for s in m['scenarios']:
        if s['file'] not in listed:
            rep.error(a, f'scenario file {s["file"]} not in files[]')
    if m['variant'] == 'full' and not isinstance(m.get('build'), dict):
        rep.error(a, 'variant full needs a build object')
    if m['variant'] == 'repo-dataset' and m.get('build') is not None:
        rep.error(a, 'variant repo-dataset has build null')
    for e in dataset_platform_errors(m, v):
        rep.error(a, e)
    # workflow.jsonl
    directions = set()
    if v.has('workflow.jsonl'):
        with v.open_text('workflow.jsonl') as f:
            directions = check_workflow(rep, f'{area}: workflow.jsonl', f)
        with v.open_text('workflow.jsonl') as f:
            OPTS['started'] = task_strength.started(f)
    else:
        rep.error(area, 'no workflow.jsonl')
    # git.log
    last = None
    if v.has('git.log'):
        with v.open_text('git.log') as f:
            last = check_git_log(rep, f'{area}: git.log', f)
        if last and last != m['commit']:
            rep.error(f'{area}: git.log', f'last commit {last[:12]} differs from manifest commit {m["commit"][:12]}')
    else:
        rep.error(area, 'no git.log')
    # replay report
    rp = 'ReplayScripts/Verification/report.json'
    if v.has(rp):
        r = v.json(rp)
        if schema_errors(rep, f'{area}: report.json', r, 'replay-report'):
            if r['final_commit'] != m['commit']:
                rep.error(f'{area}: report.json', f'final_commit {r["final_commit"][:12]} differs from manifest commit {m["commit"][:12]}')
            # the verdict is metadata (user rule: the replay is required but need not pass); manifest and report agree
            rv = m.get('replay_verification')
            if isinstance(rv, dict) and 'pass' in rv and bool(rv['pass']) != bool(r['verdict']['pass']):
                rep.error(f'{area}: report.json', f'verdict pass {r["verdict"]["pass"]} differs from manifest replay_verification.pass {rv["pass"]}')
            if not r['verdict']['pass']:
                rep.note(f'{area}: report.json', 'creation replay verification FAIL (metadata)')
    elif m['status'] == 'complete':
        rep.error(area, f'status complete but no {rp}')
    if m['status'] == 'complete':
        if m['pending']:
            rep.error(a, 'status complete with pending entries')
        if not isinstance(m.get('replay_verification'), dict) or not isinstance(m['replay_verification'].get('pass'), bool):
            rep.error(a, 'status complete needs replay_verification with pass true or false')
    else:
        rep.warn(a, f'status pending: {", ".join(m["pending"]) or "(nothing listed)"}')
    # replay_verification is null only while ReplayScripts/ is pending (docs/game-deliverable.md: "null while pending")
    if m.get('replay_verification') is None and not any(str(p).rstrip('/') == 'ReplayScripts' for p in m['pending']):
        rep.error(a, 'replay_verification is null but ReplayScripts/ is not listed as pending')
    # videos: at least one (user rule 2026-10-19: one recorded scenario is enough), unless Gameplay/ is listed as pending
    if not m['scenarios'] and not any(str(p).rstrip('/') == 'Gameplay' for p in m['pending']):
        rep.error(a, 'no scenario videos: a delivery has at least one, or lists Gameplay/ as pending')
    # a game without a gameplay video is rejected at upload (user rule 2026-11-10): pending Gameplay/ is never delivered
    if any(str(p).rstrip('/') == 'Gameplay' for p in m['pending']):
        rep.error(a, 'Gameplay/ is pending: a game is rejected without a gameplay video; record a scenario of the release '
                     'commit and package again')
    # v1.2: Brief/, the person's directions, History/
    if m['layout'] in ('dataset-layout/v1.2', 'dataset-layout/v1.3'):
        b = m.get('brief')
        if not isinstance(b, dict):
            rep.error(a, 'layout v1.2 needs brief {"brief": "Brief/brief.md", "design": "Brief/design.md"}')
        for rel in ('Brief/brief.md', 'Brief/design.md'):
            if not v.has(rel):
                rep.error(area, f'no {rel}')
            elif v.sizes[rel] < 200:
                rep.error(area, f'{rel} is nearly empty ({v.sizes[rel]} bytes)')
        if not directions:
            rep.warn(f'{area}: workflow.jsonl', "no user.direction rows: the person's directions are recorded nowhere else")
        if m['variant'] == 'full':
            check_history(rep, area, v, m)
            check_sessions(rep, area, v, m)
            if m['layout'] == 'dataset-layout/v1.3':
                check_tasks(rep, area, v, m)
        else:
            if m.get('history') is not None or v.has_dir('History'):
                rep.error(area, 'a repo Dataset/ has no History/ and history null (the repo is its own history)')
            if v.has_dir('Tasks'):
                rep.error(area, 'a repo Dataset/ has no Tasks/ (tasks live on the game repo\'s tasks branch)')
    # full variant: every asset file listed by the project's assets.manifest.json is inside UEProject/
    if m['variant'] == 'full':
        am = 'UEProject/assets.manifest.json'
        if v.has(am):
            data = v.json(am)
            check_assets_manifest(rep, f'{area}: {am}', data,
                                  lambda f: v.has_dir('UEProject/' + f) if f.endswith('/') else (v.has('UEProject/' + f) or v.has_dir('UEProject/' + f)))
            check_third_party(rep, area, v, data)
        else:
            rep.error(area, f'no {am}')
    rep.note(area, f'{m["game"]} {m["variant"]} {m["status"]}: {len(m["files"])} files, {len(m["scenarios"])} scenario video(s)')


LFS_PTR = re.compile(rb'^version https://git-lfs\.github\.com/spec/v1\r?\noid sha256:([0-9a-f]{64})\r?\nsize ([0-9]+)')
OPTS = {'hash': True, 'quick': False, 'checks_mode': 'warn', 'task_bar': 'reject', 'strength_bar': None, 'started': None}
# account names too generic to check as a word (same rule as package-game.ps1 Test-NameTerm)
GENERIC_NAMES = ('dev', 'devs', 'developer', 'user', 'users', 'admin', 'administrator', 'root', 'test', 'tester', 'guest', 'owner',
                 'default', 'build', 'builder', 'player', 'unknown', 'noreply', 'github', 'author', 'agent', 'claude', 'codex',
                 'anthropic', 'openai', 'studio', 'home', 'work', 'game', 'local', 'public')


def git_out(*args, input=None):
    r = subprocess.run(['git', *args], capture_output=True, input=input)
    if r.returncode != 0:
        raise RuntimeError(f'git {" ".join(args[:3])}: {r.stderr.decode("utf-8", "replace").strip()[:200]}')
    return r.stdout


# ---- the creation sessions read row by row, and the third party's files credited and listed ---------------------------
# The same rules the grader holds a game to (it shares no code with this factory): every rule here is an error.
SESSION_FILES = ('History/sessions/messages.jsonl', 'History/sessions/actions.jsonl')
# A session's tool calls may start before its first message or end after its last by at most this much: a turn's
# reply is written when the turn ends, so its own tool calls fall inside; the hour covers a turn cut short.
SESSION_TOLERANCE_SECONDS = 3600
SESSION_MAX_ROW_BYTES = 16 << 20   # a row is a tool call with its result, up to 1,000,000 characters as recorded


def _session_time(value):
    """A row's `time` as seconds since the epoch, or None when it is no ISO 8601 time (no offset: read as UTC)."""
    if not isinstance(value, str) or not value:
        return None
    try:
        t = datetime.datetime.fromisoformat(value[:-1] + '+00:00' if value.endswith('Z') else value)
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)).timestamp()


# A row that stops short: a new row begins inside it (one row's first key after its start; a key inside a string has
# its quotes escaped, so it cannot match there)
NEXT_ROW = re.compile(rb'\{"(?:schema|time|session_id)"\s*:')


def _unreadable(raw, error):
    """Why a row (its bytes, without its line end) is not JSON: a bad escape, a cut row (a string left open, the row
    ending before its value does, or another row glued on), or not JSON."""
    text = str(error)
    if 'escape' in text.lower():
        return 'a bad escape'
    pos, doc = getattr(error, 'pos', None), getattr(error, 'doc', '')
    if 'Unterminated' in text or (pos is not None and pos >= len(doc.rstrip())) or NEXT_ROW.search(raw, 1):
        return 'a cut row'
    return 'not JSON'


def read_session_file(f):
    """A session file's rows, from a binary file object, read strictly: ({session_id: [first, last, rows, [times]]},
    [(line, why) of each row that is not a JSON object in UTF-8], [(line, why) of each row without a session_id and a
    time that parses]). The order of the rows is not checked."""
    spans, bad, untimed, line = {}, [], [], 0
    while True:
        raw = f.readline(SESSION_MAX_ROW_BYTES + 1)
        if not raw:
            break
        line += 1
        if len(raw) > SESSION_MAX_ROW_BYTES and not raw.endswith(b'\n'):
            bad.append((line, f'a row longer than {SESSION_MAX_ROW_BYTES >> 20} MiB'))
            while raw and not raw.endswith(b'\n'):
                raw = f.readline(SESSION_MAX_ROW_BYTES + 1)
            continue
        raw = raw.rstrip(b'\r\n')
        if not raw.strip():
            continue
        if b'\x00' in raw:
            bad.append((line, 'NUL bytes'))
            continue
        try:
            r = json.loads(raw.decode('utf-8'))
        except UnicodeDecodeError:
            bad.append((line, 'not UTF-8'))
            continue
        except ValueError as e:
            bad.append((line, _unreadable(raw, e)))
            continue
        if not isinstance(r, dict):
            bad.append((line, 'not a JSON object'))
            continue
        sid, t = r.get('session_id'), _session_time(r.get('time'))
        if not isinstance(sid, str) or not sid or t is None:
            untimed.append((line, 'no session_id' if not isinstance(sid, str) or not sid else
                            'no time' if r.get('time') is None else f'time {str(r.get("time"))[:40]!r}'))
            continue
        s = spans.get(sid)
        if s is None:
            spans[sid] = [t, t, 1, [t]]
        else:
            s[0], s[1], s[2] = min(s[0], t), max(s[1], t), s[2] + 1
            s[3].append(t)
    return spans, bad, untimed


def _session_when(seconds):
    return datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')


def no_tool_call_errors(m, a, commits):
    """Each session's stretch of work with no tool call (the two files' sessions as read_session_file reads them;
    `commits`: every commit's time in the game's history, seconds since the epoch): a stretch of a session longer than
    SESSION_TOLERANCE_SECONDS with no tool call of it (between two of its tool calls, from its last tool call to its
    last prompt or reply, or from its first prompt or reply to its first tool call) in which a commit was made between
    two of the session's prompts or replies with no tool call of any session between them. A tool call's row is
    written when it ends, after its commits, and a turn's Stop row before the commit of what it left, so a commit next
    to a tool call row (of this session or another working beside it) is that call's work; a stretch with no commit is
    idle time. Neither is an error."""
    import bisect
    commits = sorted(commits)
    calls = sorted(t for s in a.values() for t in s[3])
    errors = []
    for sid in sorted(set(m) & set(a)):
        said, called = sorted(m[sid][3]), sorted(a[sid][3])
        stretches = ([(said[0], called[0])] if said[0] < called[0] else []) + list(zip(called, called[1:])) \
            + ([(called[-1], said[-1])] if said[-1] > called[-1] else [])
        for start, end in stretches:
            if end - start <= SESSION_TOLERANCE_SECONDS:
                continue
            made = 0
            for c in commits[bisect.bisect_left(commits, start):bisect.bisect_right(commits, end)]:
                before, after = bisect.bisect_left(said, c) - 1, bisect.bisect_right(said, c)
                if before >= 0 and after < len(said) and \
                        bisect.bisect_left(calls, said[before]) == bisect.bisect_right(calls, said[after]):
                    made += 1
            if made:
                n = bisect.bisect_right(said, end) - bisect.bisect_left(said, start)
                errors.append(f'session {sid}: no tool call from {_session_when(start)} to {_session_when(end)} '
                              f'({(end - start) / 3600:.1f} h) over {n} prompt(s) and repl(ies), with {made} '
                              'commit(s) made between them: the tool calls of that work are missing')
    return errors


def session_rule_errors(opened, commits=None):
    """The errors of the two session files: `opened(rel)` opens one as a binary file object, or None when it is not
    there (its absence is reported apart). Every row a JSON object with its session_id and a time; the same sessions in
    both files; each session's tool calls within its messages' span, give or take SESSION_TOLERANCE_SECONDS; and, with
    the game's commit times (`commits`), no stretch of work without tool calls (no_tool_call_errors)."""
    errors, read = [], {}
    for rel in SESSION_FILES:
        f = opened(rel)
        if f is None:
            continue
        with f:
            spans, bad, untimed = read_session_file(f)
        name = rel.rsplit('/', 1)[-1]
        read[name] = spans
        if bad:
            errors.append(f'{name}: {len(bad)} row(s) that are not a JSON object: '
                          + '; '.join(f'line {n} {why}' for n, why in bad[:5])
                          + ' (package again from the sessions as recorded; never edit them by hand)')
        if untimed:
            errors.append(f'{name}: {len(untimed)} row(s) without a session_id and a time that parses: '
                          + '; '.join(f'line {n} {why}' for n, why in untimed[:5]))
    m, a = read.get('messages.jsonl'), read.get('actions.jsonl')
    if m and a:
        for sid in sorted(set(a) - set(m)):
            errors.append(f'session {sid}: {a[sid][2]} tool call(s) from {_session_when(a[sid][0])} to '
                          f'{_session_when(a[sid][1])}, but no prompt or reply in messages.jsonl')
        for sid in sorted(set(m) - set(a)):
            errors.append(f'session {sid}: {m[sid][2]} prompt(s) and repl(ies) from {_session_when(m[sid][0])} to '
                          f'{_session_when(m[sid][1])}, but no tool call in actions.jsonl')
        for sid in sorted(set(m) & set(a)):
            if (a[sid][0] < m[sid][0] - SESSION_TOLERANCE_SECONDS
                    or a[sid][1] > m[sid][1] + SESSION_TOLERANCE_SECONDS):
                errors.append(f'session {sid}: tool calls {_session_when(a[sid][0])} to {_session_when(a[sid][1])}, '
                              f'prompts and replies {_session_when(m[sid][0])} to {_session_when(m[sid][1])}: the '
                              'prompts and replies of more than an hour of tool calls are missing')
        if commits is not None:
            errors += no_tool_call_errors(m, a, commits)
    return errors


# The asset vendors a file's path can name, each as (name, what in a path names it, what in ThirdPartyNotices.md
# credits it): the one list, for every check here. A file naming a vendor is that vendor's work.
VENDORS = (
    ('Synty', r'synty|(?<![a-z])polygon[a-z]{3,}[_/]|(?<![a-z])polygon_[a-z]{3,}/', r'synty|polygon'),
    ('Quaternius', r'quaternius|(?<![a-z])ual\d', r'quaternius|universal animation library'),
    ('Mixamo', r'mixamo', r'mixamo'),
    ('Kenney', r'kenney', r'kenney'),
    ('KayKit', r'kaykit', r'kaykit|kay lousberg'),
    ('Poly Haven', r'poly[ _-]?haven', r'poly ?haven'),
    ('ambientCG', r'ambientcg', r'ambientcg|ambient cg'),
    ('Quixel Megascans', r'megascans|quixel', r'megascans|quixel|fab'),
    ('Fab', r'(?<![a-z])fab[ _-]', r'(?<![a-z])fab(?![a-z])'),
    ('Freesound', r'freesound|(?<![a-z0-9])fs_\d+_', r'freesound'),
    ('Sketchfab', r'sketchfab', r'sketchfab'),
    ('TurboSquid', r'turbosquid', r'turbosquid'),
    ('CGTrader', r'cgtrader', r'cgtrader'),
    ('Leartes', r'leartes', r'leartes'),
    ('Kevin Iglesias', r'kevin[ _-]?iglesias', r'kevin iglesias'),
    ('Unity Asset Store', r'asset[ _-]?store', r'asset store'),
    ('itch.io', r'itch\.io|itchio', r'itch\.?io'),
    ('OpenGameArt', r'opengameart', r'opengameart'),
    ('Baidu Netdisk download', r'baidunetdisk', r'(?!)'),
)
_VENDORS = [(n, re.compile(p, re.I), re.compile(w, re.I)) for n, p, w in VENDORS]
LICENCE_FILE = re.compile(r'(?:^|[/_ -])(?:licen[cs]e|ofl|copying)(?:[_ -][^/]*)?\.(?:txt|md|html?|pdf)$', re.I)


def vendor_of(path):
    return next((n for n, rx, _ in _VENDORS if rx.search(path)), None)


def is_licence_file(path):
    leaf = path.rsplit('/', 1)[-1]
    return bool(LICENCE_FILE.search('/' + leaf)) and leaf.lower() != 'thirdpartynotices.md'


def asset_covers(path, listed):
    """Whether an assets.manifest.json path (a file, a folder, a folder ending in /, a glob's folder) covers `path`."""
    for entry in listed:
        stem = entry.split('*')[0]
        folder = stem.rstrip('/')
        if folder and (path == folder or path.startswith(folder + '/') or ('*' in entry and path.startswith(stem))):
            return True
    return False


def third_party_errors(assets, content, raw, packs, notices, project):
    """The errors of a game's third-party content. `assets`: assets.manifest.json's assets; `content`: every content
    file (relative to the project); `raw`: those that are not the game's own code or the engine's data files; `packs`:
    {pack folder: files} of the pack folders no listed asset covers; `notices`: ThirdPartyNotices.md's text or None.
    Every third-party asset named in the notices, every vendor a content path names credited there, and every pack,
    file naming a vendor and licence file covered by a listed asset."""
    errors = []
    third = [a for a in assets if isinstance(a, dict) and a.get('origin') != 'studio']
    text = notices or ''
    if notices is None and third:
        errors.append(f'no {project}/Docs/ThirdPartyNotices.md, for {len(third)} third-party asset(s): credit each '
                      'one there by its assets.manifest.json name')
    else:
        missing = [str(a.get('name')) for a in third if str(a.get('name', '')).lower() not in text.lower()]
        if missing:
            errors.append(f'{project}/Docs/ThirdPartyNotices.md does not name {len(missing)} third-party asset(s) '
                          f'by their assets.manifest.json name: {", ".join(missing[:10])}')
    found = {}
    for p in content:
        v = vendor_of(p)
        if v:
            found.setdefault(v, []).append(p)
    for name, _, words in _VENDORS:
        if name in found and not words.search(text):
            errors.append(f'{len(found[name])} file(s) name {name}, e.g. {project}/{found[name][0]}, and '
                          f'{project}/Docs/ThirdPartyNotices.md does not credit {name}')
    listed = [str(f) for a in assets if isinstance(a, dict) for f in (a.get('files') or [])]
    for folder, n in sorted(packs.items()):
        errors.append(f'{project}/{folder} ({n} files): a pack no asset of assets.manifest.json covers')
    in_packs = tuple(packs)
    groups = {}
    for p in raw:
        g = vendor_of(p) or ('licence files' if is_licence_file(p) else None)
        if g and not p.startswith(in_packs) and not asset_covers(p, listed):
            groups.setdefault(g, []).append(p)
    for g, ps in sorted(groups.items()):
        errors.append(f'{len(ps)} third-party file(s) ({g}) no asset of assets.manifest.json covers, e.g. '
                      f'{project}/{ps[0]}: list each under its asset (or a new one with its source and licence)')
    return errors


def open_session_bytes(v):
    """A dataset view's session file opener for session_rule_errors: binary, never decoded with replacement."""
    def opened(rel):
        if not v.has(rel):
            return None
        return v.zip.open(v.names[rel]) if v.zip else open(v.names[rel], 'rb')
    return opened


# The folders under Content/ that hold store packs, one pack a folder in each
PACK_FOLDERS = ('fab', 'thirdparty', 'third_party', 'third-party', 'marketplace')


def check_third_party(rep, area, v, data):
    """Full variant: the game's third-party content (the same rules as the grader's): every third-party asset of
    assets.manifest.json named in UEProject/Docs/ThirdPartyNotices.md, every vendor a content file's path names credited
    there, and every pack folder, file naming a vendor and licence file covered by a listed asset. All errors."""
    assets = data.get('assets') if isinstance(data, dict) and isinstance(data.get('assets'), list) else []
    files = [n[len('UEProject/'):] for n in v.names if n.startswith('UEProject/')]
    content = [p for p in files if p.split('/')[0] in ('Content', 'Plugins', 'RawAssets')]
    own = ('.cpp', '.h', '.cs', '.ini', '.uplugin', '.uproject', '.json', '.py')
    packs = {}
    for p in content:   # a store pack's folder: Content/Fab/<pack>/, Content/ThirdParty/<pack>/ and the like
        parts = p.split('/')
        if parts[0] == 'Content' and len(parts) > 3 and parts[1].lower() in PACK_FOLDERS:
            packs[f'Content/{parts[1]}/{parts[2]}/'] = packs.get(f'Content/{parts[1]}/{parts[2]}/', 0) + 1
    listed = [str(f) for a in assets if isinstance(a, dict) for f in (a.get('files') or [])]
    # a pack is covered by an asset that lists it, a folder holding it or a file inside it
    packs = {k: n for k, n in packs.items() if not asset_covers(k, listed) and not any(f.startswith(k) for f in listed)}
    raw = [p for p in content if not p.lower().endswith(own)]
    notes = 'UEProject/Docs/ThirdPartyNotices.md'
    notices = None
    if v.has(notes):
        with v.open_text(notes) as f:
            notices = f.read()
    for e in third_party_errors(assets, content, raw, packs, notices, 'UEProject'):
        rep.error(f'{area}: third-party content', e)


def check_sessions(rep, area, v, m):
    """Full variant: History/sessions/, the creation sessions as recorded: messages.jsonl (every prompt the person
    typed and every reply the model wrote) and actions.jsonl (every tool call), one JSON row per line. Games recorded
    before prompts and replies were have no messages.jsonl; nothing here is an error."""
    a = f'{area}: History/sessions'
    files = {'messages.jsonl': ('role', 'text'), 'actions.jsonl': ('event',)}
    stray = sorted(r for r in v.names if r.startswith('History/sessions/') and r[len('History/sessions/'):] not in files)
    if stray:
        rep.warn(a, f'{len(stray)} file(s) that are not messages.jsonl or actions.jsonl, e.g. {stray[0]}')
    listed = (m.get('history') or {}).get('sessions') or {}
    for name, keys in files.items():
        rel = f'History/sessions/{name}'
        if not v.has(rel):
            rep.error(a, f'no {name}: a game is rejected without its creation sessions (package it again where '
                         'they were recorded)')
            continue
        rows, bad, raw_ids, sessions, roles = 0, 0, 0, set(), {}
        with v.open_text(rel) as f:
            for line in f:
                if not line.strip():
                    continue
                rows += 1
                try:
                    r = json.loads(line)
                except ValueError:
                    continue   # a row that is no JSON object, or has no session_id and time, is an error below
                if not isinstance(r, dict) or not all(isinstance(r.get(k), str) for k in ('time', 'session_id')):
                    continue
                if not all(isinstance(r.get(k), str) for k in keys):
                    bad += 1
                    continue
                sessions.add(r['session_id'])
                if re.fullmatch(r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', r['session_id']):
                    raw_ids += 1
                if name == 'messages.jsonl':
                    roles[r['role']] = roles.get(r['role'], 0) + 1
        if not rows:
            rep.error(a, f'{name} holds no row: a game is rejected without its creation sessions')
            continue
        if bad:
            rep.warn(a, f'{name}: {bad} of {rows} row(s) without {", ".join(keys)}')
        if raw_ids:
            rep.warn(a, f"{name}: {raw_ids} row(s) carry the build machine's session id, not session_NN")
        if name == 'messages.jsonl' and set(roles) - {'user', 'assistant', 'thinking'}:
            rep.warn(a, f'{name}: roles other than user, assistant and thinking: {", ".join(sorted(set(roles) - {"user", "assistant", "thinking"}))}')
        want = (listed.get(name[:-len('.jsonl')]) or {}).get('rows') if isinstance(listed, dict) else None
        if want is not None and want != rows:
            rep.warn(a, f'{name}: {rows} row(s), manifest.json history.sessions says {want}')
        detail = f'{roles.get("user", 0)} prompt(s), {roles.get("assistant", 0)} repl(ies), {roles.get("thinking", 0)} reasoning summar(ies)' if name == 'messages.jsonl' else f'{rows} row(s)'
        rep.note(a, f'{name}: {detail} in {len(sessions)} session(s)')
    # check_history's reading of the bundle (None when it could not read it), or, when it did not run, a reading here
    commits = v.commit_times if hasattr(v, 'commit_times') else bundle_commit_times(v, m)
    if commits is None:
        rep.note(a, 'stretches of work without tool calls not checked: the History/ bundle was not read')
    for e in session_rule_errors(open_session_bytes(v), commits):
        rep.error(a, e)


def bundle_commit_times(v, m):
    """Every commit's time in the History/ bundle manifest.json names (seconds since the epoch), or None when there is
    no bundle, or it is not read (--quick) or cannot be read (check_history reports that)."""
    import tempfile
    rel = ((m or {}).get('history') or {}).get('bundle') if isinstance((m or {}).get('history'), dict) else None
    if OPTS['quick'] or not isinstance(rel, str) or not v.has(rel):
        return None
    with tempfile.TemporaryDirectory(prefix='validate-game-') as tmp:
        bundle = v.names[rel]
        if v.zip:
            bundle = os.path.join(tmp, 'h.bundle')
            with v.zip.open(v.names[rel]) as src, open(bundle, 'wb') as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
        try:
            bare = os.path.join(tmp, 'repo.git')
            git_out('clone', '--quiet', '--bare', '--mirror', bundle, bare)
            return [int(t) for t in git_out('-C', bare, 'log', '--all', '--format=%ct').decode().split()]
        except (RuntimeError, ValueError):
            return None


def check_history(rep, area, v, m):
    """v1.2 full variant: History/<game>.bundle + History/lfs/objects (every LFS object of every commit)."""
    v.commit_times = None   # each commit's time, once the bundle is read below (check_sessions)
    import hashlib, tempfile
    a = f'{area}: History'
    h = m.get('history')
    if not isinstance(h, dict):
        rep.error(a, 'manifest.json history must be an object in a v1.2 Dataset.zip')
        return
    if h['head'] != m['commit']:
        rep.error(a, f'history.head {h["head"][:12]} differs from manifest commit {m["commit"][:12]}')
    if not v.has(h['bundle']):
        rep.error(a, f'no {h["bundle"]}')
        return
    objs = {rel[len('History/lfs/objects/'):].split('/')[-1]: rel for rel in v.names if rel.startswith('History/lfs/objects/')}
    for oid, rel in objs.items():
        if not re.fullmatch(r'[0-9a-f]{64}', oid) or rel != f'History/lfs/objects/{oid[:2]}/{oid[2:4]}/{oid}':
            rep.error(a, f'{rel}: not at lfs/objects/<aa>/<bb>/<sha256>')
    if len(objs) != h['lfs_objects'] or sum(v.sizes[r] for r in objs.values()) != h['lfs_bytes']:
        rep.error(a, f'{len(objs)} LFS objects / {sum(v.sizes[r] for r in objs.values())} bytes, manifest history says {h["lfs_objects"]} / {h["lfs_bytes"]}')
    if OPTS['quick']:
        rep.note(a, 'quick: bundle contents and LFS hashes not checked')
        return
    with tempfile.TemporaryDirectory(prefix='validate-game-') as tmp:
        bundle = v.names[h['bundle']]
        if v.zip:
            bundle = os.path.join(tmp, 'h.bundle')
            with v.zip.open(v.names[h['bundle']]) as src, open(bundle, 'wb') as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
        try:
            heads = git_out('bundle', 'list-heads', bundle).decode().split()
            if h['head'] not in heads:
                rep.error(a, f'the bundle has no ref at history.head {h["head"][:12]}')
            bare = os.path.join(tmp, 'repo.git')
            git_out('clone', '--quiet', '--bare', '--mirror', bundle, bare)
            commits = git_out('-C', bare, 'rev-list', '--all').decode().split()
            v.commit_times = [int(t) for t in git_out('-C', bare, 'log', '--all', '--format=%ct').decode().split()]
            v.commits = set(commits)   # for the tasks' seed commits (layout v1.3)
            if len(commits) != h['commits']:
                rep.error(a, f'the bundle holds {len(commits)} commits, manifest history says {h["commits"]}')
            idents = set(git_out('-C', bare, 'log', '--all', '--format=%an%n%cn%n%ae%n%ce').decode('utf-8', 'replace').split('\n')) - {''}
            bad = sorted(i for i in idents if not re.fullmatch(r'dev_[0-9]+(@[a-z0-9.-]+)?', i))
            if bad:
                rep.error(a, f'{len(bad)} author/committer identities are not anonymised (dev_NN), e.g. {bad[0][:3]}...')
            msgs = git_out('-C', bare, 'log', '--all', '--format=%B').decode('utf-8', 'replace')
            for p in SPEC['repo']['banned_names']['patterns']:
                n = len(re.findall(p, msgs))
                if n:
                    rep.error(a, f'commit messages: {p} x{n}')
            # every LFS pointer of every commit has its object
            objlist = git_out('-C', bare, 'rev-list', '--objects', '--all').decode('utf-8', 'replace').splitlines()
            shas = '\n'.join(l.split(' ')[0] for l in objlist) + '\n'
            small = [l.split(' ') for l in git_out('-C', bare, 'cat-file', '--batch-check=%(objectname) %(objecttype) %(objectsize)',
                                                   input=shas.encode()).decode().splitlines()]
            cand = [s[0] for s in small if len(s) == 3 and s[1] == 'blob' and int(s[2]) < 300]
            need, missing = set(), []
            if cand:
                data = git_out('-C', bare, 'cat-file', '--batch', input=('\n'.join(cand) + '\n').encode())
                pos = 0
                while pos < len(data):
                    nl = data.index(b'\n', pos)
                    size = int(data[pos:nl].split()[2])
                    body = data[nl + 1:nl + 1 + size]
                    pos = nl + 1 + size + 1
                    mm = LFS_PTR.match(body)
                    if mm:
                        need.add((mm.group(1).decode(), int(mm.group(2))))
            for oid, size in sorted(need):
                rel = objs.get(oid)
                if not rel:
                    missing.append(oid)
                elif v.sizes[rel] != size:
                    rep.error(a, f'LFS object {oid[:12]}: {v.sizes[rel]} bytes, its pointer says {size}')
            for oid in missing[:10]:
                rep.error(a, f'LFS object {oid[:12]}... is referenced by a commit but not in History/lfs/objects')
            if len(missing) > 10:
                rep.error(a, f'... {len(missing) - 10} more LFS objects missing')
            if OPTS['hash']:
                badhash = 0
                for oid, rel in objs.items():
                    hs = hashlib.sha256()
                    with (v.zip.open(v.names[rel]) if v.zip else open(v.names[rel], 'rb')) as f:
                        for chunk in iter(lambda: f.read(1 << 20), b''):
                            hs.update(chunk)
                    if hs.hexdigest() != oid:
                        badhash += 1
                        if badhash <= 5:
                            rep.error(a, f'{rel}: content does not hash to its name')
            rep.note(a, f'{len(commits)} commits, {len(heads) // 2} ref(s), {len(need)} LFS objects referenced, {len(objs)} present')
        except (RuntimeError, ValueError, IndexError) as e:
            rep.error(a, f'cannot read the bundle: {e}')


# A game's platform (docs/game-format.md, "Platform"): a mobile (Android) game has Platform.json at its root, written by
# templates/new-game.ps1 -Platform mobile when the project is created; a game without the file is a desktop game.
PLATFORM_FILE = 'Platform.json'
ORIENTATIONS = ('landscape', 'portrait')
# The size every play, screenshot, still and recording of a game has: a desktop game's recording, and a mobile game's
# phone by how it is held. One table for every tool (the task check, the pipeline, the packager, the dataset check).
DESKTOP_SIZE = (1920, 1080)
PHONE_SIZE = {'landscape': (1920, 1080), 'portrait': (1080, 1920)}


def read_platform(folder):
    """How the game in `folder` (a game repo, a copy of one at a commit, a dataset's UEProject/) is held when it is a
    mobile game ('landscape' or 'portrait'), or None: a desktop game, which has no Platform.json. ValueError, saying
    why, for a file that is there and says neither: never read as desktop."""
    path = os.path.join(str(folder), PLATFORM_FILE)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding='utf-8-sig') as f:
            text = f.read()
    except OSError as e:
        raise ValueError(f'{PLATFORM_FILE} cannot be read ({type(e).__name__})') from e
    return platform_said(text)


def platform_said(text):
    """What a Platform.json's text says, for read_platform and for a dataset's UEProject/Platform.json inside a zip."""
    try:
        said = json.loads(text)
    except ValueError as e:
        raise ValueError(f'{PLATFORM_FILE} cannot be read ({type(e).__name__})') from e
    if (not isinstance(said, dict) or set(said) != {'platform', 'orientation'} or said['platform'] != 'mobile'
            or said['orientation'] not in ORIENTATIONS):
        raise ValueError(f'{PLATFORM_FILE} must be {{"platform": "mobile", "orientation": "landscape" or "portrait"}}')
    return said['orientation']


def platform_of(folder):
    """What every tool that is not Python asks (`validate-game.py --platform <folder>`, one JSON line): the platform of
    the game in `folder`, how it is held and the size it is played and recorded at. ValueError as read_platform."""
    orientation = read_platform(folder)
    width, height = PHONE_SIZE[orientation] if orientation else DESKTOP_SIZE
    return {'platform': 'mobile' if orientation else 'desktop', 'orientation': orientation, 'width': width, 'height': height}


# ---- a mobile game's own rules (rule `mobile`; mobile-game skill; the grader's format holds a mobile dataset to the same) --
# What UE 5.7 itself uses for an Android setting the project leaves out (Engine/Config/BaseEngine.ini): the editor
# drops a setting put back to its default, so a missing key is read as this, never as wrong.
ANDROID_DEFAULTS = {'Orientation': 'SensorLandscape', 'bBuildForArm64': 'true', 'bBuildForX8664': 'false',
                    'MinSDKVersion': '26', 'TargetSDKVersion': '34', 'bPackageDataInsideApk': 'false',
                    'bSupportsVulkan': 'false', 'PackageName': 'com.YourCompany.[PROJECT]'}
MOBILE_MIN_SDK, MOBILE_TARGET_SDK = 26, 34
LINUX_MOBILE_SHADERS = 'SF_VULKAN_ES31'      # what a Linux package needs to run the mobile renderer (the grader's plays)
WINDOWS_MOBILE_SHADERS = 'PCD3D_ES31'       # what the Windows build needs to run it (the recorded plays, the stills)
# renderer settings of the desktop renderer alone, which the mobile renderer has not: (key, the value that turns it on, what it is)
DESKTOP_ONLY_RENDERING = (('r.DynamicGlobalIlluminationMethod', '1', 'Lumen global illumination'),
                          ('r.ReflectionMethod', '1', 'Lumen reflections'),
                          ('r.Shadow.Virtual.Enable', '1', 'virtual shadow maps'),
                          ('r.RayTracing', 'true', 'ray tracing'), ('r.Nanite', '1', 'Nanite'))
# the renderer a mobile game's plays are launched with is the tools' choice, never a task play's (the grader's
# MOBILE_DENIED_ARGS)
MOBILE_DENIED_PLAY_ARGS = {'es31', 'featureleveles31', 'featureleveles3_1', 'sm5', 'sm6', 'vulkan', 'opengl', 'd3d11',
                           'd3d12', 'dx11', 'dx12'}


def ini_section(text, name):
    """The keys of one section of an Unreal .ini text ({key: last value}); `+Key=` lines are joined under Key."""
    found = re.search(r'(?ms)^\[' + re.escape(name) + r'\]\s*$(.*?)(?=^\[|\Z)', text)
    keys = {}
    for sign, key, value in re.findall(r'(?m)^\s*([+.]?)([A-Za-z0-9_.]+)\s*=\s*(\S*)\s*$', found.group(1) if found else ''):
        keys[key] = (keys[key] + ' ' + value) if sign and key in keys else value
    return keys


def mobile_project_errors(orientation, engine_ini, project=None):
    """What a mobile game's Config/DefaultEngine.ini (`engine_ini`, its text) breaks: the Android settings as
    Platform.json says (`orientation`), arm64 alone, the SDK levels, Vulkan, the package name of `project` (the
    .uproject's name; not checked when None), the data inside the APK, the Linux and Windows mobile shader formats,
    and nothing of the desktop renderer alone turned on."""
    errs = []
    a = {**ANDROID_DEFAULTS, **ini_section(engine_ini, '/Script/AndroidRuntimeSettings.AndroidRuntimeSettings')}
    held = a['Orientation']
    if orientation not in held.lower() or held.lower() in ('sensor', 'fullsensor'):
        errs.append(f'Orientation={held}, but {PLATFORM_FILE} says {orientation}')
    if a['bBuildForArm64'].lower() != 'true':
        errs.append('bBuildForArm64 is not True: a mobile game is built for arm64')
    if a['bBuildForX8664'].lower() == 'true':
        errs.append('bBuildForX8664 is True: a mobile game is built for arm64 alone')
    for key, least in (('MinSDKVersion', MOBILE_MIN_SDK), ('TargetSDKVersion', MOBILE_TARGET_SDK)):
        if not a[key].isdigit() or int(a[key]) < least:
            errs.append(f'{key}={a[key]}: at least {least}')
    if a['bPackageDataInsideApk'].lower() != 'true':
        errs.append("bPackageDataInsideApk is not True: the game's data goes inside its APK")
    if a['bSupportsVulkan'].lower() != 'true':
        errs.append('bSupportsVulkan is not True: a mobile game runs on Vulkan')
    if project and a['PackageName'] != f'com.{project.lower()}.game':
        errs.append(f"PackageName={a['PackageName']}: a mobile game's is com.{project.lower()}.game")
    linux = ini_section(engine_ini, '/Script/LinuxTargetPlatform.LinuxTargetSettings').get('TargetedRHIs', '')
    if LINUX_MOBILE_SHADERS not in linux.split():
        errs.append(f'[/Script/LinuxTargetPlatform.LinuxTargetSettings] has no +TargetedRHIs={LINUX_MOBILE_SHADERS}: '
                    "the game's tasks are played on Linux with the mobile renderer")
    windows = ini_section(engine_ini, '/Script/WindowsTargetPlatform.WindowsTargetSettings').get('D3D12TargetedShaderFormats', '')
    if WINDOWS_MOBILE_SHADERS not in windows.split():
        errs.append(f'[/Script/WindowsTargetPlatform.WindowsTargetSettings] has no +D3D12TargetedShaderFormats={WINDOWS_MOBILE_SHADERS}: '
                    'the Windows build of the game is recorded with the mobile renderer')
    r = ini_section(engine_ini, '/Script/Engine.RendererSettings')
    for key, on, what in DESKTOP_ONLY_RENDERING:
        if r.get(key, '').lower() == on:
            errs.append(f'{key}={r[key]} turns on {what}, which the mobile renderer has not')
    return errs


def mobile_play_errors(t):
    """The plays of a mobile game's task `t` that choose a renderer themselves: its plays are launched with the mobile
    renderer at the phone's size."""
    errs = []
    for m in t.get('milestones') or []:
        for c in (m.get('checks') or []) if isinstance(m, dict) else []:
            if not isinstance(c, dict):
                continue
            plays = [c.get('play')] if c.get('kind') == 'probe' else (c.get('plays') or [] if c.get('kind') in ('judge', 'audio_judge') else [])
            for play in (x for x in plays if isinstance(x, dict)):
                for arg in (x for x in play.get('args') or [] if isinstance(x, str)):
                    mm = PLAY_ARG.match(arg)
                    names = ([mm.group(1)] + re.findall(r'([A-Za-z][A-Za-z0-9]*)=', arg.split('=', 1)[1] if '=' in arg else '')
                             if mm else [])
                    for name in (x for x in names if x.lower() in MOBILE_DENIED_PLAY_ARGS):
                        errs.append(f"check {c.get('name')}: play {play.get('name')} can't set -{name}: a mobile game's "
                                    'plays are launched with the mobile renderer')
    return errs


def check_mobile(rep, repo, files):
    """Rule `mobile`: nothing for a desktop game (no Platform.json); a mobile game's project settings
    (mobile_project_errors). A Platform.json that says neither is an error, never read as desktop."""
    try:
        orientation = read_platform(repo)
    except ValueError as e:
        rep.error('mobile', str(e))
        return
    if orientation is None:
        return
    if PLATFORM_FILE not in files:
        rep.error('mobile', f'{PLATFORM_FILE} is not committed')
    try:
        text = open(os.path.join(repo, 'Config', 'DefaultEngine.ini'), encoding='utf-8-sig', errors='replace').read()
    except OSError:
        rep.error('mobile', 'no Config/DefaultEngine.ini')
        return
    project = next((f[:-len('.uproject')] for f in files if f.endswith('.uproject') and '/' not in f), None)
    for e in mobile_project_errors(orientation, text, project):
        rep.error('mobile', 'Config/DefaultEngine.ini: ' + e)


TASK_NAME = re.compile(r'^[a-z0-9][a-z0-9-]{1,62}$')
GRADER_KEYS = ('milestones', 'rubric', 'progress_gate')  # the grader's half of a task, with seed.reference


# A task play's command-line flags (docs/task-probes.md, section 1.1): never the checker's own.
# a value may be a folder under the copy's Saved, {saved} and its subfolders (-DTPlates={saved}/Plates; grader game
# grader 1.24.0): the checker writes the copy's own Saved folder in its place, where a files measure reads it
PLAY_ARG = re.compile(r'^-([A-Za-z][A-Za-z0-9]{0,40})(=([A-Za-z0-9_.:=,-]{1,60}|\{saved\}(/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}){0,6}))?$')
DENIED_PLAY_ARGS = {'execcmds', 'run', 'nullrhi', 'log', 'unattended', 'renderoffscreen', 'resx', 'resy', 'benchmark',
                    'fps', 'game', 'windowed'}
TASK_PLAY_DEFAULTS = {'inputs': [], 'map': None, 'args': [], 'every': None, 'after': None, 'continues': None,
                      'fresh': None, 'attended': None, 'first_on_start': None, 'saves': None, 'ends': None}


PIECE_TRIANGLES = ('triangles', 'visible_triangles')  # pieces fields whose threshold is never a literal
# fields whose threshold is never a literal: how bright a light, how big a component's bounds, how far apart an actor's
# parts, how far an object's bounds or pose moved, how much light it gives off, how loud a sound, how much the ground
# rises and falls, how fast a part spins, and what is drawn in a place (how much of it changes, its colour, how far
# along a line) depend on what a build chose (docs/task-probes.md)
NEVER_LITERAL = {'components': ('intensity', 'extent_x', 'extent_y', 'extent_z', 'bounds_change', 'pose_change', 'glow',
                                'spin'),
                 'actors': ('spread', 'bounds_change', 'pose_change', 'glow', 'spin'),
                 'audio': ('volume', 'max_volume'), 'ground': ('range',),
                 'drawn': ('motion', 'base_r', 'base_g', 'base_b', 'base_change', 'reach', 'length')}
GROUND_POINT = ('height', 'hit')        # a ground measure at a point `xy`
GROUND_BOX = ('min', 'max', 'mean', 'range', 'hits')   # a ground measure over a `box`
UI_SIGNATURE_AGGS = ('changes', 'any', 'all', 'count')  # a ui signature's value means nothing; whether it changes does
DRAWN_NEAR = ('drawn', 'motion', 'base_r', 'base_g', 'base_b', 'base_change')  # a drawn measure near a point
DRAWN_LINE = ('drawn', 'reach', 'length')    # a drawn measure along a line
WAITS = 300   # seconds of real time a task play's waits add at most
# the longest task play (s), and so every time in one: an input's t, a hold, a move's spread, a window, an event's
# within (the schema's maxima say the same; a task whose asked moment comes late in a long play needs the room)
PLAY_SECONDS = 1200
# seconds a finger stays up before it goes down again (docs/task-probes.md, section 1.5): the probe lifts a finger a
# frame after its touch is over, so a touch that began sooner would find its finger still down and miss on every run
TOUCH_GAP = 0.1
JUDGE_PLAY_SHOTS = 5   # the screenshots a judge check is shown of each of its own plays, unless its `shots` says
JUDGE_SHOTS = 20       # the screenshots a judge check is shown at most: its plays times its shots


def nears(o):
    """Every `near` inside `o` (a measure, a play's inputs), wherever it is nested."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k == 'near' and isinstance(v, dict):
                yield v
            elif k == 'near' and isinstance(v, list):  # an actor select near any of several points
                yield from (one for one in v if isinstance(one, dict))
                continue
            yield from nears(v)
    elif isinstance(o, list):
        for v in o:
            yield from nears(v)


def component_selects(measure):
    """The components selects of a measure (its own when it reads components)."""
    if measure.get('probe') == 'components' and isinstance(measure.get('select'), dict):
        yield measure['select']


def near_errors(n, o):
    """The height-band rules of every `near` inside `o`, for check `n`: z_min < z_max, and `z_relative` only with one of
    them."""
    errs = []
    for near in nears(o):
        lo, hi = near.get('z_min'), near.get('z_max')
        if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and not lo < hi:
            errs.append(f'check {n}: a near band has z_min < z_max')
        if near.get('z_relative') and lo is None and hi is None:
            errs.append(f'check {n}: `z_relative` goes with z_min or z_max')
    return errs


SELECT_KEYS = ('class', 'tag', 'name', 'near', 'has')  # what an actor select picks by (`player`: only when true)
WHERE_VALUE = 120  # characters a `where` value holds at most


def actor_selects(o, measure=None):
    """Every actor select inside `o` (a measure, a play's inputs): a measure's own select when it picks actors
    (actors, ground, a map's asset measure), the `owner` of a components, audio or pieces select, an actor point's
    `actor`, and an input's `pin`, `teleport_to`, `on` and a damage input's `to` and `from`."""
    if isinstance(measure, dict):
        sel = measure.get('select')
        if measure.get('probe') in ('actors', 'ground', 'asset') and isinstance(sel, dict):
            yield sel
        if measure.get('probe') in ('components', 'audio', 'pieces') and isinstance(sel, dict) \
                and isinstance(sel.get('owner'), dict):
            yield sel['owner']
    if isinstance(o, dict):
        if isinstance(o.get('actor'), dict):
            yield o['actor']
        for k in ('pin', 'teleport_to', 'on'):
            if isinstance(o.get(k), dict):
                yield o[k]
        if 'damage' in o:
            for k in ('to', 'from'):
                if isinstance(o.get(k), dict):
                    yield o[k]
        for v in o.values():
            yield from actor_selects(v)
    elif isinstance(o, list):
        for v in o:
            yield from actor_selects(v)


def select_errors(n, o, measure=None):
    """The rules of every actor select in `o` (actor_selects), for check `n`: it picks by at least one of class, tag,
    name, near, player (true) or has, so it never matches every actor by accident, and a `where` value is at most
    WHERE_VALUE characters."""
    errs = []
    for sel in actor_selects(o, measure):
        if not any(sel.get(k) is not None for k in SELECT_KEYS) and sel.get('player') is not True:
            errs.append(f'check {n}: a select names at least one of class, tag, name, near, player, has')
        for w in sel.get('where') or []:
            if isinstance(w, dict) and isinstance(w.get('value'), str) and len(w['value']) > WHERE_VALUE:
                errs.append(f'check {n}: a where value is at most {WHERE_VALUE} characters')
    return errs


def regex_errors(n, patterns):
    """`n`'s regular expressions that don't compile, one error each."""
    errs = []
    for pattern in patterns:
        try:
            re.compile(pattern) if isinstance(pattern, str) else None
        except re.error as e:
            errs.append(f"check {n}: {pattern!r} isn't a regular expression ({e})")
    return errs


ANGLE_FIELDS = ('yaw', 'pitch', 'roll', 'world_yaw', 'world_pitch')
ANGLE_FIELD_PREFIXES = ('rel_yaw:', 'world_yaw:', 'world_pitch:', 'world_roll:')
AUDIO_STARTS = ('started', 'started_audible', 'sounds', 'repeats', 'waves')  # read over the sounds that started
AUDIO_NAMES = ('sounds', 'repeats', 'waves')  # read over the starts' own rows (names, recordings), never one sample


def measure_errors(n, measure):
    """A measure's own rules beyond the schema, for check `n` (the shapes the cloud grader refuses): a `window` is
    [t0, t1] with 0 <= t0 < t1 <= PLAY_SECONDS and never beside `at`; `to_angle` or `to_axis`, not both, and only on an angle
    field (a `prop:` too; on an asset measure only a `prop:`); a pawn measure takes `to` exactly when it reads `dist`;
    an actors measure's `match` reads a prop: or bb: field; a widgets measure takes `match` exactly when it reads text
    or brush, and its select names a class, a name or a Slate type (a UMG class or a Slate type, not both); audio's
    sounds and repeats take no `agg`, and a started field no `owner`; an asset measure names an `asset` or a `map`:
    an asset reads a prop: and takes no select, a map selects its actors by class, tag, name or near a fixed point,
    never by `where` or `player`, and its `match` reads a prop: or material: field; every regular expression
    compiles; and every actor select's rules (select_errors)."""
    errs, probe, field = [], measure.get('probe'), measure.get('field')
    field = field if isinstance(field, str) else ''
    window = measure.get('window')
    if window is not None and measure.get('at') is not None:
        errs.append(f'check {n}: a measure takes `window` or `at`, not both')
    if isinstance(window, list) and len(window) == 2 and all(_is(v, 'number') for v in window) \
            and not 0 <= window[0] < window[1] <= PLAY_SECONDS:
        errs.append(f'check {n}: a window is [t0, t1] with 0 <= t0 < t1 <= {PLAY_SECONDS}')
    to_angle, to_axis = measure.get('to_angle'), measure.get('to_axis')
    if measure.get('signed') and to_angle is None:  # (the grader)
        errs.append(f'check {n}: `signed` goes with `to_angle`: the angle\'s signed distance to it')
    if probe == 'spawns' and measure.get('near') is not None and field == 'destroyed':
        errs.append(f'check {n}: a spawns `near` keeps the actors spawned near it: it reads `spawned` or `salvos`')
    if to_angle is not None and to_axis is not None:
        errs.append(f'check {n}: a measure takes `to_angle` or `to_axis`, not both')
    elif to_angle is not None or to_axis is not None:
        if probe == 'asset' and not field.startswith('prop:'):
            errs.append(f'check {n}: `to_angle`/`to_axis` on an asset measure go with a prop:<angle> field')
        elif probe != 'asset' and not (field in ANGLE_FIELDS or field.startswith(ANGLE_FIELD_PREFIXES + ('prop:',))):
            errs.append(f"check {n}: `to_angle`/`to_axis` go with an angle field (yaw, pitch, roll, rel_yaw:<Component>, "
                        "world_yaw:/world_pitch:/world_roll:<Component>, components' world_yaw/world_pitch, "
                        'prop:<angle>)')
    if probe == 'pawn' and (field == 'dist') != (measure.get('to') is not None):
        errs.append(f'check {n}: a pawn measure takes `to` (a point) exactly when its field is dist')
    if probe == 'actors' and measure.get('match') is not None and not field.startswith(('prop:', 'bb:')):
        errs.append(f'check {n}: `match` goes with a prop: or bb: field')
    if probe == 'widgets':
        if (field in ('text', 'brush')) != (measure.get('match') is not None):
            errs.append(f'check {n}: a widgets measure takes `match` exactly when its field is text or brush')
        sel = measure.get('select') if isinstance(measure.get('select'), dict) else {}
        if sel.get('class') is None and sel.get('name') is None and sel.get('slate') is None:
            errs.append(f'check {n}: a widget select names its class, its name or its Slate type')
        if sel.get('class') is not None and sel.get('slate') is not None:
            errs.append(f'check {n}: a widget select names a UMG class or a Slate type, not both')
        errs.extend(regex_errors(n, [sel.get('text')]))
    if probe == 'audio':
        sel = measure.get('select') if isinstance(measure.get('select'), dict) else {}
        if field in AUDIO_NAMES and measure.get('agg') is not None:
            errs.append(f'check {n}: audio `{field}` is read over the starts of every sample picked, so it takes no agg')
        if field in AUDIO_STARTS and sel.get('owner') is not None:
            errs.append(f'check {n}: audio `{field}` takes no `owner`: a start is selected at the sample after it, when '
                        'an owner that died with its sound is gone; select by sound, sound_class or near')
    if probe == 'asset':
        asset, map_, sel = measure.get('asset'), measure.get('map'), measure.get('select')
        if (asset is None) == (map_ is None):
            errs.append(f'check {n}: an asset measure names an `asset` or a `map`, one of them')
        elif asset is not None and (sel is not None or not field.startswith('prop:')):
            errs.append(f'check {n}: an `asset` measure reads a prop:<property> and takes no select')
        elif map_ is not None and sel is None:
            errs.append(f'check {n}: a `map` measure selects its actors (`select`)')
        if isinstance(sel, dict) and isinstance(sel.get('near'), list):
            errs.append(f'check {n}: a map as saved is selected near one fixed point, never a list of them')
        if isinstance(sel, dict):
            near = sel.get('near') if isinstance(sel.get('near'), dict) else {}
            point = near.get('point') if isinstance(near.get('point'), dict) else {}
            if sel.get('player') is True or (near and 'xyz' not in point):
                errs.append(f'check {n}: a map as saved has no player or camera: select by class, tag, name or near a '
                            'fixed point')
            if sel.get('where') is not None or sel.get('player') is not None:
                errs.append(f'check {n}: a map as saved is selected by class, tag, name or near, never by `where` or '
                            '`player`')
        if measure.get('match') is not None and not field.startswith(('prop:', 'material:')):
            errs.append(f'check {n}: `match` goes with a prop: or material: field')
    if probe == 'files':
        errs.extend(files_errors(n, measure))
    if probe in ('actors', 'widgets', 'components', 'asset', 'log', 'files'):
        errs.extend(regex_errors(n, [measure.get('match'), measure.get('pattern'), measure.get('lead')]))
    errs.extend(select_errors(n, None, measure))
    return errs


FILES_NOT_READ = ('TaskProbe', 'GameEnv', 'GameEnvCache', 'GameEnvPackage', 'Logs', 'Crashes')  # Saved/<these>


def files_errors(n, measure):
    """A files measure's rules beyond the schema (the grader), for check `n`: its glob is under Saved but
    never the checker's or the engine's own folders there (FILES_NOT_READ); lines and number read a `match`, number's
    with a capture group; `match` goes only with those, `agg` only with number, `size` only with pictures."""
    errs, field = [], measure.get('field')
    glob = (measure.get('select') or {}).get('glob') if isinstance(measure.get('select'), dict) else None
    if isinstance(glob, str) and len(glob.split('/')) > 1 and glob.split('/')[1] in FILES_NOT_READ:
        errs.append(f"check {n}: Saved/{glob.split('/')[1]} is the checker's or the engine's own folder, never one a "
                    'files measure reads')
    match = measure.get('match')
    if field in ('lines', 'number') and match is None:
        errs.append(f"check {n}: a files measure's {field} reads the lines that match its `match`")
    if field not in ('lines', 'number') and match is not None:
        errs.append(f"check {n}: `match` goes with a files measure's lines or number")
    if field == 'number' and isinstance(match, str):
        try:
            if re.compile(match).groups < 1:
                errs.append(f"check {n}: a files measure's number is `match`'s first capture group: give it one")
        except re.error:
            pass  # said by regex_errors
    if measure.get('agg') is not None and field != 'number':
        errs.append(f'check {n}: `agg` goes with a files measure\'s number')
    if measure.get('size') is not None and field != 'pictures':
        errs.append(f"check {n}: `size` goes with a files measure's pictures")
    return errs


def named_shots(play):
    """The names of the screenshots a task play's `shot` inputs take."""
    return [i['shot'] for i in play.get('inputs') or [] if isinstance(i, dict) and isinstance(i.get('shot'), str)]


def task_play_errors(n, play, plays):
    """A task play's rules beyond the schema, for check `n` (a probe's `play`, a judge's `plays`): not named
    look/drive/editor/trace, no input at or after its end, no touch that ends after it or begins less than TOUCH_GAP
    after its finger lifts, no grader flag, a `fresh` play never with `after` or `continues`, waits of at most 300 s
    in all, a shot's `when` under its rules (when_errors), its named
    shots each named once (20 at most), a view's pitch within -89 to 89, and identical to every other task play of its
    name in the task (`plays`: those seen so far, by name)."""
    errs, pname = [], play.get('name')
    if pname in ('look', 'drive', 'editor', 'trace'):
        errs.append(f"check {n}: a task play can't be named {pname}")
    secs = play.get('seconds')
    if isinstance(secs, (int, float)) and any(isinstance(i, dict) and isinstance(i.get('t'), (int, float))
                                              and i['t'] >= secs for i in play.get('inputs') or []):
        errs.append(f'check {n}: play {pname} has an input at or after its end ({secs} s)')
    for arg in play.get('args') or []:
        mm = PLAY_ARG.match(arg) if isinstance(arg, str) else None
        # the engine reads `Name=` anywhere on its command line, so a `Name=` inside a value sets a flag too
        names = ([mm.group(1)] + re.findall(r'([A-Za-z][A-Za-z0-9]*)=', arg.split('=', 1)[1] if '=' in arg else '')
                 if mm else [])
        # the probe plugin's own flags, this repo's and the cloud grader's (named GameEnv there)
        for name in (x for x in names if x.lower() in DENIED_PLAY_ARGS or x.lower().startswith(('taskprobe', 'gameenv'))):
            errs.append(f"check {n}: a task play can't set -{name}")
    after = play.get('after') if isinstance(play.get('after'), list) else []
    if len(set(map(str, after))) != len(after):
        errs.append(f'check {n}: play {pname} names a play twice in its after')
    # a fresh play starts from a cleared save (docs/task-probes.md 1.1), so nothing an earlier play wrote can reach it
    if play.get('fresh') and (play.get('after') or play.get('continues')):
        errs.append(f'check {n}: play {pname} starts from a cleared save (fresh), so it runs after no play and '
                    'continues no session')
    # a play whose sessions are played on the start continues a session (docs/task-probes.md 1.1)
    if play.get('first_on_start') and not play.get('continues'):
        errs.append(f'check {n}: play {pname} plays its first session on the start, so it continues a session: name '
                    'it in `continues`')
    for i in play.get('inputs') or []:
        if isinstance(i, dict) and i.get('wheel') == 0 and not isinstance(i.get('wheel'), bool):
            errs.append(f'check {n}: play {pname}: a wheel input turns at least one notch')
        if isinstance(i, dict) and isinstance(i.get('move'), list) and i['move'] and not any(i['move']):
            errs.append(f'check {n}: play {pname}: a move input moves the mouse')
    errs.extend(select_errors(n, play.get('inputs')))
    errs.extend(when_errors(n, pname, play.get('inputs')))
    waits = sum(i['wait'] for i in play.get('inputs') or []
                if isinstance(i, dict) and isinstance(i.get('wait'), (int, float)))
    if waits > WAITS:
        errs.append(f'check {n}: play {pname} waits {waits:g} s in all, more than {WAITS} s')
    shots = named_shots(play)
    if len(shots) != len(set(shots)):
        errs.append(f'check {n}: play {pname} names a shot twice')
    if len(shots) > JUDGE_SHOTS:
        errs.append(f'check {n}: play {pname} takes {len(shots)} named shots, more than {JUDGE_SHOTS}')
    for i in play.get('inputs') or []:
        view = i.get('view') if isinstance(i, dict) else None
        if isinstance(view, list) and len(view) == 2 and all(isinstance(v, (int, float)) for v in view) and not (
                -89 <= view[0] <= 89 and -360 <= view[1] <= 360):
            errs.append(f'check {n}: play {pname} has a view {view}: [pitch, yaw], pitch -89 to 89, yaw -360 to 360')
    for i in play.get('inputs') or []:
        if not isinstance(i, dict):
            continue
        if isinstance(i.get('pin'), dict) and i['pin'].get('player') is True:
            errs.append(f'check {n}: play {pname} pins the player: a pin holds another actor (a teleport holds the player)')
        if 'pin' in i and i.get('front') is not None and i.get('at') is not None:
            errs.append(f'check {n}: play {pname} pins an actor `front` of the player or `at` a point, not both')
        over, t = i.get('over'), i.get('t')
        if 'move' in i and isinstance(over, (int, float)) and isinstance(t, (int, float)) and isinstance(secs, (int, float)) \
                and t + over > secs:
            errs.append(f'check {n}: play {pname} has a mouse movement that ends after the play ({secs} s)')
    down = {}   # finger -> when its last touch lifts
    touches = [i for i in play.get('inputs') or [] if isinstance(i, dict) and ('tap' in i or 'drag' in i)
               and isinstance(i.get('t'), (int, float))]
    for i in sorted(touches, key=lambda i: i['t']):
        lasts = sum(i[k] for k in (('over', 'hold') if 'drag' in i else ('hold',))
                    if isinstance(i.get(k), (int, float)) and not isinstance(i.get(k), bool))
        finger = i.get('finger') if isinstance(i.get('finger'), int) else 0
        if isinstance(secs, (int, float)) and i['t'] + lasts > secs:
            errs.append(f'check {n}: play {pname} has a touch that ends after the play ({secs} s)')
        if finger in down and i['t'] < down[finger] + TOUCH_GAP - 1e-9:
            errs.append(f"check {n}: play {pname} puts finger {finger} down at {i['t']:g} s, less than {TOUCH_GAP:g} s "
                        f"after it lifts ({down[finger]:g} s): give the second touch another finger, or start it later")
        down[finger] = i['t'] + lasts
    whole = dict(TASK_PLAY_DEFAULTS, **play)
    if plays.setdefault(pname, whole) != whole:
        errs.append(f'check {n}: task play {pname} differs from another play of that name')
    return errs


def captures(value):
    """Whether a measure or a play's inputs make the probe render a capture of its own: a `drawn` or (grader) `silhouette` measure, an actors or components measure of `lit` or `glow` (read as rendered), or a
    select anywhere in it with `has.lit`."""
    if isinstance(value, dict):
        if value.get('probe') in ('drawn', 'silhouette') or (
                value.get('probe') in ('actors', 'components') and value.get('field') in ('lit', 'glow')):
            return True
        if isinstance(value.get('has'), dict) and value['has'].get('lit') is True:
            return True
        return any(captures(v) for v in value.values())
    return isinstance(value, list) and any(captures(v) for v in value)


def render_errors(checks):
    """A play that takes a render measure (draw calls, triangles) takes no reading that makes the probe capture
    (`captures`): the counts would hold the probe's own renders, and a budget a correct game keeps could read as
    broken. A budget check gets a play of its own (docs/task-probes.md, section 2.21)."""
    reads, capturing = set(), {}
    for c in checks:
        if c.get('kind') != 'probe' or not isinstance(c.get('measure'), dict):
            continue
        play = c.get('play')
        name = play if isinstance(play, str) else (play.get('name') if isinstance(play, dict) else None)
        if c['measure'].get('probe') == 'render':
            reads.add(name)
        if captures(c['measure']) or (isinstance(play, dict) and captures(play.get('inputs'))):
            capturing.setdefault(name, c.get('name'))
    return [f'play {name} takes a render measure and also makes the probe capture (check {capturing[name]}: a drawn, '
            'lit or glow reading, or a select with has.lit): give the render measure a play with none of them'
            for name in sorted(x for x in reads & set(capturing) if x)]


SEEN_RECT = 0.02   # a seen rect's least width and height, in frame fractions


def is_seen(c):
    """Whether check `c` is a `seen` probe: text a model reads from a screenshot, a visual check that goes with the
    judges wherever checks are counted or switched (the grader grader's checks.visual), never a deterministic probe."""
    return c.get('kind') == 'probe' and isinstance(c.get('measure'), dict) and c['measure'].get('probe') == 'seen'


def seen_errors(n, measure, play):
    """A seen measure's rules beyond the schema, for check `n` (docs/task-probes.md, section 2.22; the grader's dataset
    format probe_rules and grader checks.SeenMeasure, with their messages): it reads named shots (`shot` inputs) of its
    own task play, never of look, drive or editor; a rect is at least SEEN_RECT of the frame each way; `match` is
    given exactly when it reads text, and compiles; a list of shots reads a number or a clock, with an `agg`, and
    names each shot once; one shot takes no `agg`."""
    errs = []
    if not isinstance(play, dict):
        errs.append(f'check {n}: a seen measure reads a named shot of a task play of its own, never of {play}')
    else:
        named = set(named_shots(play))
        shots = measure.get('shot') if isinstance(measure.get('shot'), list) else [measure.get('shot')]
        for shot in (s for s in shots if s not in named):
            errs.append(f"check {n}: its play {play.get('name')} takes no shot named {shot} (a `shot` input)")
    rect = measure.get('rect')
    if isinstance(rect, list) and len(rect) == 4 and all(_is(v, 'number') for v in rect) and not (
            rect[2] - rect[0] >= SEEN_RECT - 1e-9 and rect[3] - rect[1] >= SEEN_RECT - 1e-9):
        errs.append(f'check {n}: a seen rect is [x0, y0, x1, y1], at least {SEEN_RECT} of the frame each way')
    if (measure.get('read') == 'text') != (measure.get('match') is not None):
        errs.append(f'check {n}: a seen measure takes `match` exactly when it reads text')
    if isinstance(measure.get('match'), str):
        try:
            re.compile(measure['match'])
        except re.error as e:
            errs.append(f"check {n}: {measure['match']!r} isn't a regular expression ({e})")
    listed = isinstance(measure.get('shot'), list)
    if listed and (measure.get('read') == 'text' or measure.get('agg') is None):
        errs.append(f'check {n}: a seen measure reads a list of shots as a number or a clock, with an `agg`')
    if listed and len(set(map(str, measure['shot']))) != len(measure['shot']):
        errs.append(f'check {n}: a seen measure names a shot twice')
    if not listed and measure.get('agg') is not None:
        errs.append(f'check {n}: a seen measure of one shot takes no `agg`')
    return errs


# (the grader) the measures a play samples and probes.measured reads, so a given may name one
RUNTIME_PROBES = ("pawn", "camera", "actors", "widgets", "components", "pieces", "screen", "frames", "light", "grading", "spawns",
                  "log", "audio", "ground", "ui", "drawn", "world", "render", "pad", "nav", "heard", "ended", "aim")


def measure_shape_errors(n, measure):
    """A measure's shape rules, for check `n`, wherever the measure is (a probe's own, a `since` event's): a screen
    rect and a ground box are [x0, y0, x1, y1] with x0 < x1 and y0 < y1; a ground measure takes a point `xy` or a
    `box` and the fields of that one; a drawn measure takes `near` or a `line` and the fields of that one; a components
    select names its class or `effect`; a ui measure takes `match` exactly when it reads text, `agg` changes, any, all
    or count when it reads its signature, regular expressions that compile and a select rect with x0 < x1 and y0 < y1;
    and measure_errors."""
    errs, probe = [], measure.get('probe')
    if probe == 'aim':  # (the grader)
        if (measure.get('field') != 'out_of_arc') != (measure.get('target') is not None):
            errs.append(f'check {n}: an aim measure takes a `target` exactly when its field is in_arc or on_target')
        reach = measure.get('reach')
        if isinstance(reach, list) and len(reach) == 2 and not 0 <= reach[0] < reach[1]:
            errs.append(f"check {n}: an aim measure's reach is [near, far] cm with 0 <= near < far")
    if probe == 'frames':
        for key in ('rect', 'against'):
            bounds = measure.get(key)
            if isinstance(bounds, list) and len(bounds) == 4 and not (
                    bounds[0] < bounds[2] and bounds[1] < bounds[3]):
                errs.append(f'check {n}: a frames {key} needs x0 < x1 and y0 < y1')
        if measure.get('field') == 'gap' and measure.get('against') is None:
            errs.append(f'check {n}: a frames gap needs an against rectangle')
    if probe == 'screen':
        rect = measure.get('rect')
        if isinstance(rect, list) and len(rect) == 4 and not (rect[0] < rect[2] and rect[1] < rect[3]):
            errs.append(f'check {n}: a screen rect is [x0, y0, x1, y1] with x0 < x1 and y0 < y1')
    if probe == 'ground':
        xy, box, field = measure.get('xy'), measure.get('box'), measure.get('field')
        if (xy is None) == (box is None):
            errs.append(f'check {n}: a ground measure takes a point `xy` or a `box`, one of them')
        elif xy is not None and field not in GROUND_POINT:
            errs.append(f"check {n}: a ground measure at a point reads {', '.join(GROUND_POINT)}")
        elif box is not None and field not in GROUND_BOX:
            errs.append(f"check {n}: a ground measure over a box reads {', '.join(GROUND_BOX)}")
        elif box is not None and isinstance(box, list) and len(box) == 4 and not (box[0] < box[2] and box[1] < box[3]):
            errs.append(f'check {n}: a ground box is [x0, y0, x1, y1] with x0 < x1 and y0 < y1')
    if probe == 'drawn':
        near, line, field = measure.get('near'), measure.get('line'), measure.get('field')
        if (near is None) == (line is None):
            errs.append(f'check {n}: a drawn measure takes `near` (a point) or a `line`, one of them')
        elif near is not None and field not in DRAWN_NEAR:
            errs.append(f"check {n}: a drawn measure near a point reads {', '.join(DRAWN_NEAR)}")
        elif line is not None and field not in DRAWN_LINE:
            errs.append(f"check {n}: a drawn measure along a line reads {', '.join(DRAWN_LINE)}")
    for sel in component_selects(measure):
        if sel.get('class') is None and sel.get('effect') is None:
            errs.append(f'check {n}: a components select names its class, or `effect`')
    if probe == 'ui':
        sel = measure.get('select') if isinstance(measure.get('select'), dict) else {}
        if (measure.get('field') == 'text') != (measure.get('match') is not None):
            errs.append(f'check {n}: a ui measure takes `match` exactly when its field is text')
        if measure.get('field') == 'signature' and measure.get('agg') not in UI_SIGNATURE_AGGS:
            errs.append(f'check {n}: a ui signature is read with `agg` changes, any, all or count')
        if measure.get('join') is not None and measure.get('field') != 'text':
            errs.append(f"check {n}: a ui measure's `join` joins text elements: its field is text")
        if (measure.get('field') == 'shows_count') != (measure.get('count_of') is not None):  # (the grader)
            errs.append(f'check {n}: a ui measure takes `count_of` exactly when its field is shows_count')
        if measure.get('tolerance') is not None and measure.get('field') != 'shows_count':
            errs.append(f"check {n}: a ui measure's `tolerance` is a shows_count's")
        for pattern in (measure.get('match'), sel.get('text')):
            try:
                re.compile(pattern) if isinstance(pattern, str) else None
            except re.error as e:
                errs.append(f"check {n}: {pattern!r} isn't a regular expression ({e})")
        rect = sel.get('rect')
        if isinstance(rect, list) and len(rect) == 4 and not (rect[0] < rect[2] and rect[1] < rect[3]):
            errs.append(f'check {n}: a ui select rect is [x0, y0, x1, y1] with x0 < x1 and y0 < y1')
        if sel.get('text') is not None and sel.get('kind') not in (None, 'text'):
            errs.append(f"check {n}: a ui select's `text` picks text elements: its kind is text or unset")
    errs.extend(measure_errors(n, measure))
    return errs


EVENT_UNSAMPLED = ('log', 'asset', 'seen', 'trace', 'files')  # measures no sample of the play holds


def event_errors(n, event):
    """An event's rules beyond the schema, for check `n` (a measure's `since`, a shot's `when`): the event is the first
    moment its measure meets its literal expect, so that measure is one the play samples (never log, asset, seen or
    trace, nor audio sounds, repeats or waves, which are read over a window) and takes no window, at, agg or since of its own;
    and it keeps every shape rule of a measure (measure_shape_errors)."""
    if not isinstance(event, dict) or not isinstance(event.get('measure'), dict):
        return []
    errs, inner = [], event['measure']
    if inner.get('probe') in EVENT_UNSAMPLED or (inner.get('probe') == 'audio' and inner.get('field') in AUDIO_NAMES):
        errs.append(f"check {n}: an event's measure is read from samples of the play, so it is one the probe samples "
                    '(never log, asset, seen or trace, nor audio sounds, repeats or waves)')
    own = [k for k in ('window', 'at', 'agg', 'since') if inner.get(k) is not None]
    if own:
        errs.append(f"check {n}: an event's measure takes no {', '.join(own)} of its own: the event is the first "
                    'moment its reading meets its expect')
    return errs + measure_shape_errors(n, inner)


def since_errors(n, measure):
    """A measure's `since` event's rules beyond the schema, for check `n` (the grader): event_errors."""
    return event_errors(n, measure.get('since'))


# what the probe reads itself, every frame, for a shot's `when`: a few cheap fields of the widgets and actors it
# selects (a prop: member of an actor too); never what needs a drawn frame or a capture of its own
WHEN_FIELDS = {'widgets': ('count', 'visible'), 'actors': ('count', 'x', 'y', 'z', 'hidden')}


def when_errors(n, pname, inputs):
    """A shot's `when` rules beyond the schema, for check `n`'s play `pname` (the grader): the probe reads
    the event itself every frame from the shot's `t`, so its measure reads widgets count or visible, or actors count,
    x, y, z, hidden or a prop: member, with no to_angle or to_axis and no lit part (has.lit) in its select; and it
    keeps every rule of an event (event_errors)."""
    errs = []
    for i in inputs or []:
        when = i.get('when') if isinstance(i, dict) and 'shot' in i else None
        if not isinstance(when, dict) or not isinstance(when.get('measure'), dict):
            continue
        m = when['measure']
        field = m.get('field') if isinstance(m.get('field'), str) else ''
        if not (field in WHEN_FIELDS.get(m.get('probe'), ()) or (m.get('probe') == 'actors' and field.startswith('prop:'))):
            errs.append(f"check {n}: play {pname}: shot {i.get('shot')}'s event is read by the probe itself every "
                        'frame, so it reads widgets count or visible, or actors count, x, y, z, hidden or a prop: member')
        if m.get('to_angle') is not None or m.get('to_axis') is not None:
            errs.append(f"check {n}: play {pname}: shot {i.get('shot')}'s event takes no to_angle or to_axis")
        sel = m.get('select') if isinstance(m.get('select'), dict) else {}
        if isinstance(sel.get('has'), dict) and sel['has'].get('lit'):
            errs.append(f"check {n}: play {pname}: shot {i.get('shot')}'s event asks for no lit part (has.lit): the "
                        'probe would draw the part alone to tell, every frame')
        errs.extend(event_errors(n, when))
    return errs



RELATION_UNSAMPLED = ('log', 'seen', 'track', 'agree', 'contact', 'asset', 'files', 'heard', 'ended', 'trace')
RELATION_AUDIO = ("sounds", "repeats", "waves")

def relation_errors(n, measure):
    """A track or agree measure's rules beyond the schema (the grader): its `window` [t0, t1] with
    0 <= t0 < t1 <= PLAY_SECONDS; an agree measure's a and b each a measure the play samples (never log, seen, track
    or agree, nor audio's sounds, repeats or waves), with no window, at, agg or since of their own."""
    errs = []
    window = measure.get('window')
    if isinstance(window, list) and len(window) == 2 and all(isinstance(v, (int, float)) for v in window) \
            and not 0 <= window[0] < window[1] <= PLAY_SECONDS:
        errs.append(f'check {n}: a window is [t0, t1] with 0 <= t0 < t1 <= {PLAY_SECONDS}')
    if measure.get('probe') == 'track' and measure.get('reduce') != 'unsupported_at_rest' \
            and (measure.get('allow') is not None or measure.get('depth') is not None):
        errs.append(f'check {n}: allow and depth go only with reduce unsupported_at_rest')
    if measure.get('probe') != 'agree':
        return errs
    for side in ('a', 'b'):
        m = measure.get(side) if isinstance(measure.get(side), dict) else {}
        if m.get('probe') in RELATION_UNSAMPLED or (m.get('probe') == 'audio' and m.get('field') in RELATION_AUDIO):
            errs.append(f"check {n}: an agree measure's {side} is a measure the play samples (never log, seen, track "
                        "or agree, nor audio's sounds, repeats or waves)")
        own = [k for k in ('window', 'at', 'agg', 'since') if m.get(k) is not None]
        if own:
            errs.append(f"check {n}: an agree measure's {side} takes no {', '.join(own)} of its own: it is read sample "
                        'by sample')
    return errs


def scene_errors(n, probe, field, measure):
    """A scene composition measure's rules beyond the schema (the grader): a spacing measure takes `plane`
    exactly when it reads mirror and `box` exactly when it reads inside, a coverage measure `above` exactly when it
    reads share, and a box [x0, y0, x1, y1] has x0 < x1 and y0 < y1."""
    errs = []
    if probe == 'spacing':
        if (field == 'mirror') != (measure.get('plane') is not None):
            errs.append(f'check {n}: a spacing measure takes `plane` exactly when its field is mirror')
        if (field == 'inside') != (measure.get('box') is not None):
            errs.append(f'check {n}: a spacing measure takes `box` exactly when its field is inside')
    if probe == 'coverage' and (field == 'share') != (measure.get('above') is not None):
        errs.append(f'check {n}: a coverage measure takes `above` exactly when its field is share')
    box = measure.get('box')
    if probe in ('spacing', 'coverage') and isinstance(box, list) and len(box) == 4 and \
            not (box[0] < box[2] and box[1] < box[3]):
        errs.append(f'check {n}: a {probe} box is [x0, y0, x1, y1] with x0 < x1 and y0 < y1')
    return errs


def contact_errors(n, measure):
    """A contact measure's rules beyond the schema (the grader): gap_at needs `since` (the moment it is read
    at) and `b` a select, and takes no window; `since` goes only with gap_at."""
    errs = []
    gap_at = measure.get('field') == 'gap_at'
    b = measure.get('b') if isinstance(measure.get('b'), dict) else {}
    if gap_at and (measure.get('since') is None or b.get('static')):
        errs.append(f"check {n}: a contact measure's gap_at needs `since` (the moment it is read at) and `b` a select")
    if gap_at and measure.get('window') is not None:
        errs.append(f"check {n}: a contact measure's gap_at is read around its event, with no window")
    if not gap_at and measure.get('since') is not None:
        errs.append(f'check {n}: a contact measure takes `since` only with gap_at')
    return errs


def probe_errors(c, seed, ref, plays):
    """A probe check's rules beyond the schema (docs/task-probes.md):
    asset measures only with play "editor" and trace measures only with play "trace"; an asset measure's select takes
    no `has`; a trace probe never gates and
    takes a literal value; a task play is not named look/drive/editor/trace, has no input at or after its end, sets no
    grader flag, and same-named task plays are identical; == and != take a literal value; a screen measure's threshold
    is calibrated or relative to the start (the frame's luminance moves between machines), and so is a pieces measure's
    triangles (they depend on the meshes a build chose) and every NEVER_LITERAL field; a ground measure takes a point
    `xy` or a `box` and the fields of that one; a drawn measure takes `near` or a `line` and the fields of that one;
    a components select names its class or `effect`; a near's height band has z_min < z_max and `z_relative` only
    with one of them; a task play's waits add at most 300 s; a ui measure takes `match` exactly when it reads text,
    `agg` changes, any, all or count when it reads its signature, regular
    expressions that compile and a select rect [x0, y0, x1, y1] with x0 < x1 and y0 < y1; a seen measure's rules
    (seen_errors); a calibrated threshold needs seed.reference and a start-relative one a seed."""
    errs, n = [], c.get('name')
    play = c.get('play')
    measure = c.get('measure') if isinstance(c.get('measure'), dict) else {}
    expect = c.get('expect') if isinstance(c.get('expect'), dict) else {}
    probe = measure.get('probe')
    if probe in ('track', 'agree', 'contact'):
        errs.extend(relation_errors(n, measure))
    if probe == 'contact':
        errs.extend(contact_errors(n, measure))
    pname = play if isinstance(play, str) else (play.get('name') if isinstance(play, dict) else None)
    if (probe == 'asset') != (pname == 'editor'):
        errs.append(f'check {n}: asset measures are taken by the editor pass (play "editor"), and it takes nothing else')
    if probe == 'files' and not isinstance(play, dict):
        errs.append(f"check {n}: a files measure reads what a task play of its own wrote, never {pname}'s")
    if (probe == 'trace') != (pname == 'trace'):
        errs.append(f'check {n}: trace measures are read from the trace (play "trace"), and it gives nothing else')
    if probe == 'asset' and isinstance(measure.get('select'), dict) and measure['select'].get('has') is not None:
        errs.append(f'check {n}: a map as saved is read without its components drawn, so its select takes no `has`')
    rel = 'calibrate' if 'calibrate' in expect else ('start' if 'start_times' in expect or 'start_plus' in expect else None)
    if probe == 'trace' and (c.get('required', True) or rel):
        errs.append(f'check {n}: a trace probe never gates (required: false) and takes a literal value')
    if isinstance(play, dict):
        errs.extend(task_play_errors(n, play, plays))
    if probe == 'screen' and not rel:
        errs.append(f"check {n}: the frame's luminance moves between machines, so a screen measure's threshold is "
                    'calibrated or relative to the start, never a literal value')
    if probe == 'pieces' and measure.get('field') in PIECE_TRIANGLES and not rel:
        errs.append(f'check {n}: how many triangles a fair build draws depends on the meshes it chose, so a pieces '
                    "measure's triangles threshold is calibrated or relative to the start, never a literal value")
    errs.extend(scene_errors(n, probe, measure.get('field'), measure))
    if measure.get('field') in NEVER_LITERAL.get(probe, ()) and not rel:
        errs.append(f"check {n}: a {probe} measure's {measure.get('field')} depends on what a build chose, so its "
                    'threshold is calibrated or relative to the start, never a literal value')
    errs.extend(near_errors(n, [measure, play.get('inputs') if isinstance(play, dict) else None]))
    if probe == 'seen':
        errs.extend(seen_errors(n, measure, play))
    errs.extend(measure_shape_errors(n, measure))
    errs.extend(since_errors(n, measure))
    given = c.get('given') if isinstance(c.get('given'), dict) else None
    if given is not None and isinstance(given.get('measure'), dict):  # (the grader) read in the same play
        errs.extend(measure_shape_errors(n, given['measure']))
        if given['measure'].get('probe') not in RUNTIME_PROBES:
            errs.append(f"check {n}: a given is read from the check's play, so its measure is one a play samples, "
                        "never an asset, files, seen or trace measure")
    if rel and expect.get('op') in ('==', '!='):
        errs.append(f'check {n}: == and != take a literal value, never a calibrated threshold')
    if rel == 'calibrate' and not ref:
        errs.append(f"check {n} calibrates against a reference the task's seed doesn't name")
    if rel == 'start' and not seed:
        errs.append(f'check {n} sets its threshold from the start, which only a seeded task has')
    return errs


def task_semantic_errors(t):
    """What the schema cannot say (the task format's own rules): check names unique, `needs` naming earlier
    checks, a code judge or a reference judge only with seed.reference, a before/after judge only with a seed, a judge's
    own `plays` each named once in the check and under a task play's rules (task_play_errors), its `shots` only with
    plays of its own and its plays times its shots 20 at most, and the
    probe rules (probe_errors); and a task whose start doesn't build (a build check's `fails_at_start`) has nothing
    that needs the start played: no start-relative threshold, no before/after judge (docs/task-probes.md, 3.1); and a
    task play's `after` names task plays of the task, never itself, in no cycle (play_after_errors); a task play's
    `continues` names one task play that starts a session of its own (play_continues_errors); and a play
    that takes a render measure makes no capture of the probe's own (render_errors)."""
    errs, seen, plays = [], set(), {}
    seed = t.get('seed') if isinstance(t.get('seed'), dict) else None
    ref = seed.get('reference') if seed else None
    checks = [c for m in t.get('milestones') or [] if isinstance(m, dict) for c in m.get('checks') or []
              if isinstance(c, dict)]
    broken = next((c.get('name') for c in checks if c.get('kind') == 'build' and c.get('fails_at_start') is True), None)
    for m in t.get('milestones') or []:
        for c in (m.get('checks') or []) if isinstance(m, dict) else []:
            if not isinstance(c, dict):
                continue
            n, k = c.get('name'), c.get('kind')
            if k == 'probe':
                errs.extend(probe_errors(c, seed, ref, plays))
                expect = c.get('expect') if isinstance(c.get('expect'), dict) else {}
                relative = [x for x in ('calibrate', 'start_times', 'start_plus') if x in expect]
                if broken and relative:
                    errs.append(f"check {n}: its threshold is relative to the start ({relative[0]}), but the start "
                                f"doesn't build ({broken}: fails_at_start), so it is never played; use a literal value")
            own_plays = [c.get('play')] if k == 'probe' else (c.get('plays') or [] if k == 'judge' else [])
            if broken and any(isinstance(p, dict) and p.get('first_on_start') for p in own_plays):
                errs.append(f"check {n}: a play plays its first session on the start (first_on_start), but the start "
                            f"doesn't build ({broken}: fails_at_start), so it is never played")
            if k == 'judge' and c.get('before') and broken:
                errs.append(f"check {n} compares with the start (before: true), but the start doesn't build "
                            f"({broken}: fails_at_start), so it is never played")
            if k == 'judge':
                own = [p for p in c.get('plays') or [] if isinstance(p, dict)]
                if len({p.get('name') for p in own}) != len(own):
                    errs.append(f'judge check {n} names a play twice')
                for p in own:
                    errs.extend(task_play_errors(n, p, plays))
                    errs.extend(near_errors(n, p.get('inputs')))
                shots = c.get('shots', JUDGE_PLAY_SHOTS)
                if shots != JUDGE_PLAY_SHOTS and not own:
                    errs.append(f'judge check {n} sets shots but names no play of its own to take them in')
                named = sum(len(named_shots(p)) for p in own)
                if isinstance(shots, int) and len(own) * shots + named > JUDGE_SHOTS:
                    errs.append(f"judge check {n} asks {len(own)} plays of {shots} screenshots"
                                + (f' and {named} named ones' if named else '') + f": more than a judge's {JUDGE_SHOTS}")
            if k == 'code_judge' and not ref:
                errs.append(f'check {n}: a code judge needs seed.reference')
            if k == 'judge' and c.get('before') and not seed:
                errs.append(f'check {n}: a before/after judge needs a seed')
            if k == 'judge' and c.get('reference') and not ref:
                errs.append(f'check {n}: a reference judge needs seed.reference')
            if k == 'source_absent':
                try:
                    re.compile(c.get('pattern') or '')
                except re.error as e:
                    errs.append(f"check {n}: {c.get('pattern')!r} isn't a regular expression ({e})")
            if n in seen:
                errs.append(f'check {n} is named twice')
            missing = [x for x in (c.get('needs') or []) if x not in seen]
            if missing:
                errs.append(f'check {n} needs {missing}, which come later or do not exist')
            seen.add(n)
    return errs + play_after_errors(checks) + play_continues_errors(checks) + render_errors(checks) \
        + looks_judge_errors(t) + round_errors(checks)


def round_errors(checks):
    """Hidden seeded rounds (tools/task_rounds.py, docs/task-probes.md): a play's rounds and its "$name" values agree,
    every round it can draw is a valid play (the schema's TaskPlay and task_play_errors), and a rounds play is a probe's
    alone, which no other play runs after or continues."""
    def valid_play(n, play):
        return [*check_schema(play, {"$ref": "#/$defs/TaskPlay"}, SCHEMAS["game-task"]), *task_play_errors(n, play, {})]

    found = task_rounds.task_errors(checks, valid_play)
    rounded = {c["play"]["name"] for c in checks if c.get("kind") == "probe" and isinstance(c.get("play"), dict)
               and c["play"].get("rounds") is not None}
    for c in checks:
        for p in [c.get("play"), *((c.get("plays") or []) if c.get("kind") == "judge" else [])]:
            if isinstance(p, dict) and p.get("continues") in rounded:
                found.append(f"task play {p.get('name')} continues {p['continues']}, a play with rounds: each round "
                             "is its own launch, so no play continues one")
    return found


LOOKS_JUDGE = 'looks_as_asked'     # the one judge of the brief's looks (write-tasks section 5)
ASKED, KEEP = 'asked_', 'keep_'    # its rubric keys' marks: a look the brief asks for, a look that must stay as it was
NOT_OUTCOME = ('builds', 'boots', 'still_works', 'quality')   # milestones that hold no outcome


def looks_judge_errors(t):
    """The one looks judge's rules (the owner, 2026-11-19; write-tasks section 5): a `judge` named `looks_as_asked`
    whose rubric keys are marked `asked_` (a look the brief asks for) or `keep_` (a look that must stay as it was).
    Every item marked, the marks on that judge only, the judge required; with an asked item it sits in an outcome
    milestone and carries weight (the start fails an asked item, so a no-op earns nothing), with keep items only in
    `still_works` with weight 0; and no other required judge in `still_works` beside it. A task whose judge carries no
    marks (written before the merge, with a second judge in `still_works`) is left as it was."""
    errs = []
    for m in t.get('milestones') or []:
        for c in (m.get('checks') or []) if isinstance(m, dict) else []:
            if not isinstance(c, dict) or c.get('kind') != 'judge':
                continue
            n = c.get('name')
            keys = [str(i.get('key', '')) for i in c.get('rubric') or [] if isinstance(i, dict)]
            asked = [k for k in keys if k.startswith(ASKED)]
            keep = [k for k in keys if k.startswith(KEEP)]
            if not (asked or keep):
                continue
            if n != LOOKS_JUDGE:
                errs.append(f'judge check {n}: rubric keys marked {ASKED!r} or {KEEP!r} belong only on the '
                            f'{LOOKS_JUDGE} judge')
                continue
            ms = m.get('name')
            plain = [k for k in keys if k not in asked and k not in keep]
            if plain:
                errs.append(f'judge check {n}: rubric item(s) {plain} carry no mark: key each {ASKED}... (a look the '
                            f'brief asks for) or {KEEP}... (a look that must stay as it was)')
            if c.get('required', True) is False:
                errs.append(f'judge check {n}: the looks judge is required')
            if asked and ms in NOT_OUTCOME:
                errs.append(f'judge check {n} has asked item(s) {asked}, so it goes in the outcome milestone '
                            f'with weight, not in {ms}')
            elif asked and c.get('weight', 1) <= 0:
                errs.append(f'judge check {n} has asked item(s) {asked}: it carries weight (1 or more)')
            if not asked and (ms != 'still_works' or c.get('weight', 1) != 0):
                errs.append(f'judge check {n} has only keep items, which a no-op passes: it goes in still_works '
                            'with "weight": 0')
            others = [o.get('name') for mm in t.get('milestones') or [] if isinstance(mm, dict)
                      and mm.get('name') == 'still_works' for o in mm.get('checks') or []
                      if isinstance(o, dict) and o.get('kind') == 'judge' and o is not c and o.get('required', True)]
            if others:
                errs.append(f'judge check(s) {others} in still_works beside {n}: one looks judge, so a look to keep '
                            f'is a {KEEP}... item of {n}')
    return errs


def play_after_errors(checks):
    """A task play's `after` (docs/task-probes.md 1.1; the grader grader's checks.play_order): every name it lists is a task
    play of the task (a probe's play or a judge's own plays; never look, drive, editor or trace), never the play
    itself, and the plays never wait on each other in a cycle."""
    after = {}
    for c in checks:
        named = [c.get('play')] if c.get('kind') == 'probe' else (c.get('plays') or [] if c.get('kind') in ('judge', 'audio_judge') else [])
        for p in named:
            if isinstance(p, dict) and isinstance(p.get('name'), str):
                found = p.get('after')
                after.setdefault(p['name'], [x for x in found if isinstance(x, str)] if isinstance(found, list) else [])
    errs = []
    for name, before in after.items():
        if name in before:
            errs.append(f'task play {name} names itself in its after')
        errs += [f'task play {name} runs after {other}, which is no task play of the task' for other in before
                 if other not in after]
    if errs:
        return errs
    done = set()
    while len(done) < len(after):
        free = next((x for x in after if x not in done and all(b in done for b in after[x])), None)
        if free is None:
            return [f"task plays {', '.join(x for x in after if x not in done)} can never start: their after names a "
                    'cycle']
        done.add(free)
    return []


SESSIONS = 4  # the sessions a play's `continues` chain plays before it, at most


def session_chain(found, name):
    """The plays task play `name` continues, the first session first ([] when it continues none), or why it can't: a
    chain that comes back to a play in it, names no task play, or is longer than SESSIONS."""
    chain, seen, cur = [], {name}, found[name]
    while isinstance(cur.get('continues'), str):
        other = cur['continues']
        if other in seen:
            return chain, f"task play {name}'s sessions come back to {other}: a play continues a session that ended before it"
        if other not in found:
            return chain, f'task play {cur["name"]} continues {other}, which is no task play of the task'
        seen.add(other)
        cur = found[other]
        chain.insert(0, cur)
    if len(chain) > SESSIONS:
        return chain, f'task play {name} continues a chain of {len(chain)} sessions, more than {SESSIONS}'
    return chain, None


def play_continues_errors(checks):
    """A task play's `continues` (docs/task-probes.md 1.1): it names a task play of the task, never the play itself,
    never with `after`; the play it names runs after no play, and may itself continue another: the sessions played
    earliest first, at most SESSIONS, never coming back to a play in the chain."""
    found = {}
    for c in checks:
        named = [c.get('play')] if c.get('kind') == 'probe' else (c.get('plays') or [] if c.get('kind') in ('judge', 'audio_judge') else [])
        for p in named:
            if isinstance(p, dict) and isinstance(p.get('name'), str):
                found.setdefault(p['name'], p)
    errs = []
    for name, p in found.items():
        other = p.get('continues')
        if not isinstance(other, str):
            continue
        if other == name:
            errs.append(f'task play {name} continues itself')
        elif other not in found:
            errs.append(f'task play {name} continues {other}, which is no task play of the task')
        elif found[other].get('after'):
            errs.append(f'task play {name} continues {other}, which runs after other plays: the sessions a play '
                        'continues start from a cleared save, alone')
        else:
            errs.extend(why for _, why in [session_chain(found, name)] if why)
        if p.get('after'):
            errs.append(f'task play {name} continues a session and runs after plays too: name one or the other')
    return errs


# The bar every task meets (owner, 2026-11-02): only long threads of multiple edits qualify (write-tasks sections 1, 6)
MIN_OUTCOME_PROBES = 3     # required probes outside still_works that carry weight: one per issue the thread settled
                           # (a required probe of weight 0 is a guard, not an outcome)
MIN_THREAD_FILES = 5       # game files the reference changes against the start
MIN_THREAD_COMMITS = 4     # commits from seed.commit to seed.reference that change the game (a seed on main)
MIN_THREAD_CODE_LINES = 100   # code lines added plus removed from start to reference (owner, 2026-11-09; was 300)
MIN_THREAD_SYSTEMS = 2        # systems the change crosses, as thread_size counts them (owner, 2026-11-04)
CODE_FILE = re.compile(r'\.(cpp|h|hpp|c|cc|inl|cs|py|ps1|bat|cmd|sh|js|hlsl|usf|ush)$', re.I)
NOT_CODE_DIR = re.compile(r'^(Dataset|Docs|RawAssets|Content)/')
GAME_FILE = re.compile(r'^(Source|Content|Config|Plugins)/|\.uproject$')
GAME_PATHS = ('Source', 'Content', 'Config', 'Plugins', '*.uproject')   # the game itself, not its records or docs


def outcome_probes(t):
    """Task `t`'s outcomes: its required probes outside still_works that carry weight. A required probe of weight 0 is
    a guard, not an outcome: it gates and pays nothing, and the start may pass it. A `seen` probe is a visual check,
    read by a model like a judge's, so it is no outcome either: the outcomes are what the grader decides itself."""
    return [c for m in t.get('milestones') or [] if isinstance(m, dict) and m.get('name') != 'still_works'
            for c in m.get('checks') or [] if isinstance(c, dict) and c.get('kind') == 'probe'
            and c.get('required', True) and c.get('weight', 1) > 0 and not is_seen(c)]


WHOLE_TAG = 'whole-game'   # the one task of a one-shot game: the whole game from the empty project to the finished
                           # game (whole-game-task skill). It is not a thread cut from the history, so the thread,
                           # regression and task-count rules below do not apply to it; its own rules are whole_errors.


def is_whole(t):
    return WHOLE_TAG in (t.get('tags') or [])


def whole_errors(t):
    """Why a whole-game task `t` is not one, from the task alone."""
    errs = []
    if t.get('difficulty') != 'hard':
        errs.append(f"difficulty {t.get('difficulty')!r}: a whole-game task is \"hard\"")
    seed = t.get('seed') if isinstance(t.get('seed'), dict) else {}
    if seed.get('kind') != 'feature':
        errs.append(f"seed.kind {seed.get('kind')!r}: a whole-game task is a \"feature\"")
    if any(isinstance(m, dict) and m.get('name') == 'still_works' and m.get('checks') for m in t.get('milestones') or []):
        errs.append('a still_works milestone with checks: the empty project has nothing to keep working')
    if 'long-thread' in (t.get('tags') or []) or LARGE_TAG in (t.get('tags') or []):
        errs.append(f'tagged {WHOLE_TAG} and long-thread or {LARGE_TAG}: a whole-game task is neither')
    return errs


def thread_errors(t, outcomes):
    """Why task `t` (with `outcomes` weighted required probes outside still_works) is not a long thread, from the task
    alone."""
    errs = []
    if t.get('difficulty') == 'easy':
        errs.append('difficulty \'easy\': a task is "hard" or "medium" (a game needs at least 4 "hard")')
    if is_whole(t):
        errs += whole_errors(t)
    elif 'long-thread' not in (t.get('tags') or []):
        errs.append('no long-thread tag')
    if not (isinstance(t.get('seed'), dict) and t['seed'].get('reference')):
        errs.append("no seed.reference: every task ends at the game's own accepted fix of the thread")
    if outcomes < MIN_OUTCOME_PROBES:
        errs.append(f'{outcomes} required outcome probe(s) outside still_works, fewer than {MIN_OUTCOME_PROBES} '
                    '(a required probe of weight 0 is a guard, not an outcome)')
    return errs + noop_errors(t)


def noop_errors(t):
    """Why a no-op would earn something, from the task alone: a no-op scores zero (owner, 2026-11-04). The score is the
    weighted share of checks passed, so what is true of the start takes `"weight": 0`. The task check measures the rest."""
    errs, earning = [], 0
    for m in t.get('milestones') or []:
        for c in (m.get('checks') or []) if isinstance(m, dict) else []:
            if not isinstance(c, dict):
                continue
            kind, weight = c.get('kind'), c.get('weight', 1)
            passes_at_start = (kind == 'build' and not c.get('fails_at_start')) or kind == 'boot' \
                or m.get('name') == 'still_works'
            if passes_at_start and weight != 0:
                errs.append(f'check {c.get("name")}: a no-op passes it, so a no-op would score; give it "weight": 0')
            elif not passes_at_start and c.get('required', True) and kind in ('probe', 'build') and weight > 0 \
                    and not is_seen(c):
                earning += 1
    if not earning:
        errs.append('no required outcome check carries weight, so no run can score')
    return errs


def thread_system(path):
    """Which system a changed game file belongs to, by its path and name prefix."""
    low = path.lower()
    if path.startswith('Source/'):
        return 'cpp'
    if path.startswith('Config/') or path.endswith('.uproject'):
        return 'config'
    if path.startswith('Plugins/'):
        return 'plugin'
    if low.endswith('.umap'):
        return 'level'
    name = low.rsplit('/', 1)[-1]
    if name.startswith(('m_', 'mi_', 'mf_', 't_')):
        return 'material'
    if name.startswith(('wbp_', 'bp_', 'abp_', 'ui_')):
        return 'blueprint'
    if name.startswith(('da_', 'dt_')):
        return 'data'
    return 'asset'


def thread_size(numstat):
    """(code lines, systems) from `git diff --numstat --no-renames`. Binary files and assets never count as code lines;
    assets do count as systems."""
    lines, systems = 0, set()
    for row in numstat.splitlines():
        parts = row.split('\t')
        if len(parts) != 3:
            continue
        added, removed, path = parts
        if GAME_FILE.search(path):
            systems.add(thread_system(path))
        if added.isdigit() and removed.isdigit() and CODE_FILE.search(path) and not NOT_CODE_DIR.search(path):
            lines += int(added) + int(removed)
    return lines, len(systems)


MIN_TASKS = 5          # a game with fewer tasks is rejected (user rule 2026-11-10)
MIN_HARD_TASKS = 4     # at least this many are hard; the others may be medium, none easier (owner, 2026-11-12,
                       # replacing the 2026-11-10 "max 1 medium")


def task_bar_errors(levels, whole=False):
    """Why a game's tasks ({name: its difficulty or None}) miss the bar a game is accepted at: at least MIN_TASKS tasks,
    at least MIN_HARD_TASKS of them hard; the others may be medium. A task that names no difficulty is medium, the
    format's default."""
    errs = []
    if whole:                                   # a one-shot game ships its whole-game task and nothing else
        return [] if len(levels) == 1 else [f'{len(levels)} tasks beside a {WHOLE_TAG} task: a one-shot game ships '
                                            'that one task']
    if len(levels) < MIN_TASKS:
        errs.append(f'{len(levels)} task(s): a game ships at least {MIN_TASKS}')
    level = {n: d or 'medium' for n, d in levels.items()}
    errs += [f'{n}: difficulty {d!r}: a task is "hard"' for n, d in sorted(level.items()) if d not in ('medium', 'hard')]
    hard = sum(d == 'hard' for d in level.values())
    if hard < MIN_HARD_TASKS:
        medium = sorted(n for n, d in level.items() if d == 'medium')
        errs.append(f'{hard} hard task(s): a game needs at least {MIN_HARD_TASKS} hard tasks'
                    + (f' (medium: {", ".join(medium)})' if medium else '') + '; the others may be medium')
    return errs


# The size and depth every task of a game made from now on meets (owner, 2026-11-26; write-tasks section 1). A game made
# before these rules, being fixed for a project that only warns on them, is validated with --task-bar warn.
MIN_TASK_CHECKS = 30         # every check of the task counted: build, boot, probes, judges, required or not
MIN_REGRESSION_CHECKS = 10   # required probes in still_works: behaviour outside the ask, holding at start and reference
MIN_LARGE_TASKS = 1          # tasks tagged large-feature a game carries (write-tasks section 1, "Large features")
LARGE_TAG = 'large-feature'


def task_checks(t):
    """Every check of task `t`, in every milestone."""
    return [c for m in t.get('milestones') or [] if isinstance(m, dict) for c in m.get('checks') or []
            if isinstance(c, dict)]


def regression_checks(t):
    """Task `t`'s regression checks: the required probes of its still_works milestone, which read what the task must
    leave working and which the task check holds at both the start and the reference."""
    return [c for m in t.get('milestones') or [] if isinstance(m, dict) and m.get('name') == 'still_works'
            for c in m.get('checks') or [] if isinstance(c, dict) and c.get('kind') == 'probe'
            and c.get('required', True)]


def task_size_errors(t):
    """Why task `t` is too thin: fewer than MIN_TASK_CHECKS checks or fewer than MIN_REGRESSION_CHECKS regression
    checks; and a large-feature task whose seed is not a feature."""
    errs = []
    n = len(task_checks(t))
    if n < MIN_TASK_CHECKS:
        errs.append(f'{n} check(s), fewer than {MIN_TASK_CHECKS}: every check counts (build, boot, probes, judges)')
    r = len(regression_checks(t))
    if r < MIN_REGRESSION_CHECKS and not is_whole(t):
        errs.append(f'{r} regression check(s) (required probes in still_works), fewer than {MIN_REGRESSION_CHECKS}: '
                    "attach the game's shared regression suite, minus what this task changes")
    seed = t.get('seed') if isinstance(t.get('seed'), dict) else {}
    if LARGE_TAG in (t.get('tags') or []) and seed.get('kind') != 'feature':
        errs.append(f'tagged {LARGE_TAG} but seed.kind is {seed.get("kind")!r}: a large feature is a "feature"')
    return errs


def large_task_errors(tags):
    """Why a game's tasks ({name: its tags}) carry too few large features."""
    large = sum(LARGE_TAG in (v or []) for v in tags.values())
    if tags and large < MIN_LARGE_TASKS and not any(WHOLE_TAG in (v or []) for v in tags.values()):
        return [f'{large} task(s) tagged {LARGE_TAG}: a game carries at least {MIN_LARGE_TASKS} large feature task '
                '(a new play mode, map or level, or system)']
    return []


def report_task_bar(rep, area, label, errs):
    """The task bar of 2026-11-26 is an error (a game made from now on) unless --task-bar warn says the game's project
    only warns on it (a game made before it)."""
    report = rep.warn if OPTS.get('task_bar') == 'warn' else rep.error
    for e in errs:
        report(area, f'{label}: {e} (write-tasks section 1)')


def report_thread_span(rep, area, label, repo, seed, on_main):
    """The size of a task's span is a soft bar (owner, 2026-11-18): each shortfall is a warning and never rejects the
    task. A returned task whose start and reference were rebuilt around a fix of the game is often smaller than the
    thread it was written from."""
    for e in thread_span_errors(repo, seed, on_main):
        rep.warn(area, f'{label}: {e} (write-tasks section 1: a long thread is the aim; the size is a soft bar, '
                       'so this does not reject the task)')


def thread_span_errors(repo, seed, on_main):
    """Why the span from seed.commit to seed.reference is short: game files changed, and on main the commits. The
    caller reports these as warnings: the size of a span is a soft bar, not a rejection."""
    start, ref = seed.get('commit'), seed.get('reference')
    if not (start and ref):
        return []
    errs = []
    files = [p for p in _git(repo, '-c', 'core.quotepath=off', 'diff', '--name-only', start, ref, '--', *GAME_PATHS)
             .stdout.decode('utf-8', 'replace').splitlines() if p.strip()]
    if len(files) < MIN_THREAD_FILES:
        errs.append(f'the reference changes {len(files)} game file(s) against the start, fewer than {MIN_THREAD_FILES}')
    lines, systems = thread_size(_git(repo, '-c', 'core.quotepath=off', 'diff', '--numstat', '--no-renames', start, ref)
                                 .stdout.decode('utf-8', 'replace'))
    if lines < MIN_THREAD_CODE_LINES:
        errs.append(f'the reference changes {lines} code line(s) against the start, fewer than {MIN_THREAD_CODE_LINES}')
    if systems < MIN_THREAD_SYSTEMS:
        errs.append(f'the reference crosses {systems} system(s), fewer than {MIN_THREAD_SYSTEMS}')
    if on_main:
        n = _git(repo, 'rev-list', '--count', f'{start}..{ref}', '--', *GAME_PATHS).stdout.decode().strip()
        if int(n or 0) < MIN_THREAD_COMMITS:
            errs.append(f'{n or 0} commit(s) change the game from seed.commit to seed.reference, '
                        f'fewer than {MIN_THREAD_COMMITS}')
    return errs


RETIRED_KINDS = ('actions_judge',)   # check kinds no new task carries, and with them the `trace` probe


def required_quality_judges(t):
    """The required judge checks that should be optional quality checks: every required judge but the one covering
    the brief's looks, a `judge` named `looks_as_asked`, and a `judge` in the `still_works` milestone (a task written
    before the two looks judges were merged, 2026-11-19)."""
    return [c.get('name') for m in t.get('milestones') or [] if isinstance(m, dict) for c in m.get('checks') or []
            if isinstance(c, dict) and c.get('kind') in ('judge', 'code_judge')
            and c.get('required', True) and not (c.get('kind') == 'judge' and (
                c.get('name') == 'looks_as_asked' or m.get('name') == 'still_works'))]


def retired_checks(t):
    """The task's retired checks, `actions_judge` checks and `trace` probes (the owner, 2026-11-13: nothing in a task
    reads the agent's tool calls): still valid, so games made with one keep passing, and warned about."""
    return [c.get('name') for m in t.get('milestones') or [] if isinstance(m, dict) for c in m.get('checks') or []
            if isinstance(c, dict) and (c.get('kind') in RETIRED_KINDS or c.get('kind') == 'probe'
                                        and isinstance(c.get('measure'), dict) and c['measure'].get('probe') == 'trace')]


def check_task(rep, a, label, t, game, has_commit):
    """One whole task (GameTask): schema, the format's extra rules, seed on `game` and on known commits."""
    for e in list(check_schema(t, SCHEMAS['game-task']))[:5]:
        rep.error(a, f'{label}: {e}')
    for e in task_semantic_errors(t)[:5]:
        rep.error(a, f'{label}: {e}')
    for e in task_rubric.errors(t)[:5]:  # the rubric's rubric, as the grader holds it
        rep.error(a, f'{label}: {e}')
    for w in task_rubric.warnings(t):
        rep.warn(a, f'{label}: {w}')
    gated = [c for m in t.get('milestones') or [] if isinstance(m, dict) for c in m.get('checks') or []
             if isinstance(c, dict) and c.get('kind') == 'probe' and c.get('required', True) and not is_seen(c)]
    judged = required_quality_judges(t)
    retired = retired_checks(t)
    if retired:
        rep.warn(a, f'{label}: check(s) {retired}: `actions_judge` checks and `trace` probes are retired: remove it '
                    f'(nothing in a task reads the agent\'s tool calls) (write-tasks section 5)')
    if not gated:
        rep.error(a, f'{label}: no required probe check: pass/fail must be deterministic (a seen probe is a model\'s '
                     'reading, a visual check) (write-tasks section 5)')
    for e in thread_errors(t, len(outcome_probes(t))):
        rep.error(a, f'{label}: {e} (write-tasks section 1: only long threads of multiple edits)')
    report_task_bar(rep, a, label, task_size_errors(t))
    start, repo = (t.get('seed') or {}).get('commit'), OPTS.get('repo')

    def in_start(word):  # the start commit's files hold the word: the game already has it (task_strength)
        return bool(repo and start and (has_commit is None or has_commit(start))
                    and _git(repo, 'grep', '-q', '-F', '-e', word, start, '--').returncode == 0)
    report_strength(rep, a, label, task_strength.errors(t, in_start if repo else None))
    if judged:
        rep.note(a, f'{label}: required judge check(s) {judged}: only the judge of the brief\'s looks is required '
                    '(`looks_as_asked`); other judges should be "required": false quality checks')
    s = t.get('seed')
    if isinstance(s, dict):
        if s.get('game') != game:
            rep.error(a, f'{label}: seed.game {s.get("game")!r} is not this game ({game})')
        for k in ('commit', 'reference'):
            c = s.get(k)
            if c and has_commit is not None and not has_commit(c):
                rep.error(a, f'{label}: seed.{k} {str(c)[:12]} is not a commit of this game\'s history'
                             + (' (an ancestor of main\'s head)' if a.startswith('repo') else ''))


TASKS_REFS = ('tasks', 'origin/tasks')   # where a game's tasks live: its orphan tasks branch, never main


def _git(repo, *args):
    return subprocess.run(['git', '-C', repo, *args], capture_output=True)


def report_strength(rep, area, label, errs):
    """docs/task-strength.md (owner, 2026-12-03) holds a task that carries a lead: tag, and a game whose every task
    does: an error, unless --strength-bar warn makes it a warning. A task without a lead tag (every task written
    before 2026-12-03) is never held to it, so no task that exists can fail on it. Without --strength-bar, a game
    started before the rules (task_strength.held, from its workflow.jsonl) only warns, so a game in progress whose
    session pulled the new skill meets no new error."""
    bar = OPTS.get('strength_bar') or ('reject' if task_strength.held(OPTS.get('started')) else 'warn')
    report = rep.warn if bar == 'warn' else rep.error
    for e in errs:
        report(area, f'{label}: {e} (docs/task-strength.md)')


def workflow_rows(repo, ref):
    """The rows of tasks-workflow.jsonl on the tasks branch `ref` ([] when it has none)."""
    r = _git(repo, 'show', f'{ref}:tasks-workflow.jsonl')
    rows = []
    for line in r.stdout.decode('utf-8', 'replace').splitlines() if r.returncode == 0 else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def tasks_first_written(repo, ref, rows):
    """{task name: when it was first written}: its first task.write row in tasks-workflow.jsonl (`rows`), else the
    first commit that added Tasks/<name>.json on the tasks branch `ref` (task_strength.first_written)."""
    log = _git(repo, '-c', 'core.quotepath=off', 'log', '--diff-filter=A', '--format=@%cI', '--name-only', ref, '--',
               'Tasks')
    return task_strength.first_written(rows, log.stdout.decode('utf-8', 'replace') if log.returncode == 0 else '')


def check_repo_tasks(rep, repo, files=None):
    """The game's tasks on its orphan `tasks` branch (`tasks`, else `origin/tasks`): Tasks/<name>.json, one GameTask
    each, name = file stem, seeds on commits of main's history (ancestors of HEAD, the main branch in a game checkout)
    or of the task's own start branch `starts/<name>` (write-tasks section 2), each a project of ENGINE as committed.
    The branch shares no history with main, and main's HEAD tracks nothing under Tasks/. Read from git, not the
    working tree (`files` is unused)."""
    a = 'repo: Tasks'
    game = os.path.basename(os.path.normpath(repo))
    on_main = [p for p in _git(repo, '-c', 'core.quotepath=off', 'ls-tree', '-r', '--name-only', 'HEAD', '--', 'Tasks')
               .stdout.decode('utf-8', 'replace').splitlines() if p.strip()]
    if on_main:
        rep.error(a, f'main tracks {len(on_main)} path(s) under Tasks/ (e.g. {on_main[0]}): '
                     'tasks live on the tasks branch, never on main')
    ref = next((r for r in TASKS_REFS if _git(repo, 'rev-parse', '--verify', '-q', r + '^{commit}').returncode == 0), None)
    if not ref:
        rep.error(a, 'no tasks branch (neither tasks nor origin/tasks): a game ships at least one task, '
                     'on its orphan tasks branch')
        return
    if _git(repo, 'merge-base', ref, 'HEAD').returncode == 0:
        rep.error(a, f'{ref} shares history with main: tasks must be an orphan branch')
    names = [n for n in _git(repo, '-c', 'core.quotepath=off', 'ls-tree', '--name-only', ref + ':Tasks')
             .stdout.decode('utf-8', 'replace').splitlines() if n.strip()]
    paths = ['Tasks/' + n for n in names if n.endswith('.json')]
    if not paths:
        rep.error(a, f'no task files in Tasks/ on {ref} (a game ships at least one; about 10 recommended)')
        return
    OPTS['repo'] = repo  # check_task reads names in a task's start commit (task_strength.unstated_selects)
    known, current, levels, tags = {}, {'stem': ''}, {}, {}
    try:
        mobile = read_platform(repo) is not None   # a mobile game: its plays never choose the renderer
    except ValueError:
        mobile = False                              # said by rule `mobile` (check_mobile)

    def has_commit(c):   # an ancestor of main's head, or of the task's own start branch
        key = (c, current['stem'])
        if key not in known:
            tips = ['HEAD'] + [r for r in (f'refs/heads/starts/{current["stem"]}', f'refs/remotes/origin/starts/{current["stem"]}')
                               if _git(repo, 'rev-parse', '--verify', '-q', r).returncode == 0]
            known[key] = any(_git(repo, 'merge-base', '--is-ancestor', c, tip).returncode == 0 for tip in tips)
        return known[key]
    for f in paths:
        stem = f[len('Tasks/'):-len('.json')]
        label = f'{ref}:{f}'
        r = _git(repo, 'show', label)
        if r.returncode != 0:
            rep.error(a, f'{label}: cannot read ({r.stderr.decode("utf-8", "replace").strip()[:120]})')
            continue
        try:
            t = json.loads(r.stdout.decode('utf-8-sig'))
        except ValueError as e:
            rep.error(a, f'{label}: not JSON ({e})')
            continue
        if not isinstance(t, dict):
            rep.error(a, f'{label}: not a task object')
            continue
        if t.get('name') != stem:
            rep.error(a, f'{label}: name {t.get("name")!r} differs from the file name')
        current['stem'] = stem
        levels[stem] = t.get('difficulty') if isinstance(t.get('difficulty'), str) else None
        tags[stem] = t.get('tags') if isinstance(t.get('tags'), list) else []
        check_task(rep, a, label, t, game, has_commit)
        if mobile:
            for e in mobile_play_errors(t)[:5]:
                rep.error(a, f'{label}: {e}')
        seed = t.get('seed') if isinstance(t.get('seed'), dict) else {}
        for k in ('commit', 'reference'):
            if seed.get(k) and has_commit(seed[k]):
                engine = start_engine(repo, seed[k])
                if engine != ENGINE:
                    rep.error(a, f'{label}: seed.{k} {seed[k][:12]} is a UE {engine or "?"} project: a task starts from a '
                                 f'commit that builds on UE {ENGINE} as committed (never ported; write-tasks section 2)')
        if all(seed.get(k) and has_commit(seed[k]) for k in ('commit', 'reference')):
            on_main = all(_git(repo, 'merge-base', '--is-ancestor', seed[k], 'HEAD').returncode == 0
                          for k in ('commit', 'reference'))
            report_thread_span(rep, a, label, repo, seed, on_main)
            for where, name in reference_only_names(repo, t):
                where = 'play_map' if where is None else f'check {where}'
                rep.error(a, f'{label}: {where} names {name}, which only the reference has: another fair build '
                             'names it otherwise; select by what it does or where it is, press a control by the words '
                             'it shows, start from options the start has (write-tasks sections 4 and 5)')
    for e in task_bar_errors(levels, any(WHOLE_TAG in v for v in tags.values())):
        rep.error(a, f'{ref}: {e} (write-tasks section 1)')
    report_task_bar(rep, a, ref, large_task_errors(tags))
    leads = {n: task_strength.lead({'tags': v}) for n, v in tags.items()}
    report_strength(rep, a, ref, task_strength.mix_errors(leads, task_strength.game_genre(tags)))
    rows = workflow_rows(repo, ref)
    for n in task_strength.second_solution_missing(rows, sorted(n for n, k in leads.items() if k)):
        report_strength(rep, a, f'{ref}:Tasks/{n}.json', 'no task.write row in tasks-workflow.jsonl names a second, '
                       'different correct solution (params.second_solution)')
    for n, e in task_strength.lead_missing(leads, tasks_first_written(repo, ref, rows)):
        report_strength(rep, a, f'{ref}:Tasks/{n}.json', [e])
    rep.note(a, f'{len(paths)} task(s) on {ref} (at least {MIN_TASKS}, up to about 10, every one a long thread)')


# What a probe names: the class, tag, name, mesh and asset path keys of its selects (owner selects and `has` included),
# the component a measure's field names (rel_yaw:, world_yaw:, world_pitch:, world_roll:, forward:, bone:) and the
# asset/map paths of its measure; and what its play names (play_refs). A name that exists in the reference and not at
# the start can only be matched by a build that chose the reference's names; another fair build reads as absent
# (write-tasks section 5).
NAMED_KEYS = ('class', 'tag', 'name', 'mesh', 'slate')
PATH_KEYS = ('asset', 'map')
IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]{2,120}')
# a field that names a component: world_yaw:<Component>, forward:<Component>.x, bone:<Component>.<Bone>.z
FIELD_COMPONENT = re.compile(r'(?:rel_yaw|world_yaw|world_pitch|world_roll):([^.]+)$|forward:([^.]+)\.[xyz]$'
                             r'|bone:([^.]+)\..+\.[xyz]$')
# the inputs of a play that hold an actor select or a point on one: teleport_to (and its face), pin (and its at),
# damage to/from, set on, and a shot's when event
SELECT_INPUTS = ('teleport_to', 'face', 'pin', 'at', 'to', 'from', 'on', 'when')


def _walk_names(v, names, paths, key=None):
    """The literal names (NAMED_KEYS) and /Game paths (PATH_KEYS) anywhere in `v`, wildcards skipped (they match by
    pattern); a `where` or `prop:` member path counts its member names."""
    if isinstance(v, dict):
        for k, x in v.items():
            _walk_names(x, names, paths, k)
    elif isinstance(v, list):
        for x in v:
            _walk_names(x, names, paths, key)
    elif isinstance(v, str) and key in PATH_KEYS and v.startswith('/Game/'):
        path = v.split('?', 1)[0].split('.', 1)[0]   # a map's URL options and an object's .Name left out
        if not any(ch in path for ch in '*?'):
            paths.add(path)
    elif isinstance(v, str) and not any(ch in v for ch in '*?'):
        if key in NAMED_KEYS and IDENT.fullmatch(v):
            names.add(re.sub(r'_C$', '', v))   # a Blueprint's generated class names its asset
        elif key in ('prop', 'set'):
            names.update(x for x in re.split(r'[.\[\]0-9]+', v) if IDENT.fullmatch(x))


def map_flags(url):
    """The URL option names of a map with options (/Game/Maps/L?Scenario=2?Boss -> Scenario, Boss)."""
    return {o.split('=', 1)[0] for o in url.split('?')[1:] if IDENT.fullmatch(o.split('=', 1)[0])} \
        if isinstance(url, str) else set()


def play_refs(play):
    """What task play `play` names, as {names, paths, flags, said}: `names` the actor names of its selects (teleport_to,
    pin, damage, set, a shot's when; SELECT_INPUTS) and of a set or where member; `paths` the /Game maps it opens (its
    own `map`, a `map` travel); `flags` its URL option and command-line flag names (map options, `args`); `said` the
    controls a click, tap or drag names (a widget's name, class or on-screen words), which the instruction may state."""
    refs = {'names': set(), 'paths': set(), 'flags': set(), 'said': set()}
    if not isinstance(play, dict):
        return refs
    maps = [play.get('map')] + [i.get('map') for i in play.get('inputs') or [] if isinstance(i, dict)]
    for m in (x for x in maps if isinstance(x, str)):
        _walk_names({'map': m}, refs['names'], refs['paths'])
        refs['flags'] |= map_flags(m)
    for arg in play.get('args') or []:
        mm = PLAY_ARG.match(arg) if isinstance(arg, str) else None
        if mm:
            refs['flags'].update(x for x in [mm.group(1)] + re.findall(r'([A-Za-z][A-Za-z0-9]*)=', mm.group(2) or '')
                                 if IDENT.fullmatch(x))
    for i in play.get('inputs') or []:
        if not isinstance(i, dict):
            continue
        for key in SELECT_INPUTS:
            _walk_names(i.get(key), refs['names'], refs['paths'])
        _walk_names({'set': i.get('set')}, refs['names'], refs['paths'])   # the member a set input writes
        spots = [i.get('widget') if i.get('click') else None, i.get('point'), i.get('tap')] + list(i.get('drag') or [])
        for spot in spots:
            w = spot.get('widget') if isinstance(spot, dict) else spot
            if isinstance(w, str) and w.strip() and not any(ch in w for ch in '*?'):
                refs['said'].add(re.sub(r'_C$', '', w))
    return refs


def measure_names(measure):
    """The literal names and /Game paths a measure depends on: its selects' (_walk_names), the component its field
    names (FIELD_COMPONENT) and the members a `prop:` field reads."""
    names, paths = set(), set()
    _walk_names(measure, names, paths)
    field = measure.get('field') if isinstance(measure, dict) else None
    found = FIELD_COMPONENT.match(field) if isinstance(field, str) else None
    names.update(g for g in (found.groups() if found else ()) if g and IDENT.fullmatch(g))
    if isinstance(field, str) and field.startswith('prop:'):
        _walk_names({'prop': field[len('prop:'):]}, names, paths)
    return names, paths


def probe_names(c):
    """The literal names and /Game paths a probe check depends on (wildcards skipped: they match by pattern): its
    measure's (measure_names) and its play's (play_refs, the controls it presses aside)."""
    names, paths = measure_names(c.get('measure'))
    refs = play_refs(c.get('play'))
    return names | refs['names'], paths | refs['paths']


def _has_name(repo, commit, name, tree):
    """Whether `name` shows at `commit`: as a file name in its tree, or in a text file under Source/ or Config/."""
    if any(re.search(rf'(^|/){re.escape(name)}(\.|$)', p) for p in tree):
        return True
    return _git(repo, 'grep', '-q', '-I', '-w', '-F', name, commit, '--', 'Source', 'Config').returncode == 0


def stated(text, name):
    """Whether the instruction (and title) `text` states `name`: the words themselves, or a map path or its level's
    name, as whole words (any case)."""
    words = {name, name.rsplit('/', 1)[-1]} if name.startswith('/Game/') else {name}
    return any(re.search(rf'(?<![A-Za-z0-9_]){re.escape(w)}(?![A-Za-z0-9_])', text, re.I) for w in words)


def reference_only_names(repo, t):
    """[(where, name)] of what a required check or the task's play_map names that the reference has and the start
    doesn't (a class, tag, widget, component, mesh, member, map, map option, flag or asset the thread itself created):
    a required probe's measure and play, a required judge's own plays, and play_map. A map, or a control a click, tap
    or drag presses, passes when the instruction (or the title) states it, as a ticket names a new screen's words or
    where QA plays a new level; a select's name, a member, an option or a flag never does (write-tasks sections 4
    and 5). `where` is the check's name, or None for play_map. Engine names are in neither tree and pass."""
    seed = t.get('seed') if isinstance(t.get('seed'), dict) else {}
    start, ref = seed.get('commit'), seed.get('reference')
    if not (start and ref):
        return []
    trees = {k: _git(repo, '-c', 'core.quotepath=off', 'ls-tree', '-r', '--name-only', k).stdout.decode('utf-8', 'replace')
             .splitlines() for k in (start, ref)}
    text = ' '.join(x for x in (t.get('title'), t.get('instruction')) if isinstance(x, str))
    found, cache = [], {}

    def only_ref(n):
        if n not in cache:
            cache[n] = _has_name(repo, ref, n, trees[ref]) and not _has_name(repo, start, n, trees[start])
        return cache[n]

    def path_only_ref(p):
        rel = 'Content/' + p[len('/Game/'):] + '.'
        return any(x.startswith(rel) for x in trees[ref]) and not any(x.startswith(rel) for x in trees[start])

    def judge(where, names, paths, flags=(), said=()):
        found.extend((where, p) for p in sorted(paths) if path_only_ref(p) and not stated(text, p))
        # a whole-game task's instruction ends with the names its checks find things by (whole-game-task skill): a
        # name it states is fair there, since every build is told to use it
        told = (lambda n: stated(text, n)) if is_whole(t) else (lambda n: False)
        found.extend((where, n) for n in sorted(names) if only_ref(n) and not told(n))
        found.extend((where, n) for n in sorted(flags) if only_ref(n) and not told(n))
        found.extend((where, n) for n in sorted(said) if only_ref(n) and not stated(text, n))

    pm = t.get('play_map')
    if isinstance(pm, str):
        names, paths = set(), set()
        _walk_names({'map': pm}, names, paths)
        judge(None, names, paths, map_flags(pm))
    for m in t.get('milestones') or []:
        for c in (m.get('checks') or []) if isinstance(m, dict) else []:
            if not (isinstance(c, dict) and c.get('required', True)):
                continue
            where = c.get('name')
            if c.get('kind') == 'probe':
                names, paths = measure_names(c.get('measure'))
                plays = [c.get('play')]
            elif c.get('kind') == 'judge':
                names, paths, plays = set(), set(), list(c.get('plays') or [])
            else:
                continue
            flags, said = set(), set()
            for play in plays:
                refs = play_refs(play)
                names |= refs['names']
                paths |= refs['paths']
                flags |= refs['flags']
                said |= refs['said']
            judge(where, names, paths, flags, said)
    return found


ENGINE = '5.7'   # the checker's engine: it builds a start exactly as committed


def start_engine(repo, commit):
    """The EngineAssociation of the .uproject at the root of `commit` ('' when there is none)."""
    names = _git(repo, 'ls-tree', '--name-only', commit).stdout.decode('utf-8', 'replace').split()
    up = next((n for n in names if n.endswith('.uproject')), None)
    if not up:
        return ''
    try:
        return str(json.loads(_git(repo, 'show', f'{commit}:{up}').stdout.decode('utf-8-sig')).get('EngineAssociation', ''))
    except ValueError:
        return ''


def check_tasks(rep, area, v, m):
    """Layout v1.3 Tasks/ in a Dataset.zip: README.md and Tasks/<name>/task.json + grader.json per task; the agent's part
    holds none of the grader's half; merged, each is a valid task on this game and on commits of History/."""
    a = f'{area}: Tasks'
    if not v.has('Tasks/README.md'):
        rep.error(a, 'no Tasks/README.md')
    folders = sorted({r.split('/')[1] for r in v.names if r.startswith('Tasks/') and r.count('/') >= 2})
    stray = sorted(r for r in v.names if r.startswith('Tasks/') and r != 'Tasks/README.md'
                   and not re.fullmatch(r'Tasks/[^/]+/(task|grader)\.json', r))
    for r in stray[:5]:
        rep.error(a, f'{r}: not part of the layout (Tasks/<name>/task.json, Tasks/<name>/grader.json, Tasks/README.md)')
    if not folders:
        rep.error(a, 'no tasks (a game ships at least one)')
    commits = getattr(v, 'commits', None)
    names, levels, whole_tasks, tags = [], {}, {}, {}
    for name in folders:
        tp, gp = f'Tasks/{name}/task.json', f'Tasks/{name}/grader.json'
        if not (v.has(tp) and v.has(gp)):
            rep.error(a, f'Tasks/{name}/: needs task.json and grader.json')
            continue
        try:
            task, grader = v.json(tp), v.json(gp)
        except ValueError as e:
            rep.error(a, f'Tasks/{name}/: not JSON ({e})')
            continue
        if not isinstance(task, dict) or not isinstance(grader, dict):
            rep.error(a, f'Tasks/{name}/: task.json and grader.json must be objects')
            continue
        leaked = [k for k in GRADER_KEYS if k in task] + (['seed.reference'] if isinstance(task.get('seed'), dict) and 'reference' in task['seed'] else [])
        if leaked:
            rep.error(a, f'{tp}: holds the grader\'s half ({", ".join(leaked)}): it belongs in grader.json')
        extra = [k for k in grader if k not in ('name', 'seed') + GRADER_KEYS] + \
                ([k for k in grader['seed'] if k != 'reference'] if isinstance(grader.get('seed'), dict) else [])
        if extra:
            rep.error(a, f'{gp}: only name, milestones and seed.reference belong here, not {extra}')
        if task.get('name') != name or grader.get('name') != name:
            rep.error(a, f'Tasks/{name}/: name fields must equal the folder name')
        whole = dict(task)
        for k in GRADER_KEYS:
            if k in grader:
                whole[k] = grader[k]
        if isinstance(grader.get('seed'), dict) and isinstance(whole.get('seed'), dict):
            whole['seed'] = dict(whole['seed'], **grader['seed'])
        check_task(rep, a, f'Tasks/{name}', whole, m['game'], (lambda c: c in commits) if commits is not None else None)
        names.append(name)
        whole_tasks[name] = whole
        levels[name] = whole.get('difficulty') if isinstance(whole.get('difficulty'), str) else None
        tags[name] = whole.get('tags') if isinstance(whole.get('tags'), list) else []
    for e in task_bar_errors(levels, any(WHOLE_TAG in v for v in tags.values())):
        rep.error(a, f'Tasks/: {e}')
    report_task_bar(rep, a, 'Tasks/', large_task_errors(tags))
    report_strength(rep, a, 'Tasks/', task_strength.mix_errors({n: task_strength.lead({'tags': v})
                                                                     for n, v in tags.items()},
                                                                     task_strength.game_genre(tags)))
    if commits is None and folders:
        rep.note(a, 'seed commits not checked against History/ (bundle not unpacked: --quick)')
    mt = m.get('tasks')
    if not isinstance(mt, dict):
        rep.error(a, 'layout v1.3 needs manifest tasks {"count": n, "names": [...]}')
    elif sorted(mt.get('names') or []) != names or mt.get('count') != len(names):
        rep.error(a, 'manifest tasks (count, names) differ from Tasks/')
    rep.note(a, f'{len(names)} task(s) (at least {MIN_TASKS}; about 10 recommended)')
    check_writer_checks(rep, area, v, whole_tasks, m)


def check_writer_checks(rep, area, v, tasks, manifest):
    """Writer claims warn during rollout; the project can make the same findings reject."""
    report = rep.error if OPTS.get('checks_mode') == 'reject' else rep.warn
    label = f'{area}: Checks'
    metadata = manifest.get('tasks') if isinstance(manifest.get('tasks'), dict) else {}
    at = metadata.get('last_commit_at')
    at = at if isinstance(at, dict) else {}
    scores_path = 'Checks/writer-scores.json'
    scores = None
    if not v.has(scores_path):
        report(label, f'{scores_path}: missing')
    else:
        try:
            scores = v.json(scores_path)
        except (OSError, ValueError) as exc:
            report(label, f'{scores_path}: not JSON ({type(exc).__name__})')
        else:
            for problem in score_errors(tasks, scores):
                report(label, f'{scores_path}: {problem}')
    allowed = {scores_path}
    for name, task in tasks.items():
        path = f'Checks/{name}.json'
        allowed.add(path)
        if not v.has(path):
            report(label, f'{path}: missing')
            continue
        try:
            result = v.json(path)
        except (OSError, ValueError) as exc:
            report(label, f'{path}: not JSON ({type(exc).__name__})')
            continue
        for problem in check_errors(task, result, at.get(name)):
            report(label, f'{path}: {problem}')
        for check in task_checks(task):
            kind = check.get('kind')
            measure = check.get('measure') if isinstance(check.get('measure'), dict) else {}
            folder = 'judge-shots' if kind == 'judge' else 'seen-shots' if \
                kind == 'probe' and measure.get('probe') == 'seen' else None
            if folder and isinstance(check.get('name'), str):
                allowed.add(f'Checks/{name}/{folder}/{check["name"]}/blind/answers.json')
    for path in sorted(n for n in v.names if n.startswith('Checks/')):
        if path not in allowed:
            report(label, f'{path}: not part of Checks/ (results, scores and blind answers only)')
        elif path.endswith('/blind/answers.json'):
            try:
                answer = v.json(path)
            except (OSError, ValueError) as exc:
                report(label, f'{path}: not JSON ({type(exc).__name__})')
                continue
            if not isinstance(answer, dict) or not answer or not set(answer) <= {'A', 'B'}:
                report(label, f'{path}: answers must be an object with blind A/B sides')


def run_layout_validator(rep, path, repo_dataset):
    ps = shutil.which('powershell') or shutil.which('pwsh')
    if not ps:
        rep.note('layout', 'PowerShell not found: tools/validate-dataset.ps1 not run')
        return
    args = [ps, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', os.path.join(HERE, 'validate-dataset.ps1'), path]
    if repo_dataset:
        args.append('-RepoDataset')
    r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, GF_SKIP_CONTENT='1'))
    out = r.stdout.strip().splitlines()
    vl = [l for l in out if re.match(r'^(VALID|PENDING|INVALID) ', l)]
    verdict = vl[0].strip() if vl else f'no verdict (exit {r.returncode}): {r.stderr.strip()[:200]}'
    area = f'layout ({os.path.basename(path)})'
    for line in out:
        s = line.strip()
        if s.startswith('x '):
            rep.error(area, s[2:])
        elif s.startswith('! '):
            rep.note(area, s[2:])   # validate-dataset.ps1: "!" = note
    if r.returncode == 1:
        m = re.search(r'pending: ([^)]+)\)', verdict)
        rep.warn(area, f'PENDING: {m.group(1).strip() if m else "parts"} not there yet')
    rep.note(area, f'validate-dataset.ps1: {verdict}')


# ---- repo ---------------------------------------------------------------------------------------------------------------
def check_repo(rep, repo):
    R = SPEC['repo']
    files = git_ls(repo)
    if not files:
        rep.error('repo', 'not a git repo, or nothing tracked')
        return
    tracked = set(files)
    for req in R['required_files']:
        hits = [f for f in files if re.match(req['pattern'], f)]
        if not hits:
            rep.error('repo', f'missing {req["pattern"]} ({req["what"]})')
        elif req.get('count') and len(hits) != req['count']:
            rep.error('repo', f'{len(hits)} files match {req["pattern"]}, expected {req["count"]}')
    # engine
    for up in [f for f in files if re.match(r'^[^/]+\.uproject$', f)][:1]:
        try:
            assoc = str(json.load(open(os.path.join(repo, up), encoding='utf-8-sig')).get('EngineAssociation'))
            if assoc not in R['engine_associations']:
                rep.error('repo', f'{up}: EngineAssociation {assoc!r} not one of {R["engine_associations"]}')
            else:
                rep.note('repo', f'{up}: engine {assoc}')
        except ValueError as e:
            rep.error('repo', f'{up} is not JSON: {e}')
    # .gitignore
    gi = os.path.join(repo, '.gitignore')
    text = open(gi, encoding='utf-8', errors='replace').read() if os.path.isfile(gi) else ''
    for line in R['gitignore_must_contain']:
        if line not in text.split():
            rep.error('repo: .gitignore', f'missing {line}')
    probe = subprocess.run(['git', '-C', repo, 'check-ignore', '-q', '--no-index', 'Content/_probe_/probe.uasset'])
    if probe.returncode == 0:
        rep.error('repo: .gitignore', 'Content/ is git-ignored: store content and every asset must be committed')
    # Git LFS for binaries
    lfs = set(subprocess.run(['git', '-C', repo, '-c', 'core.quotepath=off', 'lfs', 'ls-files', '--name-only'],
                             capture_output=True, text=True, encoding='utf-8', errors='replace').stdout.splitlines())
    ext_rx = re.compile(r'(?i)\.(' + '|'.join(R['lfs_required_extensions']) + r')$')
    plain = [f for f in files if ext_rx.search(f) and f not in lfs]
    for f in plain[:10]:
        rep.error('repo: LFS', f'binary tracked in plain git: {f}')
    if len(plain) > 10:
        rep.error('repo: LFS', f'... {len(plain) - 10} more binaries in plain git')
    # README images
    if 'README.md' in tracked:
        md = re.sub(r'(?s)<!--.*?-->', '', open(os.path.join(repo, 'README.md'), encoding='utf-8', errors='replace').read())
        links = re.findall(r'!\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)', md) + re.findall(r'(?i)<img\b[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']', md)
        local = []
        for l in links:
            if re.match(r'(?i)^(https?:|data:)', l):
                continue
            p = re.sub(r'^\./|^/', '', l.split('#')[0].split('?')[0]).replace('%20', ' ')
            if p not in local:
                local.append(p)
        for p in local:
            if p not in tracked:
                rep.error('repo: README', f'links {p}, which is not committed')
        imgs = R['readme']['gameplay_images']
        if len(local) < imgs['min']:
            rep.error('repo: README', 'shows no gameplay image')
        elif not imgs['recommended_min'] <= len(local) <= imgs['recommended_max']:
            rep.warn('repo: README', f'{len(local)} images; the rule is a hero + gallery of {imgs["recommended_min"]}-{imgs["recommended_max"]} gameplay stills')
        else:
            rep.note('repo: README', f'{len(local)} images, all committed' if all(p in tracked for p in local) else f'{len(local)} images')
    # banned names in tracked text files (LFS and binaries are scanned by package-game.ps1 -Rescan)
    bn = R['banned_names']
    rxs = [re.compile(p) for p in bn['patterns']]
    labels = list(bn['patterns'])
    exempt = [None] * len(rxs)
    # the account name of this machine (machine paths with it included), read at run time, never written in the repo;
    # not enforced in scripts (account_name.exempt_paths: Scripts/ and script files anywhere), which stay unchanged
    # once they ran and are scrubbed at packaging (user decision b)
    acct = os.environ.get('USERNAME') or os.path.basename(os.path.expanduser('~'))
    if acct and len(acct) >= 4 and acct.lower() not in GENERIC_NAMES:   # a generic one ("admin") is the game's own word
        rxs.append(re.compile(r'(?i)(?<![A-Za-z0-9_])' + re.escape(acct) + r'(?![A-Za-z0-9_])'))
        labels.append('the account name')
        exempt.append(re.compile(bn.get('account_name', {}).get('exempt_paths', r'^Scripts/')))
    skip = [re.compile(p) for p in bn['skip_paths']]
    hits = {}
    for f in files:
        if f in lfs or ext_rx.search(f) or any(s.search(f) for s in skip):
            continue
        full = os.path.join(repo, f)
        try:
            if os.path.getsize(full) > 20 * 1024 * 1024:
                continue
            data = open(full, 'rb').read()
        except OSError:
            continue
        if b'\0' in data[:8192]:
            continue
        text = data.decode('utf-8', 'replace')
        for rx, label, ex in zip(rxs, labels, exempt):
            if ex is not None and ex.search(f):
                continue
            n = len(rx.findall(text))
            if n:
                hits.setdefault(f, []).append(f'{label} x{n}')
    for f, h in list(hits.items())[:15]:
        rep.error('repo: banned names', f'{f}: {", ".join(h)}')
    if len(hits) > 15:
        rep.error('repo: banned names', f'... {len(hits) - 15} more files')
    # assets.manifest.json: unified format, every listed file committed under Content/ or RawAssets/
    if 'assets.manifest.json' in tracked:
        try:
            data = json.load(open(os.path.join(repo, 'assets.manifest.json'), encoding='utf-8-sig'))
        except ValueError as e:
            rep.error('repo: assets.manifest.json', f'not JSON: {e}')
            data = None
        if data is not None:
            check_assets_manifest(rep, 'repo: assets.manifest.json', data,
                                  lambda p: any(t.startswith(p) for t in files) if p.endswith('/') else (p in tracked or any(t.startswith(p + '/') for t in files)))
    # workflow.jsonl: same row schema as the dataset copy (the packager rewrites nothing else)
    if 'workflow.jsonl' in tracked:
        with open(os.path.join(repo, 'workflow.jsonl'), encoding='utf-8-sig', errors='replace') as f:
            check_workflow(rep, 'repo: workflow.jsonl', f)
        with open(os.path.join(repo, 'workflow.jsonl'), encoding='utf-8-sig', errors='replace') as f:
            OPTS['started'] = task_strength.started(f)
    check_repo_tasks(rep, repo, files)
    check_rules(rep, repo, files)


def check_rules(rep, repo, files):
    """The game contract and the sound rule (the owner's decisions of 2026-11-11): every game not yet submitted, a
    game in progress too, meets them before it is packaged; games already approved in the grader are not re-validated."""
    check_contract(rep, repo, files)
    check_sound(rep, repo, files)
    check_mobile(rep, repo, files)


# ---- the contract on a game with combat (grader docs/planning/2026-11-11_game-contact-checks/spec.md section 11.1):
# ---- damage through the engine's damage interface, key gameplay state in reflected UPROPERTY members -----------------
HEALTH_WORDS = {'health', 'hp', 'hitpoints', 'hull', 'poise', 'armor', 'armour'}
STATE_WORDS = {'shield', 'stamina', 'mana', 'lives', 'dead', 'alive', 'dying', 'stun', 'stunned', 'stagger', 'staggered',
               'invulnerable', 'invincible', 'guard', 'guarding', 'blocking', 'parry', 'parrying', 'alert', 'aggro',
               'awake', 'asleep', 'dormant', 'roused'}
WHOLE_WORDS = {'phase', 'state'}  # only on whole-number or enum members
# a member about how state is shown or heard, not the state itself (a HUD's last shown health, a hit sound's throttle)
SHOWN_WORDS = {'sound', 'sfx', 'audio', 'fx', 'vfx', 'shown', 'display', 'shake'}
# a UI class keeps copies of state to draw it; the state itself lives on the actor
UI_CLASS = re.compile(r'\b(?:UUserWidget|UWidget|AHUD|SCompoundWidget|SLeafWidget|SWidget)\b|\b\w*(?:Hud|HUD|Widget)\w*\s*(?::|$)')
NUMBER_TYPES = re.compile(r'^(?:float|double|bool|int|unsigned|uint8|uint16|uint32|uint64|int8|int16|int32|int64|'
                          r'unsigned int|E[A-Z]\w*|TEnumAsByte<\s*E\w*\s*>|uint8\s*:\s*1)$')
WHOLE_TYPES = re.compile(r'^(?:int|unsigned|uint8|uint16|uint32|uint64|int8|int16|int32|int64|E[A-Z]\w*|'
                         r'TEnumAsByte<\s*E\w*\s*>)$')
HIT_FUNCTION = re.compile(r'\b(?:Take|Receive|Apply|Deal)(?:Hit|Hurt|Damage)\w*\s*\(')
ENGINE_DAMAGE = {'TakeDamage', 'ApplyDamage', 'ApplyPointDamage', 'ApplyRadialDamage', 'ApplyRadialDamageWithFalloff',
                 'ReceiveAnyDamage', 'ReceivePointDamage', 'ReceiveRadialDamage'}
RECEIVES = re.compile(r'\bTakeDamage\s*\([^;{]*\)\s*(?:const\s*)?override|::TakeDamage\s*\(|'
                      r'\bOnTake(?:Any|Point|Radial)Damage\s*\.\s*Add')
DEALS = re.compile(r'\bUGameplayStatics\s*::\s*Apply(?:Point|Radial)?Damage(?:WithFalloff)?\s*\(|'
                   r'(?:->|\.)\s*TakeDamage\s*\(')


def _words(name):
    name = re.sub(r'^b(?=[A-Z])', '', name)
    return [w.lower() for w in re.findall(r'[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|\d+', name)]


def _key_member(type_, name):
    """Why a data member is key state (spec 11.1 K), or None."""
    t = re.sub(r'\s+', ' ', type_).strip()
    words, low = _words(name), name.lower()
    if not NUMBER_TYPES.match(t) or SHOWN_WORDS & set(words):
        return None
    if HEALTH_WORDS & set(words) or 'hitpoint' in low:
        return 'health'
    if STATE_WORDS & set(words) or 'cooldown' in low:
        return 'combat state'
    if WHOLE_WORDS & set(words) and WHOLE_TYPES.match(t):
        return 'phase or state'
    return None


def _strip_cpp(text):
    """C++ text without comments, string and char literals (their length kept as spaces, so line numbers hold)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            j = text.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i)); i = j
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r'[^\n]', ' ', text[i:j])); i = j
        elif c in '"\'':
            j = i + 1
            while j < n and text[j] != c and text[j] != '\n':
                j += 2 if text[j] == '\\' else 1
            j = min(j + 1, n)
            out.append(c + ' ' * max(0, j - i - 2) + (c if j - i >= 2 else '')); i = j
        else:
            out.append(c); i += 1
    return ''.join(out)


MEMBER = re.compile(r'^(?P<prefix>(?:\s*UPROPERTY\s*\((?:[^()]|\([^()]*\))*\))?)\s*(?P<quals>(?:(?:mutable|volatile)\s+)*)'
                    r'(?P<type>[A-Za-z_][\w:]*(?:\s*<[^;{}()]*>)?)\s+(?P<name>[A-Za-z_]\w*)\s*'
                    r'(?::\s*1\s*)?(?:\[[^\]]*\]\s*)?(?:=[^;]*|\{[^;]*\})?$', re.S)


def key_state_members(text):
    """[(line, name, why, reflected, in_reflected_type)] of the key state data members of the class and struct bodies
    in C++ `text` (spec 11.1 K): members only, never locals or functions, static/const/constexpr left out."""
    src = _strip_cpp(text)
    found, stack, stmt, stmt_line = [], [], [], None
    depth, i, n = 0, 0, len(src)
    pending = None  # (kind, reflected) of a class/struct head waiting for its `{`
    line = 1
    while i < n:
        c = src[i]
        if c == '\n':
            line += 1
        if c == '{':
            head = ''.join(stmt)
            m = re.search(r'\b(class|struct)\s+(?:[A-Z_]+_API\s+)?(\w+)\s*(?:final\s*)?(?::[^{]*)?$', head.strip())
            if m and not re.search(r'\benum\b', head):
                reflected = bool(re.search(r'\b(UCLASS|USTRUCT)\s*\(', head))
                ui = bool(UI_CLASS.search(head[head.rfind(m.group(1)):]))
                stack.append((depth + 1, reflected, ui))
            depth += 1
            stmt, stmt_line = [], None
        elif c == '}':
            depth -= 1
            if stack and stack[-1][0] == depth + 1:
                stack.pop()
            stmt, stmt_line = [], None
        elif c == ';':
            if stack and stack[-1][0] == depth:
                body = ''.join(stmt)
                body = re.sub(r'^.*?\b(?:public|private|protected)\s*:', '', body, flags=re.S)
                body = re.sub(r'\b(?:GENERATED_BODY|GENERATED_UCLASS_BODY|GENERATED_USTRUCT_BODY)\s*\(\s*\)', '', body)
                body = re.sub(r'\bU(?:CLASS|STRUCT)\s*\((?:[^()]|\([^()]*\))*\)', '', body)
                body = body.strip()
                if body and not stack[-1][2] and not re.search(r'\b(?:static|constexpr|const|typedef|using|friend|virtual|operator|'
                                          r'DECLARE_\w+)\b', body):
                    m = MEMBER.match(body)
                    if m and '(' not in m.group('type'):
                        why = _key_member(m.group('type'), m.group('name'))
                        if why:
                            found.append((stmt_line or line, m.group('name'), why, bool(m.group('prefix').strip()),
                                          stack[-1][1]))
            stmt, stmt_line = [], None
        else:
            if c == ':' and stack and stack[-1][0] == depth and re.search(r'\b(?:public|private|protected)\s*$', ''.join(stmt)):
                stmt, stmt_line = [], None
                i += 1
                continue
            if not stmt and c.isspace():
                pass
            else:
                if stmt_line is None and not c.isspace():
                    stmt_line = line
                stmt.append(c)
        i += 1
    return found


# every finding of the contract and the sound rule ends with this: a game in progress is brought up to them first
REQUIRED = ' (required before this game can be packaged: game-session skill, "Combat through the engine" and "Sound")'


# a sound made at run time (the owner's decision of 2026-11-11): every game sound is an imported asset
RUNTIME_SOUND = re.compile(r'\b(?:USoundWaveProcedural|QueueAudio|USynthComponent|ISoundGenerator|OnGenerateAudio|'
                           r'USynthSound|UModularSynthComponent|UGranularSynth|USynthSamplePlayer|'
                           r'USynthComponentToneGenerator|USynthComponentMoto)\b')


def check_sound(rep, repo, files):
    """Every sound the game plays is an imported asset: no code in Source/ makes one at run time (procedural sound
    waves, synth components, sound generators), each named with its file and line."""
    found = []
    for f in (f for f in files if f.startswith('Source/') and f.endswith(('.h', '.cpp')) and '/AutoPlay/' not in f):
        try:
            text = _strip_cpp(open(os.path.join(repo, f), encoding='utf-8-sig', errors='replace').read())
        except OSError:
            continue
        for m in RUNTIME_SOUND.finditer(text):
            found.append((f, text.count('\n', 0, m.start()) + 1, m.group(0)))
    for f, ln, what in found[:20]:
        rep.error('sound', f'{f}:{ln}: {what} makes a sound at run time: import every sound as an asset (a clip, or a '
                  'WAV a committed script made and imported), so it has a name' + REQUIRED)
    if len(found) > 20:
        rep.error('sound', f'... {len(found) - 20} more places that make a sound at run time' + REQUIRED)


def check_contract(rep, repo, files):
    """Spec 11.1 D and K on the game's Source/: a game with combat receives damage in TakeDamage (or an OnTake*Damage
    handler) and deals it through the engine's damage calls; every key state member is a UPROPERTY of a UCLASS or
    USTRUCT. For new games (the owner's decision of 2026-11-11); its findings are errors. Not checked statically, the
    skill states it: TakeDamage returns the damage actually applied (0 when the hit did nothing), which a staged hit's
    damage_taken reads."""
    # the factory's own AutoPlay recorder, copied into every game, is harness code, not the game's
    sources = [f for f in files if f.startswith('Source/') and f.endswith(('.h', '.cpp')) and '/AutoPlay/' not in f]
    keys, hit_functions, receives, deals = [], [], [], []
    for f in sources:
        try:
            text = open(os.path.join(repo, f), encoding='utf-8-sig', errors='replace').read()
        except OSError:
            continue
        for ln, name, why, reflected, in_reflected in key_state_members(text):
            keys.append((f, ln, name, why, reflected, in_reflected))
        plain = _strip_cpp(text)
        for m in HIT_FUNCTION.finditer(plain):
            word = re.match(r'\w+', m.group(0)).group(0)
            if word not in ENGINE_DAMAGE:
                hit_functions.append((f, plain.count('\n', 0, m.start()) + 1, word))
        if RECEIVES.search(plain):
            receives.append(f)
        if DEALS.search(plain):
            deals.append(f)
    combat = any(why == 'health' for *_, why, _r, _i in keys) or bool(hit_functions)
    if not combat:
        rep.note('contract', 'no combat (no health member, no hit function): the damage rule does not apply')
    else:
        if not receives:
            rep.error('contract', 'combat without the engine\'s damage interface: nothing overrides AActor::TakeDamage or '
                      'binds OnTakeAnyDamage/OnTakePointDamage/OnTakeRadialDamage' + (
                          f' (the game\'s own hit function {hit_functions[0][2]} at {hit_functions[0][0]}:{hit_functions[0][1]} '
                          'must be a step called from TakeDamage)' if hit_functions else '') + REQUIRED)
        if not deals:
            rep.error('contract', 'combat without the engine\'s damage calls: nothing calls UGameplayStatics::ApplyDamage, '
                      'ApplyPointDamage, ApplyRadialDamage(WithFalloff) or an actor\'s TakeDamage' + REQUIRED)
    bad = [k for k in keys if not (k[4] and k[5])]
    for f, ln, name, why, reflected, in_reflected in bad[:20]:
        rep.error('contract', f'{f}:{ln}: {name} ({why}) is not a UPROPERTY' + (
            '' if in_reflected else ' of a UCLASS or USTRUCT (its class or struct is not reflected)')
                  + ': make it a UPROPERTY on an actor or component' + REQUIRED)
    if len(bad) > 20:
        rep.error('contract', f'... {len(bad) - 20} more key state members not reflected' + REQUIRED)
    if not bad:
        rep.note('contract', f'{len(keys)} key state member(s), all UPROPERTY')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('repo', nargs='?', help='a game repo (games/<slug>)')
    ap.add_argument('--dataset', help='validate only this dataset (Dataset.zip or a Dataset folder)')
    ap.add_argument('--no-layout', action='store_true', help='skip tools/validate-dataset.ps1')
    ap.add_argument('--creation-only', action='store_true',
                    help="with --dataset: only the creation sessions and the third-party content (what package-dataset.ps1 asks)")
    ap.add_argument('--content-only', action='store_true', help=argparse.SUPPRESS)  # used by validate-dataset.ps1
    ap.add_argument('--no-zip', action='store_true', help="skip the repo's Dataset.zip")
    ap.add_argument('--json', help='write the findings as JSON')
    ap.add_argument('--quiet', action='store_true', help='print only errors and warnings')
    ap.add_argument('--checks-mode', choices=('warn', 'reject'), default='warn',
                    help='writer Checks/ findings warn until the grader project switches to reject mode')
    ap.add_argument('--task-bar', choices=('reject', 'warn'), default='reject',
                    help='the task bar of 2026-11-26 (30 checks, 10 regression checks, a large feature task) rejects '
                         'a game made from now on; warn for a game made before it')
    ap.add_argument('--strength-bar', choices=('reject', 'warn'), default=None,
                    help='docs/task-strength.md (2026-12-03) rejects a task that carries a lead: tag and breaks it; '
                         'warn makes those findings warnings; by default a game started before task_strength.SINCE (its '
                         'workflow.jsonl) only warns; tasks without a lead tag are never held to it')
    ap.add_argument('--no-hash', action='store_true', help='skip hashing History/ LFS objects')
    ap.add_argument('--quick', action='store_true', help='skip unpacking the History/ bundle')
    ap.add_argument('--rules-only', action='store_true',
                    help="only the game contract and the sound rule on the repo's Source/ (what the packager checks first)")
    ap.add_argument('--platform', action='store_true',
                    help="only print the platform of the game in the folder (its Platform.json), one JSON line: what the "
                         'PowerShell tools read')
    a = ap.parse_args()
    if a.platform:
        if not a.repo:
            ap.error('--platform takes a game folder')
        try:
            print(json.dumps(platform_of(os.path.abspath(a.repo))))
        except ValueError as e:
            print(str(e), file=sys.stderr)
            sys.exit(2)
        sys.exit(0)
    if a.rules_only:
        if not a.repo:
            ap.error('--rules-only takes a game repo')
        rep = Report()
        check_rules(rep, os.path.abspath(a.repo), git_ls(os.path.abspath(a.repo)))
        print(f'{"INVALID" if rep.count("error") else "VALID"}  {rep.count("error")} error(s)  [{a.repo}: contract, sound]')
        for sev, area, msg in rep.items:
            print(f'  {"x" if sev == "error" else "-"} {area}: {msg}')
        sys.exit(2 if rep.count('error') else 0)
    OPTS['hash'] = not a.no_hash
    OPTS['quick'] = a.quick
    OPTS['checks_mode'] = a.checks_mode
    OPTS['task_bar'] = a.task_bar
    OPTS['strength_bar'] = a.strength_bar
    if not a.repo and not a.dataset:
        ap.error('give a game repo or --dataset')
    rep = Report()
    targets = []
    if a.dataset:
        targets.append((os.path.abspath(a.dataset), os.path.basename(os.path.normpath(a.dataset)) == 'Dataset'))
    else:
        repo = os.path.abspath(a.repo)
        check_repo(rep, repo)
        ds = os.path.join(repo, 'Dataset')
        if os.path.isfile(os.path.join(ds, 'manifest.json')):
            targets.append((ds, True))
        else:
            rep.warn('dataset', 'Dataset/ has no manifest.json: not packaged yet (tools/package-dataset.ps1)')
        for z in ('Dataset.zip', 'Dataset.pending.zip'):
            if not a.no_zip and os.path.isfile(os.path.join(repo, z)):
                targets.append((os.path.join(repo, z), False))
    for path, repo_ds in targets:
        name = os.path.basename(path) if not repo_ds else 'Dataset/'
        if a.creation_only:
            v = DatasetView(path)
            check_sessions(rep, f'dataset {name}', v, v.json('manifest.json') if v.has('manifest.json') else {})
            if v.has('UEProject/assets.manifest.json'):
                check_third_party(rep, f'dataset {name}', v, v.json('UEProject/assets.manifest.json'))
            continue
        check_dataset(rep, path, f'dataset {name}')
        if not a.no_layout and not a.content_only:
            run_layout_validator(rep, path, repo_ds)
    verdict = 'INVALID' if rep.count('error') else 'VALID'
    print(f'{verdict}  {rep.count("error")} error(s), {rep.count("warning")} warning(s)  [{a.dataset or a.repo}]')
    for sev, area, msg in rep.items:
        if a.quiet and sev == 'note':
            continue
        mark = {'error': 'x', 'warning': '!', 'note': '-'}[sev]
        print(f'  {mark} {area}: {msg}')
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump({'verdict': verdict, 'target': a.dataset or a.repo, 'findings': [dict(severity=s, area=ar, message=m) for s, ar, m in rep.items]}, f, indent=1)
    sys.exit(2 if rep.count('error') else 0)


if __name__ == '__main__':
    main()
