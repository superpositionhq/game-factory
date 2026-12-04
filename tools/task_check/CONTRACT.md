# Task checker temporal measures

## Optional motion tracks and agreement

These measures add checks only when a task names them. Keep the instruction about the behavior a player should see;
put selectors, tolerances and pass lines in the hidden checks. Do not require a particular physics component or a
particular implementation. Exercise the motion in the play and leave enough time after the last disturbance.

`{"probe":"track","select":{"name":"Crate"},"reduce":"free_fall"}` follows at most 16 selected bodies for the
play. `reduce` is `free_fall` (largest airborne acceleration error as a share of gravity), `energy_gain` (largest
passive mechanical energy rise per unit mass), `still_after` (largest displacement after the last disturbance plus
`settle` seconds), or `jitter` (count of sustained alternating second differences above `noise`). `of` combines
bodies with `max` (default), `min`, or `mean`; `window` limits the evidence time. `settle` defaults to 1 second.
A disturbance means a scripted input or a change in contact count. A frame is airborne (free_fall) when the body touches nothing but other followed bodies that are themselves airborne, the play sends no input and it moves: select every body that flies together (a stack thrown as one), and a body lying still is never in flight. energy_gain starts again after a push (the body touches something that moved that tick: a second body landing on it, a car it rides). Three valid ticks are needed to read a body;
free fall needs an airborne run of at least five ticks. A short or malformed selected body's track is not measured.

The plugin records tick time, position, velocity, nearby contact count, input activity, angular velocity and mass.
The four reducers use the first five fields; energy is per unit mass. Unity and Godot distances use metres, energy
uses metres squared per second squared, and default jitter noise is 0.002 metres. Unreal distances use centimetres,
energy uses centimetres squared per second squared, and default jitter noise is 0.2 centimetres. Near contacts are
geometric observations, not a claim to expose the solver's complete contact manifold. `free_fall` and `energy_gain`
need positive world gravity. Stillness with no remaining settling window fails; an unread track is never zero.

`{"probe":"agree","a":{"probe":"ui","select":{"kind":"text","text":"^Air"},"field":"number"},
"b":STATE_MEASURE,"tolerance":1,"lag":0}` reads whether two sampled measures agree over time. `STATE_MEASURE` is
an ordinary scalar actor/object measure. `tolerance` is required; `lag` is a nonnegative sample count, reading b
that many samples after a; `window` limits a's times. A missing sample on a partly readable side disagrees; a wholly
unread side is not measured. Asset, file, screenshot, event, nested agreement, and track measures are not operands.

Before accepting a check, the reference and a second correct implementation must pass it, and a deliberately
incorrect implementation must fail it. Useful cases are constant-speed falling, energy injected on each bounce,
slow drift after landing, visible shaking, and a fixed HUD value while its underlying state changes.

## Optional support at rest

`{"probe":"track","select":{"tag":"ShelfItem"},"reduce":"unsupported_at_rest"}` with `{"op":"==","value":0}` checks that
what the instruction says comes to rest is held up by what is under it. It reads the seconds a selected body spends at
rest without support. At rest means slower than 2 cm/s with no input for at least four ticks. Without support means
any of: held in place by the game (kinematic, frozen, not simulated, gravity off, its fall locked); pinned by a joint
or constraint to the world or to something held; nothing of its underside within 1 cm of a collider that blocks it;
its centre of mass more than 1 cm outside the area its contacts span; or sunk deeper than `depth` (default 2 cm,
in centimetres) into another collider. Short slips of three ticks or fewer are ignored.

Why: a game can make a stack, a dropped item or a placed prop look settled by freezing it, pinning it with a hidden
joint, or letting it hang a little above or inside the surface. A player sees the difference as an object floating
or clipping; the engine's physics never leaves a resting body like that.

Use it only where the instruction says things fall, stack, land or rest (a crate dropped on a deck stays where it
lands; books stacked on a shelf). Support is read from below, so do not use it on things the instruction lets lean on
a wall, hang from a visible rope or sit in a holder. If the instruction asks for an object held or hung in place,
add `"allow":["held"]` or `"allow":["pinned"]`; the object must then still sit on something, unless both are allowed
and that is what the instruction describes. Select only the bodies the instruction is about.

Before accepting the check, the reference must read 0, and so must a second correct build (different sizes, a
staggered stack, a body resting near the edge of a ledge). A deliberately wrong build must fail it: an item frozen
in mid-air, one frozen after it starts to fall, one held up by a joint to the world, or one sunk into the floor on a
hidden collider.

## Optional contact: penetration, tunnelling and gap at impact

`contact` adds a check only when a task names it. Use it where the instruction asks for a contact behaviour a player
sees: cargo rests on a bed and never sinks into it, a fast ball never passes through a wall, a hit counts only when the
shot touches its target. Keep the instruction about that behaviour; selectors, tolerances and pass lines stay in the
hidden checks. It reads collision shapes, which can differ from what is drawn, so never use it where the instruction
speaks only of how something looks. It never requires a particular physics component: a body moved by script is read
the same way.

`{"probe":"contact","a":{"tag":"Cargo"},"b":{"tag":"Truck"},"field":"depth"}` reads, every tick, each body `a` selects (16 at most;
a projectile spawned later is read from then on) against `b`: the bodies another select matches, or
`{"static":true}` for every collision the physics does not move. A body's shape is its simple collision (boxes, spheres, capsules; a convex hull by its box) as the game made it,
read even when the game turned its collision off; a body with no collision at all is read by its drawn parts' boxes,
turned with them. `field`:

- `depth` (cm): the deepest penetration into a `b` shape held for 0.25 s. A tick's depth of 2 cm or less, or 2 % of
  the body's smallest extent, reads as 0 (an engine's resting overlap, or a landing the engine pushes back out within a few ticks), so a line such as `<= 2`
  fails only a real sink.
- `tunnel` (ticks): how often a body passed through `b` between ticks (the path of its centre from the last tick it
  touched no `b`, after at most 2 ticks of touch, to the next tick it touches none). A bounce off `b` and a body
  tumbling beside a surface cross nothing. Use `<= 0`.
- `gap_at` (cm): the smallest distance to `b`, less one tick's travel, around the moment its `since` event first holds
  (from 0.25 s before the sample before it to it). A hit counted only on contact reads 0; damage dealt from 3 m off reads
  about 300 less a tick's travel. It needs `since` (an event as a measure's `since` takes) and `b` a select, and no
  `window`. Sample the play often (`every` 0.1) so the event is placed closely.

`of` combines the bodies (default `max`; `min` for `gap_at`, the body that made the hit). `window` [t0, t1] keeps the
ticks inside it (depth, tunnel). A malformed frame, or an event that never comes, leaves the check unread, never passed.
Exercise the contact in the play: drop the cargo, fire the ball, fire the shot. Before accepting the check, the
reference and a second correct build (another collider shape) must pass it, and a deliberately wrong build must fail
it: cargo with its collision off sunk into the bed, a ball moved by script through a thin wall, damage dealt from metres
away.
