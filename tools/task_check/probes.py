"""Probe checks: what the checker asks the TaskProbe plugin to measure during a play, how it reduces what came back to
one number, and the parts it computes itself (the colour pipeline, the headless editor pass over the project). Nothing
here runs Unreal: check.py plays the game and runs the editor (unreal.py) and hands the results here. Measures are dicts
with their defaults filled in (tasks.measure).

- `plan(task)`: each play's plugin queries (game-probe-queries/1), every runtime measure of the task's probes merged
  per play under stable ids (a query's id is the hash of what it selects, its fields the union of what the probes read).
- `measured(measure, probe, log)`: one number from a play's probe.json (`measures`, and the `track` and `camera` rows
  for the pawn's and the camera's own fields) or its log, following since/window/at/of/agg/match, and why there is
  none.
- `colour(settings)`: a neutral grey (0.18) through the grading settings and the key light's colour.
- `editor_script(items, nonce)` / `editor_results(output, file, nonce)` / `reduce_asset(measure, result)`: the editor
  pass, one Python script for the `unreal` module evaluating every `asset` measure of a side."""

import hashlib
import json
import math
import re

from . import contacts, scene, tasks, tracks

QUERIES_FORMAT = "game-probe-queries/1"
EVERY = 0.5  # seconds between samples
NEAR = 0.26  # a sample within this many seconds of a time is the sample at that time
EDITOR_FILE = "Saved/TaskProbe/probes_editor.json"  # the editor pass's result, beside its printed line
MARKER = "TASK_PROBES"
GREY = 0.18
LUMA = (0.2126, 0.7152, 0.0722)  # Rec. 709 / sRGB linear


def _hash(data, n=10):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:n]


def probes(task):
    """The task's probe checks, in order (tasks.check form)."""
    return [c for _, c in tasks.checks(task) if c["kind"] == "probe"]


# -- (a) the plugin's queries -------------------------------------------------------------------------------------------


def frames_query(rect, start, diff, count, against):
    """One capture per rectangle and frame window, shared by every field that reads it."""
    return {"kind": "frames", "rect": list(rect), "from": float(start), "diff": diff, "count": count,
            **({"against": list(against)} if against is not None else {})}


def frames_field(field, values):
    """Read a cumulative capture, with no value until it has usable frame evidence."""
    count = number(values.get("frames"))
    if field == "frames":
        return count
    need = 2 if field in ("changed_max", "changed_mean", "step_max", "drop_max", "rise_max", "swing") else 1
    if count is None or count < need:
        return None
    if field == "red_over_green":
        r, g = number(values.get("r")), number(values.get("g"))
        return r - g if r is not None and g is not None else None
    return number(values.get(field))


def needs(measure):
    """The plugin queries a runtime measure needs, without ids: [{kind, ..., fields}] (none for the pawn's and the
    camera's own fields, read from the track and camera rows, nor for the log)."""
    probe, field = measure["probe"], measure.get("field")
    if probe == "pawn":
        to = measure.get("to")
        if field == "dist" and to is not None and "actor" in to:
            return [{"kind": "actors", "select": to["actor"], "fields": ["x", "y", "z"]}]
        return []
    if probe == "camera":
        return [{"kind": "camera", "fields": [field]}] if field in ("occluded", "pawn_on_screen") else []
    if probe in ("actors", "widgets", "components"):
        return [{"kind": probe, "select": selector(measure), "fields": [] if field == "count" else [field]}]
    if probe == "light":
        return [{"kind": "light", "point": measure["point"]}]
    if probe == "pieces":
        return [{"kind": "pieces", "select": measure["select"]}]
    if probe == "frames":
        return [frames_query(measure["rect"], measure["from"], measure.get("diff", 8), measure.get("count", 120),
                             measure.get("against"))]
    if probe == "screen":
        return [{"kind": "screen", "rect": measure["rect"]}]
    if probe == "audio":
        return [{"kind": "audio", "select": measure["select"]}]
    if probe == "ui":
        if field == "shows_count":  # (the grader) the text shown, and each select's actors in the samples
            return [{"kind": "ui", "select": measure["select"], "fields": ["text"]},
                    *({"kind": "actors", "select": s, "fields": []} for s in measure["count_of"])]
        fields = UI_SIGNED if field in UI_WHOLE or ui_joins_rect(measure) else [] if field == "count" else [field]
        return [{"kind": "ui", "select": measure["select"], "fields": list(fields)}]
    if probe == "ground":
        place = {"xy": measure["xy"]} if measure["xy"] is not None else {"box": measure["box"], "grid": measure["grid"]}
        return [{"kind": "ground", **place, **({"select": measure["select"]} if measure["select"] is not None else {})}]
    if probe == "drawn":  # the plugin renders only what the fields ask for
        place = {"near": measure["near"]} if measure["near"] is not None else {"line": measure["line"]}
        return [{"kind": "drawn", **place, "fields": [field]}]
    if probe == "grading":  # a post: field is asked for by name; the colour pipeline's settings always come
        return [{"kind": "grading", "fields": [field] if field.startswith("post:") else []}]
    if probe == "spawns":  # (the grader) where and when each was spawned, only for a measure that reads them
        near = measure.get("near")
        placed = near is not None or field == "salvos"
        point = near["point"] if near is not None else None
        return [{"kind": "spawns", "class": measure["class"], **({"places": True} if placed else {})},
                *([{"kind": "actors", "select": point["actor"], "fields": ["x", "y", "z"]}]
                  if isinstance(point, dict) and "actor" in point else [])]
    if probe == "world":
        return [{"kind": "world", "fields": [field]}]
    if probe == "render":
        return [{"kind": "render", "fields": [field]}]
    if probe == "pad":
        return [{"kind": "pad", "fields": [field]}]
    if probe == "nav":
        return [{"kind": "nav", "from": measure["from"], "to": measure["to"],
                 **({"agent": measure["agent"]} if measure.get("agent") is not None else {})}]
    if probe == "heard":  # (the grader) one a play: the mix's 50 ms blocks hold every field
        return [{"kind": "heard"}]
    if probe == "aim":  # (the grader) the guns' places and headings, the targets'; the sight is the camera's
        return [{"kind": "actors", "select": measure["guns"], "fields": ["x", "y", "yaw", "z"]},
                *([{"kind": "actors", "select": measure["target"], "fields": ["x", "y", "z"]}]
                  if measure.get("target") is not None else []),
                *([{"kind": "actors", "select": measure["block"], "fields": ["x", "y", "z", *EXTENTS]}]
                  if measure.get("block") is not None else [])]
    if probe == "track":
        # (the grader) unsupported_at_rest's query reads its bodies' support too: its own query
        return [{"kind": "track", "select": measure["select"],
                 **({"support": True} if measure["reduce"] == "unsupported_at_rest" else {})}]
    if probe == "agree":
        return needs(measure["a"]) + needs(measure["b"])
    if probe in tasks.SCENE:  # (the grader) scene composition
        return scene_needs(measure)
    if probe == "contact":  # (the grader) its a bodies read against b every tick
        return [{"kind": "contact", "a": measure["a"], "b": measure["b"]}]
    return []  # log


def scene_needs(measure):
    """The plugin queries a scene composition measure needs (the grader, scene.py): its view and drawn
    boxes (frame), its traces (sight), each select's collision shapes (clearance: the select's and `to`'s; overlap),
    the actors' places (spacing), the illuminance over a grid (coverage), the select drawn alone (silhouette)."""
    probe = measure["probe"]
    if probe == "sight":
        return [{"kind": "sight", "from": measure["from"], "to": measure["to"]}]
    if probe == "clearance":
        return [{"kind": "shapes", "select": measure["select"]}, {"kind": "shapes", "select": measure["to"]}]
    if probe == "overlap":
        return [{"kind": "shapes", "select": measure["select"]}]
    if probe == "spacing":
        return [{"kind": "actors", "select": measure["select"], "fields": ["x", "y", "z"]}]
    if probe == "coverage":
        return [{"kind": "coverage", "box": measure["box"], "height": measure["height"], "grid": measure["grid"]}]
    return [{"kind": probe, "select": measure["select"]}]  # frame, silhouette


# A play that measures audio (an `audio` query) needs the engine's audio device, which -nosound and -benchmark both turn
# off: it runs muted (-muteaudio: the device mixes every sound, the output is silent) and with what -benchmark gave every
# play besides (a fixed time step, a fixed seed, no ini writes, no inner exception handler; -TaskProbeSound has the
# plugin keep the application focused, as -benchmark does). On a machine with no audio output the engine mixes into a
# null device. Every other play runs as before.
QUIET = (["-nosound"], ["-benchmark"])
HEARD = (["-muteaudio"], ["-UseFixedTimeStep", "-FixedSeed", "-NOINI", "-noinnerexception", "-TaskProbeSound"])


def hears(queries):
    """Whether a play's queries (a list, or a query file) measure audio: the sounds playing, or the mix (heard)."""
    found = queries.get("queries") if isinstance(queries, dict) else queries
    return any(isinstance(q, dict) and q.get("kind") in ("audio", "heard") for q in found or [])


def sound_flags(queries):
    """(the flags in -nosound's place, the flags in -benchmark's place) of a play's command line: QUIET, or HEARD for a
    play that measures audio."""
    return HEARD if hears(queries) else QUIET


def query_id(query):
    """A query's stable id: the hash of what it measures (its fields left out, so probes reading other fields of one
    selection share it)."""
    return "q" + _hash({k: v for k, v in query.items() if k not in ("fields", "clips")})


def plan(task):
    """{play name: [query, ...]} for every play a runtime probe of `task` names ("look", "drive", a task play), each
    query with its id, sorted by id; a play whose probes need no query (the track, the log) maps to []."""
    out = {}
    for check in probes(task):
        if check["measure"]["probe"] not in tasks.RUNTIME:
            continue
        merged = out.setdefault(tasks.play_name(check), {})
        given = check.get("given")  # (the grader) its precondition's queries, of the same play
        for query in all_needs(check["measure"]) + (all_needs(given["measure"]) if given is not None else []):
            qid = query_id(query)
            found = merged.setdefault(qid, {"id": qid, **{k: v for k, v in query.items() if k != "fields"}})
            if "fields" in query:
                found["fields"] = sorted(set(found.get("fields", [])) | set(query["fields"]))
    return {name: [merged[q] for q in sorted(merged)] for name, merged in out.items()}


def files_plan(task):
    """{task play name: [glob, ...]} of the `files` measures of `task`'s probes, each glob once, sorted: the files
    listed and read under the project's Saved when that play ends (unreal.Project.play `files`; grader
    1.20.0)."""
    out = {}
    for check in probes(task):
        if check["measure"]["probe"] == "files":
            out.setdefault(tasks.play_name(check), set()).add(check["measure"]["select"]["glob"])
    return {name: sorted(globs) for name, globs in sorted(out.items())}


# -- files measures: what the game wrote under Saved, read once its play ends (docs/task-probes.md, `files`) ----------

TEXT_RUN = 4  # a binary file's printable run is a line when it holds this many characters at least
PICTURE = [16, 16]  # a picture's least width and height (pixels), by default


def glob_match(glob, path):
    """Whether project-relative `path` matches a files measure's glob: * and ? within one folder name, a ** segment
    any number of folders (none too)."""
    out, last = [], glob.count("/")
    for i, part in enumerate(glob.split("/")):
        if part == "**":
            out.append("(?:[^/]+/)*" if i < last else ".+")
            continue
        out.append("".join("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c) for c in part)
                   + ("/" if i < last else ""))
    return re.fullmatch("".join(out), path) is not None


def file_lines(data):
    """A file's text lines: a text file's own lines (UTF-8, no NUL byte), else a binary file's runs of at least
    TEXT_RUN printable characters, read as bytes (an ASCII FString in an Unreal save) and as UTF-16 at either byte (one
    that isn't ASCII), in that order."""
    if b"\0" not in data:
        try:
            return data.decode("utf-8").splitlines()
        except UnicodeDecodeError:
            pass
    runs = [m.group(0).decode("ascii") for m in re.finditer(rb"[\x20-\x7e\t]{%d,}" % TEXT_RUN, data)]
    for start in (0, 1):
        text = data[start:len(data) - (len(data) - start) % 2].decode("utf-16-le", errors="replace")
        runs += [r for r in re.findall(r"[^\x00-\x1f\x7f�]{%d,}" % TEXT_RUN, text)
                 if any(ord(c) > 0x7e for c in r) or r.isascii() and r.encode("utf-16-le") in data]
    return runs


def picture_size(data, least):
    """(width, height) of `data` when it is a PNG or a JPEG at least `least` [w, h] pixels and not one flat colour,
    else None."""
    import io

    from PIL import Image

    if not data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        return None
    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.format not in ("PNG", "JPEG") or img.width < least[0] or img.height < least[1]:
                return None
            if img.width * img.height > 64_000_000:
                return None
            bands = img.convert("RGB").getextrema()
    except Exception:  # noqa: BLE001 (a file the game wrote: whatever PIL can't read is no picture)
        return None
    return None if all(lo == hi for lo, hi in bands) else (img.width, img.height)


def files_value(measure, files):
    """(a files measure of one play as one number, or None; why none), from what unreal.Project.play listed when the
    play ended: [{path, bytes, written, data}] (data None: not read, over the limits), None when not listed. `count`
    reads every file the glob matches; `written` those the play wrote; every other field only those."""
    if files is None:
        return None, "the play's files were not listed"
    files = [f for f in files if glob_match(measure["select"]["glob"], f["path"])]
    field = measure["field"]
    if field == "count":
        return float(len(files)), None
    if field == "written":
        return float(sum(1 for f in files if f["written"])), None
    mine = [f for f in files if f["written"]]
    if field == "bytes":
        return float(sum(f["bytes"] for f in mine)), None
    unread = [f["path"] for f in mine if f["data"] is None]
    if unread:
        return None, f"{unread[0]} was written but not read (over the checker's limits)"
    if field == "pictures":
        return float(sum(1 for f in mine if picture_size(f["data"], measure.get("size") or PICTURE) is not None)), None
    pattern = re.compile(measure["match"])
    lines = [line for f in mine for line in file_lines(f["data"])]
    if field == "lines":
        return float(sum(1 for line in lines if pattern.search(line))), None
    values = []
    for line in lines:
        found = pattern.search(line)
        if found and found.group(1) is not None:
            try:
                value = float(found.group(1))
            except ValueError:
                continue
            if math.isfinite(value):
                values.append(value)
    if not values:
        return None, f"no line of the files the play wrote matching {measure['select']['glob']} gave a number"
    agg = measure.get("agg") or "last"
    return (float(len(values)) if agg == "count" else aggregate(values, agg)), None


def query_file(queries, every=None):
    """The plugin's query file (-TaskProbeQueries) for one play's queries (sampled every `every` s, default 0.5), or
    None when it has none."""
    return {"format": QUERIES_FORMAT, "every": every or EVERY, "queries": queries} if queries else None


def task_plays(task):
    """{name: task play} of the task-defined plays its probes name."""
    return {c["play"]["name"]: c["play"] for c in probes(task) if isinstance(c["play"], dict)}


# -- (b) reducing samples to one number ---------------------------------------------------------------------------------


def number(value, match=None):
    """A measured value as a number: booleans 0/1, numbers as they are, a string 1/0 by `match` (None without one)."""
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, int | float):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, str):
        return None if match is None else (1.0 if re.search(match, value) else 0.0)
    return None


EXTENTS = ("extent_x", "extent_y", "extent_z")


def field_of(row, field):
    """A selected row's value of `field`: as the plugin wrote it, but a matched actor's or component's extent the
    plugin wrote null (an empty actor: nothing with bounds, an effect never fired) is 0, as the grader reads
    it since 1.14.0, so a check of "nothing grew" reads 0 there instead of nothing. A row without the field reads
    nothing, and every other field's null stays nothing."""
    value = row.get(field)
    return 0.0 if value is None and field in EXTENTS and field in row else value


def combine(values, of):
    """One sample's rows (actors, widgets) combined by `of`; None values left out."""
    found = [v for v in values if v is not None]
    if of == "count":
        return float(sum(1 for v in found if v != 0))
    if of == "any":
        return 1.0 if any(v != 0 for v in found) else 0.0
    if of == "all":
        return 1.0 if found and all(v != 0 for v in found) else 0.0
    if of == "sum":
        return float(sum(found))
    if not found:
        return None
    if of == "min":
        return min(found)
    if of == "max":
        return max(found)
    if of == "mean":
        return sum(found) / len(found)
    if of == "first":
        return found[0]
    raise ValueError(f"no `of` {of}")


ROWS = object()  # every_match: the rows alone read the measure
UI_SIGNED = ("h", "text", "w", "x", "y")  # what a ui signature is made of, besides each row's kind
UI_GRID = 0.002  # a ui signature's geometry, rounded to this fraction of the viewport
UI_WHOLE = ("signature", "number", "clock")  # ui fields read over everything a select picks in a sample (`of` ignored)
UI_LINE = 0.01  # ui text rows whose centres are this close in height read as one line (reading order)
NUMBER = re.compile(r"(?<![\d.])(-?)(\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.(\d+))?")
CLOCK = re.compile(r"(?<!\d)(\d{1,3}):([0-5]\d)(?::([0-5]\d))?(?:[.,](\d{1,3}))?(?!\d)")


def ui_text(rows):
    """What a ui select's text elements show in one sample, in reading order (top to bottom by their centres, a line
    within UI_LINE of the viewport's height; left to right), joined with spaces; "" when none shows text."""
    def at(r, key):
        v = r.get(key)
        return float(v) if _count(v) else 0.0

    texts = [r for r in rows if r.get("kind") == "text" and isinstance(r.get("text"), str)]
    texts.sort(key=lambda r: (round((at(r, "y") + at(r, "h") / 2) / UI_LINE), at(r, "x")))
    return " ".join(r["text"] for r in texts)


def ui_lines(rows):
    """The text a ui select's text elements show in one sample, line by line (a ui measure's `join` `line`): top to
    bottom, an element on a line when its centre is within UI_LINE of the viewport's height, or half its own or the
    line's first element's height if more, of that first element's; each line's elements left to right, joined with one
    space. [] when none shows text."""
    def at(r, key):
        v = r.get(key)
        return float(v) if _count(v) else 0.0

    texts = [r for r in rows if r.get("kind") == "text" and isinstance(r.get("text"), str)]
    texts.sort(key=lambda r: (at(r, "y") + at(r, "h") / 2, at(r, "x")))
    lines = []
    for r in texts:
        centre = at(r, "y") + at(r, "h") / 2
        if lines:
            first = lines[-1][0]
            if centre - (at(first, "y") + at(first, "h") / 2) <= max(UI_LINE, at(r, "h") / 2, at(first, "h") / 2):
                lines[-1].append(r)
                continue
        lines.append([r])
    return [" ".join(r["text"] for r in sorted(line, key=lambda r: at(r, "x"))) for line in lines]


def ui_joins_rect(measure):
    """Whether a ui measure is a `text` one whose select has a `rect`, without `join` (ui_rect_text): its query also
    asks each element's rectangle (UI_SIGNED), to place it in the rect and in reading order (the grader)."""
    return measure.get("field") == "text" and (measure.get("select") or {}).get("rect") is not None and \
        measure.get("join") is None


def ui_rect_text(rows, measure):
    """Whether a ui measure of `text` whose select has a `rect` matches the text elements wholly inside that rect
    joined in reading order (ui_text), when no element alone matched: a name and a number a game draws as two labels
    ("ADA" over "1200") read as one text ("ADA 1200"). Only what is drawn is a row (the plugin leaves out a hidden or
    collapsed widget, one at render opacity 0 and everything under it, and text drawn with no alpha); an element with
    no size, no rectangle, or reaching outside the rect is never joined; a select without a rect joins nothing (grader
    game grader 1.49.0)."""
    if not ui_joins_rect(measure):
        return False
    x0, y0, x1, y1 = (float(v) for v in measure["select"]["rect"])

    def whole(r):
        x, y, w, h = (r.get(k) for k in ("x", "y", "w", "h"))
        return all(_count(v) for v in (x, y, w, h)) and w > 0 and h > 0 and \
            x0 <= x and x + w <= x1 and y0 <= y and y + h <= y1

    inside = [r for r in rows if whole(r)]
    joined = ui_text(inside)
    return bool(joined) and re.search(measure["match"], joined) is not None


def ui_number(text):
    """The first number in `text`: digits with a decimal point and comma thousands (1,234 is 1234), negative when a
    minus sign stands before it after no letter or digit (a dash between two numbers is not a sign); None if none."""
    found = NUMBER.search(text)
    if found is None:
        return None
    sign, whole, frac = found.groups()
    before = text[found.start() - 1] if found.start() > 0 else " "
    value = float(whole.replace(",", "") + (f".{frac}" if frac else ""))
    return -value if sign and not before.isalnum() else value


def ui_clock(text):
    """The first time `text` shows, in seconds: h:mm:ss or m:ss (a fraction after . or , added), else its first number
    as seconds; None if neither."""
    found = CLOCK.search(text)
    if found is None:
        return ui_number(text)
    a, b, c, frac = found.groups()
    seconds = int(a) * 3600 + int(b) * 60 + int(c) if c is not None else int(a) * 60 + int(b)
    return seconds + (float(f"0.{frac}") if frac else 0.0)


def _count(value):
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def selected_count(sample, rows):
    """How many a selection's sample matched: the plugin's `total` when more matched than its rows hold (it keeps at
    most 200 rows), else the rows."""
    total = sample.get("total")
    return float(total) if _count(total) and total > rows else float(rows)


def ui_signature(sample, rows):
    """One number for what a ui select shows in one sample: 0 when it picks nothing, else a hash (1 to 2^31 - 1) of its
    elements' kinds, texts and rectangles (rounded to UI_GRID) as a set, and how many matched. Two samples showing the
    same thing read the same, so `agg: changes` counts how often what the select shows changed, however it was drawn
    (a text's string, the strokes of a line-drawn readout); its value is otherwise meaningless."""
    total = selected_count(sample, len(rows))
    if not total:
        return 0.0

    def cell(v):
        return round(v / UI_GRID) if _count(v) else None

    items = sorted(json.dumps([r.get("kind") if isinstance(r.get("kind"), str) else "",
                               r.get("text") if isinstance(r.get("text"), str) else "",
                               *(cell(r.get(k)) for k in ("x", "y", "w", "h"))]) for r in rows)
    return float(int(_hash([total, items], 8), 16) % (2 ** 31 - 1) + 1)


def lead_of(sample, rows, field, measure):
    """(the grader) An actors measure's `lead` in one sample: the most `field` of the rows whose name
    `lead` searches, minus the most of the other rows; the lead's own most when no other row has a value; None when no
    lead row has one, or when more actors matched than the rows hold (the others are not all known)."""
    if _count(sample.get("total")) and sample["total"] > len(rows):
        return None
    lead, rest = [], []
    for r in rows:
        value = number(field_of(r, field), measure.get("match"))
        if value is None:
            continue
        named = isinstance(r.get("name"), str) and re.search(measure["lead"], r["name"]) is not None
        (lead if named else rest).append(value)
    if not lead:
        return None
    return max(lead) - max(rest) if rest else max(lead)


def every_match(sample, rows, field, of):
    """`of` over every match of a sample whose matches outnumber its rows, from the plugin's summary of their values
    of `field` (`full`: n with a number, nonzero, sum, min, max); ROWS when the rows are the whole selection, for
    `first` (the first row is the first match), or without a summary."""
    full = sample.get("full") if isinstance(sample.get("full"), dict) else {}
    found = full.get(field)
    if not (_count(sample.get("total")) and sample["total"] > rows) or of == "first" or not isinstance(found, dict):
        return ROWS
    n, nonzero, total = found.get("n"), found.get("nonzero"), found.get("sum")
    if not (_count(n) and _count(nonzero) and _count(total)):
        return ROWS
    if of == "count":
        return float(nonzero)
    if of == "any":
        return 1.0 if nonzero > 0 else 0.0
    if of == "all":
        return 1.0 if n > 0 and nonzero == n else 0.0
    if of == "sum":
        return float(total)
    if n == 0:
        return None
    if of == "mean":
        return total / n
    value = found.get(of)  # min, max
    return float(value) if _count(value) else None


def aggregate(values, agg):
    """The picked samples' values reduced by `agg`; None when no sample has a value."""
    found = [v for v in values if v is not None]
    if not found:
        return None
    if agg == "min":
        return min(found)
    if agg == "max":
        return max(found)
    if agg == "mean":
        return sum(found) / len(found)
    if agg == "first":
        return found[0]
    if agg == "last":
        return found[-1]
    if agg == "delta":
        return found[-1] - found[0]
    if agg == "any":
        return 1.0 if any(v != 0 for v in found) else 0.0
    if agg == "all":
        return 1.0 if all(v != 0 for v in found) else 0.0
    if agg == "count":
        return float(sum(1 for v in found if v != 0))
    if agg == "sum":
        return float(sum(found))
    if agg == "range":
        return max(found) - min(found)
    if agg == "std":
        mean = sum(found) / len(found)
        return math.sqrt(sum((v - mean) ** 2 for v in found) / len(found))
    if agg == "changes":
        return float(sum(1 for a, b in zip(found, found[1:]) if not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)))
    if agg == "rises":
        return float(sum(1 for a, b in zip(found, found[1:]) if b > a + 1e-9))
    if agg == "falls":
        return float(sum(1 for a, b in zip(found, found[1:]) if b < a - 1e-9))
    if agg == "step":
        return float(max((abs(b - a) for a, b in zip(found, found[1:])), default=0.0))
    raise ValueError(f"no agg {agg}")


def normal(degrees):
    """An angle in (-180, 180]."""
    out = math.fmod(degrees, 360.0)
    out = out - 360.0 if out > 180.0 else out
    return out + 360.0 if out <= -180.0 else out


def angled(measure, value):
    """An angle field's value normalised; with `to_angle`, its shortest absolute distance to that angle (0-180); with
    `to_axis`, its shortest distance to that axis (0-90: a direction and its opposite are one axis). Other fields as
    they are."""
    to_angle, to_axis = measure.get("to_angle"), measure.get("to_axis")
    turn = to_angle if to_angle is not None else to_axis
    if value is None or not tasks.is_angle(measure["field"], turn):
        return value
    if to_axis is not None:
        apart = abs(normal(value - to_axis))
        return min(apart, 180.0 - apart)
    if to_angle is not None:  # (the grader) `signed`: the signed distance, a heading apart from its opposite
        apart = normal(value - to_angle)
        return apart if measure.get("signed") else abs(apart)
    return normal(value)


def pick(series, measure, since=None):
    """The samples [(t, value)] (in time order) that `window` or `at` picks; all of them by default. `since`: the play
    time of the measure's event (event_time), which `window` and `at` count from; by default the samples from it on,
    and `at` "end" the last one only when it is not before it."""
    series = sorted(series, key=lambda s: s[0])
    base = since or 0.0
    if measure.get("window") is not None:
        t0, t1 = measure["window"]
        return [s for s in series if base + t0 - 1e-6 <= s[0] <= base + t1 + 1e-6]
    at = measure.get("at")
    if at == "end":
        return [s for s in series[-1:] if since is None or s[0] >= since - 1e-6]
    if at is not None:
        picked = []
        for t in at:
            found = _nearest(series, base + t)
            if found is not None:
                picked.append(found)
        return picked
    return series if since is None else [s for s in series if s[0] >= since - 1e-6]


NEVER = "its event never happened"  # why a measure whose `since` event never came has no value (the grader's words)


def holds(value, op, limit):
    """Whether `value` meets an expect's `op` and literal `limit` (==, !=, >= and <= within 1e-9), as verdict.passes."""
    equal = math.isclose(value, limit, rel_tol=1e-9, abs_tol=1e-9)
    if op in ("==", "!="):
        return equal if op == "==" else not equal
    # a value at its limit holds >= and <= whatever a float's last bit says (the grader)
    return {">": value > limit, ">=": value >= limit or equal, "<": value < limit, "<=": value <= limit or equal}[op]


def event_time(event, probe):
    """(the play time of a measure's `since` event, None) or (None, why): the first sample of its measure, no later
    than `within` s into the play when it says, whose value meets its literal expect. The samples are the play's (its
    `every`): the event is known to that precision."""
    inner, expect, within = event["measure"], event["expect"], event["within"]
    for t, value in sorted(series(inner, probe), key=lambda s: s[0]):
        if within is not None and t > within + 1e-6:
            break
        if value is not None and holds(value, expect["op"], expect["value"]):
            return t, None
    said = f" in the play's first {fmt(within)} s" if within is not None else ""
    if inner["probe"] == "aim":  # (the grader) the play never set up what the check is about: said so
        return None, f"not established: {AIM_WORDS[inner['field']]} at no sample of the play{said}"
    return None, (f"{NEVER} (its {inner['probe']} {inner['field']} never read {expect['op']} "
                  f"{fmt(expect['value'])}{said})")


AIM_WORDS = {"in_arc": "the crosshair's line of sight held the target inside a gun's side arc",
             "out_of_arc": "the crosshair's line of sight stayed clear of every gun's side arcs",
             "on_target": "the crosshair's line of sight held the target within the weapon's reach"}


def _nearest(rows, t, key=lambda r: r[0]):
    best = min(rows, key=lambda r: abs(key(r) - t), default=None)
    return best if best is not None and abs(key(best) - t) <= NEAR else None


def _rows(probe, name, width):
    return [[float(v) for v in row] for row in (probe or {}).get(name) or []
            if isinstance(row, list) and len(row) == width and all(isinstance(v, int | float) for v in row)]


def _samples(probe, qid):
    found = ((probe or {}).get("measures") or {}).get(qid) or []
    return sorted((s for s in found if isinstance(s, dict) and isinstance(s.get("t"), int | float)),
                  key=lambda s: s["t"])


def _distance(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b, strict=True)))


def _forward(pitch, yaw):
    p, y = math.radians(pitch), math.radians(yaw)
    return [math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)]


def point_at(point, t, probe):
    """Where `point` (tasks.point form) is at play time `t` (cm), or None when the play didn't measure it then."""
    if "xyz" in point:
        return list(point["xyz"])
    if "pawn" in point:
        row = _nearest(_rows(probe, "track", 4), t)
        return None if row is None else [a + b for a, b in zip(row[1:4], point["offset"], strict=True)]
    if "camera" in point:
        row = _nearest(_rows(probe, "camera", 7), t)
        if row is None:
            return None
        ahead = _forward(row[4], row[5])
        return [c + point["forward"] * f for c, f in zip(row[1:4], ahead, strict=True)]
    query = {"kind": "actors", "select": point["actor"]}
    sample = _nearest(_samples(probe, query_id(query)), t, key=lambda s: s["t"])
    rows = (sample or {}).get("rows") or []
    first = rows[0] if rows and isinstance(rows[0], dict) else None
    xyz = [number(first.get(k)) for k in ("x", "y", "z")] if first else None
    if xyz is None or None in xyz:
        return None
    return [a + b for a, b in zip(xyz, point["offset"], strict=True)]


def shown_numbers(rows):
    """Every whole number the text elements `rows` show (a number's group commas read, its decimals left out)."""
    out = set()
    for r in rows:
        text = r.get("text") if r.get("kind") == "text" else None
        for m in NUMBER.finditer(text if isinstance(text, str) else ""):
            out.add(int(m.group(2).replace(",", "")))
    return out


def shows_count(measure, probe):
    """[(t, 1, 0 or None)] of a ui `shows_count` (the grader): whether, in each sample, the select's
    text elements show each `count_of` select's number of actors in that same sample, within `tolerance`, as a number
    in any format; None when no frame was drawn after the sample or an actors sample is missing."""
    ui_query, *counted = needs(measure)
    texts = _samples(probe, query_id(ui_query))
    counts = [{round(s["t"], 3): s for s in _samples(probe, query_id(q))} for q in counted]
    slack, out = measure.get("tolerance") or 0, []
    for s in texts:
        matched = [c.get(round(s["t"], 3)) for c in counts]
        if not isinstance(s.get("rows"), list) or any(m is None for m in matched):
            out.append((s["t"], None))
            continue
        shown = shown_numbers([r for r in s["rows"] if isinstance(r, dict)])
        wanted = [selected_count(m, len([r for r in m.get("rows") or [] if isinstance(r, dict)])) for m in matched]
        out.append((s["t"], 1.0 if all(any(abs(n - w) <= slack for n in shown) for w in wanted) else 0.0))
    return out


def series(measure, probe):
    """[(t, value or None)] of a runtime measure, one per sample of its play."""
    probe_kind, field = measure["probe"], measure["field"]
    if probe_kind == "pawn":
        track = _rows(probe, "track", 4)
        out = []
        for i, row in enumerate(track):
            t, here = row[0], row[1:4]
            if field in ("x", "y", "z"):
                value = here["xyz".index(field)]
            elif field == "speed":
                dt = t - track[i - 1][0] if i else 0.0
                value = _distance(here, track[i - 1][1:4]) / dt if i and dt > 0 else None
            elif field == "moved":
                value = _distance(here, track[0][1:4])
            else:  # dist
                there = point_at(measure["to"], t, probe)
                value = None if there is None else _distance(here, there)
            out.append((t, value))
        return out
    if probe_kind == "camera" and field not in ("occluded", "pawn_on_screen"):
        track, out = _rows(probe, "track", 4), []
        for row in _rows(probe, "camera", 7):
            t = row[0]
            if field in ("pitch", "yaw", "fov"):
                out.append((t, angled(measure, row[{"pitch": 4, "yaw": 5, "fov": 6}[field]])))
                continue
            pawn = _nearest(track, t)
            if pawn is None:
                out.append((t, None))
            elif field == "distance":
                out.append((t, _distance(row[1:4], pawn[1:4])))
            else:  # height
                out.append((t, row[3] - pawn[3]))
        return out
    if probe_kind == "spawns" and (measure.get("near") is not None or field == "salvos"):
        return _placed_spawns(measure, probe)
    if probe_kind == "ui" and field == "shows_count":
        return shows_count(measure, probe)
    if probe_kind == "aim":
        return _aim_series(measure, probe)
    if probe_kind in tasks.SCENE:  # (the grader) every field read by scene.py
        queries = needs(measure)
        other = _samples(probe, query_id(queries[1])) if len(queries) > 1 else []
        return scene.series(measure, _samples(probe, query_id(queries[0])), other, ground=(0, 1))
    (query,) = needs(measure)[:1]
    samples = _samples(probe, query_id(query))
    if probe_kind in ("actors", "widgets", "components", "ui"):
        out, turned = [], measure.get("to_angle") is not None or measure.get("to_axis") is not None
        for s in samples:
            if probe_kind == "ui" and not isinstance(s.get("rows"), list):  # no frame was drawn after the sample
                out.append((s["t"], None))
                continue
            rows = [r for r in s.get("rows") or [] if isinstance(r, dict)]
            if field == "signature":
                out.append((s["t"], ui_signature(s, rows)))
                continue
            if field in ("number", "clock"):
                out.append((s["t"], (ui_number if field == "number" else ui_clock)(ui_text(rows))))
                continue
            if measure.get("join") == "line":  # (the grader) each line's text, not each element's
                out.append((s["t"], combine([number(text, measure["match"]) for text in ui_lines(rows)], measure["of"])))
                continue
            if measure.get("lead") is not None:  # (the grader) the lead's most over the others' most
                out.append((s["t"], lead_of(s, rows, field, measure)))
                continue
            whole = every_match(s, len(rows), field, measure["of"]) if measure.get("match") is None and not turned else ROWS
            if field == "count":
                out.append((s["t"], selected_count(s, len(rows))))
            elif whole is not ROWS:
                out.append((s["t"], whole))
            else:
                values = [angled(measure, number(field_of(r, field), measure.get("match"))) for r in rows]
                if probe_kind == "ui" and field == "text" and not any(values) and ui_rect_text(rows, measure):
                    values = [1.0]  # (the grader) the rect's text, its elements joined, as one element
                out.append((s["t"], combine(values, measure["of"])))
        return out
    values = [(s["t"], s.get("value") if isinstance(s.get("value"), dict) else {}) for s in samples]
    if probe_kind == "frames":
        return [(t, frames_field(field, v)) for t, v in values]
    if probe_kind == "heard":
        return heard_series(field, values)
    if probe_kind in ("camera", "light", "pieces", "screen", "audio", "ground", "drawn", "world", "render", "pad", "nav"):  # audio's started: per
        # interval
        return [(t, number(v.get(field))) for t, v in values]
    if probe_kind == "grading":
        if field.startswith("post:"):
            return [(t, number(v.get(field))) for t, v in values]
        return [(t, colour(v)[field]) for t, v in values]
    if probe_kind == "spawns":  # cumulative counts since the play started -> the count in each sample's interval
        out, before = [], 0.0
        for t, v in values:
            now = number(v.get(field))
            out.append((t, None if now is None else now - before))
            before = now if now is not None else before
        return out
    raise ValueError(f"no runtime probe {probe_kind}")


ONSET_RISE = 9.0  # dB a band rises over the two blocks before it, for a sound's start (heard onsets)
ONSET_FLOOR = -60.0  # dBFS a block is at least, for one
ONSET_GAP = 0.15  # s between two onsets at least


def _actor_rows(probe, select, t, fields):
    """[[field values]] of the actors `select` picks in the actors sample nearest play time `t` (every field read, as
    numbers), or None when the play has no such sample."""
    sample = _nearest(_samples(probe, query_id({"kind": "actors", "select": select})), t, key=lambda s: s["t"])
    if sample is None:
        return None
    out = []
    for row in sample.get("rows") or []:
        values = [number(row.get(f)) for f in fields] if isinstance(row, dict) else [None]
        if None not in values:
            out.append(values)
    return out


# (the grader) how an aim measure reads the line of sight
AIM_FAR = 40000.0  # cm of the line of sight out_of_arc reads
AIM_STEP = 50.0  # cm between the points of it it reads
AIM_BELOW = 300.0  # cm under the lowest gun where the line of sight is taken to have met the ground
AIM_FOOT = 100.0  # cm under the lowest gun a target's foot may stand and still be above the ground (not sunk in it)
AIM_ABOVE = 45.0  # degrees above a gun no side arc reaches (a gun's elevation)
AIM_SHORT = 300.0  # cm short of a target's foot where its line of sight stops being read for anything in the way


def _bearing(gun, x, y):
    """(cm across the ground from `gun` [x, y, yaw, z] to (x, y), degrees off square to its heading: 0 abeam, 90 dead
    ahead or astern)."""
    dx, dy = x - gun[0], y - gun[1]
    rel = (math.degrees(math.atan2(dy, dx)) - gun[2] + 180.0) % 360.0 - 180.0
    return math.hypot(dx, dy), abs(abs(rel) - 90.0)


def _through_box(eye, foot, box):
    """Whether the segment from `eye` to 3 m short of `foot` passes through `box` [x, y, z, ex, ey, ez]: the box of
    those half extents standing on (x, y, z)."""
    length = _distance(eye, foot)
    if length <= AIM_SHORT:
        return False
    end = [e + (f - e) * (1.0 - AIM_SHORT / length) for e, f in zip(eye, foot, strict=True)]
    low = [box[0] - box[3], box[1] - box[4], box[2]]
    high = [box[0] + box[3], box[1] + box[4], box[2] + 2.0 * box[5]]
    t0, t1 = 0.0, 1.0
    for i in range(3):
        d = end[i] - eye[i]
        if abs(d) < 1e-9:
            if not low[i] <= eye[i] <= high[i]:
                return False
            continue
        a, b = (low[i] - eye[i]) / d, (high[i] - eye[i]) / d
        t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
        if t0 > t1:
            return False
    return True


def _aim_series(measure, probe):
    """[(t, 1, 0 or None)] of an aim measure, one per camera row of the play: `in_arc`, a target on the crosshair's line
    of sight inside a gun's side arc (within `beam` degrees of square to its heading, `reach` cm away, no more than
    `rise` degrees above it); `out_of_arc`, every point of the line of sight clear of every gun's side arcs by `clear`
    degrees; `on_target`, a target on the line of sight within reach. A sample with no gun reads nothing."""
    out = []
    for row in _rows(probe, "camera", 7):
        t, eye, ahead = row[0], row[1:4], _forward(row[4], row[5])
        guns = _actor_rows(probe, measure["guns"], t, ("x", "y", "yaw", "z"))
        if not guns:
            out.append((t, None))
            continue
        if measure["field"] == "out_of_arc":
            floor, s, clear = min(g[3] for g in guns) - AIM_BELOW, 0.0, True
            while clear and s <= AIM_FAR:
                p = [e + s * a for e, a in zip(eye, ahead, strict=True)]
                if p[2] < floor:
                    break
                for gun in guns:
                    across, off = _bearing(gun, p[0], p[1])
                    if across < 100.0 or math.degrees(math.atan2(p[2] - gun[3], across)) > AIM_ABOVE:
                        continue
                    if off < measure["clear"]:
                        clear = False
                        break
                s += AIM_STEP
            out.append((t, 1.0 if clear else 0.0))
            continue
        lowest = min(g[3] for g in guns)
        found, floor = 0.0, lowest - AIM_FOOT
        boxes = (_actor_rows(probe, measure["block"], t, ("x", "y", "z", *EXTENTS)) or []) if measure.get("block") \
            else []
        for foot in _actor_rows(probe, measure["target"], t, ("x", "y", "z")) or []:
            # (the grader) where the line of sight must pass: `above` cm over the foot (its body)
            seen = [foot[0], foot[1], foot[2] + (measure.get("above") or 0.0)]
            along = sum((f - e) * a for f, e, a in zip(seen, eye, ahead, strict=True))
            off_line = _distance(seen, [e + along * a for e, a in zip(eye, ahead, strict=True)])
            if along <= 0 or off_line > measure["hit"] or foot[2] < floor or \
                    (measure.get("lift") is not None and foot[2] > lowest + measure["lift"]) or \
                    any(_through_box(eye, seen, box) for box in boxes):
                continue
            for gun in guns:
                across, off = _bearing(gun, foot[0], foot[1])
                if not measure["reach"][0] <= across <= measure["reach"][1]:
                    continue
                if measure["field"] == "on_target" or (
                        off <= measure["beam"] and math.degrees(math.atan2(foot[2] - gun[3], across)) <= measure["rise"]):
                    found = 1.0
        out.append((t, found))
    return out


def heard_series(field, values):
    """(the grader) [(t, value or None)] of a heard field over the mix's 50 ms blocks ([(t, {loudness,
    peak, band:<Hz>})], in order): loudness, peak and band:<Hz> as read; share:<Hz>, that band's part of the block's
    energy over every band; onsets, 1 where a sound starts (ONSET_RISE in any band over the two blocks before, at
    ONSET_FLOOR or louder, ONSET_GAP apart), else 0."""
    bands = [f"band:{hz}" for hz in tasks.HEARD_BANDS]
    if field.startswith("share:"):
        out = []
        for t, v in values:
            levels = [number(v.get(b)) for b in bands]
            if any(x is None for x in levels):
                out.append((t, None))
                continue
            power = [10 ** (x / 10) for x in levels]
            total = sum(power)
            out.append((t, power[bands.index("band:" + field.split(":", 1)[1])] / total if total > 0 else None))
        return out
    if field != "onsets":
        return [(t, number(v.get(field))) for t, v in values]
    out, last = [], None
    for i, (t, v) in enumerate(values):
        loud = number(v.get("loudness"))
        now = [number(v.get(b)) for b in bands]
        earlier = [[number(values[j][1].get(b)) for b in bands] for j in (i - 1, i - 2) if j >= 0]
        if loud is None or any(x is None for x in now) or len(earlier) < 2 or any(None in e for e in earlier):
            out.append((t, None if loud is None else 0.0))
            continue
        rise = max(n - max(e[k] for e in earlier) for k, n in enumerate(now))
        started = loud >= ONSET_FLOOR and rise >= ONSET_RISE and (last is None or t - last >= ONSET_GAP - 1e-9)
        last = t if started else last
        out.append((t, 1.0 if started else 0.0))
SALVO_GAP = 0.5  # (s) spawns of a `salvos` reading less than this apart are one salvo (grader: checks.SALVO_GAP)


def _placed_spawns(measure, probe):
    """[(t, value or None)] of a spawns measure that reads where or when each actor was spawned (grader
    1.28.0): the spawns `near` keeps, or their salvos, in each sample's interval; a sample without the places the
    plugin lists has no value."""
    near, placed = measure.get("near"), []
    for s in _samples(probe, query_id(needs(measure)[0])):
        listed = s["value"].get("places") if isinstance(s.get("value"), dict) else None
        if not isinstance(listed, list):
            placed.append((s["t"], None))
            continue
        kept = []
        for row in listed:
            if not (isinstance(row, list) and len(row) == 4 and all(
                    isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in row)):
                continue
            if near is not None:
                centre = point_at(near["point"], row[0], probe)
                if centre is None or _distance(row[1:4], centre) > near["radius"]:
                    continue
                base = centre[2] if near.get("z_relative") else 0.0
                if (near.get("z_min") is not None and row[3] < base + near["z_min"]) or \
                        (near.get("z_max") is not None and row[3] > base + near["z_max"]):
                    continue
            kept.append(float(row[0]))
        placed.append((s["t"], kept))
    if measure["field"] == "spawned":
        return [(t, None if kept is None else float(len(kept))) for t, kept in placed]
    out, last = [], None
    for t, kept in placed:
        if kept is None:
            out.append((t, None))
            continue
        starts = 0
        for when in sorted(kept):
            if last is None or when - last >= SALVO_GAP:
                starts += 1
            last = when
        out.append((t, float(starts)))
    return out


def default_agg(measure):
    started = measure["probe"] == "audio" and measure.get("field") in tasks.AUDIO_STARTED
    if measure["probe"] == "heard":
        return measure.get("agg") or ("sum" if measure.get("field") == "onsets" else "mean")
    return measure.get("agg") or ("sum" if measure["probe"] == "spawns" or started else "last")


def _heard_names(measure, probe, since=None):
    """(audio `sounds`, `repeats` or `waves` over the samples `measure` picks, or None; why none): the names of the
    sounds that started in those samples' intervals, in the order they started (each sample's `starts` rows: the plugin
    lists at most 64 a sample and says how many there were); `waves`: how many different recordings they played (each
    row's `waves`, the plugin's since the grader)."""
    (query,) = needs(measure)
    picked = pick([(s["t"], s.get("value")) for s in _samples(probe, query_id(query))], measure, since)
    if not picked:
        return None, f"no samples in the window (the play ended at {fmt(ended(probe))} s)"
    rows = []
    for _, value in picked:
        if not isinstance(value, dict) or not isinstance(value.get("starts"), list):
            return None, "no value in the window (no audio device, or a plugin that lists no starts)"
        listed = [r for r in value["starts"] if isinstance(r, dict)]
        total = value.get("starts_total")
        if value.get("starts_capped") is True or (_count(total) and total > len(listed)):
            return None, "more sounds started than the plugin lists, so their names can't all be read"
        rows += listed
    if measure["field"] == "waves":
        if any(not isinstance(r.get("waves"), list) or not r["waves"] for r in rows):
            return None, "a sound that started played no recording the plugin could name"
        return float(len({w for r in rows for w in r["waves"] if isinstance(w, str)})), None
    if any(r.get("named") is not True or not isinstance(r.get("sound"), str) for r in rows):
        return None, "a sound that started was made at run time (not a saved asset): no name tells it apart"
    names = [r["sound"] for r in sorted(rows, key=lambda r: r["t"] if _count(r.get("t")) else 0.0)]
    if measure["field"] == "sounds":
        return float(len(set(names))), None
    return float(sum(1 for a, b in zip(names, names[1:]) if a == b)), None


def reduce(measure, probe, log=""):
    """A runtime measure of one play as one number, or None when the play measured nothing for it."""
    return measured(measure, probe, log)[0]


def ended(probe):
    """When a play's samples end (s): the probe's own seconds, else its last track or camera row."""
    found = [r[0] for r in _rows(probe, "track", 4) + _rows(probe, "camera", 7)]
    seconds = (probe or {}).get("seconds")
    if isinstance(seconds, int | float) and not isinstance(seconds, bool):
        return float(seconds)
    return max(found, default=0.0)


def all_needs(measure):
    """The plugin queries a runtime measure needs (needs), and those of its `since` event's measure: the play samples
    both at its rate, as the grader plans them since 1.15.0."""
    since = measure.get("since")
    return needs(measure) + (needs(since["measure"]) if since is not None else [])


def probe_inputs(inputs):
    """A play's inputs (tasks.inputs) as the probe plugin reads them: a shot's `when` (the grader) as the
    plugin reads it every frame, {"query": the one query its measure needs (needs, with its id), "field", "of",
    "match", "op", "value", "within"} (within only when set); every other input as it is. None stays None."""
    if not inputs:
        return inputs
    out = []
    for row in inputs:
        if isinstance(row, dict) and isinstance(row.get("when"), dict) and "query" not in row["when"]:
            event = row["when"]
            inner = tasks.measure(event["measure"])
            (query,) = needs(inner)
            when = {"query": {"id": query_id(query), **query}, "field": inner["field"],
                    "of": inner.get("of") or "count", "match": inner.get("match"),
                    "op": event["expect"]["op"], "value": float(event["expect"]["value"])}
            if event.get("within") is not None:
                when["within"] = float(event["within"])
            row = {**row, "when": when}
        out.append(row)
    return out


def selector(measure):
    """A selecting measure's select as the plugin is asked it. A widgets select names `visible` whenever the measure
    matches only the widgets drawn (on_screen: its default, as in the grader since 1.9.0), and never
    otherwise, so a select that matches them drawn or not is asked without the key."""
    select = dict(measure["select"])
    if measure["probe"] == "widgets":
        select.pop("visible", None)
        if on_screen(measure):
            select["visible"] = True
    return select


def on_screen(measure):
    """Whether a widgets measure matches only the widgets drawn: what its select's `visible` says, and when it says
    nothing, every measure but one that reads the `visible` field itself (which is asked of a widget drawn or not)."""
    said = measure["select"].get("visible")
    return said if said is not None else measure.get("field") != "visible"


def map_name(path):
    """A map's own name, as a play's probe file names the map it ended in: /Game/Maps/L_Title?Scenario=1 is L_Title (an
    editor play's UEDPIE_<n>_ prefix left out); "" for none."""
    name = (path or "").split("?", 1)[0].rsplit("/", 1)[-1].rsplit(".", 1)[-1]
    return re.sub(r"^UEDPIE_\d+_", "", name)


def map_unloaded(probe, requested, travels=False):
    """"map X could not be loaded (...)" when a play asked to open map `requested` ended in another map, or in none:
    the game couldn't load it (a map only the reference has, a broken one). None when it ended in that map, when the
    play has no map of its own to ask for, when it travels to other maps by its inputs (`travels`), and when its probe
    file doesn't name a map."""
    if not requested or travels or not isinstance(probe, dict) or not isinstance(probe.get("map"), str):
        return None
    loaded = map_name(probe["map"])
    if loaded.lower() == map_name(requested).lower():
        return None
    ran = f"the game ran {loaded}" if loaded else "the game opened no map"
    return f"map {requested.split('?', 1)[0]} could not be loaded ({ran}; the play ended at {fmt(ended(probe))} s)"


def plugin_said(probe):
    """"; the plugin said: <its first query error>", or "" when it reported none."""
    errors = [str(e) for e in ((probe or {}).get("query_errors") or []) if isinstance(e, str)]
    return f"; the plugin said: {errors[0][:300]}" if errors else ""


SELECTING = ("actors", "widgets", "components")  # the runtime measures that read what their selector matches


def zero_when_none(measure):
    """Whether a selecting measure reads 0 when its selector matches nothing (an answer, like a `count`'s): a `count`,
    and a widgets measure combined by count, any, all or sum (a widget the game hides is matched by nothing, as a
    "not shown" check expects)."""
    return measure.get("field") == "count" or (measure["probe"] == "widgets"
                                               and measure.get("of") in ("count", "any", "all", "sum"))


ZERO_OF = ("count", "any", "all", "sum")  # the `of`s that combine no rows into 0 (combine)


def zero_of_nothing(measure, probe):
    """Whether a selecting measure's 0 of no match in play `probe` is an answer (the grader):
    zero_when_none's measures, and also an actors or components measure combined by count, any, all or sum whose
    selector matched no row in any sample of a play that sampled it. Never when it matched rows with no value."""
    if zero_when_none(measure):
        return True
    if measure["probe"] not in ("actors", "components") or measure.get("of") not in ZERO_OF:
        return False
    try:
        samples = _samples(probe, query_id(needs(measure)[0]))
        return bool(samples) and not any(isinstance(r, dict) for s in samples for r in s.get("rows") or [])
    except MALFORMED:
        return False


def reads_nothing(measure, probe):
    """Why a selecting measure (actors, widgets, components) read nothing in a whole play, its window aside: the plugin
    sampled its query, but its selector matched no row in any sample, or no row it matched had a value for its field
    (for `count`, any row is one). None when it read something; also when the play didn't sample it (no probe file,
    the query never answered: the play's own failure), for a malformed probe file and for every other measure. In the
    reference's play this makes the check a task error (docs/task-check.md): no version of the game can pass it."""
    if measure["probe"] not in SELECTING or not isinstance(probe, dict):
        return None
    try:
        samples = _samples(probe, query_id(needs(measure)[0]))
        if not samples:
            return None
        rows = [r for s in samples for r in s.get("rows") or [] if isinstance(r, dict)]
        field, match = measure.get("field"), measure.get("match")
        if rows and (field == "count" or any(number(field_of(r, field), match) is not None for r in rows)):
            return None
        asked = json.dumps(selector(measure), sort_keys=True)
    except MALFORMED:
        return None
    what = (f"its selector {asked} matched nothing" if not rows else
            f"nothing its selector {asked} matched had a value for {field}")
    return f"{what} in {len(samples)} samples{plugin_said(probe)}"


def well_formed(probe):
    """A play's probe.json as the probe plugin writes it, else None: the game wrote it, so one of another shape reads as
    no probe (as the cloud grader reads it), never an error of the check's own."""
    if not isinstance(probe, dict):
        return None

    def num(value):  # json reads NaN and Infinity too, and integers past a float's range: none is a reading
        try:
            return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)
        except OverflowError:
            return False

    def rows(name):  # the track's and the camera's: lists of numbers
        found = probe.get(name) or []
        return isinstance(found, list) and all(isinstance(row, list) and all(map(num, row)) for row in found)

    def misses():  # inputs_missed: absent (a plugin before it reported misses), else rows of {t, kind, target, why}
        found = probe.get("inputs_missed", [])
        return isinstance(found, list) and all(
            isinstance(row, dict) and num(row.get("t")) and all(isinstance(row.get(k), str) for k in MISSED_TEXT)
            for row in found)

    shots = probe.get("screenshots", [])
    if not (rows("track") and rows("camera") and isinstance(shots, list) and num(probe.get("seconds", 0))
            and num(probe.get("inputs_sent", 0)) and misses()):
        return None
    return probe


MISSED_TEXT = ("kind", "target", "why")  # an inputs_missed row's words, beside its time `t`


def missed(probe):
    """The inputs a play sent that didn't land (probe.json `inputs_missed`: a click no button took, a wheel or mouse
    movement no game viewport received, a touch or a stage nothing took), [{t, kind, target, why}]; [] when every one
    landed; None when it can't say (no probe file, or one written before the plugin reported misses). A named
    screenshot the plugin couldn't write is not one of them: it changed nothing the game did."""
    if not isinstance(probe, dict) or not isinstance(probe.get("inputs_missed"), list):
        return None
    return [r for r in probe["inputs_missed"] if isinstance(r, dict) and r.get("kind") != "shot"]


NOT_SHOWN = "no visible button matches it"  # the plugin's words for a click no button takes (an `optional` click)
DISABLED = "shown but disabled"  # its words for a click whose button is shown disabled (a `disabled` click)
NO_WIDGET = "no visible widget matches it"  # its words for a touch whose widget isn't shown (an `optional` touch)
COVERED = "covered by another control"  # its words for a click on a button something else is drawn over: no option
# excuses it (a player's press there lands on what is over it)
SHOT_WHEN = "shot_when"  # the kind of a missed shot whose event never came (its why: NEVER)


def _marked(i):
    """[(kind, t, widget, optional, disabled)] of one input as sent that says `optional` or `disabled`: a click's
    widget, or each widget a tap or a drag is put on (the grader)."""
    if not isinstance(i, dict) or not isinstance(i.get("t"), int | float) or not (
            i.get("optional") is True or i.get("disabled") is True):
        return []
    if i.get("click") is True and isinstance(i.get("widget"), str):
        widgets, kind = [i["widget"]], "click"
    elif "tap" in i or "drag" in i:
        kind = "tap" if "tap" in i else "drag"
        spots = [i["tap"]] if kind == "tap" else i["drag"] if isinstance(i["drag"], list) else []
        widgets = [s["widget"] for s in spots if isinstance(s, dict) and isinstance(s.get("widget"), str)]
    else:
        return []
    return [(kind, i["t"], w, i.get("optional") is True, i.get("disabled") is True) for w in widgets]


def excused(probe, inputs):
    """`probe` with the misses its play's own clicks, taps and drags allow taken out of `inputs_missed`, as the grader's
    game grader reads a play since 1.14.0 (clicks) and 1.50.3 (taps and drags): an `optional` one no button or widget
    matched, a `disabled` one whose button the plugin found shown but disabled; kept apart under `inputs_excused`. Any
    other miss stays one. `inputs`: the play's inputs as sent (tasks.inputs)."""
    if not isinstance(probe, dict) or not isinstance(probe.get("inputs_missed"), list) or not isinstance(inputs, list):
        return probe
    allowed = [m for i in inputs for m in _marked(i)]
    if not allowed:
        return probe

    def excuse(row):
        return isinstance(row, dict) and any(
            row.get("kind") == kind and abs(row["t"] - t) < 0.05 and row.get("target") == widget and
            ((optional and str(row.get("why")).startswith(NOT_SHOWN if kind == "click" else NO_WIDGET)) or
             (disabled and DISABLED in str(row.get("why"))))
            for kind, t, widget, optional, disabled in allowed)

    rows = probe["inputs_missed"]
    return {**probe, "inputs_missed": [r for r in rows if not excuse(r)],
            "inputs_excused": [r for r in rows if excuse(r)]}


def missed_text(rows, limit=3):
    """Missed inputs in a line: "click New_expedition at 1 s (no visible button matches it, UMG or Slate); ..."."""
    said = []
    for r in rows[:limit]:
        t = r.get("t")
        said.append(f"{r.get('kind')} {r.get('target')} at {fmt(t) if isinstance(t, int | float) else t} s "
                    f"({str(r.get('why'))[:200]})")
    return "; ".join(said) + (f"; and {len(rows) - limit} more" if len(rows) > limit else "")


# What a play or the editor pass wrote is the game's own: a file of the wrong shape reads as nothing, as the cloud
# grader reads it, never as an error that ends the check
MALFORMED = (TypeError, ValueError, KeyError, AttributeError, IndexError, ZeroDivisionError, OverflowError)


def measured(measure, probe, log=""):
    """(a runtime measure of one play as one number, or None; why none): _measured, a malformed probe file none."""
    try:
        return _measured(measure, probe, log)
    except MALFORMED:
        return None, "its probe file was malformed"


def _measured(measure, probe, log=""):
    """(a runtime measure of one play as one number, or None; why none). A play that ended early (quit, crashed,
    never reached the window) has no samples there: "no samples in the window (the play ended at X s)"."""
    if measure["probe"] == "log":
        return float(sum(1 for line in (log or "").splitlines() if re.search(measure["pattern"], line))), None
    if probe is None:
        return None, "no samples in the window (the play wrote no probe file)"
    if measure["probe"] == "ended":  # (the grader) the game's own shutdown, or its time ran out
        how = probe.get("ended")
        if how not in ("shutdown", "time"):
            return None, "the play recorded no ending (it crashed, or ended some other way)"
        if measure["field"] == "quit":
            return (1.0 if how == "shutdown" else 0.0), None
        return (ended(probe), None) if how == "shutdown" else (None, "the play ran to its time: it never quit")
    if measure["probe"] == "track":
        return track_value(measure, probe)
    if measure["probe"] == "agree":
        return agree_value(measure, probe)
    if measure["probe"] == "contact":
        return contact_value(measure, probe)
    since = None
    if measure.get("since") is not None:  # its window and `at` count from its event; no event, no value
        since, why = event_time(measure["since"], probe)
        if since is None:
            return None, why
    if measure["probe"] == "audio" and measure.get("field") in tasks.AUDIO_NAMED:
        return _heard_names(measure, probe, since)
    picked = pick(series(measure, probe), measure, since)
    if not picked:
        return None, f"no samples in the window (the play ended at {fmt(ended(probe))} s)"
    value = aggregate([v for _, v in picked], default_agg(measure))
    if value is not None:
        return value, None
    errors = [str(e) for e in (probe.get("query_errors") or []) if isinstance(e, str)]
    said = f"; the plugin said: {errors[0][:300]}" if errors else ""
    return None, f"no value in the window (nothing it selects was measured){said}"


# -- (c) the colour pipeline --------------------------------------------------------------------------------------------


def _mul(m, v):
    return [sum(m[i][j] * v[j] for j in range(3)) for i in range(3)]


def _matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


SRGB_TO_XYZ = [[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
               [0.0193339, 0.1191920, 0.9503041]]
XYZ_TO_SRGB = [[3.2404542, -1.5371385, -0.4985314], [-0.9692660, 1.8760108, 0.0415560],
               [0.0556434, -0.2040259, 1.0572252]]
BRADFORD = [[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]]
BRADFORD_INV = [[0.9869929, -0.1470543, 0.1599627], [0.4323053, 0.5183603, 0.0492912],
                [-0.0085287, 0.0400428, 0.9684867]]


def _planckian_uv(temp):
    u = (0.860117757 + 1.54118254e-4 * temp + 1.28641212e-7 * temp * temp) / \
        (1.0 + 8.42420235e-4 * temp + 7.08145163e-7 * temp * temp)
    v = (0.317398726 + 4.22806245e-5 * temp + 4.20481691e-8 * temp * temp) / \
        (1.0 - 2.89741816e-5 * temp + 1.61456053e-7 * temp * temp)
    return u, v


def _uv_xy(u, v):
    d = 2 * u - 8 * v + 4
    return 3 * u / d, 2 * v / d


def _daylight_xy(temp):
    temp *= 1.4388 / 1.438
    k = 1.0 / temp
    if temp <= 7000:
        x = 0.244063 + (0.09911e3 + (2.9678e6 - 4.6070e9 * k) * k) * k
    else:
        x = 0.237040 + (0.24748e3 + (1.9018e6 - 2.0064e9 * k) * k) * k
    return x, -3 * x * x + 2.87 * x - 0.275


def white_xy(temp, tint):
    """The white point of a white balance (temperature K, tint), as the engine's post-process shader computes it: the
    daylight locus (the Planckian below 4000 K), moved along the isotherm by the tint."""
    temp = min(max(float(temp), 1500.0), 15000.0)
    u, v = _planckian_uv(temp)
    base = _uv_xy(u, v)
    white = base if temp < 4000 else _daylight_xy(temp)
    ud = (-1.13758118e9 - 1.91615621e6 * temp - 1.53177 * temp * temp) / \
        (1.41213984e6 + 1189.62 * temp + temp * temp) ** 2
    vd = (1.97471536e9 - 705674.0 * temp - 308.607 * temp * temp) / (6.19363586e6 - 179.456 * temp + temp * temp) ** 2
    norm = math.hypot(ud, vd) or 1.0
    ud, vd = ud / norm, vd / norm
    moved = _uv_xy(u - vd * tint * 0.05, v + ud * tint * 0.05)
    return white[0] + moved[0] - base[0], white[1] + moved[1] - base[1]


def _xy_xyz(x, y):
    return [x / y, 1.0, (1 - x - y) / y]


def white_balance(temp, tint, kind="white_balance"):
    """The linear sRGB matrix of a white balance. Relative to the engine's neutral (6500 K, tint 0), so the default
    settings are exactly the identity. "white_balance" (the engine's default): a light of `temp` is made white, so a
    low temperature cools the image; "color_temperature" the other way."""
    src, dst = white_xy(temp, tint), white_xy(6500.0, 0.0)
    if kind == "color_temperature":
        src, dst = dst, src
    s, d = _mul(BRADFORD, _xy_xyz(*src)), _mul(BRADFORD, _xy_xyz(*dst))
    scale = [[d[0] / s[0], 0, 0], [0, d[1] / s[1], 0], [0, 0, d[2] / s[2]]]
    adapt = _matmul(BRADFORD_INV, _matmul(scale, BRADFORD))
    return _matmul(XYZ_TO_SRGB, _matmul(adapt, SRGB_TO_XYZ))


def _luma(rgb):
    return sum(a * b for a, b in zip(LUMA, rgb, strict=True))


def _vec4(settings, key, default):
    found = settings.get(key)
    if isinstance(found, list) and len(found) in (3, 4) and all(isinstance(v, int | float) for v in found):
        return [float(v) for v in found] + ([default] if len(found) == 3 else [])
    return [default] * 4


def _rgb(found):
    if isinstance(found, list) and len(found) >= 3 and all(isinstance(v, int | float) for v in found[:3]):
        return [max(0.0, float(v)) for v in found[:3]]
    return None


def colour(settings):
    """A neutral grey (0.18) lit by the key light's colour (the sun's lit_color, else its colour, else the sky light's;
    its luminance taken out, so only its hue counts), through white balance and the global saturation, contrast, gamma,
    gain and offset (the engine's ColorCorrect, in linear sRGB): {grey, cast, warmth, tint, saturation, contrast}.
    `settings` is the plugin's grading value."""
    settings = settings if isinstance(settings, dict) else {}
    sun = settings.get("sun") if isinstance(settings.get("sun"), dict) else {}
    sky = settings.get("sky") if isinstance(settings.get("sky"), dict) else {}
    light = _rgb(sun.get("lit_color")) or _rgb(sun.get("color")) or _rgb(sky.get("color")) or [1.0, 1.0, 1.0]
    luma = _luma(light)
    rgb = [GREY * c / luma for c in light] if luma > 0 else [GREY] * 3
    temp = settings.get("white_temp", 6500.0)
    tint = settings.get("white_tint", 0.0)
    kind = settings.get("temperature_type", "white_balance")
    if isinstance(temp, int | float) and isinstance(tint, int | float):
        rgb = _mul(white_balance(temp, tint, kind), rgb)
    sat, con = _vec4(settings, "saturation", 1.0), _vec4(settings, "contrast", 1.0)
    gamma, gain = _vec4(settings, "gamma", 1.0), _vec4(settings, "gain", 1.0)
    offset = _vec4(settings, "offset", 0.0)
    luma = _luma(rgb)
    rgb = [max(0.0, luma + (c - luma) * sat[i] * sat[3]) for i, c in enumerate(rgb)]
    rgb = [(c / GREY) ** (con[i] * con[3]) * GREY for i, c in enumerate(rgb)]
    rgb = [c ** (1.0 / max(1e-6, gamma[i] * gamma[3])) for i, c in enumerate(rgb)]
    rgb = [max(0.0, c * gain[i] * gain[3] + offset[i] + offset[3]) for i, c in enumerate(rgb)]
    grey = _luma(rgb)
    over = grey if grey > 1e-9 else 1e-9
    return {"grey": grey, "cast": (max(rgb) - min(rgb)) / over, "warmth": (rgb[0] - rgb[2]) / over,
            "tint": (rgb[1] - (rgb[0] + rgb[2]) / 2) / over, "saturation": sum(sat[:3]) / 3 * sat[3],
            "contrast": sum(con[:3]) / 3 * con[3]}


# -- (d) the editor pass --------------------------------------------------------------------------------------------------


def _asset_json(measure):
    """An asset measure as the editor script reads it: its set fields only."""
    return {k: v for k, v in measure.items() if v is not None}


def editor_id(measure):
    return "a" + _hash(_asset_json(measure))


def editor_items(task):
    """[(id, measure as JSON)] of the task's asset measures, each once, by a stable id."""
    seen = {}
    for check in probes(task):
        if check["measure"]["probe"] == "asset":
            seen.setdefault(editor_id(check["measure"]), _asset_json(check["measure"]))
    return sorted(seen.items())


EDITOR_SCRIPT = r'''# The task checker's editor pass (game-factory docs/task-check.md): every asset measure of the project, as saved.
import fnmatch
import json
import math
import os
import re

import unreal

MEASURES = json.loads(%(measures)r)
NONCE = %(nonce)r
OUT = %(out)r
DEFAULT_MATERIALS = ("WorldGridMaterial", "DefaultMaterial", "DefaultLitMaterial", "DefaultDeferredDecalMaterial")
CLASSES = {}


def snake(name):
    if re.match(r"^b[A-Z]", name):
        name = name[1:]
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name).lower()


def read(obj, name):
    for candidate in (name, snake(name)):
        try:
            return obj.get_editor_property(candidate)
        except Exception:
            pass
    raise KeyError("no property " + name + " on " + type(obj).__name__)


def component(actor, name):
    for found in actor.get_components_by_class(unreal.ActorComponent):
        cls = found.get_class().get_name()
        if found.get_name() == name or cls in (name, name + "Component"):
            return found
    return None


def step(obj, part, actor=None):
    m = re.match(r"^(\w+)(?:\[(\d+)\])?$", part)
    name, index = m.group(1), m.group(2)
    try:
        value = read(obj, name)
    except KeyError:
        value = component(actor, name) if actor is not None else None
        if value is None:
            raise
    if index is not None:
        items = list(value) if value is not None else []
        value = items[int(index)] if int(index) < len(items) else None
    return value


def path_value(obj, path, actor=None):
    value = obj
    for i, part in enumerate(path.split(".")):
        if value is None:
            return None
        value = step(value, part, actor if i == 0 else None)
    return value


def plain(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, unreal.EnumBase):
        return float(value.value)
    if isinstance(value, (str, unreal.Name, unreal.Text)):
        return str(value)
    if isinstance(value, unreal.Object):
        return 1.0
    return None


def resolve(name):
    if name not in CLASSES:
        found = None
        native = getattr(unreal, name, None)
        if native is not None and hasattr(native, "static_class"):
            found = native.static_class()
        elif name.endswith("_C"):
            registry = unreal.AssetRegistryHelpers.get_asset_registry()
            for data in registry.get_assets_by_class(unreal.TopLevelAssetPath("/Script/Engine", "Blueprint"), True):
                if str(data.asset_name) == name[:-2]:
                    found = unreal.load_class(None, str(data.package_name) + "." + name)
                    break
        CLASSES[name] = found
    return CLASSES[name]


def selected(actor, select):
    if "class" in select:
        target = resolve(select["class"])
        own = actor.get_class()
        if own.get_name() != select["class"] and (target is None
                                                   or not unreal.MathLibrary.class_is_child_of(own, target)):
            return False
    if "tag" in select and not actor.actor_has_tag(select["tag"]):
        return False
    if "name" in select and not (fnmatch.fnmatchcase(actor.get_name(), select["name"])
                                 or fnmatch.fnmatchcase(actor.get_actor_label(), select["name"])):
        return False
    if "near" in select:
        here, there = actor.get_actor_location(), select["near"]["point"]["xyz"]
        if math.sqrt((here.x - there[0]) ** 2 + (here.y - there[1]) ** 2 + (here.z - there[2]) ** 2) \
                > select["near"]["radius"]:
            return False
    return True


def is_default(material):
    if material is None:
        return True
    base = material.get_base_material() if hasattr(material, "get_base_material") else material
    return base is None or (base.get_path_name().startswith("/Engine/") and base.get_name() in DEFAULT_MATERIALS)


def slots(found):
    return [found.get_material(i) for i in range(found.get_num_materials())]


def actor_rows(actor, field, match):
    label = actor.get_actor_label()
    meshes = list(actor.get_components_by_class(unreal.MeshComponent))
    if field == "count":
        return [{"name": label, "value": 1.0}]
    if field == "material_default":
        bad = any(not slots(m) or any(is_default(s) for s in slots(m)) for m in meshes)
        return [{"name": label, "value": 1.0 if bad else 0.0}]
    if field.startswith("material:"):
        prop, rows = field.split(":", 1)[1], []
        for m in meshes:
            for s in slots(m):
                value = None
                for owner in (s, s.get_base_material() if s is not None else None):
                    if owner is None:
                        continue
                    try:
                        value = plain(read(owner, prop))
                        break
                    except KeyError:
                        continue
                rows.append({"name": label + "/" + m.get_name(), "value": value})
        return rows
    if field == "mesh_collision":
        rows = []
        for m in actor.get_components_by_class(unreal.StaticMeshComponent):
            mesh = m.get_editor_property("static_mesh")
            has = False
            if mesh is not None:
                try:
                    count = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem).get_simple_collision_count(mesh)
                except Exception:
                    count = unreal.EditorStaticMeshLibrary.get_simple_collision_count(mesh)
                body = mesh.get_editor_property("body_setup")
                flag = body.get_editor_property("collision_trace_flag") if body is not None else None
                has = count > 0 or flag == unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE
            rows.append({"name": label + "/" + m.get_name(), "value": 1.0 if has else 0.0})
        return rows
    try:
        value = plain(path_value(actor, field[5:], actor))
    except (KeyError, IndexError):  # this actor hasn't the component or the property: no value
        value = None
    return [{"name": label, "value": value}]


def measure(m):
    if "asset" in m:
        asset = unreal.load_asset(m["asset"])
        if asset is None:
            return {"error": "no asset " + m["asset"]}
        return {"value": plain(path_value(asset, m["field"][5:]))}
    world = unreal.EditorLoadingAndSavingUtils.load_map(m["map"])
    if world is None:
        return {"error": "no map " + m["map"]}
    actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor)
    rows = []
    for actor in actors:
        if selected(actor, m["select"]):
            rows += actor_rows(actor, m["field"], m.get("match"))
    return {"rows": rows}


results = {}
for mid, m in MEASURES.items():
    try:
        results[mid] = measure(m)
    except Exception as e:
        results[mid] = {"error": (type(e).__name__ + ": " + str(e))[:300]}
line = json.dumps({"nonce": NONCE, "measures": results}, sort_keys=True)
try:
    os.makedirs(os.path.dirname(os.path.join(unreal.Paths.project_dir(), OUT)), exist_ok=True)
    with open(os.path.join(unreal.Paths.project_dir(), OUT), "w", encoding="utf-8") as f:
        f.write(line)
except Exception as e:
    unreal.log_warning("probes: couldn't write " + OUT + ": " + str(e))
print(%(marker)r + " " + line)
'''


def editor_script(items, nonce):
    """The editor pass's Python script for `items` ([(id, measure JSON)]): evaluates each with the `unreal` module and
    writes {"nonce", "measures": {id: {"value"} | {"rows": [{name, value}]} | {"error"}}} to EDITOR_FILE in the project
    and as one line, after MARKER, to its output. `nonce` (the checker's, unknown to the project) marks the real one."""
    return EDITOR_SCRIPT % {"measures": json.dumps(dict(items), sort_keys=True), "nonce": nonce, "out": EDITOR_FILE,
                            "marker": MARKER}


def editor_results(output, file=None, nonce=None):
    """{id: result} from the editor pass: its file's contents (bytes) when it wrote one, else the last MARKER line of
    its output, whichever carries `nonce`; None when neither does."""
    candidates = []
    if file is not None:
        candidates.append(file.decode("utf-8", errors="replace") if isinstance(file, bytes) else file)
    for line in reversed((output or "").splitlines()):
        at = line.find(MARKER + " ")
        if at >= 0:
            candidates.append(line[at + len(MARKER) + 1:])
    for text in candidates:
        try:
            found = json.loads(text)
        except ValueError:
            continue
        if isinstance(found, dict) and found.get("nonce") == nonce and isinstance(found.get("measures"), dict):
            return found["measures"]
    return None


def reduce_asset(measure, result):
    """(number or None, why none) of an asset measure from its editor result; a malformed one none."""
    try:
        return _reduce_asset(measure, result)
    except MALFORMED:
        return None, "the editor pass's result was malformed"


def _reduce_asset(measure, result):
    if not isinstance(result, dict):
        return None, "the editor pass gave nothing for it"
    if "error" in result:
        return None, f"the editor couldn't measure it: {str(result['error'])[:200]}"
    if measure.get("asset") is not None:
        value = angled(measure, number(result.get("value"), measure.get("match")))
        return value, None if value is not None else "the property has no number"
    rows = [r for r in result.get("rows") or [] if isinstance(r, dict)]
    if measure["field"] == "count":
        return float(len(rows)), None
    value = combine([angled(measure, number(r.get("value"), measure.get("match"))) for r in rows], measure["of"])
    return value, None if value is not None else "no selected actor has a value"


def fmt(value):
    return "nothing" if value is None else f"{value:.6g}"


UP, METRES = 2, 0.01


def track_value(measure, probe, up=UP, scale=METRES):
    """(a track measure as one number, or None; why none), as the Unreal grader reads one (game_grader.tracks): each
    object's frames (a sample's rows: {name, frames [[t, x, y, z, vx, vy, vz, contacts, input]]}, its gravity in m/s^2)
    reduced, then combined over the objects by `of`. A Unity track is in metres already."""
    bodies, gravity = {}, None
    for s in _samples(probe, query_id(needs(measure)[0])):
        g = s.get("gravity")
        if isinstance(g, int | float) and not isinstance(g, bool) and math.isfinite(g) and g > 0:
            gravity = g * scale
        for r in s.get("rows") or []:
            if isinstance(r, dict) and isinstance(r.get("name"), str) and isinstance(r.get("frames"), list):
                bodies.setdefault(r["name"], []).extend(r["frames"])
    if not bodies:
        return None, "no object followed (its select matched nothing, or the play took no sample)"
    reducer = measure["reduce"]
    if gravity is None and reducer in ("free_fall", "energy_gain"):
        return None, "the play told no gravity"
    window = measure.get("window")
    values = []
    for rows in bodies.values():
        frames = tracks.frames(rows, up, scale)
        if window is not None:
            frames = [f for f in frames if window[0] <= f["t"] <= window[1]]
        value = tracks.reduce(reducer, frames, gravity, settle=measure.get("settle", 1.0),
                              noise=measure.get("noise", 0.002) * scale, allow=measure.get("allow") or (),
                              depth=tracks.SINK if measure.get("depth") is None else measure["depth"] * scale)
        if value is None:
            if reducer == "unsupported_at_rest":
                return None, "a followed object has fewer than 3 valid frames in the window, or no support read"
            return None, "a followed object has fewer than 3 valid frames in the window"
        values.append(value * {"still_after": 1 / scale, "energy_gain": 1 / (scale * scale)}.get(reducer, 1.0))
    if not values:
        return None, "no object was followed for 3 frames or more in the window"
    of = measure.get("of", "max")
    return (max(values) if of == "max" else min(values) if of == "min" else sum(values) / len(values)), None


def agree_value(measure, probe):
    """(an agree measure's share of agreeing samples, or None; why none): a's series and b's, sample by sample, a's
    samples inside the window."""
    a, b = series(measure["a"], probe), series(measure["b"], probe)
    found = tracks.agree_series(a, b, measure["tolerance"], measure.get("lag", 0), measure.get("window"))
    if found is None:
        return None, f"no samples in the window (the play ended at {fmt(ended(probe))} s)"
    return found, None


def contact_value(measure, probe, scale=0.01):
    """(a contact measure as one number in the engine's units (cm), or None; why none), as the grader reads
    one (game_grader.contacts): each a body's frames (a sample's rows: {name, frames [[t, depth, size, gap, tunnel,
    step]]}) reduced, then combined over the bodies by `of` (max; min for gap_at)."""
    bodies = {}
    for s in _samples(probe, query_id(needs(measure)[0])):
        for r in s.get("rows") or []:
            if isinstance(r, dict) and isinstance(r.get("name"), str) and isinstance(r.get("frames"), list):
                bodies.setdefault(r["name"], []).extend(r["frames"])
    if not bodies:
        return None, "no body read (its a select matched nothing, or the play took no sample)"
    field, near = measure["field"], None
    if field == "gap_at":
        at, why = event_time(measure["since"], probe)
        if at is None:
            return None, why
        near = contacts.around(at, [t for t, _ in series(measure["since"]["measure"], probe)])
    window, values = measure.get("window"), []
    for name, rows in bodies.items():
        found = contacts.frames(rows, scale)
        if not found:
            return None, f"body {name}'s contact frames are unreadable"
        if window is not None:
            found = [f for f in found if window[0] <= f["t"] <= window[1]]
        value = contacts.reduce(field, found, near)
        if value is not None:
            values.append(value if field == "tunnel" else value / scale)
    if not values:
        return None, ("no body was within reach of b around its event" if field == "gap_at"
                      else "no body was read in the window")
    return contacts.combine(values, measure.get("of") or ("min" if field == "gap_at" else "max")), None
