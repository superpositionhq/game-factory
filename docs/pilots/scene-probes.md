# Scene composition probe reference (pilot only)

**Pilot only — Researcher tasks.** These seven measures are not available for ordinary task writing yet. The content review does not understand them until WP8 adds calibrated support. Use this material only for Researcher pilot tasks; do not submit or distribute it as a default writing skill. WP8 will remove this restriction and restore the how-to to the default skills after review support is ready.

### 2.25 Scene composition: `frame`, `sight`, `clearance`, `overlap`, `spacing`, `coverage`, `silhouette`

How actors sit together and how the player's view frames them, each read as one number (Lab game grader 1.52.0).
Framing, sight and silhouette read what is **drawn** (an actor's visible primitives); clearance and overlap read
**collision** (its colliding primitives' simple shapes; an actor with no collision at all, its drawn meshes' boxes,
turned with them); spacing reads places; coverage reads light. Every one is sampled like any measure (`window`, `at`,
`agg`; default `last`) and none takes `since`. A select that matches more than 64 boxes or actors with shapes (1024
primitives for a silhouette) has no value that sample, never 0. How to write a scene task with them:
[scene-composition.md](scene-composition.md).

- **`frame`** `{"probe": "frame", "select": <actor select>, "field": F}`: how the player's view frames what the select
  matches, by the drawn boxes of its primitives (27 lattice points inside each box). `on_screen`: the share of the
  lattice points in view (0-1). `area`: the share of the frame the boxes' outlines cover. `offset`: how far their
  middle on screen is from the frame's centre (viewport fractions: 0 centred, 0.5 at the middle of an edge). `third`:
  how far it is from the nearest crossing of the thirds lines. `occluded`: the share of the points in view a line
  trace (visibility channel) from the view finds hidden by anything that is neither the selected actors nor the pawn.
  Put the view where the shot is with the play's inputs (`teleport_to` with `face`, `view`) and read it with `at` or a
  window after them.
- **`sight`** `{"probe": "sight", "from": <point>, "to": <actor select>, "field": "clear"}`: the share of line traces
  (visibility channel) from the point to the lattice points of the target's drawn boxes that nothing blocks (0-1). The
  targets, the pawn and an `actor` the point names are traced through. Lift the point to eye height with `offset`.
- **`clearance`** `{"probe": "clearance", "select": A, "to": B, "field": "distance", "of": "min"}`: each actor A selects
  gives its signed distance (cm) to the nearest actor B selects (never itself), by their collision; below 0 it is how
  deep they sink into each other. `of` combines the A actors (default `min`: the closest one). A box, sphere or capsule
  shape of a primitive's body is read exactly; a convex shape as its box; a colliding primitive with no simple shape
  as its bounds' box.
- **`overlap`** `{"probe": "overlap", "select": S, "depth": 2, "field": "pairs" | "deepest"}`: of the actors the select
  matches, `pairs` counts the pairs that sink into each other deeper than `depth` cm (default 2); `deepest` is how deep
  the deepest pair sinks (cm, 0 when none touch). An actor attached under another matched actor is part of it.
- **`spacing`** `{"probe": "spacing", "select": S, "field": F}` by the actors' places: `nn_min`, `nn_max`, `nn_mean`
  (cm, each one's distance to its nearest neighbour); `nn_spread` (the spread of those distances over their mean: 0
  evenly spaced, whatever the spacing); `span` (cm, the two furthest apart); `mirror` with `"plane": {"axis": "x",
  "at": 0}` (cm, the worst distance from one's mirror image to the nearest one: 0 symmetric); `inside` with `"box":
  [x0, y0, x1, y1]` (how many stand in it). Needs two actors (one for mirror and inside); no value when more match than
  the rows hold (200).
- **`coverage`** `{"probe": "coverage", "box": [x0, y0, x1, y1], "height": z, "grid": 6, "field": F}`: at each point of
  a `grid` x `grid` lattice over the box at that height (corners and edges included), the `light` probe's
  `illuminance` (lux) there. `share` with `"above": L` (the share of points at L lux or more), `min`, `mean`. Read the
  values on the reference in the task check before choosing `above`.
- **`silhouette`** `{"probe": "silhouette", "select": S, "field": F}`: the select drawn alone from the player's view,
  in a view twice as wide and high. `drawn` (1 when any of it is), `area` (the share of the frame it covers), `inside`
  (the share of it inside the frame: 1 when nothing is cut off), `aspect` (its outline's width over its height on
  screen). It captures, so a play that reads `render` takes none.

```json
{"name": "tower_framed_from_gate", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"],
 "describe": "Standing at the gate and facing the watchtower, the whole tower is in the frame.",
 "play": {"name": "gate_view", "seconds": 8, "every": 0.1,
          "inputs": [{"t": 0.5, "teleport_to": {"tag": "Gate"}, "distance": 150, "face": {"actor": {"tag": "Watchtower"}}}]},
 "measure": {"probe": "frame", "select": {"tag": "Watchtower"}, "field": "on_screen", "window": [1, 8], "agg": "min"},
 "expect": {"op": ">=", "value": 0.9}}
```

