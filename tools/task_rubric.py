"""A task's rubric: the buyer's weighted score, as the Lab's game grader 1.45.0 holds it (its game_grader.rubric; the
Lab's docs/planning/2026-12-03_game-task-rubric/spec.md). Standard library only.

A task may carry `rubric` in its grader half: the buyer's items (id, description, dimension, criterion_type,
criterion_necessity, type, weight, levels for a gradient item), each naming in `checks` the task's checks that give
its level. The Lab's grade is then the rubric's score:

    max(0, (sum of positive weight x level + sum of penalty weight x hit) / sum of positive weight)

A positive item's level: binary 1 only when every check of it passed, gradient floor(4 m) / 4 of the share m passed.
A penalty item's checks pass when its error did not happen: its hit is binary 1 when one failed, gradient floor(4 f) / 4
of the share f that failed. A Subjective item names one judge check, which the Lab asks for one of its five anchored
levels three times, the median its level.

errors(task) and warnings(task) are what validate-game says of a task's rubric; score(...) is what a task check reports
of a side; a side whose feature checks all fail (progress) scores 0."""

import math

DIMENSIONS = ("完整性", "可玩性", "需求对齐", "美观度与表现质量", "游戏设计与体验", "工程与运行质量")
WEIGHTS = (10, 7, 3, -3, -7, -10)
LEVELS = ("1", "0.75", "0.5", "0.25", "0")
NOT_USED = "Not used"
FIELDS = ("id", "description", "dimension", "criterion_type", "criterion_necessity", "type", "weight", "levels",
          "checks")


def reachable(count):
    """The levels a gradient item of `count` checks can reach, or None for fewer than 2."""
    if count < 2:
        return None
    return {_fmt(math.floor(4 * n / count) / 4) for n in range(count + 1)}


def _fmt(level):
    return {1.0: "1", 0.75: "0.75", 0.5: "0.5", 0.25: "0.25", 0.0: "0"}[float(level)]


def item_errors(i, n):
    """What item `i` (the n-th, from 1) gets wrong of its own rules."""
    at = f"rubric item {n}"
    if not isinstance(i, dict):
        return [f"{at}: an object"]
    errs = [f"{at}: no field {k}" for k in FIELDS if k not in i and k != "levels"]
    errs += [f"{at}: field {k} is not a rubric field" for k in i if k not in FIELDS]
    if errs:
        return errs
    if not isinstance(i["id"], str) or not (len(i["id"]) in (3, 4) and i["id"][0] == "R" and i["id"][1:].isdigit()):
        errs.append(f"{at}: id is R01, R02, ...")
    if not isinstance(i["description"], str) or not i["description"].strip():
        errs.append(f"{at}: a description")
    if i["dimension"] not in DIMENSIONS:
        errs.append(f"{at}: dimension is one of {', '.join(DIMENSIONS)}")
    if i["criterion_type"] not in ("Objective", "Subjective"):
        errs.append(f"{at}: criterion_type is Objective or Subjective")
    if i["criterion_necessity"] not in ("Explicit", "Implicit"):
        errs.append(f"{at}: criterion_necessity is Explicit or Implicit")
    if i["type"] not in ("binary", "gradient"):
        errs.append(f"{at}: type is binary or gradient")
    if isinstance(i["weight"], bool) or i["weight"] not in WEIGHTS:
        errs.append(f"{at}: weight is one of {', '.join(map(str, WEIGHTS))}")
    checks = i["checks"]
    if not isinstance(checks, list) or not checks or not all(isinstance(c, str) for c in checks):
        return errs + [f"{at}: checks names at least one check"]
    if len(set(checks)) != len(checks):
        errs.append(f"{at}: a check named twice")
    levels = i.get("levels")
    if i["type"] == "binary":
        if levels is not None:
            errs.append(f"{at}: a binary item has no levels")
        if i["criterion_type"] == "Subjective":
            errs.append(f"{at}: a Subjective item is a gradient one, its judge giving its level")
        return errs
    if not isinstance(levels, dict) or set(levels) != set(LEVELS):
        return errs + [f"{at}: a gradient item's levels are exactly {', '.join(LEVELS)}"]
    if any(not isinstance(t, str) or not t.strip() for t in levels.values()):
        return errs + [f"{at}: every level says what it means"]
    used = [t.strip() for t in levels.values() if not t.startswith(NOT_USED)]
    if len(set(used)) != len(used):
        errs.append(f"{at}: two levels say the same")
    if i["criterion_type"] == "Subjective":
        if len(checks) != 1:
            errs.append(f"{at}: a Subjective item names one judge check, which gives its level")
        if len(used) != len(LEVELS):
            errs.append(f"{at}: a judge can give every level, so none is {NOT_USED!r}")
        return errs
    reach = reachable(len(checks))
    if reach is None:
        return errs + [f"{at}: a gradient item names at least 2 checks (4 or more, so every level can happen)"]
    for key, text in levels.items():
        if (key in reach) == text.startswith(NOT_USED):
            errs.append(f"{at}: with {len(checks)} checks the levels {', '.join(sorted(reach))} can happen and only the "
                        f"others start {NOT_USED!r} (level {key})")
            break
    return errs


def errors(t):
    """What task `t`'s rubric breaks: its items' rules, then the task's (two +10 items, a penalty, the penalties under
    half the positive weight, every check named by exactly one item, a judge check only a Subjective item's)."""
    found = t.get("rubric") if isinstance(t, dict) else None
    if found is None:
        return []
    if not isinstance(found, list) or not found:
        return ["rubric: a list of at least one item"]
    errs = [e for n, i in enumerate(found, 1) for e in item_errors(i, n)]
    if errs:
        return errs
    kinds = {c.get("name"): c.get("kind") for m in t.get("milestones") or [] if isinstance(m, dict)
             for c in m.get("checks") or [] if isinstance(c, dict)}
    ids = [i["id"] for i in found]
    if ids != [f"R{n:02d}" for n in range(1, len(found) + 1)]:
        errs.append(f"rubric: ids run R01, R02, ... in order, not {', '.join(ids)}")
    if sum(1 for i in found if i["weight"] == 10) < 2:
        errs.append("rubric: at least 2 items of weight 10")
    if not any(i["weight"] < 0 for i in found):
        errs.append("rubric: at least one penalty item (a negative weight)")
    positive, penalty = sum(i["weight"] for i in found if i["weight"] > 0), sum(-i["weight"] for i in found
                                                                               if i["weight"] < 0)
    if not penalty < 0.5 * positive:
        errs.append(f"rubric: the penalties' weight {penalty} is under half the positive weight {positive}")
    named = {}
    for i in found:
        for name in i["checks"]:
            if name not in kinds:
                errs.append(f"rubric {i['id']}: no check {name}")
            elif name in named:
                errs.append(f"rubric {i['id']}: check {name} is {named[name]}'s already: one item a check")
            else:
                named[name] = i["id"]
            if kinds.get(name) == "judge" and i["criterion_type"] != "Subjective":
                errs.append(f"rubric {i['id']}: judge check {name} gives a Subjective item's level alone")
            if i["criterion_type"] == "Subjective" and name in kinds and kinds[name] != "judge":
                errs.append(f"rubric {i['id']}: a Subjective item's one check is a judge check, not {kinds[name]}")
    left = [n for n in kinds if n not in named]
    if left:
        errs.append(f"rubric: every check is an item's; {', '.join(left)} no item names")
    groups = {c.get("name"): m.get("name") for m in t.get("milestones") or [] if isinstance(m, dict)
              for c in m.get("checks") or [] if isinstance(c, dict)}
    rows = [{"name": n, "group": groups.get(n), "kind": k, "passed": False} for n, k in kinds.items()]
    if not progress(found, rows)[1]:
        errs.append("rubric: no check the progress gate can compare: a feature or fix check of an outcome milestone "
                    "(not builds, boots, still_works or quality), not a build, boot, log, package or file check, named "
                    "by no penalty item; without one every delivery scores 0")
    return errs


def start_shows_no_progress(found, start_rows):
    """What makes a rubric task INVALID at its task check, as check names, or None (the Lab's game grader 1.47.0): the
    compared checks the start already passes (a 'must not happen' check in an outcome milestone: a grade never measures
    the start for a literal threshold, so an untouched start would score), else every compared check when the start
    fails none of them, or there is none (every delivery would score 0)."""
    _, compared, flipped = progress(found, start_rows)
    if flipped:
        return flipped
    passed = {r["name"]: r["passed"] for r in start_rows}
    return None if any(not passed.get(n, False) for n in compared) else compared


def warnings(t):
    """What a valid rubric holds but should rarely: judged (Subjective) items over 20% of the positive weight."""
    found = t.get("rubric") if isinstance(t, dict) else None
    if not found or errors(t):
        return []
    judged = sum(i["weight"] for i in found if i["criterion_type"] == "Subjective" and i["weight"] > 0)
    positive = sum(i["weight"] for i in found if i["weight"] > 0)
    if positive and judged > 0.2 * positive:
        return [f"rubric: judged (Subjective) items carry {judged} of {positive} positive weight, over 20%"]
    return []


NO_OUTCOME = ("builds", "boots", "still_works", "quality")  # milestones that hold no outcome
# check kinds no feature is shown by
NOT_FEATURE = ("build", "boot", "log_absent", "source_absent", "package", "file_exists")


def progress(found, rows):
    """The progress gate (Li's rule): (passed, the checks compared, those that passed). A side scores 0 unless one of
    its feature or fix checks passed: of an outcome milestone, of a kind that shows a feature, named by no penalty
    item. The start fails each by the task's rules, so the start's check scores 0 and the reference's passes."""
    penalty = {n for i in found if i["weight"] < 0 for n in i["checks"]}
    compared = [r["name"] for r in rows if r.get("group") not in NO_OUTCOME and r.get("kind") not in NOT_FEATURE
                and r["name"] not in penalty and not str(r.get("detail", "")).startswith("not asked")]
    flipped = [r["name"] for r in rows if r["name"] in compared and r["passed"]]
    return bool(flipped), compared, flipped


def score(found, rows, judged=None):
    """(score, item levels) of a rubric over a side's check rows ([{name, passed, detail}]), the Lab's sum: a check
    "not run" is unmet for a positive item and no hit for a penalty; one not asked (a judge, here) or unknown is left
    out of its item. `judged`: {judge check: level}, the writer's own scores of the Subjective items."""
    by = {r["name"]: r for r in rows}

    def state(name):
        r = by.get(name)
        if r is None or str(r.get("detail", "")).startswith("not asked"):
            return None
        if r["passed"]:
            return "passed"
        return "not_run" if str(r.get("detail", "")).startswith(("not run", "skipped: task play ")) else "failed"

    earned, total, levels = 0.0, sum(i["weight"] for i in found if i["weight"] > 0), {}
    for i in found:
        if i["criterion_type"] == "Subjective":
            level = float((judged or {}).get(i["checks"][0], 0.0))
        else:
            seen = [s for s in map(state, i["checks"]) if s is not None]
            if not seen:
                level = 0.0
            elif i["weight"] > 0:
                share = sum(s == "passed" for s in seen) / len(seen)
                level = (1.0 if share == 1 else 0.0) if i["type"] == "binary" else math.floor(4 * share + 1e-9) / 4
            else:
                failed = sum(s == "failed" for s in seen) / len(seen)
                level = (1.0 if failed else 0.0) if i["type"] == "binary" else math.floor(4 * failed + 1e-9) / 4
        levels[i["id"]] = level
        earned += i["weight"] * level
    moved = progress(found, rows)[0]
    return (round(max(0.0, earned / total), 3) if total and moved else 0.0), levels
