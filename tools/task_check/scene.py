"""Scene composition (game grader 1.52.0, docs/planning/2026-12-03_scene-composition-measures/spec.md): how objects
sit together and how a view frames them, each read as one number from what a probe plugin hands back. The same code
for every engine: a plugin gives points, directions and lengths in its engine's own units and axes (Unreal cm, Z up;
Godot and Unity metres, Y up), and nothing here names an axis but a measure's own (a mirror's plane, a region's box).

- `frame_field(value, field)`: from a `frame` sample (the view: its place, its forward, right and up, and the tangents
  of its half angles, or an orthographic view's half size; the select's drawn boxes; the plugin's own count of the
  boxes' lattice points in view and of those something else hides): `on_screen` (the share of the lattice points in
  view), `area` (the share of the frame the boxes cover), `offset` (how far the boxes' middle on screen is from the
  frame's centre), `third` (from the nearest crossing of the thirds lines), `occluded` (the share of the points in view
  something else hides).
- `sight_field(value)`: from a `sight` sample (rays from a point to the target's lattice points, and how many
  something blocked): `clear`, the share nothing blocked.
- `clearances(a, b)` / `overlaps(value, depth)`: from `shapes` samples (each object's collision shapes, each a box,
  a segment or a point swept by a radius): the signed distance of each object of `a` to the nearest of `b` (below 0:
  how deep they sink into each other), and the pairs of objects that sink into each other deeper than `depth`.
- `spacing_field(points, field, plane=None, box=None, up=None)`: from the selected objects' places: nearest-neighbour
  distances, the spread of them, the span, the mirror error about a plane, the count inside a region.
- `coverage_field(value, field, above)`: from a `coverage` sample (the illuminance at each point of a grid): the
  share at or above a line, the least, the mean.
- `silhouette_field(value, field)`: from a `silhouette` sample (the select drawn alone from the view, in a frame
  twice as wide and high as the view's): `drawn`, `area`, `inside`, `aspect`.

Every function returns None when the sample can't give the number (no view, nothing selected, a capped list), never
0: a measure that could not read its data is not measured."""

import math

LATTICE = (-0.8, 0.0, 0.8)  # a box's lattice points, as fractions of its half sizes: 27 points, none on its faces
THIRDS = ((1 / 3, 1 / 3), (2 / 3, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 2 / 3))
FRAME_FIELDS = ("on_screen", "area", "offset", "third", "occluded")
SPACING_FIELDS = ("nn_min", "nn_max", "nn_mean", "nn_spread", "span", "mirror", "inside")
COVERAGE_FIELDS = ("share", "min", "mean")
SILHOUETTE_FIELDS = ("drawn", "area", "inside", "aspect")
OVERLAP_FIELDS = ("pairs", "deepest")
EPS = 1e-9
PAIR_CAP = 200


def _num(v):
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) else None


def _vec(v):
    if not isinstance(v, list) or len(v) != 3:
        return None
    out = [_num(x) for x in v]
    return None if None in out else out


def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _add(a, b):
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def _scale(a, s):
    return [a[0] * s, a[1] * s, a[2] * s]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _norm(a):
    return math.sqrt(_dot(a, a))


# -- boxes: a centre and three half-size axis vectors (an oriented box; an axis may be zero) --------------------------


def box_of(row):
    """{"c", "x", "y", "z"} (and "r" for a shape) as (centre, [axis, axis, axis], radius), or None when malformed."""
    if not isinstance(row, dict):
        return None
    c, axes = _vec(row.get("c")), [_vec(row.get(k)) for k in ("x", "y", "z")]
    r = _num(row.get("r", 0.0))
    if c is None or None in axes or r is None or r < 0:
        return None
    return c, axes, r


def lattice(box):
    """A box's 27 lattice points (LATTICE fractions of each half axis): what a ray of `frame` and `sight` aims at."""
    c, axes = box[0], box[1]
    return [_add(c, _add(_scale(axes[0], i), _add(_scale(axes[1], j), _scale(axes[2], k))))
            for i in LATTICE for j in LATTICE for k in LATTICE]


def corners(box):
    """A box's 8 corners (fewer when an axis is zero: a face, a segment, a point)."""
    c, axes = box[0], box[1]
    out = []
    for i in (-1, 1):
        for j in (-1, 1):
            for k in (-1, 1):
                p = _add(c, _add(_scale(axes[0], i), _add(_scale(axes[1], j), _scale(axes[2], k))))
                if not any(_norm(_sub(p, q)) < EPS for q in out):
                    out.append(p)
    return out


# -- frame ------------------------------------------------------------------------------------------------------------


def view_of(value):
    """The view a frame or silhouette sample names: {"at", "forward", "right", "up", "tan": [tx, ty]} for a
    perspective one (tangents of its half angles) or "ortho": [half width, half height]; None when malformed."""
    cam = value.get("camera") if isinstance(value, dict) else None
    if not isinstance(cam, dict):
        return None
    out = {k: _vec(cam.get(k)) for k in ("at", "forward", "right", "up")}
    if None in out.values():
        return None
    for key in ("tan", "ortho"):
        pair = cam.get(key)
        if isinstance(pair, list) and len(pair) == 2 and all(_num(v) is not None and v > 0 for v in pair):
            out[key] = [float(v) for v in pair]
            return out
    return None


def project(view, p):
    """(u, v) of world point `p` in viewport fractions (0-1, v down from the top), or None behind the view."""
    d = _sub(p, view["at"])
    depth = _dot(d, view["forward"])
    if "tan" in view:
        if depth <= EPS:
            return None
        x = _dot(d, view["right"]) / (depth * view["tan"][0])
        y = _dot(d, view["up"]) / (depth * view["tan"][1])
    else:
        if depth < 0:
            return None
        x = _dot(d, view["right"]) / view["ortho"][0]
        y = _dot(d, view["up"]) / view["ortho"][1]
    return 0.5 + 0.5 * x, 0.5 - 0.5 * y


def _on(uv):
    return uv is not None and 0.0 <= uv[0] <= 1.0 and 0.0 <= uv[1] <= 1.0


def _union_area(rects):
    """The area of the union of axis-aligned rectangles [u0, v0, u1, v1] (coordinate compression: few rectangles)."""
    us = sorted({r[0] for r in rects} | {r[2] for r in rects})
    vs = sorted({r[1] for r in rects} | {r[3] for r in rects})
    area = 0.0
    for a, b in zip(us, us[1:]):
        for c, d in zip(vs, vs[1:]):
            mu, mv = (a + b) / 2, (c + d) / 2
            if any(r[0] <= mu <= r[2] and r[1] <= mv <= r[3] for r in rects):
                area += (b - a) * (d - c)
    return area


def boxes_of(value, key="boxes"):
    """A sample's boxes, or None when it has none, one is malformed or the plugin capped the list."""
    rows = value.get(key) if isinstance(value, dict) else None
    if not isinstance(rows, list) or not rows or value.get("capped") is True:
        return None
    out = [box_of(r) for r in rows]
    return None if None in out else out


def frame_field(value, field):
    """One frame field of a frame sample (module doc), or None."""
    if field == "occluded":
        points, blocked = _num((value or {}).get("points")), _num((value or {}).get("blocked"))
        return blocked / points if points and blocked is not None else None
    view, boxes = view_of(value), boxes_of(value)
    if view is None or boxes is None:
        return None
    if field == "on_screen":
        points = [p for b in boxes for p in lattice(b)]
        return sum(1 for p in points if _on(project(view, p))) / len(points)
    rects = []
    for b in boxes:
        uvs = [project(view, p) for p in corners(b)]
        uvs = [uv for uv in uvs if uv is not None]
        if uvs:
            rects.append([min(u for u, _ in uvs), min(v for _, v in uvs), max(u for u, _ in uvs),
                          max(v for _, v in uvs)])
    if not rects:
        return None
    if field == "area":
        clipped = [[max(0.0, r[0]), max(0.0, r[1]), min(1.0, r[2]), min(1.0, r[3])] for r in rects]
        return _union_area([r for r in clipped if r[0] < r[2] and r[1] < r[3]]) if clipped else 0.0
    u = (min(r[0] for r in rects) + max(r[2] for r in rects)) / 2
    v = (min(r[1] for r in rects) + max(r[3] for r in rects)) / 2
    if field == "offset":
        return math.hypot(u - 0.5, v - 0.5)
    if field == "third":
        return min(math.hypot(u - a, v - b) for a, b in THIRDS)
    raise ValueError(f"no frame field {field}")


def sight_field(value):
    """The share of a sight sample's rays nothing blocked, or None when it cast none."""
    rays, blocked = _num((value or {}).get("rays")), _num((value or {}).get("blocked"))
    return 1.0 - blocked / rays if rays and blocked is not None else None


# -- shapes: the distance between two convex cores (Wolfe's minimum-norm point), and how deep they sink --------------


def _solve(m, rhs):
    """Gaussian elimination with partial pivoting; None when singular."""
    n = len(rhs)
    a = [row[:] + [rhs[i]] for i, row in enumerate(m)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-14:
            return None
        a[col], a[piv] = a[piv], a[col]
        for r in range(n):
            if r != col:
                f = a[r][col] / a[col][col]
                for c in range(col, n + 1):
                    a[r][c] -= f * a[col][c]
    return [a[i][n] / a[i][i] for i in range(n)]


def _affine_min(points):
    """The weights of the point of least norm on the affine hull of `points`, or None when they are dependent."""
    n = len(points)
    m = [[_dot(points[i], points[j]) for j in range(n)] + [1.0] for i in range(n)] + [[1.0] * n + [0.0]]
    sol = _solve(m, [0.0] * n + [1.0])
    return None if sol is None else sol[:n]


def min_norm(points):
    """The point of least norm in the convex hull of `points` (Wolfe's algorithm), as a vector."""
    x = min(points, key=lambda p: _dot(p, p))
    s, w = [x], [1.0]
    scale = max(_dot(p, p) for p in points) or 1.0
    for _ in range(100):
        p = min(points, key=lambda q: _dot(x, q))
        if _dot(x, x) - _dot(x, p) <= 1e-12 * scale or any(_norm(_sub(p, q)) < EPS for q in s):
            return x
        s, w = s + [p], w + [0.0]
        for _ in range(100):
            alpha = _affine_min(s)
            if alpha is None:  # numerically dependent: keep the best point so far
                return x
            if all(a > 1e-12 for a in alpha):
                w = alpha
                x = [sum(a * q[i] for a, q in zip(w, s)) for i in range(3)]
                break
            theta = min(w[i] / (w[i] - alpha[i]) for i in range(len(s)) if alpha[i] <= 1e-12 and w[i] - alpha[i] > 0)
            w = [theta * a + (1 - theta) * b for a, b in zip(alpha, w)]
            keep = [i for i in range(len(s)) if w[i] > 1e-12]
            s, w = [s[i] for i in keep], [w[i] for i in keep]
            total = sum(w)
            w = [v / total for v in w]
            x = [sum(a * q[i] for a, q in zip(w, s)) for i in range(3)]
    return x


def _interval(points, r, n):
    proj = [_dot(p, n) for p in points]
    return min(proj) - r, max(proj) + r


def _axes(box):
    return [a for a in box[1] if _norm(a) > EPS]


def signed_distance(a, b):
    """How far apart two shapes are (each a box, segment or point swept by a radius: box_of), or below 0 how deep
    they sink into each other: the least move along any face normal or edge cross of theirs that parts them."""
    pa, pb = corners(a), corners(b)
    diff = [_sub(p, q) for p in pa for q in pb]
    gap = _norm(min_norm(diff))
    # Cores of rank at most two have no volume. When they intersect, there is a direction normal to their
    # affine hull along which only the swept radii overlap (parallel/crossing capsules, or a sphere on a capsule).
    directions = _axes(a) + _axes(b)
    basis = []
    for direction in directions:
        v = direction[:]
        for u in basis:
            v = _sub(v, _scale(u, _dot(v, u)))
        length = _norm(v)
        if length > EPS * max(1.0, _norm(direction)):
            basis.append(_scale(v, 1 / length))
    if len(basis) < 3:
        return gap - a[2] - b[2]
    if gap > 1e-7 * (1.0 + max(_norm(p) for p in diff)):
        return gap - a[2] - b[2]
    axes = [_scale(v, 1 / _norm(v)) for v in _axes(a) + _axes(b)]
    for u in _axes(a):
        for v in _axes(b):
            c = _cross(u, v)
            if _norm(c) > 1e-9 * _norm(u) * _norm(v):
                axes.append(_scale(c, 1 / _norm(c)))
    if not axes:  # two points at the same place
        return -(a[2] + b[2])
    depth = math.inf
    for n in axes:
        lo_a, hi_a = _interval(pa, a[2], n)
        lo_b, hi_b = _interval(pb, b[2], n)
        depth = min(depth, min(hi_a - lo_b, hi_b - lo_a))
    return -max(depth, 0.0)


def _reach(shape):
    return sum(_norm(v) for v in shape[1]) + shape[2]


def objects_of(value):
    """A shapes sample's objects as [(id, [shape, ...])], or None when it is malformed or capped."""
    rows = value.get("objects") if isinstance(value, dict) else None
    if not isinstance(rows, list) or value.get("capped") is True:
        return None
    out = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("shapes"), list):
            return None
        shapes = [box_of(s) for s in row["shapes"]]
        if None in shapes:
            return None
        out.append((str(row.get("id")), shapes))
    return out


def object_distance(a, b, stop=None):
    """The signed distance between two objects' shape lists (the least over their pairs); `stop`: a value below which
    the search may end early (it only has to know the distance is below it)."""
    best = math.inf
    for sa in a:
        for sb in b:
            if _norm(_sub(sa[0], sb[0])) - _reach(sa) - _reach(sb) > best:
                continue
            best = min(best, signed_distance(sa, sb))
            if stop is not None and best < stop:
                return best
    return best


def clearances(a_value, b_value):
    """Each object of `a` with shapes: its signed distance to the nearest object of `b` (never itself), or None when a
    sample can't be read; [] when either selects nothing with shapes."""
    a, b = objects_of(a_value), objects_of(b_value)
    if a is None or b is None:
        return None
    out = []
    for ida, sa in a:
        others = [sb for idb, sb in b if idb != ida and sb]
        if sa and others:
            out.append(min(object_distance(sa, sb) for sb in others))
    return out


def overlaps(value, depth):
    """(pairs of objects that sink into each other deeper than `depth`, the deepest any pair sinks: 0 when none), or
    None when the sample can't be read."""
    objs = objects_of(value)
    if objs is None:
        return None
    objs = [o for o in objs if o[1]]
    if not objs or len(objs) * (len(objs) - 1) // 2 > PAIR_CAP:
        return None
    pairs, deepest = 0, 0.0
    for i in range(len(objs)):
        for j in range(i + 1, len(objs)):
            d = object_distance(objs[i][1], objs[j][1])
            deepest = max(deepest, -d)
            pairs += 1 if -d > depth else 0
    return pairs, deepest


# -- a measure's samples ----------------------------------------------------------------------------------------------


AXES = {"x": 0, "y": 1, "z": 2}


def _combine(values, of):
    """Values combined by a measure's `of` (as the probes' combine: None when there is none to take a min of)."""
    if of == "count":
        return float(sum(1 for v in values if v != 0))
    if of == "any":
        return 1.0 if any(v != 0 for v in values) else 0.0
    if of == "all":
        return 1.0 if values and all(v != 0 for v in values) else 0.0
    if of == "sum":
        return float(sum(values))
    if not values:
        return None
    return {"min": min, "max": max}.get(of, lambda v: v[0] if of == "first" else sum(v) / len(v))(values)


def _nearest_sample(samples, t, within=0.26):
    best = min(samples, key=lambda s: abs(s["t"] - t), default=None)
    return best if best is not None and abs(best["t"] - t) <= within else None


def series(m, samples, other=(), ground=(0, 1)):
    """[(t, value or None)] of a scene measure `m` (a dict: probe, field, and where it has them of, depth, above,
    plane {axis, at}, box) over its first query's `samples` (each {"t", "value"} or, for spacing, an actors or objects
    sample's {"t", "rows", "total"}), and for clearance the `to` select's own samples `other`. `ground`: the indices of
    the ground's two axes, for spacing's box."""
    kind, field, out = m["probe"], m["field"], []
    for s in samples:
        value, t = s.get("value"), s["t"]
        if kind == "frame":
            out.append((t, frame_field(value, field)))
        elif kind == "sight":
            out.append((t, sight_field(value)))
        elif kind == "clearance":
            match = _nearest_sample(other, t)
            found = None if match is None else clearances(value, match.get("value"))
            out.append((t, None if found is None else _combine(found, m.get("of") or "min")))
        elif kind == "overlap":
            found = overlaps(value, m["depth"])
            out.append((t, None if found is None else float(found[0] if field == "pairs" else found[1])))
        elif kind == "spacing":
            out.append((t, _spacing(s, m, ground)))
        elif kind == "coverage":
            out.append((t, coverage_field(value, field, m.get("above"))))
        elif kind == "silhouette":
            out.append((t, silhouette_field(value, field)))
        else:
            raise ValueError(f"no scene measure {kind}")
    return out


def _spacing(sample, m, ground):
    """A spacing measure of one objects sample: None when more matched than the rows hold, or a place is missing."""
    rows = [r for r in sample.get("rows") or [] if isinstance(r, dict)]
    total = _num(sample.get("total"))
    if total is not None and total > len(rows):
        return None
    points = [[_num(r.get(k)) for k in ("x", "y", "z")] for r in rows]
    if any(None in p for p in points):
        return None
    plane = (AXES[m["plane"]["axis"]], float(m["plane"]["at"])) if m.get("plane") else None
    return spacing_field(points, field=m["field"], plane=plane, box=m.get("box"), ground=ground)


# -- spacing ----------------------------------------------------------------------------------------------------------


def spacing_field(points, field, plane=None, box=None, ground=(0, 1)):
    """One spacing field over the objects' places `points` ([x, y, z] each), or None (fewer than two for a
    nearest-neighbour field or a span). `plane`: (axis index, value) of the mirror's plane. `box`: [a0, b0, a1, b1] on
    the ground's two axes `ground` (indices), for `inside`."""
    if field == "inside":
        a, b = ground
        return float(sum(1 for p in points if box[0] <= p[a] <= box[2] and box[1] <= p[b] <= box[3]))
    if field == "mirror":
        if not points:
            return None
        axis, at = plane
        worst = 0.0
        for p in points:
            m = list(p)
            m[axis] = 2 * at - p[axis]
            worst = max(worst, min(_norm(_sub(m, q)) for q in points))
        return worst
    if len(points) < 2:
        return None
    if field == "span":
        return max(_norm(_sub(p, q)) for i, p in enumerate(points) for q in points[i + 1:])
    nn = [min(_norm(_sub(p, q)) for j, q in enumerate(points) if j != i) for i, p in enumerate(points)]
    if field == "nn_min":
        return min(nn)
    if field == "nn_max":
        return max(nn)
    mean = sum(nn) / len(nn)
    if field == "nn_mean":
        return mean
    if field == "nn_spread":  # the coefficient of variation: 0 when evenly spaced, whatever the spacing
        return math.sqrt(sum((d - mean) ** 2 for d in nn) / len(nn)) / mean if mean > EPS else None
    raise ValueError(f"no spacing field {field}")


# -- coverage, silhouette -----------------------------------------------------------------------------------------------


def coverage_field(value, field, above=None):
    """One coverage field of a coverage sample (its "lux": the illuminance at each grid point), or None."""
    lux = (value or {}).get("lux")
    if not isinstance(lux, list) or not lux or value.get("capped") is True:
        return None
    vals = [_num(v) for v in lux]
    if None in vals:
        return None
    if field == "share":
        return sum(1 for v in vals if v >= above) / len(vals)
    if field == "min":
        return min(vals)
    if field == "mean":
        return sum(vals) / len(vals)
    raise ValueError(f"no coverage field {field}")


def silhouette_field(value, field):
    """One silhouette field of a silhouette sample: {"pixels" (drawn in the view's frame), "outside" (drawn past it,
    in the frame twice as wide and high), "bbox" [u0, v0, u1, v1] of everything drawn in view fractions (past 0-1
    when it reaches out of the view), "size" [w, h] of the view's frame in pixels}, or None."""
    if not isinstance(value, dict):
        return None
    pixels, outside, size = _num(value.get("pixels")), _num(value.get("outside")), value.get("size")
    if pixels is None or outside is None or not isinstance(size, list) or len(size) != 2 or \
            not all(_num(v) and v > 0 for v in size):
        return None
    if field == "drawn":
        return 1.0 if pixels + outside > 0 else 0.0
    if field == "area":
        return pixels / (size[0] * size[1])
    if pixels + outside <= 0:
        return None
    if field == "inside":
        return pixels / (pixels + outside)
    if field == "aspect":
        bbox = value.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4 or None in [_num(v) for v in bbox]:
            return None
        w, h = (bbox[2] - bbox[0]) * size[0], (bbox[3] - bbox[1]) * size[1]
        return w / h if h > 0 else None
    raise ValueError(f"no silhouette field {field}")
