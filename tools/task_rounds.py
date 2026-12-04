"""Hidden seeded rounds: a task play may declare `rounds`, a count and named ranges (`vary`), and its inputs may name a
range's value as "$name". The play is then played once per round, from a fresh launch, its "$name" values drawn from
the round's seed, and the game's global random (FMath::Rand, FMath::FRand, FMath::RandRange, FMath::SRand) seeded with that seed (the
probe's {"t": 0, "seed": n} input row, sent first). A probe on such a play passes when enough of its rounds pass. The instruction states the behaviour and its
scope ("anywhere on the deck"); which rounds are tried stays hidden, as a hidden line hides its exact number.

Where the rounds come from:
- this checker (task-check.py, task-try.py) plays the writer's rounds, seeds 0 to 7 (WRITER_SEEDS; task-check.py
  --seeds plays another pool instead, such as 8-39, to see the reference pass rounds it wasn't tuned on), and holds the
  reference to passing at least SHARE of them (every one of 8) and the start to failing at least SHARE of them (every
  one of 8);
- the independent verification pass draws 20 seeds of its own the writer never sees, and holds the reference and the start to the same
  shares there; a solution's grade draws `count` seeds of its own, never the writer's, different for every run, and a
  probe passes there when GRADE_SHARE of its rounds pass (80 %). This checker grades a solution (a task try's run,
  task-check.py --as-solution) by that same rule, and holds a task's reference to SHARE.
So a game that handles only the writer's rounds (their spots hard-coded) passes here and fails in the grader.

A round whose play missed an input (its staged object never appeared) or wrote no probe file is drawn again with a
derived seed, at most REDRAWS times; still missed, its checks read it as it played. A round's values are drawn the same
way here and in the grader (SHA-256 of the seed and the range's name), so seed 3 is the same round everywhere.

Standard library only: validate-game.py reads the rules (task_errors) and the checker the draws (values, resolve)."""

import hashlib
import json
import math
import re
import statistics

REF = re.compile(r"^\$([a-z][a-z0-9_]{0,31})$")  # an input's value named by a range: "$spawn_x"
NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")  # a range's name
MIN_ROUNDS, MAX_ROUNDS = 2, 20  # a play's `count`: the rounds a grade plays
MAX_VARY = 8  # named ranges in one play
MAX_CHOICES = 20
WRITER_SEEDS = tuple(range(8))
SEEDS = WRITER_SEEDS  # the seeds this run plays: the writer's, or a fresh pool (task-check.py --seeds)
MAX_SEEDS = 200  # a --seeds pool at most
SHARE = 0.95  # the reference passes this share of the rounds, the start fails this share (here: all 8)
GRADE_SHARE = 0.8  # a solution's grade: a check passes when this share of its rounds pass (the grader's grade)
REDRAWS = 2
DIGITS = 4  # a drawn number's decimals: the same value in every engine's JSON (Unreal's are in cm)


def refs(value):
    """The range names "$name" strings anywhere in `value` (a play's inputs as JSON) name, as a set."""
    if isinstance(value, str):
        found = REF.match(value)
        return {found.group(1)} if found else set()
    if isinstance(value, dict):
        return set().union(*(refs(v) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(refs(v) for v in value)) if value else set()
    return set()


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def vary_errors(rounds, where):
    """Why a play's `rounds` ({count, vary}) is malformed, as sentences ([]: it isn't)."""
    if not isinstance(rounds, dict) or set(rounds) != {"count", "vary"}:
        return [f'{where}: rounds is {{"count": n, "vary": {{name: [low, high] or {{"choices": [...]}}}}}}']
    out = []
    count = rounds["count"]
    if not isinstance(count, int) or isinstance(count, bool) or not MIN_ROUNDS <= count <= MAX_ROUNDS:
        out.append(f"{where}: rounds count is a whole number from {MIN_ROUNDS} to {MAX_ROUNDS}")
    vary = rounds["vary"]
    if not isinstance(vary, dict) or not 1 <= len(vary) <= MAX_VARY:
        return out + [f"{where}: rounds vary names 1 to {MAX_VARY} ranges"]
    for name, spec in vary.items():
        if not NAME.match(name):
            out.append(f"{where}: rounds vary name {name!r} is lower case letters, digits and _, starting with a "
                       "letter")
        if isinstance(spec, list):
            if len(spec) != 2 or any(not _number(v) for v in spec) or not spec[0] < spec[1]:
                out.append(f"{where}: rounds vary {name} is [low, high], two numbers with low below high")
        elif isinstance(spec, dict) and set(spec) == {"choices"}:
            choices = spec["choices"]
            if (not isinstance(choices, list) or not 2 <= len(choices) <= MAX_CHOICES
                    or any(not (_number(c) or isinstance(c, (str, bool))) for c in choices)
                    or len({json.dumps(c) for c in choices}) != len(choices)):
                out.append(f"{where}: rounds vary {name} choices are 2 to {MAX_CHOICES} different numbers, words or "
                           "booleans")
        else:
            out.append(f'{where}: rounds vary {name} is [low, high] or {{"choices": [...]}}')
    return out


def play_errors(play, where):
    """Why a task play (a dict) misuses rounds: a "$name" its rounds don't vary, a range no input names, "$name" in a
    play without rounds, or rounds on a play that runs after others."""
    rounds = play.get("rounds")
    used = refs(play.get("inputs") or [])
    if rounds is None:
        return [f"{where}: input value ${n} names a range, but the play has no rounds" for n in sorted(used)]
    out = vary_errors(rounds, where)
    if out:
        return out
    for key in ("after", "continues", "first_on_start", "saves"):
        if play.get(key):
            out.append(f"{where}: a play with rounds is played once per round from a fresh launch, so it takes no "
                       f"`{key}`")
    vary = rounds["vary"]
    out += [f"{where}: input value ${n} names no range of the play's rounds vary" for n in sorted(used - set(vary))]
    out += [f'{where}: rounds vary {n} is named by no input ("${n}")' for n in sorted(set(vary) - used)]
    return out


def resolve(value, drawn):
    """`value` (JSON) with every "$name" string replaced by drawn[name]."""
    if isinstance(value, str):
        found = REF.match(value)
        return drawn[found.group(1)] if found and found.group(1) in drawn else value
    if isinstance(value, dict):
        return {k: resolve(v, drawn) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, drawn) for v in value]
    return value


def bounds(vary):
    """The drawn values every round must make a valid play of: each range's ends, each choice."""
    names = sorted(vary)
    ends = [list(vary[n]["choices"]) if isinstance(vary[n], dict) else list(vary[n]) for n in names]
    return [{n: e[min(i, len(e) - 1)] for n, e in zip(names, ends)} for i in range(max(len(e) for e in ends))]


def task_errors(checks, valid_play):
    """The rounds rules of a task's checks (dicts) beyond the schema: play_errors of every task play; every round a
    rounds play can draw a valid play (`valid_play(check name, play) -> [problem]`, the schema's and the play rules');
    a rounds play a probe's alone, never a seen probe's, never one another play runs after; no "$name" in a probe's
    measure or expect."""
    errs, rounded = [], set()
    for c in checks:
        n, kind = c.get("name"), c.get("kind")
        plays = [c.get("play")] if kind == "probe" else (c.get("plays") or []) if kind == "judge" else []
        for p in (p for p in plays if isinstance(p, dict)):
            errs += [f"check {n}: {e}" for e in play_errors(p, f"play {p.get('name')}")]
            if kind == "judge" and p.get("rounds") is not None:
                errs.append(f"check {n}: a play with rounds is a probe's alone (a judge sees one play)")
        if kind != "probe":
            continue
        errs += [f"check {n}: ${r} names a range, and only a play's inputs take one"
                 for r in sorted(refs([c.get("measure"), c.get("expect")]))]
        play = c.get("play")
        if not isinstance(play, dict) or play.get("rounds") is None or play_errors(play, ""):
            continue
        rounded.add(play.get("name"))
        if isinstance(c.get("measure"), dict) and c["measure"].get("probe") in ("asset", "seen"):
            errs.append(f"check {n}: a {c['measure']['probe']} measure reads no round of its play: give it a play "
                        "without rounds")
        for drawn in bounds(play["rounds"]["vary"]):
            one = {**{k: v for k, v in play.items() if k != "rounds"}, "inputs": resolve(play.get("inputs") or [], drawn)}
            errs += [f"check {n}: a round of play {play.get('name')} with {json.dumps(drawn)}: {e}"
                     for e in valid_play(n, one)]
    for c in checks:
        for p in [c.get("play"), *((c.get("plays") or []) if c.get("kind") == "judge" else [])]:
            named = sorted(rounded.intersection((p.get("after") or []) if isinstance(p, dict) else []))
            if named:
                errs.append(f"task play {p.get('name')} runs after {named[0]}, a play with rounds: each round is its "
                            "own launch, so no play follows one")
    return list(dict.fromkeys(errs))


def _unit(seed, name):
    h = hashlib.sha256(f"game-rounds/1:{seed}:{name}".encode()).digest()
    return int.from_bytes(h[:8], "big") / float(1 << 64)


def values(vary, seed):
    """{name: value} of round `seed`: a range's number drawn evenly (DIGITS decimals), a choice picked evenly."""
    out = {}
    for name in sorted(vary):
        spec, u = vary[name], _unit(seed, name)
        if isinstance(spec, dict):
            out[name] = spec["choices"][min(int(u * len(spec["choices"])), len(spec["choices"]) - 1)]
        else:
            out[name] = round(spec[0] + u * (spec[1] - spec[0]), DIGITS)
    return out


def redraw(seed, attempt):
    """The seed round `seed` is drawn again with, its `attempt`-th time (1, 2): never a writer's seed."""
    h = hashlib.sha256("game-rounds/1:".encode() + json.dumps(["redraw", seed, attempt]).encode()).digest()
    return (1 << 20) + int.from_bytes(h[:8], "big") % ((1 << 31) - (1 << 20))


def round_play(play, seed, drawn):
    """The play of one round, as a task file writes a play: its inputs' "$name" values `drawn`, its rounds left out,
    named <name>.<seed> (never a task play's name). The checker sends its seed first (seed_row)."""
    return {**{k: v for k, v in play.items() if k != "rounds"}, "name": f"{play['name']}.{seed}",
            "inputs": resolve(play.get("inputs") or [], drawn)}


def seed_row(seed):
    """The input row that seeds the game's global random, sent before a round's own inputs."""
    return {"t": 0, "seed": seed}


def median(found):
    """The median of the measured values (None left out), or None: a relative line's anchor."""
    found = [v for v in found if v is not None]
    return statistics.median(found) if found else None


def parse_seeds(text):
    """The seeds `--seeds` names: a range "8-39", a list "8,9,40", or both ("0-7,100"). A fresh pool (seeds beyond the
    writer's 0 to 7) shows whether the reference passes rounds it was not tuned on, as the grader's own draws do."""
    found = []
    for part in str(text).split(","):
        low, _, high = part.strip().partition("-")
        if not low.isdigit() or (high and not high.isdigit()):
            raise ValueError(f"--seeds takes ranges and seeds such as 8-39 or 8,9,40, not {text!r}")
        lo, hi = int(low), int(high or low)
        if hi < lo:
            raise ValueError(f"--seeds range {part.strip()} runs backwards")
        found += [s for s in range(lo, hi + 1) if s not in found]
    if not 1 <= len(found) <= MAX_SEEDS:
        raise ValueError(f"--seeds names 1 to {MAX_SEEDS} seeds, not {len(found)}")
    return tuple(found)


def said(passed, of):
    return f"({passed} of {of} rounds passed)"
