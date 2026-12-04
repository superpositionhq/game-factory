"""Per-tick tracks of bodies and what they are reduced to (game grader 1.52.0; docs/planning/2026-12-03_verifier-strength/
decisions.md, WP2): the reducers every engine's `track` measure uses, and `agree`, which relates two measures of one
play over time. Only the standard library: an exported folder carries it.

A track is the list of one body's frames during a play, one per tick of the game's clock: (t, position, velocity,
contacts, input). Each engine's plugin reads them in its own axes and units; `frames` turns a query's samples into
frames in metres with the up axis last (z), so the reducers are one code for every engine:

- free_fall: the largest error, as a share of g, of the body's vertical acceleration from -g over its airborne frames
  in runs of AIRBORNE or more, the first and last EDGE frames of each run left out (a contact's start and end). A frame
  is airborne when the body is unsupported, the play sends no input and its place changes (faster than STILL_SPEED). Unsupported:
  it touches no collision but the other bodies the measure follows, and none of those touches any either (a stack of
  followed bodies flying together is airborne, one riding a car or lying on the floor is not); a frame of the plugin's
  first form (without that column) is unsupported when it touches nothing. 0 for a body never airborne. A canned fall at
  constant speed, or one damped to a crawl, reads near 1; a body with no collision lying still is never airborne.
- energy_gain: the largest rise of mechanical energy per kg (J/kg: m^2/s^2) between a frame and a later one with no
  input and no push between them (pushed: it touches something that moved that tick, such as a second body landing on
  it or a car it rides). A passive body never gains energy; a scripted bounce that keeps its height reads above 0. A
  rise smaller than RISE_FLOOR of what the body ever had is the engine's own noise and reads 0.
- still_after: the largest distance (m) the body moves from where it is `settle` seconds after its last disturbance (the
  last frame with input or a change in its contact count) to the play's end; a move that returns within RECOVER frames
  is excused (a solver's one-frame slip). A body that creeps or drifts reads above 0; inf when it never settled within
  the play (its check fails, and an exercise minimum says why).
- jitter: how many frames are visible shaking: on any axis, in a run of SHAKE or more second differences of position in a
  row, each above `noise` (m) and reversing the one before. A fall, a slide or a bounce reads 0.
- unsupported_at_rest (game grader 1.54.0, WP7): the time (s) the body spends at rest (slower than REST_SPEED, no
  input, for more than RECOVER frames in a row) without support: held in place by the game (kinematic, frozen, its
  gravity off or its fall locked; not simulated at all), pinned by a constraint to the world or to something held,
  with nothing under it (no point of its underside within REACH of another collider that blocks it), its centre of
  mass more than EDGE_OUT outside what holds it up (the hull of those points), or sunk into another collider deeper
  than `depth`. An unsupported run of RECOVER frames or fewer is excused. `allow` lifts "held" or "pinned" for a task
  whose instruction asks for a body held or hung in place. Its frames carry four more fields: the plugin reads them
  only for this reducer's query.
- agree: the share of sample pairs where series a equals series b within `tolerance`, b read `lag` samples later (a
  HUD number and the state it shows). A sample either side read nothing for counts as a disagreement."""

import math

REDUCERS = ("free_fall", "energy_gain", "still_after", "jitter", "unsupported_at_rest")
AIRBORNE = 5  # frames in a row a body is airborne, at least, for its acceleration to be read
EDGE = 1  # frames left out at each end of an airborne run (where contact starts or ends)
RECOVER = 3  # frames within which a move that comes back is excused (still_after)
RISE_FLOOR = 0.01  # a rise of energy under this share of the most the body had is the engine's noise (energy_gain)
STILL_NOISE = 0.002  # m: a move this small is no move (still_after's return)
SHAKE = 4  # second differences in a row, each reversing the one before, that are shaking (jitter)
STILL_SPEED = 0.05  # m/s: a body slower than this isn't in flight (free_fall)
REST_SPEED = 0.02  # m/s: a body slower than this is at rest (unsupported_at_rest)
REACH = 0.01  # m: a point of a body's underside this near another collider below it is held up by it (the plugins')
EDGE_OUT = 0.01  # m: a centre of mass this far outside the hull of its support points is still held (a narrow edge)
SINK = 0.02  # m: the default depth a body may sit in another collider (an engine's resting slop is up to 2 cm)
ALLOW = ("held", "pinned")  # what an unsupported_at_rest measure may allow


def frames(rows, up, scale):
    """[{t, pos, vel, contacts, input, supported, pushed}] of one body's raw frames `rows` ([t, x, y, z, vx, vy, vz,
    contacts, input, wx, wy, wz, mass, supported, pushed], in the engine's own axes and units; a row of the plugin's first
    form ends at mass), in metres with the up axis last: `up` is the index (0, 1, 2) of the engine's up axis, `scale` the
    metres in one of its units (Unreal 0.01, Godot and Unity 1). A first-form row is supported when it touches anything
    and never pushed. Support queries append held, pinned, support and sink. Any malformed row makes it unreadable."""
    out = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 9 or not all(
            isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in row[:9]
        ) or row[7] < 0 or row[7] != int(row[7]) or row[8] not in (0, 1):
            return []  # incomplete or corrupt evidence must not become a passing shorter track
        order = [i for i in range(3) if i != up] + [up]
        pos = [row[1 + i] * scale for i in order]
        vel = [row[4 + i] * scale for i in order]
        later = row[13:15] if len(row) == 15 or len(row) >= 19 else None
        if later is not None and any(v not in (0, 1) or isinstance(v, bool) for v in later):
            return []
        out.append({"t": float(row[0]), "pos": pos, "vel": vel, "contacts": int(row[7]), "input": bool(row[8]),
                    "supported": bool(later[0]) if later is not None else int(row[7]) > 0,
                    "pushed": bool(later[1]) if later is not None else False})
        if len(row) == 17 or len(row) >= 19:
            out[-1]["rest"] = _rest(row[-4:], scale)
    out.sort(key=lambda f: f["t"])
    if any(a["t"] >= b["t"] for a, b in zip(out, out[1:])):
        return []
    return out


def _supported(row):
    return row["supported"] if "supported" in row else row["contacts"] > 0


def _moving(track, i):
    """Whether the body moves at frame i: its place changes faster than STILL_SPEED to the next frame or from the one
    before (a body moved by script reports no velocity of its own)."""
    for j, k in ((i, i + 1), (i - 1, i)):
        if 0 <= j and k < len(track) and track[k]["t"] > track[j]["t"]:
            if math.dist(track[j]["pos"], track[k]["pos"]) / (track[k]["t"] - track[j]["t"]) > STILL_SPEED:
                return True
    return False


def _rest(fields, scale):
    """A support row's [held, pinned, support, sink] as {held, pinned, support, sink} in metres; None when any is not a
    number (the tick it was not read), support None for -1 (nothing under the body)."""
    if not all(isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in fields):
        return None
    held, pinned, support, sink = fields
    return {"held": bool(held), "pinned": bool(pinned), "support": None if support < 0 else support * scale,
            "sink": max(0.0, sink * scale)}


def unsupported(row, allow=(), depth=SINK):
    """Why a frame's body is not held up as it rests ("held", "pinned", "nothing under it", "outside its support",
    "sunk", "unread"), or None when it is."""
    rest = row.get("rest")
    if rest is None:
        return "unread"
    if rest["held"] and "held" not in allow:
        return "held"
    if rest["pinned"] and "pinned" not in allow:
        return "pinned"
    if rest["support"] is None:
        return "nothing under it"
    if rest["support"] > EDGE_OUT:
        return "outside its support"
    if rest["sink"] > depth:
        return "sunk"
    return None


def _speed(track, i):
    """A frame's speed (m/s): the smaller of the velocity the engine reports and how far it moved since the frame
    before (a frozen body may keep reporting the velocity it had)."""
    told = math.hypot(*track[i]["vel"])
    if i == 0:
        return told
    a, b = track[i - 1], track[i]
    return min(told, math.dist(a["pos"], b["pos"]) / (b["t"] - a["t"]))


def unsupported_at_rest(track, allow=(), depth=SINK):
    """The seconds a body spends at rest and unsupported (unsupported), runs of RECOVER frames or fewer excused; a
    frame at rest is one in a run of more than RECOVER frames slower than REST_SPEED (_speed) with no input. A tick the plugin
    could not read is unsupported: a body the probe cannot see held up is not held up."""
    still = [not r["input"] and _speed(track, i) < REST_SPEED for i, r in enumerate(track)]
    rest = [False] * len(track)
    i = 0
    while i < len(track):
        j = i
        while j < len(track) and still[j]:
            j += 1
        if j - i > RECOVER:
            rest[i:j] = [True] * (j - i)
        i = max(j, i + 1)
    total, i = 0.0, 0
    while i < len(track):
        j = i
        while j < len(track) and rest[j] and unsupported(track[j], allow, depth):
            j += 1
        if j - i > RECOVER:
            total += track[min(j, len(track) - 1)]["t"] - track[i]["t"]  # to the next frame, or the last
        i = max(j, i + 1)
    return total


def _airborne_runs(track):
    run = []
    for i, row in enumerate(track):
        if not _supported(row) and not row["input"] and _moving(track, i):
            run.append(row)
            continue
        if len(run) >= AIRBORNE:
            yield run
        run = []
    if len(run) >= AIRBORNE:
        yield run


def free_fall(track, g):
    """The largest share-of-g error of a body's vertical acceleration from -g over its airborne frames; 0 when it is
    never airborne long enough to read."""
    worst = 0.0
    for run in _airborne_runs(track):
        run = run[EDGE:len(run) - EDGE]
        for a, b, c in zip(run, run[1:], run[2:]):
            h1, h2 = b["t"] - a["t"], c["t"] - b["t"]
            if h1 <= 0 or h2 <= 0:
                continue
            acc = 2 * ((c["pos"][2] - b["pos"][2]) / h2 - (b["pos"][2] - a["pos"][2]) / h1) / (h1 + h2)
            worst = max(worst, abs(acc + g) / g)
    return worst


def energy(row, g):
    """A frame's mechanical energy per kg (J/kg): kinetic and potential, above the play's own zero."""
    return 0.5 * sum(v * v for v in row["vel"]) + g * row["pos"][2]


def energy_gain(track, g):
    """The largest rise of energy per kg between a frame and a later one with no input and no push between them, under
    the engine's noise read as 0."""
    worst, low, most = 0.0, None, 0.0
    if not track:
        return 0.0
    base = min(energy(r, g) for r in track)
    for row in track:
        if row["input"] or row.get("pushed"):
            low = None
            continue
        e = energy(row, g) - base
        most = max(most, e)
        low = e if low is None else min(low, e)
        worst = max(worst, e - low)
    return worst if worst > RISE_FLOOR * most else 0.0


def still_after(track, settle):
    """The largest distance a body moves from its rest place, `settle` s after its last disturbance; a move that comes
    back within RECOVER frames excused; inf when it never settled within the play."""
    last = track[0]["t"] if track else 0.0
    for a, b in zip(track, track[1:]):
        if b["input"] or a["contacts"] != b["contacts"]:
            last = b["t"]
    rest = [r for r in track if r["t"] >= last + settle]
    if not rest:
        return math.inf
    home = rest[0]["pos"]
    away = [math.dist(home, r["pos"]) for r in rest]
    worst, i = 0.0, 0
    while i < len(away):
        if away[i] <= STILL_NOISE:
            i += 1
            continue
        j = i
        while j < len(away) and away[j] > STILL_NOISE:
            j += 1
        if j - i > RECOVER or j == len(away):  # a move that stayed away, or never came back before the play ended
            worst = max(worst, max(away[i:j]))
        i = j
    return worst


def jitter(track, noise):
    """Frames of visible shaking: on any axis, frames in a run of SHAKE or more second differences in a row, each above
    `noise` (m) and of the sign opposite to the one before. A fall (gravity alone is above any visible noise at 30
    ticks a second), a slide and a bounce (one impact: a single reversal) never make such a run; a body shaken back and
    forth by script makes one as long as the shaking."""
    frames_shaking = 0
    for k in range(3):
        run, prev = 0, 0.0
        for a, b, c in zip(track, track[1:], track[2:]):
            d2 = c["pos"][k] - 2 * b["pos"][k] + a["pos"][k]
            if abs(d2) <= noise:
                run, prev = 0, 0.0
                continue
            run = run + 1 if prev and (d2 > 0) != (prev > 0) else 1
            prev = d2
            if run >= SHAKE:
                frames_shaking += 1
    return float(frames_shaking)


def reduce(reducer, track, g, settle=1.0, noise=0.002, allow=(), depth=SINK):
    """One body's track as its reducer's number (REDUCERS); None for a track with fewer than 3 frames, or, for
    unsupported_at_rest, one whose frames carry no support fields (a query that did not read them)."""
    if len(track) < 3:
        return None
    if reducer == "unsupported_at_rest":
        return unsupported_at_rest(track, allow, depth) if all("rest" in r for r in track) else None
    if reducer == "free_fall":
        return free_fall(track, g)
    if reducer == "energy_gain":
        return energy_gain(track, g)
    if reducer == "still_after":
        return still_after(track, settle)
    if reducer == "jitter":
        return jitter(track, noise)
    raise ValueError(f"no track reducer {reducer}")


def agree(a, b, tolerance=0.0, lag=0):
    """The share of pairs (a's value, b's value `lag` samples later) that are equal within `tolerance`; None when there
    is no pair (the play took fewer samples than the lag)."""
    pairs = list(zip(a, b[lag:]))
    if not pairs or not any(x is not None for x, _ in pairs) or not any(y is not None for _, y in pairs):
        return None
    return sum(1 for x, y in pairs if x is not None and y is not None and abs(x - y) <= tolerance) / len(pairs)


def agree_series(a, b, tolerance=0.0, lag=0, window=None):
    """Align by sample time before applying lag; a missing tick is not silently paired with a later tick.

    Missing values in a partly read series disagree. A wholly unread side is not measured. The lag can read beyond
    the window, which restricts a's times only. The final lag ticks have no later partner and are left out.
    """
    left, right = dict(a), dict(b)
    times = sorted(left.keys() | right.keys())
    pairs = [(left.get(t), right.get(times[i + lag])) for i, t in enumerate(times)
             if i + lag < len(times) and (window is None or window[0] <= t <= window[1])]
    return agree([x for x, _ in pairs], [y for _, y in pairs], tolerance)
