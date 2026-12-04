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
