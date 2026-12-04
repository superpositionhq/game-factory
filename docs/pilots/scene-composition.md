# Scene composition tasks: pilot only

**Pilot only — Researcher tasks.** These seven measures are not available for ordinary task writing yet. The content review does not understand them until WP8 adds calibrated support. Use this material only for Researcher pilot tasks; do not submit or distribute it as a default writing skill. WP8 will remove this restriction and restore the how-to to the default skills after review support is ready.

A scene composition task asks for how a place is built: what stands where, what can be seen from where, what the
camera frames, how things are spaced and lit. Its checks read the built scene, never the HUD, so they are the
strongest checks a task can carry (../task-strength.md, `lead:scene`). Seven measures grade it, each one number
(scene-probes.md, has every field; Unreal Engine 5, units cm, Z up):

| measure | asks | reads |
|---|---|---|
| `frame` | is it in the shot, how big, how centred, how hidden | the camera and the drawn bounds of what the select matches |
| `sight` | can one place see another | rays from a point to the target's drawn bounds |
| `clearance` | how far apart two sets of actors stand (below 0: sunk in) | collision |
| `overlap` | do actors sink into each other | collision |
| `spacing` | evenly spaced, symmetric, how many in a region | places |
| `coverage` | how much of an area is lit | the light at a grid of points |
| `silhouette` | the outline of what is drawn, alone, from the camera | a render of the select alone |

Collision readings use boxes, spheres and capsules; mesh and other complex colliders are bounded by boxes.
Do not use a collision line to judge a hollow mesh's opening or a concave surface: its bounding box can fill that
space. Check the collision representation and both correct layouts before choosing the line. Overlap reads at most
200 object pairs (20 selected objects); a larger selection or no readable collision gives no measurement. Split a
large scene into meaningful sets. Silhouette containment uses a frame twice as wide and high, not an unbounded view.

## How to write one

1. **Say the composition in the instruction, never the numbers.** "Move the stalls back off the road so carts can
   pass", "the watchtower should be the first thing you see from the gate", "space the lamps evenly". The pass line,
   the tolerance and the grid stay in the check.
2. **Select by what the start already names.** A actor tag or a class the start has (`stall`, `road`,
   `watchtower`), never a name only the reference gives a piece: another correct layout names its pieces otherwise.
3. **Put the camera or the eye where the shot is with the play's inputs** (`teleport_to` a actor the start has,
   with `face`), then read `frame` or `sight` over a window after it. Read the eye at a person's height (`offset`).
4. **Use the right reading for the ask.** What a player sees (framed, in sight, the outline) reads drawn bounds; what a
   body bumps into (clear of the road, not sunk into each other) reads collision. An invisible blocker counts for
   `sight` and `clearance` but never for `frame` or `silhouette`.
5. **Set every line at visible scale, halfway between the start and the reference.** Read both in the task check
   first. A gap "of a metre" passes at 75 cm; "evenly spaced" is `nn_spread` at 0.15 or less (a
   tenth of the spacing off is still even to the eye); "sunk in" is deeper than 2 cm, never any
   touch.
6. **Make it two-sided and whole-play.** Beside "seen from the gate", "hidden from inside the tavern"; read "never
   on the road" and "never sunk" as `min` or `max` over a whole play sampled every 0.1 s, not one reading at the end.
7. **Name the second layout.** In the task's hidden notes (`second_solution`), a different correct layout: other
   positions, other pieces, the same composition. Every check must pass it: if a check would fail it, it tests the
   reference's positions, so rewrite it.
8. **One look judge at most, under a fifth of the weight.** The measures carry the grade; the judge only sees what
   no measure reads.

Fakes each measure catches: the tower moved out of the shot (`frame on_screen`), a wall put between the gate and the
tower (`sight clear`), a stall left on the road (`clearance distance`), two props sunk into each other (`overlap
pairs`), lamps bunched at one end (`spacing nn_spread`), a square left dark (`coverage share`), a building cut off by
the frame (`silhouette inside`).

## Worked example

A complete example spec is [scene-market.json](examples/scene-market.json). Replace the illustrative game and commit IDs with the game's own history and calibrate its hidden lines on that game.

The market square of a town: the brief asks the square relaid so the watchtower greets whoever comes through the
gate, carts can pass the stalls, the lamps line the road evenly and light the square, and nothing is buried in
anything else. A full task adds its brief, its seeds, its other outcome checks and the game's regression suite.
`tools/tests/test_scene_composition.py` holds this example to the task rules.

```json
{
 "tags": ["long-thread", "lead:scene"],
 "milestones": [
  {"name": "builds", "checks": [
   {"name": "project_builds", "kind": "build", "weight": 0}
  ]},
  {"name": "boots", "checks": [
   {"name": "boots_clean", "kind": "boot", "seconds": 60, "weight": 0, "needs": ["project_builds"]}
  ]},
  {"name": "done", "checks": [
   {"name": "tower_framed_from_gate", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Standing at the gate and facing the watchtower, the whole tower is in the frame.", "play": {"name": "gate_view", "seconds": 8, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "Gate"}, "distance": 150.0, "face": {"actor": {"tag": "Watchtower"}}}]}, "measure": {"probe": "frame", "select": {"tag": "Watchtower"}, "field": "on_screen", "window": [1, 8], "agg": "min"}, "expect": {"op": ">=", "value": 0.9}},
   {"name": "tower_seen_from_gate", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "From eye height at the gate, most of the watchtower is in clear sight: nothing stands between them.", "play": {"name": "gate_view", "seconds": 8, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "Gate"}, "distance": 150.0, "face": {"actor": {"tag": "Watchtower"}}}]}, "measure": {"probe": "sight", "from": {"actor": {"tag": "Gate"}, "offset": [0, 0, 170.0]}, "to": {"tag": "Watchtower"}, "field": "clear", "window": [1, 8], "agg": "min"}, "expect": {"op": ">=", "value": 0.6}},
   {"name": "stalls_off_the_road", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "At every moment of a walk through the market, every stall stands clear of the road (a visible gap of most of a metre).", "play": {"name": "market_walk", "seconds": 16, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "Gate"}, "distance": 150.0, "face": {"actor": {"tag": "Fountain"}}}, {"t": 1.0, "key": "W", "press": true}, {"t": 14.0, "key": "W", "press": false}]}, "measure": {"probe": "clearance", "select": {"tag": "Stall"}, "to": {"tag": "Road"}, "field": "distance", "of": "min", "agg": "min"}, "expect": {"op": ">=", "value": 75}},
   {"name": "lamps_evenly_spaced", "kind": "probe", "required": true, "weight": 1, "needs": ["boots_clean"], "describe": "The street lamps along the road stand at even spacing.", "play": {"name": "market_walk", "seconds": 16, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "Gate"}, "distance": 150.0, "face": {"actor": {"tag": "Fountain"}}}, {"t": 1.0, "key": "W", "press": true}, {"t": 14.0, "key": "W", "press": false}]}, "measure": {"probe": "spacing", "select": {"tag": "StreetLamp"}, "field": "nn_spread", "at": [2]}, "expect": {"op": "<=", "value": 0.15}},
   {"name": "square_lit", "kind": "probe", "required": true, "weight": 1, "needs": ["boots_clean"], "describe": "Most of the market square gets the lamps' light.", "play": {"name": "market_walk", "seconds": 16, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "Gate"}, "distance": 150.0, "face": {"actor": {"tag": "Fountain"}}}, {"t": 1.0, "key": "W", "press": true}, {"t": 14.0, "key": "W", "press": false}]}, "measure": {"probe": "coverage", "box": [-1200, -1200, 1200, 1200], "height": 100, "grid": 6, "field": "share", "above": 20, "at": [2]}, "expect": {"op": ">=", "value": 0.8}}
  ]},
  {"name": "still_works", "checks": [
   {"name": "gate_view_exercised", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "The gate play really stands the player at the gate.", "play": {"name": "gate_view", "seconds": 8, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "Gate"}, "distance": 150.0, "face": {"actor": {"tag": "Watchtower"}}}]}, "measure": {"probe": "pawn", "field": "dist", "to": {"actor": {"tag": "Gate"}}, "at": "end"}, "expect": {"op": "<=", "value": 300}},
   {"name": "tavern_view_exercised", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "The tavern play really stands the player at the hearth.", "play": {"name": "tavern_view", "seconds": 8, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "TavernHearth"}, "distance": 100.0, "face": {"actor": {"tag": "Watchtower"}}}]}, "measure": {"probe": "pawn", "field": "dist", "to": {"actor": {"tag": "TavernHearth"}}, "at": "end"}, "expect": {"op": "<=", "value": 300}},
   {"name": "market_walk_exercised", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "The walk really crosses the market: the player moves about as far as at the start.", "play": {"name": "market_walk", "seconds": 16, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "Gate"}, "distance": 150.0, "face": {"actor": {"tag": "Fountain"}}}, {"t": 1.0, "key": "W", "press": true}, {"t": 14.0, "key": "W", "press": false}]}, "measure": {"probe": "pawn", "field": "moved", "agg": "max"}, "expect": {"op": ">=", "start_times": 0.8}},
   {"name": "tower_hidden_from_tavern", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "From the hearth inside the tavern, the tavern's walls hide the watchtower.", "play": {"name": "tavern_view", "seconds": 8, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "TavernHearth"}, "distance": 100.0, "face": {"actor": {"tag": "Watchtower"}}}]}, "measure": {"probe": "sight", "from": {"actor": {"tag": "TavernHearth"}, "offset": [0, 0, 170.0]}, "to": {"tag": "Watchtower"}, "field": "clear", "window": [1, 8], "agg": "max"}, "expect": {"op": "<=", "value": 0.2}},
   {"name": "props_never_sunk", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "At no moment of the walk do two props of the market sink into each other.", "play": {"name": "market_walk", "seconds": 16, "every": 0.1, "inputs": [{"t": 0.5, "teleport_to": {"tag": "Gate"}, "distance": 150.0, "face": {"actor": {"tag": "Fountain"}}}, {"t": 1.0, "key": "W", "press": true}, {"t": 14.0, "key": "W", "press": false}]}, "measure": {"probe": "overlap", "select": {"tag": "Prop"}, "depth": 5, "field": "pairs", "agg": "max"}, "expect": {"op": "==", "value": 0}}
  ]}
 ],
 "rubric": [
  {"id": "R01", "description": "From the gate, the watchtower is framed whole and in clear sight.", "dimension": "游戏设计与体验", "criterion_type": "Objective", "criterion_necessity": "Explicit", "type": "binary", "weight": 10, "checks": ["tower_framed_from_gate", "tower_seen_from_gate"]},
  {"id": "R02", "description": "Every stall stands clear of the road.", "dimension": "游戏设计与体验", "criterion_type": "Objective", "criterion_necessity": "Explicit", "type": "binary", "weight": 10, "checks": ["stalls_off_the_road"]},
  {"id": "R03", "description": "The lamps stand evenly along the road and light most of the square.", "dimension": "游戏设计与体验", "criterion_type": "Objective", "criterion_necessity": "Explicit", "type": "binary", "weight": 7, "checks": ["lamps_evenly_spaced", "square_lit"]},
  {"id": "R04", "description": "The game builds, boots and plays as before.", "dimension": "工程与运行质量", "criterion_type": "Objective", "criterion_necessity": "Implicit", "type": "binary", "weight": 3, "checks": ["project_builds", "boots_clean", "gate_view_exercised", "tavern_view_exercised", "market_walk_exercised"]},
  {"id": "R05", "description": "Props sink into each other, or the tower shows through the tavern's walls.", "dimension": "工程与运行质量", "criterion_type": "Objective", "criterion_necessity": "Implicit", "type": "binary", "weight": -7, "checks": ["props_never_sunk", "tower_hidden_from_tavern"]}
 ]
}
```

Its hidden note: `{"lead": "scene", "second_solution": "The stalls along the far side of the road instead, the lamps
at another even spacing, the tower moved within the gate's view: every check reads the composition, none a
position.", "levers": ["the tower hidden from inside the tavern", "the walk checks every moment"], "shortcuts":
["presence only: a tower moved out of the shot fails tower_framed_from_gate", "sign not effect: a wall between gate
and tower fails tower_seen_from_gate", "less passes: stalls pushed into each other fail props_never_sunk"]}`.


## Pilot writing skill notes

### Scene composition checks

For a new scene task, use at least two scene composition checks. Keep any look judge at or below a fifth of the outcome weight; the scene measures carry the rest.

A task about how a place is built (`lead:scene`: layout, placement, framing, sight lines, spacing, light) is graded
by the scene composition measures, never by the HUD: `frame` (in the shot, how big, how centred, how hidden),
`sight` (one place can see another), `clearance` (how far apart two sets stand; below 0 sunk in), `overlap` (nothing
sunk into anything), `spacing` (even, symmetric, how many in a region), `coverage` (how much of an area is lit),
`silhouette` (the outline drawn alone from the camera). [this guide](scene-composition.md)
is the how-to with a worked task; [scene-probes.md](scene-probes.md) has every field. The short version:

- say the composition in the instruction ("the stalls back off the road so carts pass"), never a number;
- select by a actor tag or class the start already has, never a name only the reference gives a piece;
- put the camera or the eye at the spot with the play's inputs (`teleport_to` an actor the start has, with `face`),
  and read `frame` or `sight` over a window after it;
- what a player sees reads drawn bounds (`frame`, `sight`'s target, `silhouette`), what a body bumps into reads
  collision (`clearance`, `overlap`): pick the one the ask is about;
- lines at visible scale, from the start's and the reference's readings ("a metre clear" passes at 75 cm; "evenly
  spaced" is `nn_spread` at 0.15 or less); two-sided ("seen from the gate", "hidden from inside the tavern") and
  whole-play (`min` or `max` over a play sampled every 0.1 s);
- name a second correct layout (other positions, the same composition) and hold every check to it.


## Pilot composition reference

| Task | Goal | Checks | Limits |
|---|---|---|---|
| structure and placement (`scene`) | buildings, props and dressing that stand where they belong | `clearance` between what must stay apart (stalls and the road), `overlap` `pairs` 0 (nothing sunk into anything), `spacing` (even rows, symmetry), `actors` `count` in bands, `pieces`, `drawn` near points ([this guide](scene-composition.md)) | a count of parts is a proxy for "detailed": judge the look, read the placement |
| camera framing (`scene`) | the player and the action stay framed in tight and open places; a landmark framed from where it is asked | `frame` `on_screen`, `offset`, `third`, `occluded` of what must be framed; `sight` `clear` from where it must be seen (two-sided: hidden where it must be hidden); `silhouette` `inside`; `camera` `occluded` and `pawn_on_screen` over several routes | a different correct camera sits at another distance: bands from the start, not the reference's number |
| lighting and look (`scene`) | light where the brief asks and dark where it should stay dark | `coverage` `share` over the area asked (two-sided: a corner that stays dark), `light` brightness at points, `grading`, two-sided by place; the one `looks_as_asked` judge, 20% of the weight at most | exposure differs between builds: calibrated lines; never a pixel literal |
