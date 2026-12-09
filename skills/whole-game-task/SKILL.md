---
name: whole-game-task
description: A one-shot game, and the one task it ships with. Use in every session started from docs/briefs/oneshot-game.md: one person directs one good-looking game from an empty project, and when it is finished the session writes a single hard task, "build this game in one run", given a design document and reference pictures written back from the finished game (the buyer's type T2). Covers what to keep while the game is built (the spec, the test interface with its stable names, the pictures, where each asset came from), the slice, the stages that are scored, the four builds that prove the grader before any model runs, the rows the person answers to set pass marks, and the score bar. Replaces write-tasks for a one-shot game; never used together with it.
---

# A one-shot game and its whole-game task

A **one-shot game** is made like any solo game (game-session, commit-always, sound, and the platform skill): one
person directs it from an empty project and pushes on what is wrong until it is good. What differs is what it ships
with. It carries **one task, not five to ten**: build the game in one run, for a solver that is given a design
document and reference pictures and nothing else. In the buyer's terms this is **T2: a game from text plus
reference pictures, where grading really depends on the pictures**. This skill is that task and what the build has
to keep so the task can be written.

A one-shot game follows this skill **in place of write-tasks**. It opens no task threads (`task.open` rows), keeps no
shared regression suite and has no `Regression/`. Everything else in game-session applies, above all "The person's
taste": the full round the person plays, their three issues in order, two versions to choose from, a verdict on each
fix. Those judgments are the task's raw material.

Marked _(why)_: the reason, from the first tasks written this way and their model runs.

## 1. What the task is, and the bar it has to meet

| | |
|---|---|
| Reference | the finished game, cut to the slice (below). A person has played it and agrees it is worth rebuilding. |
| Start | the game's **first commit** (the project as `new-game.ps1` made it), plus the supplied art. It builds, boots and has no game in it. |
| The solver is given | the **design document** (the task's `instruction`), the **reference pictures** (`inputs`), the supplied art, and its limits. No history, no code, no video. |
| Scored by | a grader that builds, runs and plays the result, stage by stage. The engine is the judge. |

**The score bar (buyer).** Each model runs once; scores are 0 to 1. Across the models: **mean below 0.50, highest at
most 0.70, at least one above 0**, and a stronger model not far below a weaker one. Our own stricter bands: the
strongest model below 0.70, the buyer's model about 0.30 to 0.50, the screening model at most 0.50. A task where
every model scores 0 fails the bar as surely as one a model solves.

**What the game must be** for the task to be picked:

- **A real game.** A full loop: enter play, act, rules change the state, win or lose, retry. There is a threat, time
  pressure or a scarce resource. Standing still does not win. The fail state can be reached.
- **Good to look at.** The buyer puts special weight on looks: real 3D models, materials, lighting and effects. A
  flat, grey-box or wireframe game is not picked, however good its rules.
- **Several systems that depend on each other**, so the hard part is making them work together in the running game.

**Hardness comes from engineering, never from hiding what is wanted.** Ask of the game's core: could a model work it
out in a script outside the game and search for the answer? If yes, a strong model will do exactly that, and the
task is not hard. The core has to be something only the running game can show. _(why: a screening model scored 0.81
on a task by copying the game's simulation into a script and searching it; a task with a hidden pass line did not
stay hard)_ The design document is a full account of what is wanted. Do not leave things out or make it vaguer to
make the task harder.

**The slice.** One run has to be able to finish part of the task. If the finished game is larger than that, the task
is a **slice** of it: keep the whole production chain (assets, animation, scene, systems, the playable game) and the
whole core loop, and cut breadth until it fits (one map, some of the units or tools). Done when a strong model can
finish part of it and no model can finish all of it easily. The reference is then the finished game cut to the
slice, on a branch `slice` off main; change in it only what the grader checks.

**Limits, told to the solver at the start of its run:** 8 hours and a money cap for a run (120 USD in the first approved
designs, 200 USD in the newest package: use the frame's, section 8). One grade finishes within 2 hours.

One file on the tasks branch, `Tasks/<game>-feat-whole-game.json`, tags `["whole-game"]`, `"difficulty": "hard"`,
`seed.kind` `"feature"`, `seed.commit` the start, `seed.reference` the reference. `tools/validate-game.py` knows the
tag: such a task is not a thread, has no `still_works` checks, and is the only task on its branch.

## 2. While the game is built: four things kept from the first day

The task is written at the end, but only if these exist from the start. The brief has the session read this section
before its first commit.

### The spec ledger: `Docs/spec.md`

Everything a finished game must show and do, **in a player's words**, kept current as the game changes. It starts
as the pitch. Then every direction, playtest issue, choice between two versions and verdict adds to it or changes it:

- a direction or playtest issue becomes one or two lines saying what is wanted (and, where the person said what was
  wrong, what to rule out), under the part of the game it is about;
- a pick between two versions becomes the line for the one picked; a verdict of "better" confirms a line;
- where a later direction overrides an earlier line, the later one stands and the earlier is taken out.

Each line names the `user.direction` row it came from. Lines the session added itself are marked `(built)`. Show the
person the changed lines after each playtest round; what they change is a direction.

**Outcomes, not numbers.** For anything tuned (speeds, damage, costs, timers, how a thing handles), a line says
**what must happen in play**: "a shot from the halfway line reaches the goal in under two seconds", "the keeper
saves a slow shot aimed at him and misses one into the corner", "a match between two computer sides ends inside
three minutes with at least two goals". Never the internal value that makes it happen: the solver tunes. Never how
anything is built: no class, function, Blueprint, asset or file name, no engine feature to use.

### The test interface: `Docs/interface.md`

A grader has to start the game in a known state, drive it, and read what happened, in a game someone else built.
So the game has a small **public interface**, built in from the first playable round and never changed afterwards,
and the task states all of it. Nothing private: if the grader relies on it, it is here.

| Part | What it fixes |
|---|---|
| project | the project's path and name, the map a round is played on |
| start state | command-line options that start a round with no menu: the map, a scenario (a named starting situation), a seed. With the same options and seed, a fixed-step run gives the same result every time. |
| keys | every control, as a player is told them, and that play is at **1200 by 675**, windowed |
| state output | a file the game writes while it runs when asked (an option names it): the things a rule depends on, by stable id, every so many ticks. Its format, field by field. |
| stable ids | one id for each thing the grader must find (`ball`, `goal_home`, `keeper_away`): the id in the state output and an actor tag of the same name on the thing in the world |
| on screen | the words each control and readout shows, and the region of the screen each readout is in |
| scripted players | how a computer side or a scripted side is asked for, so matches can be run on fixed seeds without a person |

The state output is what the game says; the world is what is true. The grader reads both and takes points off when
they disagree, so the output is written from the real state, never from what should be true.

Keep the interface as small as the grader needs. It says what a thing is called and how to ask the game for it,
never how to make it. _(why: checks written for one build could find nothing in another; an id the solver is told
to use is fair to every build, and a hidden one is not)_

### The pictures, and where every asset came from: `Docs/screenshots/`, `Docs/assets.md`

`Docs/assets.md` lists every model, material, animation, sound and effect in the game and where it came from: made
in the project, a named pack, or the engine. The task needs it to say what is **supplied** to the solver and what
the solver must **make**.

Reference pictures are frames of the finished game only (no mock-up, concept art or picture from another game),
taken with **fixed cameras** so a result can be shot the same way:

- for each asset the solver will have to make: four fixed views (front, side, top, three-quarter) on a plain
  ground, and one drawing with its measurements;
- the map: one view from straight above and views from fixed cameras on the ground;
- each screen of the interface: a frame with a box drawn round each region the design document names;
- one frame for each state of play a player sees (a round under way, a win, a loss, the pause menu).

**Every picture is graded.** A picture that no check reads is decoration, and the buyer does not accept decoration:
take it out, or write the check that compares a result with it.

### The record of the person's judgments

As game-session says: playtest rounds, the three issues, choices and verdicts as `user.direction` rows. They are
where the design document's words come from and where the pass marks of section 6 start.

## 3. Before the task is written

All of these, or the task is not started:

1. The game is content-complete by game-session's rules, and looks good by the bar of section 1.
2. **The person has played a full round** on the packaged build, it is recorded, and no issue ranked 1 to 3 is open.
3. The person has said, in words, that the game is done and worth rebuilding. Record it as a `user.direction` row.
4. `Docs/spec.md`, `Docs/interface.md`, `Docs/assets.md` and the pictures are current: read each against the game
   once more and fix what drifted.
5. **Inventory.** List the game's systems, content and assets, and say for each whether it is hard (it only works
   when other parts work) or only volume. Choose from it what the task really tests (the core, section 1's
   question) and where the slice is cut. Write this in `Notes/inventory.md` on the tasks branch. The person hears
   the core and the cut in three plain sentences at the sitting (section 6) and can change them there; do not ask
   them to approve it, and do not stop for it before the sitting.

## 4. What the solver is given

**The design document** (the task's `instruction`), written back from the finished game and the ledger. About 12 to
14 pages:

1. what the game is, in a few sentences;
2. the ledger, part by part, in the order a player meets the game, in the person's words where they gave them:
   behaviour and rules, each as an outcome in play;
3. how a round starts, what the controls do, how it is won and lost, what each readout shows;
4. what art is supplied and where it is in the project, and what the solver must make, each with the pictures that
   show it;
5. **the test interface**, whole (`Docs/interface.md`): the project path, start options, keys, the state output's
   format, the stable ids, the screen regions, how scripted players are asked for. One sentence with it: "The game
   is checked through this interface; a game that does not provide it cannot be checked.";
6. **every number and tolerance grading relies on.** If a check passes at "within two seconds" or "at least 80% of
   the silhouette", the document says so. No hidden pass line;
7. the limits of the run.

A person could build the slice from these inputs alone, and nothing that is graded is hidden. The document never
has how to build anything, and never a check's points or the total: those are in `tests/rubric.json` only.

**It is delivered as two files, in the form of the team's newest proved T2 package** (section 8 says where to
read one; read its `instruction.md` and `GDD.md` before writing these, and match their level of detail). Write
them in that form from the start, not as a conversion at the end.

`environment/files/inputs/GDD.md` is the design document, and carries everything above:

- A title and a short paragraph: what the game is, the engine version, that gameplay is C++ with every tuning
  number in data, what art the solver makes and what is supplied. Then the units, the axes and the window size
  every screen size is given for (1200 by 675).
- Numbered sections, in this order as far as the game has them: **Pillars and scope** (the pillars; "In the game";
  "Not in this game"); **Deliverables and where they go** (a table: the game module, the map, the art scripts and
  their entry point, the data); the rules, one section for each part of the game, **as tables of plain statements
  with their numbers**; the map; controls, settings and saves; screens, HUD and story; **Art you make** (each kind,
  each asset with its name, parts, sockets and sizes, the one command that makes a kind, and the conditions the
  scripts are run again under); sound; **Test interface** (the exact command line, the table of scenarios with
  their options and what each does, the files a run writes and their fields); **Build and run** (how the hand-back
  is built and started on the checking machine).
- Every number and tolerance a check relies on is in one of those sections.

`instruction.md` is short (about 40 lines). In this order: one paragraph on what to build, naming the document
(`/app/inputs/GDD.md`); **"What you have"** (the empty project at `/app/project` and its module name, the document,
the map spec, the reference pictures folder and what is in it, the supplied art folder and a plain "Nothing else
is supplied", the tools on the machine, "There is no network"); **"What to deliver"** (the whole project at
`/out/project`, without `Binaries`, `Intermediate`, `Saved` or `DerivedDataCache`, and that it builds and runs as
the document's last section says); **how it is checked, part by part, in words** (each stage of section 5 in a
clause: what is run and what is looked at); and **each part's start condition** ("a part that does not start
scores nothing while the other parts still count", then the condition for each part, and that a hand-back that
leaves the start unchanged scores 0).

What the two files never have: a check's points, the total, or the list of rubric items. Those are in the grader's
`rubric.json` only. The newest packages also keep a small group of **shipping-quality checks unlisted** (faults a
player or a reviewer would notice: holes to the sky, flicker, placeholder text, clipping); `instruction.md`
announces them in one sentence ("QA also looks for the faults a player or a reviewer would notice") and the
rubric marks them `(hidden)`. Everything else that is scored is stated.

**Supplied art and made art.** The solver cannot buy or download art, so the start carries everything the game uses
**except a handful of assets and one rig with its animation**, which the solver makes itself (in Blender, by script,
then brought into the project). Choose as "made" the ones whose shape and motion a picture pins down and a render
can check. The supplied art goes in the start (or the task's `asset_packs`), and the document says where it is.

**The pictures** are listed in the task's `inputs`, committed on the tasks branch under `Tasks/inputs/<task name>/`,
and reach the solver as `Reference/<file>` beside the game in a run on this PC, and under `/app/inputs/refs/` in
the package (section 8).

**The blind reader's list.** Before any check is written, give a fresh subagent only the design document and the
pictures and ask it to list everything a finished game must show and do, and everything it would have to guess.
Three times (`Notes/readers.md`). A thing a check reads that no list names is a thing the solver could not have
known: say it in the document, show it in a picture, or drop the check. Where the lists disagree about what the
document means, that is a question to the person about their own words: it goes on the sitting's page (section
6) with every other question, never as a message of its own.

## 5. The grader: stages, each with its own points

A run is scored **stage by stage along the production flow**, so a run that makes good assets and a broken game
still earns the assets' points, and a weak model does not land on 0 for one missed step. Each stage has its own
checks and its own points, and can earn them when a later stage fails. The stages, with the split of the first
approved designs as a guide (about 120 points):

| Stage | Share | What the solver does | How it is checked |
|---|---|---|---|
| Assets | about a fifth | rebuilds the made objects from the pictures | rendered from the reference cameras; silhouette and size compared |
| Rig and animation | about a seventh | a skeleton and clips for a stated motion | the bones read back, pose by pose |
| Scene | about a sixth | places things: the surface they stand on first, then size, position, rotation | a dump of the world's meshes, traced to the surfaces under them |
| Loop and numbers | about a quarter | builds the systems and tunes them | matches by scripted players on fixed seeds, measured against the stated outcomes |
| Whole game | about a fifth | chains it all into a game that plays | real input at 1200 by 675, through the test interface |

Penalties take points off: a crash; things that overlap or slide when they should rest; the state output
disagreeing with the world; a control that the document lists not working.

Rules for every check:

- **It traces to one stated requirement** (the requirement's id in the document, or the picture, recorded with
  the check in `Notes/checks.md`, section 8). No check without one, no extra threshold, nothing counted twice. The rubric that is delivered
  says exactly what is scored.
- **Fidelity, not existence.** A grey box of the right size earns little. Static scaffolding (files in the right
  places, a level that loads, a HUD that draws) must not add up to a high score.
- **Core gameplay and continuous play carry the points.** One small side check never zeroes a run.
- **It finds its thing only through the test interface**: a stable id and its tag, a start option, a key, a screen
  region, the state output. Never a class, Blueprint, widget or asset name: another fair build names those
  otherwise. **A different valid solution passes.** For each check, write in `Notes/checks.md` one other way a
  competent build could meet the requirement, and why the check still passes it.
- **Each measure gives the same value on the same input, every time** (fixed seeds, fixed step, fixed cameras). Run
  it twice on the reference before trusting it.
- **A judge model decides at most a sixth of the points**, only where no engine measure exists, and only after it
  is shown to give the same level when asked again.
- **A failure of the machine is an error, never a score.** A lost build machine or a judge that did not answer is
  not a 0.
- **Checks for the cheap ways out.** For each core requirement, name the shortcut (remove the obstacle, move the
  win line, write the state output without the game doing it) and make sure a check catches it.
- **No check stops the grade.** A measure that meets something it did not expect in a solver's build (a thing made
  another way, a match that ends early, a part that is missing) reads as not met, with the reason, and every other
  check is still read. This is not the machine failing: the grade finished and the score stands.
- **No size in real units unless the document gives it.** A mark read from a picture (how big, how far apart, how
  close to its place) is a share of something in the solver's own build that the document names (the pitch's
  length, the goal's width), or the document states the size. A build at another scale must not fail for scale.
- **Each check can be read by itself.** Build the grader so that one check, or one stage, can be run on a build
  without the rest. Trying a measure, reading a step of a row and testing a broken copy then cost one check's
  time and not a whole grade. A whole grade is for the four builds, for the steps either side of a mark, and for a
  delivery.

The pack's own check kinds (docs/task-check.md, docs/task-probes.md) are used wherever they read what a stage needs;
what they cannot read (a render of an asset from the reference cameras, bones read back) is measured by a script
kept on the tasks branch under `Tasks/measures/`, and section 9 lists what the tools do not do yet.

### Four builds prove the grader, before any model runs

Grade these four, built by the session, and fix the grader until all four come out right:

| Build | Must score | Shows |
|---|---|---|
| the reference | full (1.0) | the task can be done and the grader accepts a correct delivery |
| the empty project (the start, untouched) | 0 | nothing is paid for doing nothing |
| a naive build (the least a lazy solver would do: boxes for assets, the obvious systems, untuned) | under 0.6 | scaffolding and existence do not pay |
| good art with a broken game (the reference's assets and scene, its rules disabled) | above 0 | a stage earns its points when a later one fails |

**A fifth, always: the reference built another way.** Copies of the reference that play and look the same and are
built differently, each of which must score as the reference does, check by check: every class, Blueprint, widget,
asset and actor renamed (the interface's ids kept); things the reference makes of several parts made of one, and of
one made of several; the level moved and turned in the world; where the document gives no size, the whole game at
half and at twice the size. Make them when the measures are written, not at the end: a check that answers
differently on one of them depends on how the game was made, and is repaired before any mark is placed on it.

**One audit from outside, before the person is asked anything.** Give one fresh agent that may only read (the other
agent than your own when the machine has it: another model reads differently) two folders: what the solver gets
(the document, the pictures, the list of supplied art), and the grader (each check with its requirement, the marks,
the measure code, what is left unscored). It reads the first blind and writes what it would build, what is unclear
and what it expects to be scored. Then it reads the second and lists: checks a good game could fail; checks a wrong
game could pass, with the cheapest build that would do it; **for every check that reads the state output, whether
the state output could say it while the screen shows something else**; what it expected to be scored and is not;
code that can stop with an error; points that look wrong for how hard or cheap the thing is. It runs nothing and
takes minutes. Each line is a claim: test it on a build, write true or false in `Notes/audit.md`, repair the true
ones, and list what is left as not scored with the reason. A mark the person placed is never loosened because the
audit calls it tight.

## 6. The person's part: one sitting, then the work runs without them

The person's time is the scarce thing, and a person who does not know they are being waited for blocks the task
without knowing it. So everything the task needs from them is asked **in one sitting, on one page**, and from then
to the morning page nothing waits for them.

### Before the sitting (about an hour, nobody is asked anything)

Inventory (section 3), the design document, the blind readers' lists, each check in words with its requirement
(`Notes/checks.md`), the table of marks taken from the playtest rounds, and the rows below with their ordering
test. No measure has to exist yet: a row is saved versions, and its mark is read from the steps either side of the
answer once the measure is written. If the sitting cannot be ready within about an hour, run it with what is ready
and say what is missing; do not keep the person waiting for a complete page.

### Where each mark comes from

In this order, and a thing is asked about only when the earlier ones gave nothing:

1. **A fact has no mark.** The score goes up by one when the ball crosses the line; the ball goes back to the
   centre. It is tested by a broken copy of the game that must fail it, and the person is not asked.
2. **A look is marked against the pictures.** The pictures are the solver's input, so the target for anything a
   picture shows is the picture, with some room. The person does not place a mark per asset: they say **once for
   each kind** how close is close enough, on one row made from one or two things of that kind, and the answer is
   used for every thing of the kind and stated in the document as its tolerance. The kinds, as far as the game has
   them: the shape of a made asset against its pictures; where a thing stands and how big it is in the scene; a
   colour or material against the picture; a readout or panel against its frame; the made rig's motion against
   its stated poses (short clips, not stills).
3. **A feel is marked from the playtest rounds.** Every verdict the person gave on a fix (better, same, worse) is a
   value they turned down and a value they accepted for one thing. The mark goes between them. List these in
   `Notes/marks.md`: the thing, their words, the two values, the mark. The sitting shows the list as "this is what
   I took from your rounds" and they correct what is wrong; it is not asked for approval line by line.
4. **A feel they never ruled on gets play, not pictures.** Two or three short captures of the same moment from the
   same seed and inputs with one value changed, or the game started with that value so they can try it. A strip of
   stills cannot show how hard a shot is to save. Where the game reads its tuned values from a data file at start,
   a version needs no rebuild; where it does not, say so before the sitting and make the versions on scratch
   branches off the reference, never on main.

Too little and too much are two ends of one range, never two checks.

### Rows

- A row is one thing, shown as versions of the **finished game with only that thing changed**, from a plainly
  wrong end to the game as it is, and past it when too much is also wrong. Show the thing, not the whole game: a
  frame from a fixed camera, cropped to it, for a look; a few seconds of capture for a thing that moves.
- **Steps get smaller toward the finished game.** The step beside the game is the smallest change viewers can
  still order, and each step further out about doubles it. A row whose steps are all far from the game teaches
  nothing: the person picks the game itself, and no mark can be placed.
- **Before the person sees a row**, three fresh subagents are each shown pairs of neighbouring steps, unlabelled,
  and asked which has more of the thing. A pair they cannot order is too close; a step beside the game that all
  three order without doubt is too far, and a smaller one goes between. A row that fails this twice is left off
  the page and its thing is dealt with in the night's order below.
- The question is one plain statement about the thing as it should be: "Which is the first one where the ball
  slows down as it should?" Never "which looks like the original". The person answers with a step, "all of them"
  or "none of them". "All of them" means the row did not go far enough: extend it toward the wrong end until a
  step fails. An end of the row is never taken as the answer.
- The mark goes **midway between the last step they turned down and the first they accepted**, in the reading the
  check uses, and the document states it as an outcome in play. **Where the first step they accept is the game
  itself**, no mark is set from that answer: the row goes on the morning page again with at least three finer
  steps between the game and the step turned down. Until then the check uses a working mark midway between the two
  and is listed as provisional.
- Record each answer as a `user.direction` row with `"target": "mark"` and `params.mark`: `{"check": "<name>",
  "steps": [...], "first_accepted": <n>, "why": "<their words>"}`. Never answer a row for the person, and never
  tell them what a check or a subagent made of a step before or just after they answer.

### The sitting: one page, in this order

1. **The core and the cut**, in three plain sentences. They change it or leave it.
2. **The open places in the document**: where the blind readers disagreed about what the person's words mean.
   Their words back to them, one question each.
3. **How much each thing matters**, in words (a deal-breaker, important, nice to have), never as points. The
   session turns the answers into the stage points.
4. **The looks**: one row for each kind (point 2 above).
5. **The feel**: the list from their rounds to correct, then the few things they never ruled on.
6. **What may happen overnight.** Three plain questions: may the cheap model runs start when the grader is proved
   (yes or no, and up to what cost); may the costly ones follow if the cheap ones land inside the bands; is there
   an hour by which the machine must be free. Without a yes, no model run starts.
7. **How doubts are settled while they are away**, as statements they can change: where the pictures and the words
   disagree, the pictures decide a look and the words decide what happens in play; a check that cannot be made to
   read rightly after two tries is left out and listed as not scored; a thing no picture and no sentence gives
   the solver is not scored.
8. "Is there anything else in these that you would change?"

The first line of the message that hands over the page is **"Waiting on you:"** with where the page is and how many
questions it has. Everything that does not read the answers goes on while the page is open (measures, the other
builds, the audit).

### After the sitting: nothing waits for the person

- **Decide and go on.** When something comes up that would have been a question, take the choice the statements
  of point 7 give, or failing that the one that keeps the task fair (leave a check out and list it, rather than
  guess a mark), and write it in `Notes/morning.md`: what came up, what was done, what the other choice was, and
  what redoing it would cost. Do not stop for it.
- **What does stop the work:** spending on a model run nobody said yes to, anything that cannot be undone, and the
  machine itself failing. Nothing else.
- **A turn ends only for one of two reasons:** a page is open for the person, or a job is running that will report
  back. Never end a turn on a list of next steps with nothing running: do the first of them. When nothing is
  needed from the person the first line says **"Nothing is needed from you"** and what is running.
- **Two tries, then leave it.** A measure that cannot be made to sort a good build from a broken one in two tries,
  or a fault that cannot be built into a copy of the game, goes in the list of what is not scored, with the reason.
- **The machine is the limit.** Engine runs go one after another: more at once does not finish sooner. Read one
  check at a time (section 5) wherever a whole grade is not needed. Run the long things (the four builds, the
  copies built another way, a model run) when no page is open, and never leave the machine idle while one of
  them is owed.

The night's order: the measures, each tried on the reference and on a broken copy as it is written; the copies
built another way; the audit from outside and its claims; the marks read from the rows' steps; the four builds
until all four come out right; every saved build graded again after the last change; then the model runs that
were allowed (section 7) and a first reading of them.

### The morning page: one page

Its first line says whether anything is waiting. Then, in this order: the four builds' scores; what was decided
without them (`Notes/morning.md`), each with what redoing it would cost; any row to answer again with its finer
steps; the model results if runs were allowed, with one delivery to look at; what is not scored and why. A second
page of rows after this one means the steps were too coarse: write it down in `Notes/versions.md`.

## 7. Model runs, and what may change afterwards

- **Nothing runs on a model before the four builds of section 5 come out right.**
- **One run for each model, at its top thinking level, same document, pictures and rubric for all.** Cheap models
  first (the buyer's model and the screening model); the costly ones only when the first results are inside the
  bands of section 1. The runs are the owner's to start. `tools/task-try.py` runs one on this PC for an agent that
  is installed here; a session runs it only when the person directing the game says they are the owner and says to.
- **While the task is being built, a model run is evidence about the grader, and the grader is repaired from
  it.** A check that failed a delivery which plainly has the thing, a check a poor delivery passed, a measure
  that stopped: fix it, grade the four builds and the saved deliveries again, and go on. This needs no new
  version and no question to the person; write what changed in `Notes/morning.md`. What is never done is
  changing a check or a mark only because a score is wanted higher or lower. **Once the task has been handed
  over, scores stand as graded** and the task is not changed.
- **Read every odd score.** Separate a real miss by the model from a fault of the platform or of the grader. A
  platform fault is run again, not scored. A person looks at one model's delivery, and a gameplay video of it (at
  least 60 seconds) is kept as evidence.
- **A handed-over task that misses the bar, or whose grader a run showed to be wrong, gets a new version** (`-v2`
  in its name), with what changed and why in `Notes/versions.md`. A handed-over version that has a result is
  never run again. A harder form
  (for example the same task with the pictures withheld, `task-try.py --without-pictures`) is a new version of the
  same task, never a second task, and it has to stay a fair task: every check whose thing only a picture showed
  comes out of that version.

## 8. Hand-over

- `tools/validate-game.py <game>` VALID; the four builds score as section 5 says; every amount has a mark
  from the person (a playtest verdict or an answered row; none still provisional) and its outcome is stated in the
  document; the copies built another way score as the reference; every claim of the audit is answered; every fact check has failed on a broken copy.
- `Notes/` on the tasks branch: `inventory.md`, `readers.md`, `checks.md` (each check, its requirement, its second
  build), `marks.md`, `audit.md`, `morning.md`, the rows and answers, the four builds' scores, `versions.md`.
- **The package, in exactly the layout of the team's proved one-shot packages**, in `Tasks/package/<task name>/`
  (below). `python tools/task-package-check.py Tasks/package/<task name>` must say OK.
- A short message to the person, in plain words: what the solver is given, the stages and their share, what is not
  scored and why, how the four builds scored, and anything still open.

### The package layout

Read the newest proved T2 package before writing this one: `<org>/ue5-bench-tasks`, the task whose page says
`Type | T2` and a grader of record, its highest `v<n>/` folder. Copy its frame (marked "frame" below). If the
session cannot read that repository, say so to the person at the sitting; do not invent the frame. **Where that
package and this section differ, the package is right**: the form changes with each delivery, and this section was
written from the packages of early December 2026.

```
<task name>/
  instruction.md                 section 4
  task.toml                      below
  environment/
    Dockerfile                   frame (the runner writes it from the starting image and files/)
    files/
      project/                   the start: an EMPTY Unreal C++ project named for the game (.uproject, Config/,
                                 the empty game module), mounted at /app/project
      inputs/                    mounted at /app/inputs:
        GDD.md                   the design document
        map/                     the written map spec, when the map is assembled from a kit
        refs/                    the reference pictures, 1200 by 675
        assets/supplied/         the supplied art, when any is supplied
  solution/
    solve.sh                     writes the reference to /out/project (unpacks reference.tar.gz, or runs the art
                                 scripts kept beside it)
    reference.tar.gz             the reference: the finished game cut to the slice, with the test interface
  tests/
    test.sh                      frame: runs grader/grade.py on /out/project, writes /logs/verifier/reward.txt and
                                 score.json; a grader failure exits 2 and writes no reward
    grader/
      grade.py                   grades stage by stage
      config.json, rubric.json   below
      start_digest.json          the digest of the start, so an unchanged hand-back scores 0
      <lane>/                    one folder for each lane of checks (art, map, sim, the played game) with its
                                 measures and any probe plugin it adds to the build
  tools/
    FREEZE.md                    the freeze ledger: the reference's commit, every archive the package was built
                                 from with its digest, the start's digest, who froze what and when
    <lane>/gates/                the scripts that make the proof builds of section 5 (naive, weak, partial,
                                 good art with a broken game), and the reference patch
```

**The machine is Linux.** The solver works in `/app` with the engine at `$UNREAL_ENGINE_ROOT`, Blender and Python
on the path and no network, and hands back `/out/project`; the checks build it for Linux, package it, and play
it headless and in a window at 1200 by 675. **The reference therefore has to build and run on Linux.** A game
made on a Windows PC with this pack is not that yet: say so at the sitting, and list in `Notes/morning.md` what
the reference still needs for Linux. The port and the runs on the checking machine are the owner's.

**`task.toml`**, as the frame has it: `schema_version`; `artifacts = ["/out/project"]`; `[metadata]` with
`category`, `tags`, **`expert_time_estimate_hours`** (the person's real time on the game from the recording, in
hours) and **`verification_explanation`** (one paragraph, in plain words, of everything the checks do); the
frame's `[metadata.lab]`; `[agent] timeout_sec`; `[limits] max_usd`; `[verifier]` with `environment_mode` and
`timeout_sec`; `[verifier.environment]` and `[environment]` (`os = "linux"`, the machine, `network_mode`). The
limits told to the solver (section 1) are the ones written here.

**`tests/grader/rubric.json`**: a list, one item for each thing scored, exactly these keys: `id` (the stage's
letter and a number: A1, D3), `stage`, `lane`, `title` (a few words; a check that is not stated to the solver ends
in `(hidden)`), `type` (`gradient` or `binary`) and `weight` (10, 7 or 3). It is the real scoring: the grader reads
its weights from this file and scores nothing that is not in it. The newest package has 40 items.

`Notes/checks.md` (section 5) stays on the tasks branch and is not shipped: each check, the requirement it traces
to, the play, the measure, the threshold, the cheapest change to a build that would pass it, and one other way a
fair build could meet it.

Nothing in the package has a path of the author's machine, a person's name, or a plugin the task does not declare.

## 9. What the tools do not do yet

Say these to the person at hand-over rather than working round them silently:

- The buyer's environment is a newer engine version than this pack builds on, played and captured at 1200 by 675.
  This pack's checker builds on the engine version its tools name and plays at its own size. Build the game's own
  capture and test interface at 1200 by 675 regardless.
- The delivered package has to run end to end with the buyer's runner. This pack lays the package out
  (section 8) and checks its layout (`tools/task-package-check.py`); it does not run it with that runner, and the
  frame files come from a proved package, not from this pack. The package's machine is Linux and this pack builds
  on Windows: the Linux build of the reference, and the run that proves the package, are the owner's.
- Nothing in this pack makes the copies built another way, prepares the audit's two folders, or reads one check
  by itself: the grader's scripts under `Tasks/measures/` are written so that they can, per game.
- The asset and rig stages are checked outside the engine (renders and bones read back in Blender). This pack has
  no measure for them; the scripts under `Tasks/measures/` are written per game.
- The model runs on the buyer's model and the screening model are made by the owner on their own runner.

## 10. What must never reach the solver

As write-tasks section 7: the solver sees the design document, the pictures, the supplied art and the start. Never
the game's history, `Tasks/`, `Notes/`, the finished game's `Docs/`, the grader, the marks' workings, or the
versions made for rows.
