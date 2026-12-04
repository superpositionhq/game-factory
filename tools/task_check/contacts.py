"""What two sets of bodies do where they meet, read every tick (game grader 1.53.0; docs/planning/2026-12-03_verifier-
strength/decisions.md, WP5): the reducers every engine's `contact` measure uses. Only the standard library: an exported
folder carries it.

A contact query follows the bodies its `a` select matches (at most BODIES at once) and, every tick of the game's clock,
reads each one against `b` (the bodies another select matches, or every static collision): one frame
[t, depth, size, gap, tunnel, step] per body and tick, in the engine's own units, which `frames` turns into metres:

- depth: how far its shape is sunk into a `b` shape (the deepest pair), 0 when none overlaps. Its shape is its collision
  as the game made it, read even with its collision turned off; a body with no collision shape at all (one the game
  makes solid by its own code) is read by each drawn part's box, turned with it.
- size: its own smallest extent (what a share of its size is measured against).
- gap: how far its shape is from the nearest `b` shape, moved along the line between their centres; 0 when they touch
  or overlap; None when no `b` was found to measure against.
- tunnel: 1 when, touching no `b` shape now, the path of its centre from where it was at the last tick it touched none
  (the tick before, or before a touch of at most 2 ticks) to where it is now crosses a `b` shape: it passed through
  between ticks (a bounce off a wall goes back the way it came and crosses nothing; a body tumbling beside a surface
  turns but its centre never crosses it); else 0.
- step: how far it moved since the tick before (0 at its first).

Reduced per body (`reduce`) and over the bodies (the measure's `of`):

- depth: the deepest penetration held for HOLD seconds, a tick's depth of max(FLOOR, SHARE of the body's size) or
  less read as 0 (a solver's resting overlap: Godot's rests bodies 1 cm into each other, Jolt's allows 2 cm; a landing
  the solver pushes back out within a few ticks: Godot's sinks a brick landing at 3 m/s 5 cm for 3 ticks). A crate
  resting on a deck reads 0; cargo sunk into the bed reads how deep.
- tunnel: how many ticks it passed through a `b` between two ticks.
- gap_at: its smallest gap over the ticks around a moment (the measure's event): from LOOKBACK s before the sample that
  came before the event to the event's sample, each tick's gap less its step (a projectile the game removes on the tick
  it hits is last read a tick before, as far off as it moves in one). A hit that counts only on contact reads 0; damage
  dealt from metres away reads the distance less a tick's travel. None when it had no frame with a gap there."""

import math

FIELDS = ("depth", "tunnel", "gap_at")
BODIES = 16  # the a bodies a contact query reads at once, at most
HOLD = 0.25  # s a penetration must hold to count (depth): longer than a landing the solver pushes back out
FLOOR = 0.02  # m: a penetration this shallow or shallower is never counted (depth)
SHARE = 0.02  # of a body's smallest extent: a penetration this shallow is never counted (depth)
LOOKBACK = 0.25  # s before the sample before the event that gap_at still reads (contact may come a tick before damage)


def _number(v):
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


def frames(rows, scale):
    """[{t, depth, size, gap, tunnel, step}] of one body's raw frames `rows` ([t, depth, size, gap, tunnel, step] in the
    engine's own units; gap may be null), in metres: `scale` the metres in one of its units (Unreal 0.01, Godot and
    Unity 1).
    Any malformed row makes the whole body unreadable (an empty list): incomplete evidence never reads as a clean body."""
    out = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 6 or not all(_number(v) for v in (row[0], row[1], row[2], row[5])) \
                or not (row[3] is None or _number(row[3])) or row[4] not in (0, 1) \
                or row[1] < 0 or row[2] < 0 or row[5] < 0 or (row[3] is not None and row[3] < 0):
            return []
        out.append({"t": float(row[0]), "depth": row[1] * scale, "size": row[2] * scale,
                    "gap": None if row[3] is None else row[3] * scale, "tunnel": int(row[4]), "step": row[5] * scale})
    out.sort(key=lambda f: f["t"])
    if any(a["t"] >= b["t"] for a, b in zip(out, out[1:])):
        return []
    return out


def depth(track):
    """The deepest penetration (m) held for HOLD seconds (every tick from one to one HOLD s later), a tick's depth at
    its floor or under read as 0; 0 for a track shorter than HOLD."""
    counted = [f["depth"] if f["depth"] > max(FLOOR, SHARE * f["size"]) else 0.0 for f in track]
    times = [f["t"] for f in track]
    best = 0.0
    for i, start in enumerate(times):
        if times[-1] < start + HOLD - 1e-9:
            break
        held = [d for d, t in zip(counted[i:], times[i:]) if t <= start + HOLD + 1e-9]
        best = max(best, min(held))
    return best


def tunnel(track):
    """How many ticks the body passed through a b shape between two ticks."""
    return float(sum(f["tunnel"] for f in track))


def gap_at(track, t0, t1):
    """The body's smallest gap (m), less its step, over its frames from t0 to t1; None when it has none with a gap
    there."""
    gaps = [max(0.0, f["gap"] - f["step"]) for f in track if t0 <= f["t"] <= t1 and f["gap"] is not None]
    return min(gaps) if gaps else None


def reduce(field, track, around=None):
    """One body's frames as its field's number (m for depth and gap_at, a count for tunnel); None for a body with no
    frame (depth, tunnel) or no gap around the event (gap_at: `around` (t0, t1))."""
    if not track:
        return None
    if field == "depth":
        return depth(track)
    if field == "tunnel":
        return tunnel(track)
    if field == "gap_at":
        return gap_at(track, *around)
    raise ValueError(f"no contact field {field}")


def around(event_t, sample_times):
    """(t0, t1) of the ticks gap_at reads for an event first seen at the sample at `event_t`: from LOOKBACK s before the
    sample before it (the event happened after that one) to it."""
    before = [t for t in sample_times if t < event_t - 1e-9]
    return (max(before) - LOOKBACK if before else 0.0), event_t


def combine(values, of):
    """The bodies' values as one by `of` (max, min, mean, sum)."""
    if of == "max":
        return max(values)
    if of == "min":
        return min(values)
    if of == "sum":
        return sum(values)
    return sum(values) / len(values)
