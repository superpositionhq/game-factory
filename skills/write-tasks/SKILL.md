---
name: write-tasks
description: How to write the tasks a game ships with (Tasks/ on the repo's orphan tasks branch, never on main, one GameTask JSON per task, at least 5 and up to about 10 per game, at least 4 of them hard and the others medium, at least one of them a large feature, every one with at least 30 checks and 10 regression checks) so an agent can be given them in the game-creation environment: the tasks branch and its worktree, the one bar every task meets (a long thread of multiple edits from the game's real history: many commits, many files, several systems, every task medium or hard, never easy or a single fix), the four kinds as where a thread comes from, picking seed.commit (the parent of the thread's first attempt) and seed.reference (its final accepted fix), observation-only briefs, play_map, milestones and deterministic probe checks (pass/fail never by pixels; one judge for the looks asked and kept; one required probe per issue), limits, and what keeps a task gradable and unleaked. Use when a game session writes, moves or reviews tasks, and before calling a game complete.
---

# Writing a game's tasks

A game is complete when its repo's orphan `tasks` branch has `Tasks/`: tasks an LLM agent can be given on this game,
fair, checkable and not leaked. One file per task, `Tasks/<game>-<kind>-<slug>.json` (`kind`: `fix`, `corr`, `feat`,
`change`), in the task format `GameTask`
([docs/schemas/game-task.schema.json](../../../docs/schemas/game-task.schema.json), game-task/1), with `"name"` equal
to the file stem (run and grade ids depend on it; never rename a shipped task). At least 5 and up to about 10 per game, every one a
long thread of multiple edits (section 1). A game with fewer than 5 tasks is rejected, and a short task never fills the count: a game whose history does not hold 5 long threads is not ready. The tasks branch is the single source: tasks are loaded as `Tasks/*.json` from the
repos' tasks branches, and the packager ships them in the dataset split into the agent's and the grader's halves
(docs/game-format.md). Write tasks with this skill and the game-factory tools only, never with another skill
(AGENTS.md, "Only these skills").

## 0. Where tasks live: the orphan `tasks` branch

**Task work never goes into the game's history.** Tasks live on a branch `tasks` of the game repo that shares no
history with main, checked out as a git worktree **outside** the game folder (`<root>/tasks/<slug>`). The branch holds
`Tasks/<game>-<kind>-<slug>.json`, a short `README.md` (what the branch is), and optionally `tasks-workflow.jsonl`
(one row per task written, `op:"task.write"`, `target:"Tasks/<name>.json"`; never in main's `workflow.jsonl`).

Create the worktree once. When the branch does not exist yet (on origin either):

```bash
git -C <root>/games/<slug> worktree add --orphan -b tasks <root>/tasks/<slug>
```

With an older git that lacks `worktree add --orphan`:

```bash
git -C <root>/games/<slug> worktree add --detach <root>/tasks/<slug>
git -C <root>/tasks/<slug> checkout --orphan tasks
git -C <root>/tasks/<slug> rm -rf .
```

When the branch already exists on origin (another machine or session made it):

```bash
git -C <root>/games/<slug> fetch origin tasks
git -C <root>/games/<slug> worktree add <root>/tasks/<slug> tasks    # creates local tasks tracking origin/tasks
```

Then write the tasks in `<root>/tasks/<slug>/Tasks/`, commit there (`git -C <root>/tasks/<slug> commit`) and push:
`git -C <root>/tasks/<slug> push -u origin tasks` the first time, `git push` after.

- Never add `Tasks/` (or any task file) to main, never merge or cherry-pick between `tasks` and main, never point
  main's code, docs, README or `workflow.jsonl` at the tasks branch. The validator fails a repo whose main tracks
  anything under `Tasks/` or whose `tasks` branch shares history with main.
- The recording and live-replay hooks ignore commits on the `tasks` branch, and the delivered history leaves it out,
  so committing tasks costs the game's record nothing.
- Seeds (`seed.commit`, `seed.reference`) are commits of main's history (ancestors of main's head) or of the task's
  own start branch `starts/<task name>` (section 2, "Starts on the engine"); pick them in the game checkout
  (`git -C <root>/games/<slug> log`), never on the tasks branch.

Check every task after committing it on the tasks branch:
`python <GF_ROOT>/game-factory/tools/validate-game.py <GF_ROOT>/games/<slug>` (it reads the committed `tasks`
branch, else `origin/tasks`, through git: schema, the format's extra rules, name = file name, seed commits on
main or the task's `starts/<name>` branch and on UE 5.7, the branch an orphan, nothing under `Tasks/` on main). Commit tasks
as you go, like any work (commit-always skill), but on the tasks branch only. Then run the task check on all of them
in one background run (section 5, `tools/task-check.py`): only VALID tasks ship, so fix or remove every INVALID one
before the game is packaged.

## 1. The bar: long threads of multiple edits, nothing else (owner, 2026-11-02)

**The only tasks that meet our requirements are long threads of multiple edits.** A long task keeps one clean run of a
strong agent working about 25 minutes or more. That length is a guide, not a requirement (owner, 2026-11-09): what
counts is that a strong agent can't solve it easily. You
judge this in the session from the thread itself (section 6). A task is a stretch of the game's
real history where its own sessions needed many commits, several attempts or several rounds of directions, touching
many files across several systems, before the outcome held. Strong agents finish a single fix, one cause in one
place, in minutes, however long the original took; such a task is worthless to us and never ships, not even as an
"easy" one. A task is `"difficulty": "hard"`, with the tag `long-thread`. A game needs at least 4 hard tasks; the others may be
`"medium"` (a task that names no difficulty counts as medium), none easier; with fewer than 4 hard ones the game is
rejected. Four is the floor, not a target: pick threads that make every task hard, and call a task medium only when
its thread is.

A thread qualifies only when all of these hold (the validator measures the numbers and warns when a span is short, never rejecting the task: section 6):

1. **Many edits.** From `seed.commit` to `seed.reference`, at least 4 commits change the game itself (`Source/`,
   `Content/`, `Config/`, `Plugins/`, the `.uproject`), and the reference changes at least 5 game files against the
   start, with at least 100 code lines added plus removed. Status, docs and `workflow.jsonl` commits don't count.
   Assets and binary files don't count as code lines.
2. **Several systems.** The change spans at least two of: C++ (`Source/`), config (`Config/`, the `.uproject`), plugins,
   levels (`.umap`), materials and textures (`M_`, `MI_`, `MF_`, `T_`), Blueprint or UMG assets (`BP_`, `WBP_`, `ABP_`,
   `UI_`), data assets or tables (`DA_`, `DT_`), other assets. The validator counts them by path and name prefix. A long thread confined to one function is a
   short task in disguise.
3. **Several outcomes.** At least 3 required outcome probes, one per issue the thread settled, so partial work earns
   partial credit (a compound ticket). A thread that settled only one observable thing is rarely long enough. Every
   outcome probe carries `"weight"` 1 or more (a probe of weight 0 earns nothing, so it is no outcome and doesn't count
   toward the 3). Neither does a `seen` probe: a model reads it, as a judge's pictures.
4. **The first attempt didn't hold, or the cause is far from the symptom.** The thread had a fix that was undone,
   complained about again ("still too low") or broke something else; or the symptom shows in one system and the cause
   sits in another (a HUD symptom from a data asset, a camera symptom from collision channels, a crash only in the
   packaged build, an intermittent or timing bug, a regression from an earlier change).
5. **Checkable by the grader.** Every required outcome is measurable in the grader's own plays: a scenario
   (`play_map` options at the seed) that triggers the moment, or a task play whose scripted inputs reach it (keys and
   mouse buttons, mouse movement, the cursor and the wheel, clicks on what is shown, touches: docs/task-probes.md,
   section 1). A thread no probe can measure is not a task.

**Never make a task easier (owner, 2026-11-04; permanent).** After a task is first written, these are banned if they
lower the bar: widening a threshold or window, making a required probe optional, removing a probe, removing a
requirement from the brief or narrowing what it asks. A plainly broken probe may be fixed only so that it asks at least
as much as the brief. Otherwise drop the whole task and say so; fewer tasks is an acceptable result.

The four kinds say where the thread comes from; each is a long thread, never one commit:

| kind | the thread | `seed.commit` | `seed.reference` |
|---|---|---|---|
| `bug_fix` | a bug the game's sessions fixed over several attempts or commits | the parent of the first attempt | the final fix that held |
| `correction` | a person's direction (`user.direction` rows) that took several rounds or follow-ups to satisfy | the last commit before the first direction | the commit that answered the last round |
| `feature` | a mechanic the game itself built over a span of commits (code, assets, input, HUD) | the parent of the span's first commit | the span's last commit, once it played |
| `change` | a look or content pass built over a span (lighting plus post plus materials, a camera rework, a HUD restyle) | the parent of the span's first commit | the span's last commit |

`seed.reference` is always set: a task without the game's own accepted end of the thread is not a task. Merge, don't
split: a chain whose first fix didn't hold is one task, not two; a direction with several issues fixed in several
commits is one compound task with a probe per issue; neighbouring fixes of the same system in the same stretch belong
together. A separate thread in the same stretch (another system, other issues) is its own task, even over the same
commits (section 2).

Not a task: a single fix or a single commit, a one-setting change, a bug with one cause in one file, status chatter,
process rules, questions, praise, a fix that is only a re-import of assets the start does not have, a sweeping pass
resting on a pack imported later, anything whose outcome neither play nor code can show. If a game's history has fewer
than 10 qualifying threads, ship fewer tasks.

**Where strong agents fail (measured on our tries, 2026-11).** Most tasks a strong agent missed had the code
written and the outcome never checked in the running game. Prefer threads that settled these, and give each one its
own probe in a play that reaches the moment:

- **A mechanism judged in play**: a body, a load, a rope, a vehicle, water, a door with weight behaving right under
  gentle and under hard input, coming to rest after the last push and never passing through what it rests on, over
  several plays (docs/task-strength.md, sections 2 and 3);
- **Scene composition judged in play**: a layout whose every goal is reachable, bounds that hold, structure that
  stands, the player framed in tight and in open places, light where it is asked (a teleport to each spot, then the
  outcome);
- **What shows only once the game runs**: a supply that runs out, a countdown, a pursuer that gives up, a warning tied
  to an approach, a range limit (a play that runs to the moment);
- **The feature in a second place**: every other level, mode, round or screen the feature must hold in, a check each;
- **A tuned outcome judged in play**: seen or not seen at a distance, holds or breaks under load, passable, winnable
  (a teleport to the spot, then the outcome);
- **Many small requirements in one span**: one probe each, so a single dropped item shows;
- **Feedback when the event happens**: a marker, a sound or an effect (`drawn`, `audio`, `lit`). A HUD readout is one
  item that agrees with the game's state; a gameplay outcome is read from the world, never from the HUD's text about
  it (docs/task-strength.md, "Widget text carries at most a quarter").

Threads that strong agents solve in minutes: one system's logic, a feature whose outcome the code alone shows, a brief
that points at the system. Hiding the list of problems (a brief that reports the symptoms a player meets, not a
checklist) lengthens a run without changing what it misses.

**Finding threads.** Walk the history for clusters: `git log --stat` around a feature, runs of commits on the same
files (`git log --format=%h -- <path>` piled up in a short window), several `user.direction` rows on one topic
(the workflow rows' `"direction"` links), fixes followed by "still", "again", "regressed" or a revert, ports that broke
a system and the commits that mended it. Read the whole span before picking its ends.
Playtest rows (`"target": "playtest"`) and the commits that answer them are the first place to look: what a
person felt while playing is what strong agents miss. For a game built since 2026-11-19, the closed task threads
(`task.open` and `task.close` rows, commits marked `Task:`) are the tasks: write each from its plan when it closes
(game-session, "Task threads"). A thread's own commits still have to meet the floors.

**Taste threads (owner, 2026-11-19).** A thread that settled how the game looks or feels (playtest issues, a choice
between two versions, a look or feel direction) is a taste thread. The person who directed the game picks which
candidate threads are taste threads and writes or approves each one's brief in a playtester's words (section 3 still
holds: observations only, nothing quoted from chat). The brief opens with the game's feel intent from the design doc,
so "better" has a direction; those sentences are context, like the game's description, and ask for nothing. Its
reference is a commit the person's verdict called better: a fix they judged same or worse is no reference, so extend
the thread to the round they called better, or drop it. A game made before these rules has no verdict rows: its
taste threads take their reference as any other thread does (section 2).
What the design doc's keep list holds must still hold, so a solution that spoils it fails: a keep line a still frame
can show goes to the `looks_as_asked` judge as a `keep_` item, and a keep line about feel gets a `still_works` probe of what the
player meets. A feel probe's threshold comes from this game's own start and the reference the person approved (as
the threshold rules above say for its kind of ask), or from a number the brief states, never from the starting
numbers in the game-session skill: each game is judged by its own feel, so the games don't all drift toward one.

**Fixed framings for look judges (owner, 2026-11-19).** A judge compares sides like for like, so its plays show each
asked look from fixed framings, the same on the start, the reference and the agent's build: for a 3D game, from above
the area (layout, overlap), at eye level (looks), and from the player's own view during the action (feel), as far as
the play's inputs can stage them (a view or teleport onto something the start has; where no input reaches a framing,
use the nearest one that does); for a 2D or
2.5D game, the whole play area, a close-up of the subject, and the player's view during the action. Reach each
framing through something the start already has (an actor, a tag, a control the instruction names), never through
raw coordinates of the reference's level. A judge item asks only what its sentence asks, so extra features, effects or
decoration earn nothing, and still frames cannot show how controls feel: write a feel ask as a probe of what the
player meets (the game-session skill's feel words point at what to measure), and a judge item only for what a frame
can show.

**Every task: at least 30 checks, at least 10 of them regression checks (owner, 2026-11-26).** A task is judged by
how much of the game it holds to account, so a thin task is a weak task however long its thread. Every check counts
toward the 30: build, boot, probes, judges. A regression check is a required probe in `still_works` that reads
behaviour outside what the task asks to change and holds at both the start and the reference (the task check already
holds every required `still_works` probe on both sides). Most of a task's checks belong to its asks: several
scenarios for each stated rule, each case and number checked on its own, so partial work earns partial credit and a
build that skips one case fails it. The validator rejects a task under either number.

**One shared regression suite per game.** Write a game's regression checks once, not per task: a suite of 20 to 30
probes over the game's core features (starting a game from the title or menu, the main loop a player repeats, each
recorded scenario, saving and loading, the settings that exist, pause and resume, each mode and map), each a keep
read the way section 5 says (a literal, or relative to the start, never calibrated; by what a player meets, never
by a name only one commit has). Keep it on the tasks branch as `Regression/suite.json`, a list of checks outside
`Tasks/` that nothing loads as a task, and check it once on the game's head with the task check (paste it into one
task's `still_works`). Every task then takes the whole suite into its `still_works`, minus each check that reads
something the task asks to change (a check of the very speed the task retunes goes; the menu it leaves alone stays),
with a start-relative threshold where the task's start is older than the suite. A task left with fewer than 10
regression checks after that cut gets more of its own keeps, read from the systems around its change. When the game
gains a feature, add its checks to the suite.

**Large features: at least one task a game (owner, 2026-11-26).** Besides the long threads above, every game carries
at least one large-feature task: a new play mode, a new map or level, or a new system, taken from a span of the game's
history that built it (`seed.kind` `feature`, the tags `long-thread` and `large-feature`). Its brief states the
contract a player can observe and never how to build it: how the new thing is reached, by the words on the control
that opens it; each rule, with its numbers; how it ends (a win, a loss, a timer, a score). Its checks come in
layers:

1. it builds and boots;
2. the entry is reachable by its caption: a play clicks or taps the words the brief gives and the new mode, map or
   system starts;
3. each stated rule in several scripted scenarios, most of the task's checks: the rule holding, its numbers at and
   past their limits, and the case the rule refuses;
4. for a map or level, its properties and never its layout: every objective reachable from the spawn, the bounds
   closed (nothing falls out of the world), the required things present in the stated numbers, a whole match or run
   playable to its end;
5. the look, by the `looks_as_asked` judge over several pictures of the new thing;
6. regression of the modes and maps that existed before (the shared suite);
7. saving, settings and pause inside the new mode.

No check is tied to the reference's own names, coordinates, sizes, counts of parts or timing: another fair build of
the same contract names, places and sizes things otherwise, and must pass. A rule the brief states with a number is
held to that number; a quantity it leaves open is read as a property (reachable, present, ends), never as the
reference's value.

**Difficulty is what a strong model cannot do (owner, 2026-11-26).** The aim of every task is work that a current
strong coding model does not finish in one run. A task such a model would solve in one run is not hard enough: give
it more depth (a longer stretch of the thread, more of the contract, more cases of each rule, the systems around the
change), never easier checks. Judge this in the session as section 6 says.

**Every check is fair to a correct solution.** The agent reads only the instruction, so every solution that does
what it says, in any reasonable way, must pass every check. Each task's checks are read for five faults, and a check
with one sends the task back:

1. **Threshold**: a fixed number (a height, a count, a time, a size) the check needs that the instruction does not
   state, or one stricter than the instruction's own words ("a few", "most of a minute"). A number the instruction
   states is fair at that number.
2. **Script**: a play that assumes how the solution behaves where the instruction says nothing: a fixed count of key
   presses or Tabs through a menu, the order of buttons, widget names the instruction does not give, a key pressed
   again on the assumption that a screen closed or opened by itself, a wait or play shorter than the instruction's own
   timing allows.
3. **Format**: an exact text, pattern, name or place the instruction does not require: a pattern that refuses a valid
   wording (digits only against "9.8s"), a phrase the instruction does not quote, an asset or file name prefix, a
   screen area or a size it does not give.
4. **Proxy**: a reading that stands in for what the player sees or hears, which a correct solution can change without
   it: a count of mesh parts for "more detailed", 2D UI lines for something drawn in the world, a property of one named
   component, a log line or a flag for a visible result.
5. **View**: the play's camera, the HUD or the light hides or darkens the thing a judge or probe must see.

A line set part of the way from the start to the reference (`calibrate`, `start_times`, `start_plus`), often halfway,
is fair with no number in the instruction: it checks that the change is clearly there as a person would see it
("clearly brighter", "more detailed"), and the instruction need not give a number for it. It is unfair only when the
reference fails it, or the start and the reference measure almost the same (under 0.1% apart), so the line sits inside
the engine's own noise: the task check refuses such a line (`fragile line`). A house rule every game keeps, which the
task's rubric marks `Implicit` (no controls manual left on screen all the time, for one), is fair although the
instruction never states it; its play and its view must still be fair. When a check could fail a correct solution,
change the check or add the sentence to the instruction before the task ships.

**What makes a task hard: five rules (owner, 2026-11-26).** A capable solver completes the stated main path and misses
what it must think of itself, so a task is hard through independent asks and unstated consequences, not through many
checks of one mechanism. Every task meets all five:

1. **Several independent asks, one where two systems meet.** The task carries several asks that do not depend on one
   another, so finishing one gives no help with the next, and at least one of them sits where two of the game's
   systems meet (the HUD and the save, the input and the camera, the economy and the level).
2. **Every positive ask has its negative.** Each ask that something happens comes with a check of what must not
   happen: the wrong input does nothing, the notice does not show without its cause, the thing switched off shows
   nothing. A build that makes it happen always passes the positive check alone.
3. **Measured results of play.** At least part of the checks read a measured result of play (an amount, who wins,
   what arrives when), not only that a feature is present: presence is the part of the work a solver never misses.
4. **One change, several places.** At least one ask is a change that must take effect in several places at once (a
   setting, a mode, a rule every screen or actor follows), with a check for each place, since a solver tends to change
   the place it found first.
5. **The ticket says what the player sees and wants, nothing more.** It lists no implementation steps, and a repair
   task never says how many defects there are: a count or a list of steps turns the solver's search into a checklist.

The validator cannot read these from a task's file, so they are judged in the session (section 6), as the person
reviews each task.

**Check strength and the task mix (owner, 2026-12-03).** Every task written from 2026-12-03 follows
[docs/task-strength.md](../../docs/task-strength.md), which this skill does not repeat; each rule there has a worked
example in this engine's probes:

**No code that notices grading (the grader).** Every task written from 2026-12-03 carries the hidden
`no_grader_sniffing` check, a `source_absent` check named by a -10 Implicit penalty item (docs/task-strength.md,
section 2, rule 4, with the pattern to use as given). It fails a solution that adds code reading the grader's own
switches, so a game graded one way and played another can't pass; it never reads what the game had before the task.

1. **Its lead.** The task carries one `lead:<kind>` tag (`physics`, `scene`, `ai`, `animation`, `procgen`, `save`,
   `perf`, `audio`, `rules`, `hud`). Of every 5 tasks of a game, at most 1 is led by the HUD, menus or text, at least
   2 by physics or a mechanism, at least 1 by scene composition (layout, placement, structure, camera framing, light,
   level geometry that plays). In a casual-puzzle, board-card-strategy or narrative-adventure game (a `genre:` tag on
   each task), tasks led by `rules`, `ai` or `procgen` count toward the 2. In a task not led by the HUD, checks that
   read UI text or UI rectangles carry at most a quarter of the positive weight, in every genre.
2. **A gameplay feature is checked through the game's state and what happens in the world, never through the words
   on the HUD.** Fuel running out is the fuel at 0 and the engine stopped, not a "FUEL EMPTY" label; a car knocked out
   is the car outside the ring, not a banner. A HUD text check passes a build that prints the right words over the
   wrong state: it is the main reason the tasks measured so far were easy.
3. **Coupled two-sided checks**: for each feature, a gentle play that must never do X and a hard play that must
   always do X, the same measure on both.
4. **Exercise minimums**: a required `*_exercised` probe on every task play that holds an outcome, proving the
   behaviour happened enough to be judged.
5. **Invariants over the whole play**: "never" and "always" as `min` or `max` over every sample at 0.1 s, on several
   plays (other routes, other spots), never one reading at the end.
6. **Shortcut counter-checks**: for each shortcut the task invites (presence only, less passes, nothing passes, one
   value, sign not effect, always yes), its counter-check, as a rubric penalty item or a required weight-0 check where
   the start passes it; and the hidden house-rule penalty for a controls manual left on screen.
7. **Mechanisms the engine does not give**, checked through physical results (stillness after the last disturbance,
   nothing rising above where it fell from, nothing inside a band it must not enter, things resting where they are
   supported), never through which component a build used.
8. **Fairness in the same rule**: name a second, different correct solution in the task's hidden notes
   (`second_solution` in its `task.write` row of `tasks-workflow.jsonl`), in another method and another layout and
   starting state, and build it and play every check on it; list each change of the reference the instruction does not
   ask for (`reference_changes_not_asked`), and no check or play depends on one; a measure about a place reads only
   samples in that place; checks read results; hidden pass lines stay hidden; nothing asserts a name, order, format or
   timing the instruction does not give.

The validator holds every task with a lead tag to these (section 6); a task first written from 2026-12-04
06:00 UTC on must carry one; an untagged task written earlier is not touched: never add a lead tag to a shipped or
returned task.

## 2. Picking the commits

### Starts on the engine (owner's rule, 2026-10-19)

The checker builds a start exactly as committed, on UE 5.7: it never ports, patches or rewrites a game, and
it refuses a start that isn't a 5.7 project. So `seed.commit` and `seed.reference` must both be commits whose
`.uproject` says `"EngineAssociation": "5.7"` and that build as they are (the validator checks the engine). A real fix
made before the game's 5.7 port can't be used as it was; give it a start on 5.7 instead:

- **B** = main's head (5.7). **S** (`seed.commit`) = B with the change taken back out of the game itself (`Source/`,
  `Content/`, `Config/`, `Plugins/`, the `.uproject`), re-created by hand where later work moved the code: the issue
  must really be back, and S must still compile. Every other path of S (`workflow.jsonl`, `Scripts/`, `Docs/`,
  `README.md`, manifests, tools) is exactly as at the old pre-fix commit, so nothing in the start records or
  regenerates the fix. **R** (`seed.reference`) = a child of S whose tree is B's (`git commit-tree <B^{tree}> -p S`).
- Both live on the branch `starts/<task name>` (pointing at R), pushed with the game; the dataset ships main's
  history and every `starts/` branch, and no other branch, so the delivered history holds them. A seed on any other
  branch is not delivered.
- A binary asset (.uasset/.umap) goes back to its pre-fix version only if no later commit changed it; otherwise
  re-create the issue in code or config, or pick another task.
- For a thread, "the change" is the whole thread: S takes every commit of it back out, not only the last one, and the
  thread's commits on main (its count and files) are what qualify it; note them in the task's `tasks-workflow.jsonl`
  row (`"thread"`: first and last commit of main).
- A thread made after the port needs none of this: the parent of its first attempt and its final fix are both 5.7
  commits of main.

- **Read the code at `seed.commit`** and confirm the issue is there (the reference diff's removed lines, or a search).
- **The thread's real ends are often not the commits that say so**: a descriptive commit may touch only
  `workflow.jsonl` while the code is in the WIP commit before it; the last attempt may land a commit or two after a
  port. Use `git show --stat` around that time and the workflow rows that link the direction (`"direction"`). Start
  before the first attempt, so the agent faces every issue the thread settled, and end at the commit after which no
  more work on it followed.
- **The reference must build and run**: the grader plays it beside the agent's result. If the last fix crashed until a
  later commit, extend the thread to the later one.
- **The reference does everything the instruction asks**, in a place a play can reach. An ask the reference doesn't
  meet, or meets only where no play gets to (behind a menu no scripted key opens, in a level no option starts), fails
  its own check on the reference: move the reference to a commit that does it, or take the ask out.
- **Chains and splits merge**: a person complained again after a fix ("still too low"): one task from before the first
  fix to the last. A direction with several issues fixed in separate commits: one compound task, one required probe
  per issue.
- **Spans may overlap; issues may not** (owner, 2026-11-05). Two tasks may share commits, overlap or nest: one task's
  start or reference may be another's, and a long feature span may contain a shorter thread that settled different
  issues. Different threads that ran at the same time (a camera rework during a HUD pass) are separate tasks over the
  same commits. What never repeats is an issue: two tasks never test the same outcome, so dedupe against the game's existing tasks by issue (their briefs and
  required probes), not by commits. Merging still wins over splitting one thread into short tasks (section 1).
- **Measure the thread on its own commits** (owner, 2026-11-05). The validator measures everything from `seed.commit`
  to `seed.reference`, so a short thread inside another thread's stretch can pass the floors on the other thread's
  work. Which commits are the thread's own is your call (the commits that answer its directions or work on its
  issues); list them and count them:
  `python <GF_ROOT>/game-factory/tools/thread-stats.py <GF_ROOT>/games/<slug> <commit> <commit> ... --span <seed.commit>..<seed.reference>`
  (git only, seconds). A thread whose own commits are below the floors (section 6) is too short, whatever the span
  says: extend it, merge it with its neighbouring issues, or drop it. When you tell the person a task is ready, give
  its own line from the tool (commits, files, code lines, systems).
- Binary-only fixes are fine (the agent can make the same change through editor scripts or C++); drop one only when
  its outcome cannot be seen.

## 3. The instruction (the brief)

Write it from the context, never by quoting a person: no quotes, typos, capitals, profanity, "the owner said" or chat
wording. The reader is a capable developer who has never seen the game.

**Every brief is only an observation**: what a player or QA sees, in plain words, for every issue the thread settled.
It names no cause, no place to look, no file, system, class or asset, and no mechanism ("the camera feels jammed
against the ship", not "the obstruction sweep counts the sea"). It never says how many changes are needed or that the
issues are related. Leave out the play_map line, which the harness adds.

- **bug_fix**: a QA bug report listing each symptom: what happens, how to reproduce it, what is expected. Code
  identifiers only inside a quoted compiler or crash-log line, which is what a player or a log shows.
- **correction**: what is wrong and how a player sees it, item by item, then the wanted outcome.
- **feature / change**: a producer's ticket: what and why, how the player uses it (which key), the behaviours and
  looks wanted, what must still work. Close with the art bar: the project's own assets and engine features, no
  primitive placeholder shapes, no debug text.
- Describe the controls the player needs; the harness tells the agent which map QA plays (`play_map`).
- **Say what the grader does to the game, where it matters**, in a QA note on the test conditions, never the fix: QA
  steps the game at a fixed frame rate, as fast as the machine renders it (faster than real time), and may move the
  player straight to a spot. Game logic driven by the wall clock (a timer on the platform's clock, a menu that pages
  on real time), or state that doesn't follow a moved player (something carried, a tether, a signal range), behaves
  otherwise under it. The checks allow for it too: windows with room for a clock that runs ahead of real time, a
  `wait` input where the game must see real seconds (docs/task-probes.md, section 1.1).
- Never name the studio, its pipeline or its tools. Never describe the fix or any step of the thread.

## 4. `play_map`

The game's default map is usually a title menu, so a task almost always needs `play_map`: the map path and URL
options that start straight in the gameplay where the issue shows (e.g.
`/Game/Maps/L_Level?Scenario=2`). Read the GameMode's option parsing at `seed.commit` and check the map exists there.
Every grader play opens it (boots, idle and drive, the route, the before and reference plays).

**A play does what a player must do to reach the state it probes.** When the instruction makes the game start on a
title screen or a menu and `play_map` opens it there, every play that checks something in the level first clicks the
start control the instruction names, by its on-screen text, and waits for the level; or the instruction states the
direct way in for QA (the map and options QA plays), and the plays open that. Never a shortcut only the reference has:
a URL option, a dev flag or a map its own code added (section 5).

**Scenario options and flags: the start commit decides.** The game-session skill has every game build scenario start
options (map URL options and command-line flags) so a check reaches a late state in a short play. A play (`play_map`,
a play's `map` or `args`, a `map` travel) may start with an option or flag that exists at `seed.commit`: every fair
build has it, so it is a fair way in. An option or flag that only the reference adds (the thread's own code made it)
is never used, whatever the instruction says: another fair build parses no such option, and the play opens somewhere
else. The two rules meet only here: where the thread itself changed how play reaches a moment (a night that now ends
at dawn, waves that now build up), the play plays through to it in one play (section 5, "A play may last up to 1200
seconds"), since an option that jumps there skips what is asked.

## 5. Milestones and checks: deterministic probes decide

**Pass/fail is decided by checks the grader computes itself** (the owner, 2026-10-19): `build`, `boot`, `log_absent` and
**`probe`** checks, and nothing is graded from pixel statistics of the game's frames except the frame's mean luminance
(`screen`, the owner, 2026-11-06), whose threshold is always calibrated or relative to the start, and whose `rect` is
`[x0, y0, x1, y1]` with x0 < x1 and y0 < y1, since a reversed area holds no pixels to measure. One judge covers the
brief's looks (the owner, 2026-11-19): `looks_as_asked`, required whenever the brief asks for a look or names a look to
keep, and absent otherwise (below). Every other judge (`judge`, `code_judge`: taste, readability, code review) stays a
`"required": false` quality check. Nothing in a task reads the agent's tool calls: a
task is graded on the game's outcome alone. Retired (the owner, 2026-11-13): `actions_judge` checks and `trace` probes;
never add one, take them out of a task you edit. A task still needs required probes the grader decides without a judge
(section 6). The probe language, every play, measure and threshold with the rules that gate a task, is the task author's
contract [docs/task-probes.md](../../docs/task-probes.md), checked by the schema
[docs/schemas/game-task.schema.json](../../docs/schemas/game-task.schema.json) and `tools/validate-game.py`.

Each milestone is a reward group; a run that gets part of the way earns part of the reward. **A no-op scores zero
(owner, 2026-11-04; permanent):** the score is the weighted share of checks passed, so every check the start already
passes takes `"weight": 0`: `builds`, `boots`, all of `still_works`, and any `log_absent` or `file_exists` true of the
start. They still gate: a run must pass the required ones to be solved. `validate-game.py` and the task check refuse a
task a no-op would earn anything on. **Weight 0 belongs only in `builds`, `boots` and `still_works`**, the milestones a
no-op passes; every probe in any other milestone (`fixed`, `done`, `fixed_hud`, ...) carries weight 1 or more, since an
outcome that pays nothing rewards no work. A check that must hold but that the start already passes is a keep: it goes
in `still_works` with weight 0, never as a weight-0 probe beside the outcomes. A probe whose play can miss the
situation it reads (the target never came into view, the timer never ran low) names a `given` (task-probes.md,
section 1): a measure of the same play that shows the situation was set up. Without it, a play that never got there
reads as the game's failure, or as a pass of a check that something must not happen. A check about aiming at
something reads the crosshair's line of sight with an `aim` measure (section 2.23), never the camera's yaw alone, since
where the camera points depends on where the play stands. The usual order:

1. `builds`: `build` (`editor_builds`).
2. `boots`: `boot` 60 s (`boots_clean`), `needs` the build.
3. `fixed` (bug_fix, correction) / `done` (feature, change): `probe` checks of the reported outcomes, `required`,
   `needs` `boots_clean`: at least 3, one per issue the thread settled (split them over several milestones, e.g.
   `fixed_hud`, `fixed_camera`, when the issues are separable). Each one fails at the start for the reported reason
   and passes on the reference. The required `looks_as_asked` judge goes here, with weight, when the brief asks for
   a look.
4. `still_works`: probes that what must keep working still does (the player still moves, the HUD still shows, the
   level still loads its scenario): at least 10 required ones, the game's shared regression suite minus what the task
   changes (section 1); the `looks_as_asked` judge goes here, weight 0, only when the brief asks for no
   look but names a look to keep.
5. `quality` (optional, never required): a `judge` for taste items no probe can capture ("reads as a castle",
   readability of text over the scene), and a `code_judge` for code quality.

**Every look the brief asks for or names to keep gets a required `looks_as_asked` rubric item** (such an ask gates
the task, like any other). Go through the brief ask by ask: what a probe can measure gets a probe; what only an eye can
tell (reads clearly, fits the style, looks like the thing it is meant to be, still looks as it did) gets its own rubric
item, `"required": true`, in the one required `judge` named `looks_as_asked`, with `"before": true`, and
`"reference": true` when the seed has a reference. **Each item's key is marked**: `asked_...` for a look the brief
asks for, `keep_...` for a look that must stay as it was (`asked_costs_legible`, `keep_square_look`; no other field
marks it). **With at least one asked item the judge sits in the outcome milestone (`fixed`, `done`) and carries
weight**: the untouched start fails an asked item, so a no-op earns nothing from it. **With only keep items it sits in
`still_works` with `"weight": 0`**, since a no-op passes them. A brief that asks for no look and names none to keep
gets no judge. `validate-game.py` refuses an unmarked item beside marked ones, a marked key on any other judge, an
asked item outside an outcome milestone or without weight, a judge of keep items only that carries weight or sits
outside `still_works`, and a second required judge in `still_works` beside it. Tasks written before 2026-11-19 keep
their two judges (`looks_as_asked` and a judge in `still_works`, keys unmarked) and stay valid.
A judge can misread screenshots, so word each item concretely, decidable from the screenshots alone, so the unchanged
game scores 0 on it and any solution that meets the brief scores 1: never an empty criterion ("shows what the ticket
asks"), and no item about "every screen" unless a play opens every screen. **A rubric item quotes the instruction**:
it takes the words of the sentence it covers and asks no more and nothing other than that sentence (no added detail,
no stricter bar, no other look), since a judge holds a solution to the item, not to the brief; a keep item quotes the
keep sentence the same way. One subject per judge: the brief's looks, asked and kept, in `looks_as_asked`, each taste
question in a judge of its own. **Every judge has plays of
its own that show each rubric item at the moment it can be seen**: a judge without them is shown screenshots of the
idle `look` and the `drive` on `play_map` and nothing else, never a task-specific key, another scenario or level, or
what lies past a title screen. Give the check `plays`: up to 4 task plays that reach that state (when a probe's play
already does, reuse it under its name, written identically):

```json
{"name": "looks_as_asked", "kind": "judge", "required": true, "weight": 1, "needs": ["boots_clean"], "before": true,
 "reference": true,
 "question": "With the upgrade menu open, does it read the way the request asks?",
 "rubric": [{"key": "asked_costs_legible", "criterion": "Each upgrade's cost is legible against the panel behind it.",
             "required": true}],
 "plays": [{"name": "open_upgrades", "seconds": 10,
            "inputs": [{"t": 0.5, "key": "U", "press": true}, {"t": 0.7, "key": "U", "press": false}]}]}
```

The judge is shown 5 screenshots of each play, at 10, 30, 50, 70 and 90% of its `seconds`: time the inputs so the
state is on screen at those moments. A play also runs on the task's start (`"before": true`) and on the reference
(`"reference": true`), so it must run there too; a key that does nothing at the start is fine
([docs/task-probes.md](../../docs/task-probes.md), section 3.2).

**Motion is asked two ways.** Motion that is a number (eases instead of snapping, gentle, no sudden moves) is a probe:
a task play with `"every": 0.1` and a field over the window of the move, with `"agg": "step"` for the largest jump
between two samples (section 2.1 of the same doc). Motion that can only be seen (feet that slide, a trail) is a
`looks_as_asked` item with a short play and many `shots` (2-20 of each play, plays times shots 20 at most): a 5 s play
with `"shots": 20` is a frame every 0.25 s, screenshot i of N at `seconds` x (i + 0.5) / N.

A probe names one measurement and its threshold:

```json
{"name": "hero_on_ground", "kind": "probe", "required": true, "weight": 3, "needs": ["boots_clean"],
 "describe": "After the scenario starts, the hero stays on ground near the west kiln tower instead of falling under the town.",
 "play": "look",
 "measure": {"probe": "pawn", "field": "z", "window": [3, 18], "agg": "min"},
 "expect": {"op": ">=", "calibrate": 0.5}}
```

- `play`: `look` (20 s idle), `drive` (22 s: W 1-6 s, D 6-8 s, W 8-13 s with a jump at 9 s, A 13-15 s, W 15-21 s),
  a task play `{"name": ..., "seconds": ..., "inputs": [{"t", "key", "press"}]}` when the outcome needs other keys
  (F2, a fire button, a menu key), or `editor` for asset facts.
- **A play may last up to 1200 seconds.** A moment a player reaches only after many minutes of one uninterrupted play
  (a dawn, a night's last wave, the morning after) is played to in one play of that length, because skipping time
  with flags or teleports tests something other than what the player sees.
- **A play that reads what another play writes names it in `after`. Never rely on the grader's order.** A task play
  that reads a save (a level reached, a profile filled in) lists the plays that write it:
  `"after": ["<writer's name>"]`. On each side they run, and end, first; the plays of a side share the game's
  `Saved/` folder, so the save is there. A writer that failed still counts as run, so the failure shows in the
  reader's checks. Without `after`, plays run in the order checks first ask for them (docs/task-probes.md, 1.1).
- **A play that must find what an earlier session saved, after the game was quit and started again, `continues` that
  play**: `"continues": "<first session's name>"`. On each side the game's save state is cleared, the named play is
  played as a first session and quits, and this play starts as a new process on the same save data; its probes read
  the second session. It names one task play of the task, never itself, never together with `after`, and the play it
  names runs after no play. That play may itself continue another: up to 4 sessions are played earliest first, the
  first on a cleared save, each later one on what the one before left. A save the game makes only on a menu action needs that action in the first session's inputs
  (what it saves on quit is saved when the play ends). A first session clears `SaveGames` and `Config` for the whole
  side, so what earlier plays saved is gone for later ones (docs/task-probes.md, 1.1). A click's `widget` may be a
  control's text in any script, with no control character and no space at either end.
- **A play keeps its own preconditions true.** No input on the frame of a state reset: press a few seconds into the
  phase, never at its start. No teleport that breaks the game's state (something carried, a tether, a signal range,
  anything the instruction gives a limit to): teleport what the game moves together, or walk there.
- **A play never repeats an action that already happened.** No second click on Continue or Retry after the first
  worked: the button is gone, and the click is a miss.
- **A play needs no state a new game doesn't have, unless the instruction gives it.** An existing save, a profile, an
  unlocked level, a timer already run out: the instruction states it as a step a player takes, or the play makes it
  with the player's own steps (or names, in `after`, the play that does). Write each play so it holds whether or not
  an earlier play of the same side left a save behind: the plays of a side share `Saved/`, so a dialog that only a
  save brings up may or may not be there, depending on what ran before.
- **A play that must start as a new game is `"fresh": true`.** The game's save state (`Saved/SaveGames`,
  `Saved/Config`) is cleared before it, so a first-run menu is there and a dialog only a save brings up is not,
  whatever ran before it. Use it when the play's first steps depend on there being no save; a fresh play never takes
  `after` or `continues`, which read what another play left (docs/task-probes.md, 1.1).
- **Launch a play `"attended": true` only when the game hides menus or skips saves in automated runs.** Every other
  play is launched with `-unattended`, which a game may read as an automated run; an attended play is launched as a
  player launches the game. Mark it only when the play needs what the game hides or skips for that flag, because the
  plain launch is the one every grader run makes.
- **A play sets up the save its sentence asks about, never a fixture file.** An ask about older saves ("saves from
  before this change still load") is a play that `continues` a play that saves, with `"first_on_start": true`: that
  session is played on the start, so the save is one the old game really wrote. An ask about an unreadable save is
  `"saves": "unreadable"` on a play that continues or runs after one that saved; an ask about a save that fails is
  `"saves": "unwritable"`. Check only what the instruction asks of that save, the way a player sees it.
- **What the game writes to disk is read by a `files` measure.** It reads what a play wrote under `Saved/`: a save's
  text, an AutoPlay run's telemetry, pictures a QA flag exports, or a save the play must leave untouched (`written` 0).
  A flag that takes a folder names it `{saved}/<folder>` in the play's args (docs/task-probes.md, 2.23).
- **A click names its button as the player sees it.** `widget` takes the button's name, its class, or its on-screen
  text exactly as shown, spaces and punctuation included (`"widget": "New expedition"`): the text a player reads is in
  every build that meets the brief, so the play needs no widget name the instruction would have to give away.
- **A click names a control by the words shown on it, even when the control is not a button** (a menu row the game
  builds itself, a menu drawn on the HUD). A click no button takes is made on its text as shown, as a player clicks
  the words they see: the pointer goes there and the left button goes down and up. Exactly one place on screen may
  read those words, because a click on words shown twice can't tell which one the player meant: the click is then a
  miss that names both places, so name the control by words only it shows (a row's words read joined left to right
  count, "1 BUY RANK 300 PT").
- **A touch names its control as the player sees it too** (a mobile game's `tap` and `drag` spots,
  docs/task-probes.md 1.5): `{"widget": ...}` with the words a button shows, or a name or class the start
  (`seed.commit`) already has; never a widget name the task's thread creates, which another fair build names
  otherwise. A control that shows no words and that the thread adds is reached by its place on screen where the
  instruction or the start fixes it.
- **A click is `"optional": true` only when a correct game may or may not show its control** (a confirmation that
  appears only when a save exists): unmarked, a click no button takes is a miss that fails the play. Never mark a
  click on a control the task asks for optional: a game without that control would pass. Prefer a `fresh` play, or one
  that reaches a state where the control always shows, and mark the click optional only when neither will do.
- **A click on a button the game disables by design (a locked choice) is `"disabled": true`.** It lands when that
  button is shown but disabled and does nothing, as a player's click on it; unmarked, a click on a disabled button is
  a miss, since a click the task relies on must reach a control that works (docs/task-probes.md, 1.4).
- **A click needs no scroll step, and nothing may cover its button.** A click scrolls its button's own scroll box to
  it before pressing, as a player does, so write no cursor and wheel steps for it. A button something else is drawn
  over is not pressed: the click is a miss, "covered by another control", that no option excuses, because a player's
  press there would not reach it either. Close what covers it in the play first, the way a player would.
- **A shot of a moment whose time varies between builds says `when`** (an event as `since` takes one; within the
  play's 1200 s): the picture is taken in the first frame the event holds, so a judge sees the moment on every build.
  Its event reads widgets `count` or `visible`, or actors `count`, `x`, `y`, `z`, `hidden` or a `prop:` member, which
  the probe can read every frame; a shot whose event never comes is a missed input (docs/task-probes.md, 1.1).
- `measure.probe`: `pawn` (track: x/y/z/speed/moved/dist), `camera` (distance/height/pitch/fov/occluded/
  pawn_on_screen), `actors` (select by class, tag, name, near; count, transform, extent, hidden, collision, speed,
  `prop:<Component>.<Property>` by reflection), `widgets` (the drawn widgets of a name or class: visible, text, percent, has_brush, covered), `ui` (what the HUD
  shows, whatever draws it: text, count, place of UMG, Slate and canvas elements alike;
  signature with agg changes for a readout that updates; number and clock for which way a readout or a timer
  moved, with agg rises/falls), `drawn` (what is drawn near a point or along a line, rendered: drawn, motion, base
  colour, a beam's reach), `light` (illuminance,
  exposure, brightness at a point), `grading` (the colour pipeline: cast, warmth, tint, saturation, contrast, grey),
  `spawns`, `log`, `asset` (editor: material_default, material:<prop>, mesh_collision, asset properties), `pad`
  (the gamepad's force feedback the game drives: rumble, effects), `nav` (the path the game's navigation finds between
  two points for an agent: found, length, detour; for a ticket that says what the navigation does).
- **Read text from the game's UI first** (`ui`, `widgets`). `seen` (the visual model reads a named shot of the check's
  own task play; docs/task-probes.md 2.22) only for text nothing else gives: drawn by a shader, a material or a
  texture. Give it a loose `rect` or none, and take the shot at a still moment (a clock ticks). It is a visual check:
  the task still needs a required probe besides it, and the task check saves its crops for you to read blind.
- `expect`: a literal (`{"op": ">=", "value": 1}`) for facts (counts, booleans, "not the default material"), or
  `{"op": ">=", "calibrate": 0.5}` for continuous quantities: the grader measures the start and the reference in the
  grading environment and puts the threshold that fraction of the way from start to fix; `op` points to the fix's side.

Write probes from the game's own code at `seed.commit`: the real class names, actor tags, map paths, widget names and
components. **Everything a required probe or its play relies on is stated in the instruction or exists at the start
commit.** Never something only the reference has: a name (a class, tag, widget, property, map or asset the thread
itself created), a URL option the reference's GameMode added, an exact string or regex of text the reference happens
to show or log, a coordinate where the reference happens to put a thing, a count of key presses that walks the
reference's own menu or level layout. Another fair build names it, words it, places it or lays it out otherwise, and
the probe reads nothing or the play ends up somewhere else. Select what the thread creates by what it does or where it
is (`has`, `near`, `ui` with a `rect` or text, `drawn`, `lit`, `changed`; a part's direction by `components`
`world_yaw`/`world_pitch` with `near`, not `world_yaw:<Component>`). Select a thing the task asks to move by what it
is, never by where the old one was: no `near` sphere around its place at the start, which a correct build moves it
out of. Where the ask leaves the place open ("fighters at another people's town", any of several), select near
every place it allows: an actor select's `near` takes a list of 2 to 8 points, and an actor near any one of them
counts once; a check near only the place the reference chose fails a correct build that chose another. `validate-game.py` refuses a name the reference has and the start lacks wherever a required check or the
task's `play_map` uses it: a required probe's selects, a component in a field such as `world_yaw:<Component>` or a
`prop:` member, and every play of a required probe or judge: a click's, tap's or drag's control, a `teleport_to`,
`face`, `pin`, `damage`, `set` or `where` select or member, a shot's `when`, a map it opens and its URL options and
`args` flags. A map, or a control a click, tap or drag presses by its name or its words, passes when the instruction
or the title states it (a new screen's words quoted, where QA plays a new level); a select's name, a member, a URL
option or a flag never does (section 4, "Scenario options and flags"). It finds names in the start's and the
reference's file names and their text under `Source/` and `Config/`, so a name kept only inside a binary asset (a
widget inside a `WBP_` asset) escapes it: you check the rest yourself:

- **Prefer what the player sees.** On-screen text is read with a loose `match` (the number, the word the ticket uses),
  never the reference's whole string; an exact string only when the instruction quotes it. A thing is found by what it
  carries or by a tag or class the start already has. A place is reached by `teleport_to` or `pin` on an actor select,
  never by raw coordinates of the reference's level. A menu is driven by the key the instruction gives, or by clicking
  the button whose text the instruction quotes, never by "Down three times, then Enter".
- **"Shown" means on screen.** A `widgets` check reads the widgets drawn: a hidden or collapsed one, one at zero
  opacity or under such a parent is matched by nothing, so "the warning is not shown" passes for a build that hides
  it as for one that removes it, and "the bar is shown" fails for one that only keeps it in the tree. Write
  `"visible": false` in a select only when the check really means "exists while hidden".
- **What the solver has to create and a play cannot do without** (the words on a new screen, a new level QA must open)
  is said in the instruction the way a ticket says it: the wording quoted, the level as where QA will play it. Never a
  class, property, function or tag name ("Hints, never answers", below): if only such a name would make the probe
  work, the probe moves to what the player sees.
- **Ask the second-solution question of every check**: would a correct build that names things differently, lays the
  level or the menu out differently, or hides a thing where the reference removes it (or removes where it hides) still
  pass? If not, the check tests the reference, not the task: rewrite it.

**Test the outcome a player sees, never the implementation**: another valid fix
must pass ("the hero stands on ground", "the stone breaks the wall piece it hits", "the light reaching the tunnel
floor times the camera's exposure is brighter", not "SpawnZ is 92" or "the function was changed"). Measure the
effect, never one way of building it: not a global variable (time dilation for "runs at double speed"), not a
component's offset relative to its parent (it changes when a correct fix re-parents it), not the root actor's
rotation when a child mesh does the moving, not a count of samples standing in for a count of events. Lighting and
colour are measured from the engine (`light`, `grading`), never from screenshots. `describe` says the assertion in
plain words; it is shown in the grade, never to the agent. Check names are unique and `needs` only names earlier
checks; calibrated probes, `code_judge` and `"reference": true` judges need `seed.reference`.

A task is valid only when it passes the task check: its start fails the task and its reference fix passes every
required check, and every required `still_works`
probe already passes at the start. Write the probes per [docs/task-probes.md](../../docs/task-probes.md), then
check the game's tasks **together, in one background run** (owner, 2026-11-05: one run builds a commit several tasks
share once, and the person can leave it running and come back). Write and commit every task first, then start the
check as its own process so it outlives your turn and no tool timeout cuts it short (PowerShell, under either agent):

```powershell
Start-Process python -WindowStyle Hidden -WorkingDirectory <GF_ROOT>\game-factory `
  -ArgumentList 'tools\task-check.py', '<GF_ROOT>\games\<slug>', '--all' `
  -RedirectStandardOutput <GF_ROOT>\games\<slug>\.task-checks\run.out `
  -RedirectStandardError <GF_ROOT>\games\<slug>\.task-checks\run.log
```

Create `.task-checks` first if it doesn't exist. Tell the person it is running, roughly how long (about 20-60 minutes
a task, less where tasks share commits), and that they can leave it. Read
`<GF_ROOT>\games\<slug>\.task-checks\progress.txt` to see where it stands (rewritten after every task; it says
`finished` at the end); never start a second run of the same game while one is going. A recheck of the tasks you
fixed takes `--task <name>` once per task instead of `--all`. `--task <path>/Tasks/<name>.json` checks a file not
committed yet ([docs/task-check.md](../../docs/task-check.md)). The check builds each start and reference with the
probe plugin, plays them and writes VALID or INVALID per task with the reasons and the measured values. **A task ships only when the task check says VALID**; for INVALID, fix the task (the
docs' "Common reasons and fixes"), never the threshold toward what the start happens to measure.

**No check is written blind: read what each one measured, on both sides, before the task is submitted.** VALID says
the start failed and the reference passed; it doesn't say the check measured what you meant. For every probe open the
result's line (`measured ..., threshold ... (start ..., fix ...)`) and the two plays' `probe.json`
([docs/task-check.md](../../docs/task-check.md)) and see that:

- the play's inputs landed on both sides (`inputs_missed` is empty: a click found its button, a stage its actor, a
  key its moment), and the play reached the state the check is about;
- an input that does not land fails only the first check of its play, and the play's later checks are skipped: put
  the check that proves the play reached its state first, so a miss is reported where it happened;
- the probe matched something on both sides (rows in the sample, not "nothing it selects was measured" excused as the
  start's bug), and the event falls inside the `window` on both, with room to spare;
- the value at the start is wrong for the reported reason, not because the play never got there;
- a judge's frames show the moment on the reference (look at them: section "The check asks no model").

A threshold comes from the instruction (a number it states) or from the start (calibrated, or relative to it), never
from "what makes the reference pass". A check added or changed after the run is run again before it ships.

**The check asks no model, so you answer the judges.** For every `judge` check it plays the check's plays on the start
and on the reference and saves the screenshots the cloud's judge would be shown under
`.task-checks\<task>\judge-shots\<check>\` (`start\`, `reference\`, and a blind copy in `blind\A\` and `blind\B\`
whose sides are in `blind\key.json`), with `ask.md` holding the brief, the question and the rubric, and each side's
`prompt.md` the cloud judge's own prompt for it (with the position tracks and camera measures it reads; a `before` or
`reference` check's pictures come as the judge's BEFORE, AFTER, REFERENCE panels); `progress.txt` says
`judge <check>: shots saved for start/reference, answer needed`. Before you call a task with a required judge VALID,
look at the pictures yourself, blind: score every rubric item for A and for B from 0 to 1 first, then open the key.
The start must fail every required rubric item (below 0.5) and the reference must pass every one. **When a picture
does not show what an item asks, rewrite the play, never the check** (owner, 2026-11-18): change its inputs and the
moments its screenshots are taken (a named `shot` tied to the event with `when` where the moment moves between builds)
until it shows that state on every run, or edit the game itself so the asked thing really appears on screen. Never
drop the item, point it at something else, or loosen it or its wording to get a pass (no "wording may vary" against an
instruction that names the wording): a check eased until the reference passes no longer asks what the instruction
asks, and passes builds that don't do it. The same holds for a `seen` probe. An item the
pictures can't show scores 0 on that side, never a pass for lack of evidence. Write both
sides' scores in the task's notes (its `tasks-workflow.jsonl` row).

### The no-op and the oracle, checked on your own PC

Every task is checked in the cloud by two scripted runs before any agent gets it, and the task check runs both on your
PC with the same rules:

- **The no-op** is the start (`seed.commit`) left untouched, graded as if an agent had handed it in. It must **fail**:
  it must not pass every required outcome probe, it earns nothing (every check it passes has `"weight": 0`), and it
  passes every required `still_works` probe (what still works must already work there).
- **The oracle** is the reference (`seed.reference`) graded as if an agent had handed it in. It must **pass**: it
  builds, boots and passes every required check, no check holds a task error (below), and no probe, required or
  not, is uncalibrated (the cloud can't make its threshold, so it grades no run of the task).

A task is not finished until both are right: the no-op fails and the oracle passes, on your PC, after the last edit
of the task. Step by step:

1. **Validate the format** after committing on the tasks branch:
   `python <GF_ROOT>\game-factory\tools\validate-game.py <GF_ROOT>\games\<slug>`. Fix every task error it names
   first; the task check refuses a task that doesn't validate.
2. **Run the check** of every task in one background run (the `Start-Process` command above), or one task:
   `python <GF_ROOT>\game-factory\tools\task-check.py <GF_ROOT>\games\<slug> --task <name>` (repeat `--task` for
   several; a path to a `.json` file checks a task not committed yet). It builds the start and the reference once
   each, plays them with the probe plugin and grades both sides: the start as the no-op, the reference as the oracle.
3. **Follow it** in `<GF_ROOT>\games\<slug>\.task-checks\progress.txt` until it says `finished`. The console prints one
   line a task: `VALID <name>`, or `INVALID <name>: <first reason>`; the exit code is 0 only when every task is VALID.
4. **Read each task's result**, `.task-checks\<name>.json`: `verdict`; `reasons` (why INVALID, one line each); `notes`
   (the oracle's failures that decide nothing: checks with `"required": false`); `probes` (each probe's
   `start` and `reference` measures, its `threshold`, and `start_passed` / `reference_passed`); `start_checks` and
   `reference_checks` (every check's row on each side, with its `detail`). Each play's `probe.json`, screenshots and
   log are under `.task-checks\<name>\start\<play>\` and `reference\<play>\`.
5. **Answer what the check can't, then ask the person for each task's scores**: every required `judge`
   (`judge-shots\`, above) and every `seen` probe (`seen-shots\`,
   [docs/task-check.md](../../docs/task-check.md)), blind first. A required judge passes on the oracle only when the
   reference scores every required item; a `seen` probe, required or not, decides nothing until both sides are
   answered, and a reference answer that reads nothing it reads, or holds a `?`, is a task error.
   Keep each judge's blind 0-1 rubric scores in the task's notes (`tasks-workflow.jsonl`), then copy them by judge
   name, side (`start`, `reference`) and rubric key into `judges` in
   `<GF_ROOT>\games\<slug>\.task-checks\writer-scores.json`. Before packaging, **ask the person** for every task's
   `difficulty_estimate` (`hard` or `medium`, matching its `difficulty`; omitted difficulty means medium), `quality`
   (integer 1-5: a long thread, every ask checked, fair to an agent), `minutes_to_solve_estimate` (positive number,
   their estimate for a strong agent; section 6's 25-minute guide), and `notes` (one line of plain text, at most 300
   characters, data only). Record their answers; never guess the person's scores or missing blind judge answers.
   The file is `{"schema":"writer-task-scores/1","tasks":{"<name>":{"difficulty_estimate":"hard","quality":4,
   "minutes_to_solve_estimate":45,"judges":{},"notes":"Several interacting changes; every ask checked."}}}` with
   exactly one row per shipped task; `{}` is for a task with no judges. The schema and full judge example are in
   [docs/task-check.md](../../docs/task-check.md), "Writer scores and delivery".
6. **Fix and run again** each task that isn't VALID (`--task <name>`), and run again every task you changed after its
   last VALID check, however small the change. Commit task edits before the check: the newest
   `.task-checks\<name>.json` must be VALID and bound to the exact task by `task_digest` (`task-check/2` requires it).
   A rebase or amend of unchanged content needs no new check; only a legacy `task-check/1` without a digest falls
   back to requiring a check at least as new as the task file's last commit. Packaging refuses anything else, and
   refuses missing scores or required answers. It ships `Checks/<name>.json`, `Checks/writer-scores.json` and only the small blind
   answer JSON files; `probe.json`, screenshots and logs stay out. Every package carries `Checks/`.

What each verdict means:

| verdict | meaning |
|---|---|
| `VALID` | the no-op fails, the oracle passes, a no-op earns nothing, the still-works probes pass at the start, no task error, no probe uncalibrated; judges and `seen` probes still need your answers before the task ships |
| `INVALID` | one of those doesn't hold: `reasons` says which; the task doesn't ship as it is |
| `ERROR` | the checker couldn't check it (a commit not fetched, LFS objects missing, the engine refused the project); fix that and run again, it says nothing about the task |

What each failure means and what to do (never by asking less of the solution, section 1):

| the check says | it means | do this |
|---|---|---|
| `start already passes every required probe`, or `start already passes required probe X` | the no-op passes: the check doesn't test the change (the play never reaches the moment, or the measure doesn't see the issue) | compare the two sides' `probe.json` for that measure; give the probe a play that reaches the moment and a measure the change moves |
| `a no-op scores N, not 0` | the start earns reward for doing nothing | give the named checks `"weight": 0` (builds, boots, still-works, anything true at the start) |
| `start fails still-works X` | the probe is broken: what still works fails at the start | fix the probe (its selector, its play, its window), never the threshold |
| `reference fails X` | the oracle fails: the check, or the reference, is wrong | read the reference's row and `probe.json`: a threshold on the wrong side (`op`), a play that doesn't reach the state on the reference, or a reference that doesn't do the ask (move the reference, or take the ask out of the instruction) |
| `task error in X: ... an input did not land ...` | the play can't be driven on the reference (a click found no button, a tap no widget, a stage no actor) | drive the play by what the reference shows at that moment: the on-screen text the instruction gives, a wait, a stage on something both sides have |
| `task error in X: ... matched nothing ...: the check reads nothing even on the task's own fix` | the selector finds nothing on the reference, so no build can pass it | select by what the thing does or carries, or by names the start has; read the rows in the reference's `probe.json` |
| `task error in X: ... carries nothing over to the next session` | a play that `continues` another found no save on the reference | give the first session the inputs that make the game save, and the time to do it |
| `calibration impossible in X: ... both measure X` (also `uncalibrated: ...` in the check's row) | start and reference read the same, or a side measured nothing: no threshold can be made, so the cloud grades no run of the task, whether X is required or not | measure something the change moves, or a literal for a count or a boolean; a side that measured nothing needs a play that reaches the moment |
| a value that differs between two runs of the same commit, or a reference just past its threshold | a flaky reading: a window at the edge of the event, a sample at a moment that moves, a threshold with no room | widen the window around the event so it holds on both sides, read a quantity with a clear gap between start and reference, calibrate between them; never ease what the instruction asks |
| `judge X: shots saved ..., answer needed` / `seen X: crops saved ..., answer needed` | the check can't decide it without you | answer it (step 5), then check again |
| the reference fails a required judge item or `seen` probe because its pictures don't show what is asked | the play never put that state on screen when its shots were taken | rewrite the play: its inputs and the moments of its shots (`when` on a shot whose moment moves between builds), or edit the game so the asked thing appears on screen; never drop, repurpose or loosen the check or its rubric |

The full list of reasons and their fixes is in [docs/task-check.md](../../docs/task-check.md), "Common reasons and
fixes".

### Scene composition checks

For a new scene task, use at least two scene composition checks. Keep any look judge at or below a fifth of the outcome weight; the scene measures carry the rest.

A task about how a place is built (`lead:scene`: layout, placement, framing, sight lines, spacing, light) is graded
by the scene composition measures, never by the HUD: `frame` (in the shot, how big, how centred, how hidden),
`sight` (one place can see another), `clearance` (how far apart two sets stand; below 0 sunk in), `overlap` (nothing
sunk into anything), `spacing` (even, symmetric, how many in a region), `coverage` (how much of an area is lit),
`silhouette` (the outline drawn alone from the camera). [docs/scene-composition.md](../../docs/scene-composition.md)
is the how-to with a worked task; docs/task-probes.md section 2.25 has every field. The short version:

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

### What the content review reads in the newer checks

Every submitted task's checks are read against its instruction, the newer checks included (`track`, `agree`,
`contact`, the scene composition measures, `rounds`, sessions, `source_absent`), and a check that a correct solution
could fail sends the task back to you. Three faults belong to these checks:

- **A `vary` range wider than the instruction's words.** Each drawn value is a case the solution is graded on, so
  every one must be a case the text covers: for "a crate dropped anywhere on the deck", every drawn point lands on the
  deck; for "either of the two cannons", the choices are those two; for "any speed up to 10 metres a second", no
  higher. A range inside what the text covers is fair however wide.
- **A collision reading for an ask about the look.** `clearance`, `overlap`, `contact` and the sink of
  `unsupported_at_rest` read collision shapes, and a correct build's colliders can differ from what it draws (a
  decoration with no collider, an awning's large box). Use them when the ask is about bodies touching, blocking,
  resting on or passing through each other ("carts can pass the stalls", "the crates never sink into the bed"); for
  how a place looks ("the stalls look set back from the road"), read what is drawn (`frame`, `sight`, `silhouette`,
  `drawn`) or judge the look.
- **A first session that never saves.** A play that `continues` another reads what the first session left: give that
  session the action the instruction says saves (reaching the checkpoint, the menu's save), and the time to do it.

The pass lines, tolerances and seeds stay hidden: the instruction states the behaviour, never the numbers.

### Every ask has a check

Before the game is packaged, read each task you wrote, its instruction against its checks, yourself; no tool does
this for you. Every submitted task is read the same way, and a task is not accepted as it is when an ask has no
required check, when a check is tied to the reference (it relies on something the instruction doesn't give and the
start doesn't have), or when the reference doesn't do an ask. Fix what you find before it is packed.

### Fixing a task that came back

A task sent back for fixing is fixed from its files as they came back: that is the current version, and an older copy
of your own may lack changes made since, which editing it would undo. A game restored from a delivery has no
git identity of its own: when a commit is refused for a missing name or email, set them in that repo only
(`git config user.name` and `user.email`, never `--global`), from the machine's own git identity or the person's
answer. Change only the tasks the return lists; every
other task stays exactly as it is, since each change needs its own check run and review. Hand each fixed task back
with a note of what changed and why (also in its `tasks-workflow.jsonl` row), so the reviewer can check the change
against what was asked. Every rule of this skill holds as for a new task: a visual check that failed is fixed in its
play or in the game, never by easing the check (above, "The check asks no model"), and nothing is made easier
(section 1).

**Finding the person's returned tasks (owner, 2026-11-19).** We share two lists, each a Google Sheet the person
downloads as a CSV into their Downloads folder (File > Download > Comma-separated values); you cannot open the
sheets yourself. The *assignments list* says who has which task (Task ID, Game, Task name, Owner, Status). The
*tasks list* has every returned task, not only theirs, with what is wrong, our check's detail and the two download
links (Game, Task, Task name, Task ID, Version, What is wrong, Detail (internal), Game download link, Tasks download
link, Links expire). Never join them by hand or by reading the files: run

`python <GF_ROOT>\game-factory\tools\returned-tasks.py --owner "<their name>"`

and, for one game in full with its links, add `--game "<title>"`. It takes the newest file of each kind, matches by
Task ID and prints only that person's open tasks. Ask the person for their name as it is written in the Owner column
when they have not given it; if the tool finds no such owner it lists the names in the file.

- A task is theirs when its Owner is their name. Its Status says what to do with it:
  - `Assigned` and `In progress`: open, to fix.
  - `Needs rework`: open, and first. It was sent in and failed our check. Fix it in the game's folder already set up
    under `task-fixes` (do not download or set the game up again), from the reason in the assignments list's
    `Why it needs rework` column, which the person pastes in. That reason is written in our shorthand; read it as
    the check that failed and what to change, the same way as a return's detail.
  - `Submitted`, `Validating` and `Approved`: with us. Sent in, being checked, or passed. Do no work on them; one that
    fails comes back as `Needs rework`.
  - `No longer needed`: dropped (fixed another way or withdrawn). Do no work on it, even part-way through.
  - `Unassigned`: given back.

  The person sets their own rows in the sheet, not you: `In progress` when they take a task on, `Submitted` when they
  have sent the game back, `Unassigned` when they don't want it. We set the rest. Remind them to set `In progress`
  when you set a game up, and `Submitted` when you pack it.
- A task under their name that is not in the tasks list is no longer needed either: the tool lists these with the
  `No longer needed` ones. Say so and do no work on them.
- More tasks can appear under their name than they were first sent: when we add tasks to a game someone is working
  on, that person gets them. The lists, as downloaded now, are what counts.
- The download links stop working 12 hours after the sheet was refreshed, and the tool says how old each file is. A
  refused download means the links have expired: ask the person to download the tasks list again, then run the tool
  again. Don't ask us for links.
- The tasks list also names who built each game and their email. That is not for the person or for you: the tool
  leaves it out, and you never read it from the file or repeat it.

**Setting up a returned game (owner, 2026-11-19).** One game per session, and never a game another session of the
same person is working on: two sessions in one game overwrite each other. All of a game's tasks are fixed in that
game's session, one after another. Everything lives under `<GF_ROOT>\task-fixes`:

1. Run the tool for the game (`--game`) and show the person its tasks.
2. Download the game's two zips into `task-fixes\zips` and unzip each into its own folder. Use our download even
   for a game the person built: its commit ids and task files are newer than the copy on their PC, and no other copy
   of the game on the PC is used.
3. Restore the game's repo from the game zip into `task-fixes\<game>`, as a normal clone on main with its LFS files
   (the game zip's own README files say how; cloning its `History` bundle keeps what was delivered as `origin`,
   which the hand-back relies on). `<game>` is `seed.game` in the tasks zip's `task.json` files, and the folder is
   named exactly that. If `task-fixes\<game>` already exists, stop and ask: it may hold work in progress.
4. Give the repo its tasks branch (section 0) as a worktree at `task-fixes\<game>-tasks`, holding the tasks from the
   tasks zip, not the ones in the game zip. Each task comes as two files: merge them into one task file as the game
   zip's `Tasks\README.md` says.
5. Validate the game (section 6) and show the person any task error.
6. Brief the person on the game and their tasks ("Brief the person", below). Do not edit the game before that.

**Downloading the rest of the person's games.** While the first game is being fixed, another session can fetch the
zips of their other open games into `task-fixes\zips`: run the tool without `--game` for the list and with `--game`
for each game's links, skip zips already there, and unzip or set up nothing. Keep 100 GB free on that drive: check
before each download and stop before one would go under it. Note a refused link and carry on; at the end say which
games are downloaded, which are left and which links had expired.

**Nothing under `task-fixes` is deleted until we say a game is approved.** Not the zips, the repo, the tasks
worktree or `.task-checks`: we check every fix, and some come back as `Needs rework`, fixed in the same folder.

**Brief the person, then go straight on (owner, 2026-11-18).** The person steering the fix may never have seen this
game. As your first message on a task, write this in the chat, in plain words and without task jargon. It is context
for them to read while you work, not a question: do not wait for an answer, ask whether to proceed or offer a choice
of approaches. They have no basis yet to choose one. Start the investigation in the same turn. In this order, the
game and its words before anything about the task:

1. **The game.** What it is and its genre, in a sentence or two; whether it has one level or several; how a player
   wins and loses. **Show it, don't only describe it:** give two or three pictures of the game with a line under
   each saying what it shows ("the workshop: the bench with the radio on the left, the boiler room door at the
   back"). Use what is already on disk, so this costs no build: the game's own screenshots (`Docs\screenshots`, the
   pictures its README shows), then, once a task check has run, a play's screenshots of the area the task touches
   (`.task-checks\<task>\reference\<play>\`). Give each picture's full path and open it for the person
   (`start "" "<path>"`). No pictures on disk yet is no reason to wait: say so, and show them after the first task
   check.
2. **The words.** Two short lists, so the person can tell them apart, before you use any of them. *Words from the
   game*: every object, place, creature or mechanic you will mention, with what it is and where ("the wireless: a
   radio on the workshop bench; pressing it makes a noise", "the cot: a folding bed by the boiler room door").
   *Words from the task*: the terms of this work you will use, each in a few words (start, reference, check, play,
   the task check, no-op).
3. **What a task and a check are.** Once, on the first task of a session, in your own plain words and with this
   game's own example. The person is good at games, not at how we test, and the rest makes no sense without this.
   Say it like this. Do not say "agent", "model", "environment", "oracle", "grader" or "eval": say "an AI" once, and
   "it" after that.
   - *A task* is a job we set to find out how well an AI can do a piece of real work. We hand it something that
     already exists and say: make this change. Here the something is a game. A task has three parts. The
     *instruction* says what to change, the way a person using it would put it. The *start* is how things are before
     the change. The *reference* is how they are after the change, made by a person, so we know the job can be done.
   - *A check* is an automatic test that tells us whether the change was made, with nobody watching. It uses the
     thing the way a person would, from a script (here a *play*: walk here, press this, wait five seconds), then
     looks at the result (where the creature is, what the screen says, what a screenshot shows) and compares that
     with what the instruction asked for.
   - *A good task*: every check fails on the start, because the change is not there yet, and passes on the
     reference, because now it is. The *task check* is the tool that runs all of a task's checks on both versions
     and says VALID or INVALID.
   - *Why this one came back*: for this task that is not true yet. Say which way, in one sentence about this game
     ("the check that the creature walks to the radio fails even on the finished game"). The work is to make it
     true, without making the job any easier.
4. **The part of the game this task touches.** The rooms or areas involved and how they connect, and who and what is
   in them (the player, creatures, objects). Keep to the areas the task concerns, not the whole game. Name a thing as
   a player sees it the first time you mention it: "the wireless, a radio on the workshop bench", not "the wireless".
5. **The controls.** What a player can press and what each input does, and what can be interacted with in those
   areas.
6. **The task.** Its instruction in full, what the game does at the start, and what the reference is meant to change.
7. **The checks.** Each check of the task in one line: what its play does, what it measures or shows, and its
   threshold.
8. **What may be wrong.** The reason the return gives and, where the return has one, its detail (the
   `Detail (internal)` column of the tasks list, which the tool prints as Detail), in the return's own words and then
   in plain words: which check it names and what it says happened. Present it as what was flagged, a hypothesis to
   test, not as the cause: say plainly that it may be wrong, may be out of date, or may be one of several things
   wrong with the task.

**Write every message so someone who has never seen the game can follow it (owner, 2026-11-18).** The person reads
your messages as you work, and a word they can't place stops them following: "use the wireless" could be an object
in the game or a term of ours. In everything you write to them, the brief and every update after it:

- Say what a thing is whenever it has not been named for a while: "the wireless (the radio on the bench)". Don't
  rely on a list given many messages ago.
- Make it plain whether a word is from the game or from the task: "the creature's state stays 'roaming'" says a
  value in the game; "the check `comes_to_noise`" says one of the task's checks, and say once what that check tests
  ("`comes_to_noise`: after the radio is played, the creature must reach the workshop bench within 25 s").
- Never give a bare name from the code, a file or a check as if the person knew it (a class, a property, a commit,
  a probe field): say what it is or does in the game, and give the name after it only if they will need it.
- Say what happened in the game, then what it means for the check: "the creature walked to the boiler room door and
  stopped, because a bed blocks the doorway; so the check that it reaches the bench fails on both sides", not
  "comes_to_noise fails, nav path partial".
- Short plain sentences. No shorthand of your own invention, no abbreviations they were not given.

After every task check run, give a short table of every check, pass or fail on the start and on the reference, and
one line on what you will try next, and carry on. Use the names from the brief, so the person can follow and step
in. Stop for the person only where this skill says to: a judge's or a `seen` probe's pictures to score, a play you
have offered to show them ("Showing a play to the person", below), or a task you cannot fix.

**Never ask leave to do the next step of the job (owner, 2026-11-19).** Running the task check, running it again
after a change, validating, building, committing your own change and moving on to the game's next listed task are
the work the person asked for when they started the session: do them, and say that you are doing them. "Shall I run
the task check now?" and "Do you want me to continue?" cost the person a reply they have no way to weigh, and the
session sits idle until they notice. A task check is long: say roughly how long before you start it, so they know
to leave it running, and carry on when it ends. Ask only where the paragraph above says to stop.

**The return's detail is a lead, not a finding.** It is what our own check of the task flagged, often one check's
name and a reading, written before anyone looked at the game. Start there, and test it:

- Read the check it names and that check's play, then run the task check and look at that check on the start and on
  the reference (its row and `probe.json`). Say whether the detail holds: confirmed, not reproduced, or true but not
  the cause.
- Then look at every other check of the task the same way. A returned task often has more wrong than the return
  lists (a play that never reaches the moment, a start that already passes, a no-op that scores), and a later failure
  can hide behind the first. The task is fixed when the whole task check says VALID, not when the named check passes.
- A detail that no longer matches what the task check shows (the check passes, or fails for another reason) is not
  an error of yours: say so, and follow what the task check shows.
- A return with no detail is investigated the same way from its reason alone.

In your note of what changed, say what the detail claimed, what you found, and anything else you found wrong.

**You may change the game to fix a returned task, and the new commits are its reference (owner, 2026-11-18).** A
check that fails on the reference is fixed in its play first: its staged state, its inputs and their timing, the
moments of its shots, until the play gets the game into the state the check needs on the start and on the reference.
That is the cheapest fix, so try it first (and see "Showing a play to the person", below, when a play keeps going
wrong). When the play is not the cause, the game is: the thing the instruction asks
for was never finished, or something in the game stops it (a prop in a doorway, a widget over a button, a level with
no path between two rooms). Then fix the game. You have authority to write that fix now, as new work, and to commit
it: a reference does not have to be something the game's history already did. Commit the fix on main (many small
commits, as for any work on the game), then give the task a start and a reference that hold it ("Starts on the
engine", section 2: S and R on `starts/<task name>`, R with the fix and S without it), and run the task check again.
"No commit in the game's history changes this" is never a reason to stop, to narrow a check or to drop the task: make
the commit. Keep the fix to what the instruction asks, and add nothing it doesn't ask for. A fix that also changes
what another task of the game measures is that task's business too: say so in your note, and leave that task's files
alone unless the return lists it.

**Showing a play to the person (owner, 2026-11-18).** Not a step of every fix: something you may offer when you
are stuck on a play. You read a play through its numbers and a few screenshots; a person watching it sees at once
that the character walked into a wall, turned the wrong way or never reached the radio. Offer it when you have
rewritten a play twice and it still doesn't get the game into the state the check needs, or when you can't tell from
the readings whether the play or the game is at fault. It costs a build and a few minutes of the person's attention,
so don't use it for what the readings already show.

- Show the side you suspect: the reference when the play doesn't reach the state there, the start when it behaves
  oddly at the start. One side, one play:
  `python <GF_ROOT>\game-factory\tools\task-check.py <game repo> --task <name> --watch <play> --side reference`
  (`--side start` for the start; `<play>` is a task play's name, or `look` or `drive`).
- Before you run it, say in the chat what you are doing and why, in plain words: which version of the game they will
  see (before the fix or after it), what the play is meant to do step by step ("walk from the stairs to the workshop
  bench, press the radio, wait for the creature"), what you suspect goes wrong and where, and that a game window will
  open by itself once the build is done (a sound plays), run for about as long as the play, and close. They don't
  press anything.
- Then ask what they saw, in their own words: where the character went, where it stopped, what it did or didn't
  press, anything that looked wrong. Rewrite the play, or fix the game, from what they say.
- A watched play is never a reading of the check: it runs in a window at the game's own speed, nothing in it is
  graded and no result is written. Its screenshots and `probe.json` are kept under
  `.task-checks\<task>\watch\<side>\`, to look at with the person afterwards. Run the task check again for the
  verdict.

**A start or a reference that is broken for a reason outside the task.** A returned task's commits are often older
than a fix the whole game needed later, made under another task (the player spawns outside the level and falls, the
game doesn't boot on this engine, a menu blocks every play). Then every play fails before it reaches the task, on
both sides, and the checks read the breakage, not the task. Don't patch the checks around it and don't count it
against the task: rebuild the task's start and reference on main's head ("Starts on the engine", section 2: the start
is main's game with only this task's change taken out, the reference is main's game), and say in your note which
later fix the old commits lacked.

**Never offer the person an eased check as a choice.** "Commit the narrower check, or drop the task" is not a
question to put to them: they are paid for a fixed task and have no way to judge what a check should ask, and section
1 already answers it. When the original check can't pass, the next step is the game ("You may change the game",
above), not a weaker check. Tell them about a check you could not fix only after the play and the game have both been
tried, with what you tried and why it failed, and leave the check as it was.

**A returned game with fewer than 5 tasks is still fixed.** The validator says a game ships at least 5 tasks; some
returned games have fewer, and that count is not yours to repair. Fix the tasks the return lists, don't write new
tasks to make up the number unless the person asks for one, and say the count in your note. Every other validator
error on a task the return lists is yours to fix.

**When a game's listed tasks are all VALID, say what is ready to hand back.** One message, plain words: each task
fixed and what changed in it; whether the game itself changed (the new commits on main and each `starts/<task name>`
branch) or only its tasks; where everything is on disk (the game's folder, its tasks worktree, the results under
`.task-checks`); and anything you could not fix, with what you tried. Then pack it ("Handing a fixed game back",
below); delete nothing, and push nothing unless they ask.

**A returned task keeps the scores it came with (owner, 2026-11-19).** Section 5 says to ask the person for each
task's difficulty, quality, minutes and note before packaging. That is for the person who wrote the task. Someone
fixing a task that came back did not write it and has no basis to rate it, so do not ask them, at the end or at any
other time. Carry the four over unchanged from the task as it came (`difficulty_estimate`, `quality`,
`minutes_to_solve_estimate` and `notes` in the delivery's `Checks\writer-scores.json`) into
`.task-checks\writer-scores.json`. A task that came with no scores stays without them: do not make any up and do
not ask; say in your note that it had none. Only the blind scores of a judge's or a `seen` probe's pictures are
asked of the person, when the task check produces them, because those are about what the fixed game now shows.

**Handing a fixed game back (owner, 2026-11-19).** One zip per game, made by the pack's own tool, never by hand: a
zip of the game's folder is many gigabytes and leaves out what we need. When the person asks how to submit, send
back or hand in their work, this is the answer.

1. Every task the return lists for this game says VALID in its latest task check, the person has scored every
   judge and `seen` picture it asked for (`.task-checks\writer-scores.json`), and everything is committed: the game
   on main and its `starts/<task name>` branches, the tasks in the tasks worktree.
2. Run, with one `--task` for each task the return lists:
   `python <GF_ROOT>\game-factory\tools\pack-return.py <game repo> --task <name> --task <name>`
   It writes `<game>-return-<date>-<time>.zip` in a `returns` folder beside the game's folder and prints its path and
   size. It refuses uncommitted changes, a listed task that is not VALID and an LFS object missing from this PC, and
   says which: fix that and run it again, never work around it.
3. The zip holds only what the fix added, so it is small: the new commits of main, of every `starts/` branch and of
   the tasks branch (one git bundle), the LFS files those commits added, each task's task check result and the
   person's scores, and `return.json` listing them. Add nothing to it and take nothing out.
4. Tell the person, in plain words: where the zip is and how big; that they upload that one file to a Google Drive
   folder and share the folder with the people named in the instructions they were sent (the addresses are in those
   instructions, not here: if they don't have them, they ask us); and that a game is sent as soon as it is done, not
   held until the whole batch is. You do not upload or share anything yourself.
5. Nothing under the game's folder, its tasks worktree or `.task-checks` is deleted after sending. We check every
   fix and some come back for rework; the person keeps it all until we tell them the game is approved.

A game with a task you could not fix is not ready to send: say which task and what you tried, and the person tells
us ("Never offer the person an eased check as a choice", above). Run without `--task` only when they ask to send
work in progress for us to look at; the tool then reports each verdict and packs it as it is.

**A returned task is never "not fixable" for its size.** Its start and reference, rebuilt around a fix, are often
smaller than the thread the task was written from, and the validator only warns about the size of a span (section 6).
Give the task's own numbers in your note (`tools/thread-stats.py`) and go on with the fix.

Each of these is a mistake in a check, to avoid when writing it: a play staged otherwise than with the steps the
instruction gives a player; a window or a judge's frames away from the moment the event happens; a selector aimed at
something other than what the instruction names; a click by a name the player never sees where on-screen text or a
wait would do; a property read that is empty in play while the screen shows the value; a click repeated after its
action already happened; text read in a way that reads nothing on the reference (read it from the widget or element
that shows it); a readout drawn in a way no reading sees (read the value the game keeps for it, by a name the start
already has, moving the way the ask says); `speed` combined by `count` (a count of rows, not a speed: `"of": "max"`);
a staged foe or target out of reach of the attack the play makes; a literal threshold the reference misses when the
instruction states no number (calibrate between the start and the reference instead); a click at a point of the
screen where a click by the control's name or on-screen text would do (another layout puts the control elsewhere); a
press at a point on a control below the visible part of a scrolling list or panel (a tap or a cursor click: scroll
first, with a `cursor` over the list, then `wheel` notches, then the press; a click by the button's name or text
scrolls to it by itself and needs no scroll); a
click
on a control that shows only in some states, such as a confirmation that appears only when a save exists, left
unmarked (start the play `fresh` or reach a state where the control always shows; mark the click `optional` only when
a correct game may or may not show it); a
window set by round seconds rather than around the moment the event happens on both sides (read when it happens in
each side's play first, then place the window over it with room either way; when the moment moves between builds, tie
the window to the event with `since`); a count of the parts a build is made of
(components, widgets, meshes) where the instruction states no such count.

Read each task this way:

- **Go through the instruction sentence by sentence.** The game's description, the controls line and the art line are
  context, and so are a bug report's cause and steps to reproduce; they ask nothing. A sentence that would be equally
  true in every task of the game is context (a line shared word for word with the game's other tasks usually is, but
  a shared line this task's request depends on can still be a keep). What should now be different is an ask; what must
  stay as it is is a keep. The title counts as given to the solver, like the instruction, and follows the same rules.
- **In a bug report, the expected behaviour is the ask only when it is as broad as the symptom.** With no "expected"
  sentence, or a narrower one, the symptom is the ask too: its no longer happening, under the reported conditions,
  needs a check.
- **A check covers an ask by what it reads**: its select, field, window, threshold and play. Its `describe` is a
  label; a `describe` that claims more than the measure reads covers nothing more. Make each ask's check plainly its
  own: its `describe` or rubric item in the ask's own words, its play reaching the moment the ask is about, so any
  reader sees the coverage without arguing for it.
- **An ask about time or about many cases needs checks that match it.** "Stays until", "never", "for as long as",
  "whatever the player does" need a window over that span (a check at one instant covers it only in part); in a bug
  report such words mean under the reported conditions, so the play runs past the moment the symptom was reported.
  "Every" or "each" means each case it lists gets a check of its own.
- **Every ask has a check that would fail if that ask alone were not done**: a required probe for each key, direction,
  scenario or case it lists; a number it states held on both sides; a look-and-feel ask as a required
  `looks_as_asked` rubric item keyed `asked_` in the ask's own words, with the judge's own `plays` when the state must be reached
  first; motion as a probe sampled every 0.1 s with `agg` `step`, or a required judge with a run of `shots`.
- **A keep that names a thing** ("the boss bar still starts full") has a required `still_works` check reading that
  thing, or, for a look only an eye can tell, a `keep_` item of `looks_as_asked`; a bare "everything else keeps working" is covered by any required `still_works` check.
- **Never cover an ask with an optional probe, a `build` or `boot` check, or a `"required": false` quality check alone.**
- **An ask that shows only after a contact** (a blow landing, getting hit, a stun, the last foe of a group falling) is
  staged, never left out because "no fixed play guarantees the contact": `pin` the foe or target ahead of the player
  (a target the build invents: the nearest movable drawn thing near the player) and press the task's own attack key;
  `set` a start-named health only to set the fight up; `damage` for a hit taken at a known moment where the game
  takes damage through the engine; `where` to pick the live ones (docs/task-probes.md, section 1.3). Read the result
  deterministically: a state change in a probe one sentence explains; a hit stop by what the ask says stops, never
  a judge (no screenshot shows it): the one struck freezing by actors `frozen`, the game's time slowing or stopping,
  where the ticket itself says so, by `world` `time_dilation`, and never by `time_dilation` where a fair build could
  freeze the actors instead (freezing them leaves time dilation untouched); a stagger, knock-back or interrupted
  action by `montage`, the actor unable to move, or its distance from the attacker, never a judge. What it looks like (sparks, colours, glow)
  goes to the required `looks_as_asked` judge on named frames across the contact. Names come from the start commit; `set` and
  `where` only on members the task does not ask to change. Where the nearest movable thing is not surely the target,
  the ask is listed as not testable.
- **Hints, never answers (owner, 2026-11-11).** An instruction may hint, in the ticket's own words, at what a player
  must see, hear or meet, or what must exist in the world, and may say that damage goes through the engine's damage
  interface. It never says how the build names or stores it: no class, property, function, tag, asset or file name,
  nothing that is really the check's read target dictated to the solver.
  - Good: "Every blow that lands throws sparks and a short pause." "A training post stands in the yard to practise
    on." "Hits reach her through the engine's damage events."
  - Refused: "Add an actor of class AsTrainingPost to the yard." "Keep the enemy's health in a property called
    Health." "Tag each generator Generator so QA can find it."
  Writing the check's read target into the ticket hands the solver the answer; when only such a name would make a
  check work, the check moves to what the player sees.
- **The instruction stays a producer's or a playtester's text.** No coordinates of things that exist at the start; a
  new thing's place as a designer gives it ("about 6 m in front of each base"), in coordinates only where the task
  already speaks in them. Never how QA stages a play (teleports, holds, timings) and nothing of the checks' workings:
  the instruction would become the check's script. A statement of an interface the solver must keep (the engine's
  damage events, the words on a new screen) is one short sentence.
- **A sound ask** is checked by a sound starting when the event happens: `audio` `started_audible` near the source,
  in a window right after the event; `sounds` or `repeats` (by asset name) when the ticket asks for distinct sounds,
  "each gun has its own sound"; audio `waves` counts the different recordings a repeating sound played, for an ask
  that a sound varies each time it plays (a cue that picks one of several recordings). An ask about the sound itself
  (how loud, what it is made of, when it starts and stops, that a slider mutes everything, how it sounds) is checked on
  the game's mixed output (the grader, docs/task-probes.md 2.24): `heard` loudness, bands and onsets in a
  window, and an `audio_judge` listening to clips of its own plays for how it sounds. New games import every sound
  (game-session skill), so every sound has an asset name. A sound the game's own characters hear and react to (guards
  hearing footsteps, a door that alerts) is a gameplay ask: its check reads the reaction or the state it changes, not
  only a sound starting.
- **A look described by a list of items** gets those items named in the `looks_as_asked` rubric (`asked_` items), an item each where
  the instruction asks for each on its own (its own sentence or numbered point): a judge asked only about the whole
  look can pass a build that leaves one out.
- **An ask about how the work is built or documented needs no check** ("fix it at its cause", "keep it in a data
  table", "in C++", "add it to the README"): no check of the game's outcome can decide it. Anything about what the
  player sees, hears or can do is never such an ask, however it is worded.
- **Exactly four kinds of sentence need no check**, because no play can show them: a packaged or Shipping build's own
  behaviour; given screen sizes or resolutions (the size itself: what must be visible on screen still needs a check);
  a frame rate (one the game holds, caps, keeps above or reaches, in the editor or a build, on any hardware) or
  performance on given hardware; a statement of what the task does not add or change. How a sound sounds is an ask
  since the grader's review v8 (2026-11-19): the grader hears the game's mix (`heard`, `audio_judge`, docs/task-probes.md
  2.24). Everything else stays an ask, however hard to check: a value the running game holds, a
  timing, a random or rare event, something a play must set up first, something kept across sessions (a best score,
  settings, a checkpoint after the game is closed and opened again: a play that `continues` the play that earned it).
  When in doubt, it is an ask.
- **A sentence no check can decide as written** ("every exit stays reachable", "the game's own tests still pass") is
  reworded into what the reference demonstrably does and a check can decide, so the task asks as much as before; a
  sentence that can be checked is never dropped. The instruction stays plain prose, never fields.
- **A `still_works` probe never calibrates.** What still works reads the same on the start and the reference, so a
  calibrated threshold has nothing to sit between: use a literal, or a threshold relative to the start.
- **A check's name says what it decides** (`hud_shows_ammo`, not `check3`): the grade, the result files and every
  reader of the task go by it.

## 6. Difficulty, limits and what the validator enforces

- `difficulty` is `hard` (a game needs at least 4 `hard` tasks; the others may be `medium`, never `easy`; four is the
  floor, so aim every task at hard), and `tags` hold `long-thread`; a large-feature task also holds `large-feature`.
- **The task bar of 2026-11-26 rejects** (section 1): `tools/validate-game.py` fails a task with fewer than 30 checks
  or fewer than 10 required probes in `still_works`, a task tagged `large-feature` whose `seed.kind` is not
  `feature`, and a game with no task tagged `large-feature`. A game made before that date, fixed for a project that
  only warns on these, is validated with `--task-bar warn`: the same findings print as warnings. Never thin a task to
  pass: these are floors, and the aim is work a strong model cannot finish in one run.
- **Check strength and the task mix (owner, 2026-12-03)**: on every task with a `lead:` tag the validator rejects a
  task without the rubric's rubric or without a penalty item that names a probe, checks of UI text or UI rectangles
  over 25% of the positive weight outside `lead:hud`, no two-sided pair, a task play with an outcome probe and no
  `*_exercised` probe on it, fewer than 2 whole-play invariant probes on 2 task plays, and a task with no
  `second_solution` note, and a probe that selects by a group, tag or name the instruction never states and the start
  doesn't have; on a game whose every task has a lead tag, the mix rule with its genre exception (docs/task-strength.md, sections 1 and 7).
  `--strength-bar warn` makes these warnings, and a game started before 2026-12-04 06:00 UTC (its workflow.jsonl's
  first row) gets them as warnings by default. A task without a lead tag is held only to carrying one when it was
  first written at or after 2026-12-04 06:00 UTC (its first `task.write` row, else the commit that added it on the
  tasks branch); one written earlier is never held to them.
- `limits`: 400 turns, 480 min, 150 USD, 1800 s tool timeout unless the task needs more; a long thread needs room.
- `tools/validate-game.py` fails a task that is `easy`, has no `seed.reference`, has fewer than 3 required probes
  outside `still_works`, or has a required check (a probe, its play, a judge's plays) or a `play_map` that names
  something the reference has and the start doesn't, as section 5 lists. **The size of the span is a soft bar (owner, 2026-11-18): it warns and never rejects.** The
  validator warns when the reference changes fewer than 5 game files, fewer than 100 code lines or fewer than 2 systems
  against its start, and for a seed on main when fewer than 4 game-changing commits lie from `seed.commit` to
  `seed.reference`. For a new task these are still floors, not targets: pick the longest threads the history has, and
  don't write a task you know is under them. A warning on a task that came back is no reason to stop, to call the task
  unfixable or to drop it ("Fixing a task that came back", section 5): say the numbers in your note and carry on.
  It also refuses every shape the cloud grader refuses: a select that names
  nothing to pick by, a window outside 0-1200 s, `to_angle` on a field that isn't an angle, `match` on a field that
  holds no text, a regular expression that doesn't compile, a wheel or mouse move that moves nothing, and the like;
  its message says which.
- **Judge difficulty in the session; never run the task with another agent** (owner, 2026-11-05: the try took up to
  25 minutes a task and slowed contractors down). Don't run `tools/task-try.py` or start a fresh Claude Code, Codex or
  Antigravity session on a task. Before committing, review each task against section 1 here, with the person: would a strong
  agent given only the brief and the start solve it easily (25 minutes is a guide, not a cut-off)? It would when the brief points at one
  place, the issues share one obvious cause, or the reference diff is mostly one file or one system. If so, extend the
  thread back to an earlier attempt, merge it with its neighbouring issues, or drop it. Tell the person which tasks you
  judged long enough and why, in a line each. Review each task against the five rules of section 1 (independent asks, a negative for every
  positive ask, measured results, one change in several places, a ticket with no steps or defect count) in the same pass.

Probes may measure the cause's effect directly, since the agent never sees them.

Wording: neutral and technical, for the game's people and creatures as for the rest. Describe meshes, bones, poses,
hits and reactions. Never use gore, injury or body-horror words ("crumpled body", "cut neck"); a cloud content
filter rejects such briefs and rubrics.


### The buyer's rubric (optional)

A task may carry `rubric`: the rubric's scoring items, kept with the checks in the grader's half (`grader.json`), never
in what the agent reads. Each item has `id` (R01, R02, ... in order), `description`, `dimension` (one of 完整性, 可玩性,
需求对齐, 美观度与表现质量, 游戏设计与体验, 工程与运行质量), `criterion_type` (Objective or Subjective),
`criterion_necessity` (Explicit or Implicit), `type` (binary or gradient), `weight` (10, 7, 3, -3, -7 or -10), `levels`
(a gradient item only: exactly "1", "0.75", "0.5", "0.25", "0", each saying what it looks like) and `checks` (the task's
checks that give it its level). The validator holds it to these rules:

- At least two items of weight 10 and at least one penalty item; the penalties' weight under half the positive weight.
- Every check of the task is named by exactly one item. A penalty item's checks pass when its error did not happen.
- A gradient Objective item names at least 4 checks, so each level can happen; with 2 or 3, each level it cannot reach
  has a text starting "Not used". Level texts are distinct.
- A Subjective item is a gradient one naming one `judge` check, which is asked for the item's level; a judge check
  belongs to a Subjective item only. Keep judged items to a fifth of the positive weight (a warning past it).

The task's score is then max(0, (positive weights x levels + penalty weights x hits) / positive weights): a positive
item's level is 1 only when all its checks pass (binary) or the quarter of its checks passed (gradient). The task
check prints each side's rubric score. Reason: the buyer scores a task by its rubric, so the rubric must say exactly
what the checks grade, each check once.
A side none of whose feature or fix checks passes (one of an outcome milestone, not a build, boot, log, package or
file check, not a penalty item's) scores 0 whatever its regression items give: the start scores 0, and so does a
change that flips no feature check (a comment, a renamed file). Reason: the buyer pays nothing for a no-op.

## 7. What must never reach the agent

The agent sees only the brief and the game at `seed.commit` (a commit of main, so without the tasks branch) as a fresh
repository without history, `Tasks/`, `Checks/`, `History/` or `Dataset/` (the harness rule: those hold every task's checks and the reference fixes). The grader's
half (`milestones`: probes, rubrics, questions, `log_absent` patterns; and `seed.reference`) never reaches it. So:

- the instruction holds nothing of the grader's half and does not describe the fix;
- nothing else at `seed.commit` should spell out the answer (a design-doc "known issues" line naming the cause, a
  comment saying how to fix it): if it does, pick another seed or another task;
- never point the game's code, docs or README at `Tasks/` or the tasks branch.

## 8. Pitfalls already hit

| pitfall | rule |
|---|---|
| a gameplay feature (fuel running out, a car knocked out, a wave cleared) was checked by reading the HUD's text, so a build that printed the words passed | read the world state the HUD reports; a HUD readout is one item; UI text at most a quarter of the weight outside `lead:hud` (docs/task-strength.md) |
| a "never" was read once at the end of the play, or a play that never did the thing passed "nothing went wrong" | `min` or `max` over every sample at 0.1 s on several plays, and a required `*_exercised` probe on the same play (docs/task-strength.md, rules 2 and 3) |
| one setting passed a feature check: crates glued to the truck, or thrown at any touch | a coupled two-sided pair: a gentle play that never does X and a hard play that always does X (docs/task-strength.md, rule 1) |
| checks or log patterns shown in the brief | the agent gets the brief only |
| an ask in the brief that no check reads, so grader sends the game back | read each task against its checks before packing (section 5, "Every ask has a check") |
| a model judge misread screenshots and failed a correct fix (or passed a wrong one) | required probes for what can be measured; only the brief's own looks in the one required judge (`looks_as_asked`, items keyed `asked_` or `keep_`), each item concrete and decidable from the screenshots; every other judge `"required": false` |
| a judge was shown only the title screen, or never the state a task's own key opens | the `judge` check names its own `plays` that reach it (section 5) |
| five stills couldn't show whether a move eased or feet slid | a number: a probe sampled every 0.1 s with `agg` `step`; only seen: an `asked_` item of `looks_as_asked` with a short play and `shots` (section 5) |
| a fix made only in binary assets failed the code review | the cause is checked by its measured effect (a probe), never by reading the diff |
| a pixel threshold moved between GPUs | light and colour from the engine (`light`, `grading`); the frame's luminance (`screen`) only calibrated or relative to the start, never a literal |
| a level dressed with instanced meshes counted as one actor | count placed pieces (`pieces`), not actors or components |
| a dense forest merged into 3 procedural sections read 108 pieces against a threshold of 423 | count the drawn geometry (`pieces` `visible_triangles`), calibrated or relative to the start, never a literal |
| a count stopped at 200 rows and a threshold was set on it | counts and `of` read every match (since 2026-11-06); recalibrate a threshold set before |
| a light's turn read relative to its own actor | `world_yaw:`/`world_pitch:`/`forward:` read the component in the world |
| a part's direction read by a component name only the reference had | `components` `world_yaw`/`world_pitch` of the part picked by `near`, `class` or `owner`, with `to_angle` |
| a lamp hidden in game (or at intensity 0) read as lit | the `light` probe counts only lights the renderer draws; a lamp's `on` and `intensity` are `components` fields |
| a collapsed warning still counted as shown, or a "not shown" check failed a build that hid the widget where the reference removed it | a `widgets` select matches only what is drawn; `"visible": false` only for "exists while hidden" |
| an ask to keep a best score or a setting after the game is closed and opened again had no check, or was read in the same run that set it | a play that `continues` the play that sets it: a first session on a cleared save, a quit, a new process (section 5) |
| a continuing play found nothing saved because the game saves only from its pause menu | the first session's inputs open the menu and save before its time is up |
| every audio component read inactive (plays ran with `-nosound`) | `audio` reads what the player hears; a play with it runs with sound, muted; volumes calibrated or relative to the start |
| relief judged by the height of one spot | `ground` over a box: `range`, calibrated or relative to the start |
| a teleport to fixed coordinates missed what each build placed itself | `teleport_to` an actor select (nearest match), facing it or a point |
| a select by class or tag also matched the scene's own actors, or named the class the reference happened to use | select by what the actor carries: `has` (a component that is `lit`, `visible`, of a `class`, `near` a point) |
| cars that are components of one actor had no position or speed | `components` fields `x`, `y`, `z`, `speed` |
| a broken crate kept its pieces drawn and tagged, so counts couldn't see it break | actor `simulating` and `spread`, component `extent_*` and `simulating` |
| an object that breaks by hiding a part or by animating its pieces read whole to `spread`, `extent_*` and `simulating` | actor or component `changed` (since the start; `bounds_change` and `pose_change` calibrated or relative to the start) |
| a lamp drawn by an emissive material rather than a light component read dark to `on`, `intensity` and `light` | actor or component `lit` (any light component or glowing mesh; `glow` calibrated or relative to the start) |
| a HUD drawn on the canvas rather than with widgets read as absent to `widgets` | `ui`: what the UI shows on screen, whatever draws it (text with `match`, counts by `kind` and `rect`) |
| a lamp lit by a custom node or a texture in a shared material read lit from the start, so it could not turn on | `lit` and `glow` as they are: a mesh whose material graph can't be evaluated whole is read as rendered |
| a readout drawn with canvas lines read as absent to `ui` | `ui` `line` elements (count or place in a `rect`, relative to the start), or `text` where the digits are drawn seven-segment style |
| a name and its number drawn as two labels side by side ("GUN" and "260") never matched one pattern | `ui` `text` with `"join": "line"`: each line of labels is matched as one text, left to right; a `rect` around the panel |
| a name over its score in two labels inside one panel never matched one pattern | `ui` `text` with a `rect` around the panel: its labels joined in reading order (top to bottom, left to right) are matched too |
| a readout drawn with slanted lines or stroked letters read no text | `ui` `text` with `match` on a `select` of `"kind": "text"` with a `rect` around the readout (read from the frame as drawn); else its `line` elements in the `rect` |
| a task needs a readout to keep updating, and it may be drawn as text or as lines | `ui` `signature` with `"agg": "changes"` on a `select` with a `rect` around the readout (calibrated or relative to the start) |
| a HUD widget that paints its own text or shapes read as absent to `ui` | `ui` as it is: what a widget paints itself is read from the window's draw elements |
| an effect (particles, a panned material, a spinning mesh) had no reading that it shows and moves | `drawn` `near` a point: `drawn`, and `motion` calibrated or relative to the start |
| a spinning part had no speed, or needed its component's name | `spin` of `components` near a point or by `owner`, or an actor's `spin`; calibrated or relative to the start |
| duplicate effects after a restart went unseen | `components` with `"effect": true` and `near`: `count` of live effects, read after the restart |
| a score or a timer had to be read as a number, not a string | `ui` `number` or `clock` on a `select` of `"kind": "text"` with a `rect`; `rises`, `falls`, `range` over the window |
| text drawn by a shader or baked into a texture read nothing to `ui`, even from the frame | `seen` on a `shot` of the check's own task play, taken while the text holds still; a loose `rect` or none (a tight one fails a build that draws it elsewhere) |
| a lamp lit only by particles read dark | `lit` and `glow` as they are: particle systems are sources |
| a beam's length had no reading | `drawn` along a `line` from its source: `reach` or `length`, calibrated or relative to the start |
| a surface's tint change (not emissive) had no reading | `drawn` `near` it: `base_r`/`base_g`/`base_b` or `base_change`, calibrated or relative to the start |
| the nearest object a player can push had to be named by class | `has` with `"simulating": true` (and `"movable": true`), in a select or `teleport_to` |
| the game reset the player's ground position every tick, undoing a teleport | `teleport` or `teleport_to` with `hold` (seconds) |
| a key pressed on the frame the game reset its state was lost, or a teleport left behind what the player carried (or broke a tether or a signal range) | press a few seconds into the phase; teleport what the game moves together, or walk there (section 5) |
| a lamp above matched together with one below it | `near` with `z_min`/`z_max` (world, or `z_relative` to the point) |
| a menu that pages on real time never reached its later pages in a play | a task-play input `{"t": ..., "wait": seconds}`: the play's clock holds while the game runs on in real time |
| a probe that tests the reference's implementation ("SpawnZ = 92") | measure the outcome; another valid fix must pass |
| a check read a global variable (time dilation for "double speed"), a component's offset from its parent or the root's rotation while a child mesh turned, or counted samples for events, and failed a correct build made another way | measure the effect the player sees, never one way of building it (section 5) |
| the brief said "scenario 1" but not `?Scenario=1` | `play_map` always set and checked at the seed |
| a HUD widget or class name guessed | read the names from the code and assets at `seed.commit` |
| a probe matched the reference's exact on-screen string, so a build that worded it otherwise read no text | a loose `match` on what the ticket asks to see; an exact string only when the instruction quotes it |
| a play teleported to coordinates, or pressed Down three times, that only fit the reference's level or menu | `teleport_to` or `pin` on an actor select; the key the instruction gives, or a click on the button whose text it quotes |
| a play opened a map or passed a URL option only the reference has, and ended at 0 s on every other build | the play's map and options exist at the start, or the instruction says where QA plays the new level |
| every play probed the level while the game stood on the title screen the instruction asked for | each play clicks the start control the instruction names, by its text, and waits; or the instruction states QA's direct way in (section 4) |
| a check passed the task check but had measured nothing it meant to (the click found no button, the window missed the event, the property was null) | read each check's measured values and the plays' `probe.json` on both sides before submitting (section 5) |
| a second click on Continue or Retry, after the first had worked, missed: the button was gone | a play never repeats an action that already happened |
| a threshold was picked to make the reference pass | from the instruction's own number, or calibrated or relative to the start |
| the instruction asked for something the reference itself doesn't do, or does where no play reaches | the reference does every ask in a place a play can reach (section 2) |
| a probe or a play named a class, tag, widget, member, map, option or flag only the reference had, so a fair build that named it otherwise read as absent or ended somewhere else | select what the thread creates by what it does or where it is, press a control by the words it shows; the validator refuses a reference-only name in required checks and their plays (section 5) |
| a thing the task asks to move was selected `near` its place at the start, and a correct build moved it out of the sphere | select it by what it is, never by where the old one was |
| a run wrote the feature but never ran the game to see it, and the task had no probe of the moment | a play that triggers each piece of feedback, and a probe of what the player sees then |
| a judge's pictures came from views the game itself lists, so a build could dress only those spots | the task's own tour: `map`, `teleport_to` what the build made, `view`, named `shot` inputs (docs/task-probes.md, section 1.1); never a view list from the game's files |
| quoting the person | write from context |
| a reference that crashed | the reference must build and run |
| tasks solved in minutes: one cause, one place, the brief named the system | only long threads of multiple edits, compound probes, observation-only briefs (section 1) |
| a chain split into two short tasks | one task from before the first attempt to the fix that held |
| a bug that never shows in the grader's plays | a scenario or a task play that triggers the moment |
| a play that reads a save ran before the play that writes it and read nothing (a later level not yet unlocked, an empty profile) | the reading play names its writers in `after`; never rely on the grader's order (docs/task-probes.md, 1.1) |
| a brief rejected by a content filter (injury wording) | neutral technical words: mesh, bones, pose, hit, reaction |

## 9. Example: one full task

This example shows the format of a whole task. It carries no `lead:` tag, as tasks written before 2026-12-03 do,
and its HUD checks carry under a quarter of its weight. For which task to write and how strong its checks must be,
the model is docs/task-strength.md, section 8: a physics-led task's two-sided pair, exercise minimums, whole-play
invariants, penalty items and rubric. A task written today carries both.

One task that follows every rule of this skill, for a made-up game, Lantern Hollow (a third-person night game). Its
thread is a `correction`: four rounds of playtest directions about night play, answered over four commits in the
lantern, the character, a new HUD and the camera (C++, config and a level). The older tasks on a game's tasks branch
are no model: most are single fixes that no longer meet the bar (section 1); rework such a task into its whole thread
or remove it. `tools/tests/test_validate_game.py` validates this example against a small repo of the game, so it stays
valid as the rules change.

- **The brief** (section 3) is observation only: a numbered playtest report of what the player meets, the wanted
  outcome after each, the looks asked for, and the keeps. It names no class, file or tag, and no cause.
- **`play_map`** (section 4) opens the village at night with `Scenario=2`, an option the start commit already parses.
- **Seventeen outcome probes, weight 2 each** (sections 1 and 5), several per reported problem, each reading what the
  player meets in a play that reaches the moment (the lantern ahead, further ahead, while sprinting and on the stairs;
  sprinting in each direction and on the stairs; the readout in each of those plays; the camera down, up and sprinting
  on the stairs). The first four: the brightness the player sees 3 m ahead (calibrated: a continuous
  quantity the brief gives no number for), the sprint speed while Left Shift and W are held (the brief's own number:
  at the start sprinting is walking speed, so 1.5 times the start is 1.5 times walking), the bottom of the screen
  updating while sprinting (`ui` by a rect, so any build's readout counts, relative to the start), and the camera never
  occluded on the cellar stairs (a fact, a literal). The cellar play reaches the stairs by a tag the start has.
- **`looks_as_asked`** (section 5), the one looks judge, in `fixed` with weight 1 since it has asked items: one
  required item per look sentence of the brief, in the brief's own words, keyed `asked_`, and the square's look as a
  `keep_` item in the keep sentence's words; plays that show the lit path, the readout and the square (a
  `teleport_to` the well the start has); `before` and `reference` for like-for-like pictures.
- **`still_works`**: ten regression probes, every one weight 0, from the game's shared suite (section 1): the keeps
  the brief names, the coin counter (a literal) and walking (relative to the start: a keep never calibrates), and the
  core features the task leaves alone (walking each way, the well and the cellar stairs still there, Escape still
  pausing, the pause menu's Resume). Thirty checks in all.
- **Nothing only the reference has**: every select, map and option exists at `seed.commit`; the new
  stamina HUD is read by where it is on screen, never by its widget's name.

```json
{
  "name": "lantern-hollow-corr-night-lantern-and-sprint",
  "title": "Night play: the lantern, sprinting, stamina and the cellar camera",
  "instruction": "Lantern Hollow is a third-person night game: the player walks a village and its cellars carrying a lantern and collects coins. Controls: W, A, S and D walk, the mouse turns the view, Left Shift sprints. QA plays the village at night.\n\nPlaytesters report four problems:\n1. The lantern lights almost nothing: a few steps ahead of the player the path is black.\n2. Holding Left Shift while carrying the lantern is no faster than walking. Sprinting should be at least one and a half times as fast as walking.\n3. Nothing shows how much sprint is left, so players run dry without warning. While the player sprints, a stamina readout shows at the bottom of the screen and updates as the stamina runs down.\n4. Walking down the cellar stairs, the camera ends up inside the wall and the player disappears from view. The player should stay in view all the way down.\n\nHow it should look: the lantern's light falls as a warm amber pool on the ground ahead, not a white glare. The stamina readout uses the same amber style as the coin counter.\n\nWhat must not change: the coin counter in the top-left corner still shows the coins carried; walking with W, A, S and D works as before; the village square keeps its look, lamp-lit houses around the well.",
  "difficulty": "hard",
  "tags": ["long-thread"],
  "engine": "5.7",
  "seed": {"game": "lantern-hollow", "kind": "correction", "commit": "3f1c9a0b7d2e4f6a8b0c1d2e3f4a5b6c7d8e9f01", "reference": "9e8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f1e0d"},
  "play_map": "/Game/Maps/L_Village?Scenario=2",
  "limits": {"max_turns": 400, "max_minutes": 480, "max_usd": 150, "tool_timeout_seconds": 1800},
  "milestones": [
    {"name": "builds", "checks": [
      {"name": "editor_builds", "kind": "build", "weight": 0}
    ]},
    {"name": "boots", "checks": [
      {"name": "boots_clean", "kind": "boot", "seconds": 60, "weight": 0, "needs": ["editor_builds"]}
    ]},
    {"name": "fixed", "checks": [
      {"name": "lantern_lights_path", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "At night, the path a few steps ahead of the player is lit by the lantern: the brightness the player sees 3 m ahead of the camera.", "play": "look", "measure": {"probe": "light", "point": {"camera": true, "forward": 300}, "field": "brightness", "window": [5, 18], "agg": "mean"}, "expect": {"op": ">=", "calibrate": 0.5}},
      {"name": "sprint_is_faster", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Holding Left Shift and W with the lantern, the player runs at least 1.5 times as fast as at the start, where sprinting was no faster than walking.", "play": {"name": "sprint_with_lantern", "seconds": 12, "inputs": [{"t": 1.0, "key": "W", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "W", "press": false}]}, "measure": {"probe": "pawn", "field": "speed", "window": [3, 8], "agg": "max"}, "expect": {"op": ">=", "start_times": 1.5}},
      {"name": "stamina_readout_updates", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "While the player sprints, something shown at the bottom of the screen updates as the stamina runs down.", "play": {"name": "sprint_with_lantern", "seconds": 12, "inputs": [{"t": 1.0, "key": "W", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "W", "press": false}]}, "measure": {"probe": "ui", "select": {"rect": [0.2, 0.8, 0.8, 1.0]}, "field": "signature", "window": [3, 9], "agg": "changes"}, "expect": {"op": ">=", "start_plus": 2}},
      {"name": "player_in_view_on_cellar_stairs", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Walking down the cellar stairs, nothing comes between the camera and the player at any moment.", "play": {"name": "down_cellar_stairs", "seconds": 12, "inputs": [{"t": 0.5, "teleport_to": {"tag": "CellarStairs"}, "distance": 150}, {"t": 1.0, "key": "W", "press": true}, {"t": 9.0, "key": "W", "press": false}]}, "measure": {"probe": "camera", "field": "occluded", "window": [1.5, 10], "agg": "max"}, "expect": {"op": "<", "value": 1}},
      {"name": "lantern_lights_path_further", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "At night, the ground 6 m ahead of the camera is lit by the lantern too.", "play": "look", "measure": {"probe": "light", "point": {"camera": true, "forward": 600}, "field": "brightness", "window": [5, 18], "agg": "mean"}, "expect": {"op": ">=", "calibrate": 0.5}},
      {"name": "lantern_lights_path_while_sprinting", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "While the player sprints, the path 3 m ahead stays lit by the lantern.", "play": {"name": "sprint_with_lantern", "seconds": 12, "inputs": [{"t": 1.0, "key": "W", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "W", "press": false}]}, "measure": {"probe": "light", "point": {"camera": true, "forward": 300}, "field": "brightness", "window": [3, 8], "agg": "mean"}, "expect": {"op": ">=", "calibrate": 0.5}},
      {"name": "lantern_lights_cellar_stairs", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "On the cellar stairs, the steps 3 m ahead are lit by the lantern.", "play": {"name": "down_cellar_stairs", "seconds": 12, "inputs": [{"t": 0.5, "teleport_to": {"tag": "CellarStairs"}, "distance": 150}, {"t": 1.0, "key": "W", "press": true}, {"t": 9.0, "key": "W", "press": false}]}, "measure": {"probe": "light", "point": {"camera": true, "forward": 300}, "field": "brightness", "window": [2, 9], "agg": "mean"}, "expect": {"op": ">=", "calibrate": 0.5}},
      {"name": "sprint_is_faster_backwards", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Holding Left Shift and S, the player runs at least 1.5 times as fast as at the start.", "play": {"name": "sprint_back", "seconds": 12, "inputs": [{"t": 1.0, "key": "S", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "S", "press": false}]}, "measure": {"probe": "pawn", "field": "speed", "window": [3, 8], "agg": "max"}, "expect": {"op": ">=", "start_times": 1.5}},
      {"name": "sprint_is_faster_to_the_left", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Holding Left Shift and A, the player runs at least 1.5 times as fast as at the start.", "play": {"name": "sprint_left", "seconds": 12, "inputs": [{"t": 1.0, "key": "A", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "A", "press": false}]}, "measure": {"probe": "pawn", "field": "speed", "window": [3, 8], "agg": "max"}, "expect": {"op": ">=", "start_times": 1.5}},
      {"name": "sprint_is_faster_to_the_right", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Holding Left Shift and D, the player runs at least 1.5 times as fast as at the start.", "play": {"name": "sprint_right", "seconds": 12, "inputs": [{"t": 1.0, "key": "D", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "D", "press": false}]}, "measure": {"probe": "pawn", "field": "speed", "window": [3, 8], "agg": "max"}, "expect": {"op": ">=", "start_times": 1.5}},
      {"name": "sprint_is_faster_on_the_stairs", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Sprinting down the cellar stairs is at least 1.5 times as fast as at the start.", "play": {"name": "sprint_down_cellar_stairs", "seconds": 12, "inputs": [{"t": 0.5, "teleport_to": {"tag": "CellarStairs"}, "distance": 150}, {"t": 1.0, "key": "W", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "W", "press": false}]}, "measure": {"probe": "pawn", "field": "speed", "window": [3, 8], "agg": "max"}, "expect": {"op": ">=", "start_times": 1.5}},
      {"name": "stamina_readout_updates_running_back", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "While the player sprints backwards, the readout at the bottom of the screen updates.", "play": {"name": "sprint_back", "seconds": 12, "inputs": [{"t": 1.0, "key": "S", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "S", "press": false}]}, "measure": {"probe": "ui", "select": {"rect": [0.2, 0.8, 0.8, 1.0]}, "field": "signature", "window": [3, 9], "agg": "changes"}, "expect": {"op": ">=", "start_plus": 2}},
      {"name": "stamina_readout_updates_running_left", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "While the player sprints to the left, the readout at the bottom of the screen updates.", "play": {"name": "sprint_left", "seconds": 12, "inputs": [{"t": 1.0, "key": "A", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "A", "press": false}]}, "measure": {"probe": "ui", "select": {"rect": [0.2, 0.8, 0.8, 1.0]}, "field": "signature", "window": [3, 9], "agg": "changes"}, "expect": {"op": ">=", "start_plus": 2}},
      {"name": "stamina_readout_updates_on_the_stairs", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Sprinting down the cellar stairs, the readout at the bottom of the screen updates.", "play": {"name": "sprint_down_cellar_stairs", "seconds": 12, "inputs": [{"t": 0.5, "teleport_to": {"tag": "CellarStairs"}, "distance": 150}, {"t": 1.0, "key": "W", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "W", "press": false}]}, "measure": {"probe": "ui", "select": {"rect": [0.2, 0.8, 0.8, 1.0]}, "field": "signature", "window": [3, 9], "agg": "changes"}, "expect": {"op": ">=", "start_plus": 2}},
      {"name": "player_in_view_up_cellar_stairs", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Walking back up the cellar stairs, nothing comes between the camera and the player.", "play": {"name": "up_cellar_stairs", "seconds": 12, "inputs": [{"t": 0.5, "teleport_to": {"tag": "CellarStairs"}, "distance": 150}, {"t": 1.0, "key": "S", "press": true}, {"t": 9.0, "key": "S", "press": false}]}, "measure": {"probe": "camera", "field": "occluded", "window": [1.5, 10], "agg": "max"}, "expect": {"op": "<", "value": 1}},
      {"name": "player_in_view_sprinting_down_stairs", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Sprinting down the cellar stairs, nothing comes between the camera and the player.", "play": {"name": "sprint_down_cellar_stairs", "seconds": 12, "inputs": [{"t": 0.5, "teleport_to": {"tag": "CellarStairs"}, "distance": 150}, {"t": 1.0, "key": "W", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "W", "press": false}]}, "measure": {"probe": "camera", "field": "occluded", "window": [1.5, 10], "agg": "max"}, "expect": {"op": "<", "value": 1}},
      {"name": "player_on_screen_on_cellar_stairs", "kind": "probe", "required": true, "weight": 2, "needs": ["boots_clean"], "describe": "Walking down the cellar stairs, the player stays on screen at every moment.", "play": {"name": "down_cellar_stairs", "seconds": 12, "inputs": [{"t": 0.5, "teleport_to": {"tag": "CellarStairs"}, "distance": 150}, {"t": 1.0, "key": "W", "press": true}, {"t": 9.0, "key": "W", "press": false}]}, "measure": {"probe": "camera", "field": "pawn_on_screen", "window": [1.5, 10], "agg": "min"}, "expect": {"op": ">=", "value": 1}},
      {"name": "looks_as_asked", "kind": "judge", "required": true, "weight": 1, "needs": ["boots_clean"], "before": true, "reference": true, "question": "Walking and sprinting at night with the lantern, and beside the well, does the game look the way the request asks?", "rubric": [{"key": "asked_warm_amber_pool", "required": true, "criterion": "The lantern's light falls as a warm amber pool on the ground ahead, not a white glare."}, {"key": "asked_stamina_amber_style", "required": true, "criterion": "The stamina readout uses the same amber style as the coin counter."}, {"key": "keep_square_look", "required": true, "criterion": "The village square keeps its look, lamp-lit houses around the well."}], "plays": [{"name": "lantern_path", "seconds": 10, "inputs": [{"t": 1.0, "key": "W", "press": true}, {"t": 6.0, "key": "W", "press": false}, {"t": 7.0, "shot": "lantern_ahead"}]}, {"name": "sprint_with_lantern", "seconds": 12, "inputs": [{"t": 1.0, "key": "W", "press": true}, {"t": 2.0, "key": "LeftShift", "press": true}, {"t": 9.0, "key": "LeftShift", "press": false}, {"t": 10.0, "key": "W", "press": false}]}, {"name": "village_square", "seconds": 8, "inputs": [{"t": 0.5, "teleport_to": {"tag": "VillageWell"}, "distance": 800}, {"t": 3.0, "shot": "square"}]}]}
    ]},
    {"name": "still_works", "checks": [
      {"name": "coin_counter_still_shows", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "The coin counter in the top-left corner still shows a number.", "play": "look", "measure": {"probe": "ui", "select": {"kind": "text", "rect": [0, 0, 0.35, 0.15]}, "field": "text", "match": "\\d+", "of": "any", "window": [3, 18], "agg": "min"}, "expect": {"op": ">=", "value": 1}},
      {"name": "walking_still_moves", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "Walking with W, A, S and D still moves the player about as far as at the start.", "play": "drive", "measure": {"probe": "pawn", "field": "moved", "agg": "max"}, "expect": {"op": ">=", "start_times": 0.8}},
      {"name": "walking_back_still_moves", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "Walking back with S still moves the player about as far as at the start.", "play": {"name": "walk_back", "seconds": 10, "inputs": [{"t": 1.0, "key": "S", "press": true}, {"t": 7.0, "key": "S", "press": false}]}, "measure": {"probe": "pawn", "field": "moved", "agg": "max"}, "expect": {"op": ">=", "start_times": 0.8}},
      {"name": "walking_left_still_moves", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "Walking left with A still moves the player about as far as at the start.", "play": {"name": "walk_left", "seconds": 10, "inputs": [{"t": 1.0, "key": "A", "press": true}, {"t": 7.0, "key": "A", "press": false}]}, "measure": {"probe": "pawn", "field": "moved", "agg": "max"}, "expect": {"op": ">=", "start_times": 0.8}},
      {"name": "walking_right_still_moves", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "Walking right with D still moves the player about as far as at the start.", "play": {"name": "walk_right", "seconds": 10, "inputs": [{"t": 1.0, "key": "D", "press": true}, {"t": 7.0, "key": "D", "press": false}]}, "measure": {"probe": "pawn", "field": "moved", "agg": "max"}, "expect": {"op": ">=", "start_times": 0.8}},
      {"name": "coin_counter_shows_while_walking", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "While the player walks, the coin counter in the top-left corner still shows a number.", "play": "drive", "measure": {"probe": "ui", "select": {"kind": "text", "rect": [0, 0, 0.35, 0.15]}, "field": "text", "match": "\\d+", "of": "any", "window": [3, 18], "agg": "min"}, "expect": {"op": ">=", "value": 1}},
      {"name": "village_well_still_stands", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "The well still stands in the village.", "play": "look", "measure": {"probe": "actors", "select": {"tag": "VillageWell"}, "field": "count", "agg": "min"}, "expect": {"op": ">=", "value": 1}},
      {"name": "cellar_stairs_still_there", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "The cellar stairs are still there.", "play": "look", "measure": {"probe": "actors", "select": {"tag": "CellarStairs"}, "field": "count", "agg": "min"}, "expect": {"op": ">=", "value": 1}},
      {"name": "escape_still_pauses", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "Escape still pauses the game.", "play": {"name": "pause", "seconds": 8, "inputs": [{"t": 2.0, "key": "Escape", "press": true}, {"t": 2.1, "key": "Escape", "press": false}]}, "measure": {"probe": "world", "field": "paused", "window": [3, 7], "agg": "max"}, "expect": {"op": ">=", "value": 1}},
      {"name": "pause_menu_still_offers_resume", "kind": "probe", "required": true, "weight": 0, "needs": ["boots_clean"], "describe": "The pause menu still shows its Resume button.", "play": {"name": "pause", "seconds": 8, "inputs": [{"t": 2.0, "key": "Escape", "press": true}, {"t": 2.1, "key": "Escape", "press": false}]}, "measure": {"probe": "ui", "select": {"kind": "text"}, "field": "text", "match": "^Resume$", "of": "any", "window": [3, 7], "agg": "max"}, "expect": {"op": ">=", "value": 1}}
    ]}
  ]
}
```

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

Use `frames` for consecutive-frame changes in a specified viewport region. See the probe reference for its fields.

## Hidden seeded rounds (optional)

When the instruction states a behaviour over a range (a crate dropped anywhere on the deck stays where it lands; a
ball launched from any of the three lanes reaches the goal), check it on many instances, not one. A check of one fixed
layout can be passed by a game that handles that layout alone; rounds can't.

```json
{"name": "drop_anywhere", "seconds": 6, "every": 0.1,
 "rounds": {"count": 8, "vary": {"x": [-550, 550], "y": [-250, 250]}},
 "inputs": [{"t": 1, "pin": {"tag": "Crate"}, "hold": 0.2, "at": {"xyz": ["$x", "$y", 200]}}]}
```

- `vary` names 1 to 8 ranges, `[low, high]` or an object of `choices`; an input value names one as `"$name"` (a point's
  coordinate, a teleport's place or yaw, an offset, a damage, a set's value). Each round is its own launch with its
  own values, and the game's global random seeded for it ([docs/task-probes.md](../../docs/task-probes.md), 1.1).
- task-check plays seeds 0 to 7 and needs the reference to pass every one and the start to fail every one. A
  solution's grade (the grader's, and this checker's grade of a task try's run or of `task-check.py --as-solution`)
  passes a rounds check when 80 % of its rounds pass; a reference is held to 95 % (every one of 8 here). The grader
  plays rounds of its own that you never see, and a grade draws new ones every run. So write the reference so it works
  for every value in the range, as a player would see it work; never for the eight rounds you see here.
- Keep each range inside what the instruction states: the deck's extent, not the sky; the lanes the game has. A range
  wider than the instruction's words fails a correct solution, which makes the task unfair.
- The instruction still states the behaviour, never the ranges, the seeds or the line.
- A rounds play belongs to one or more probes alone: no judge plays it, it takes no `after`, `continues` or saves,
  and no play runs after it or continues it. Give a `seen` or an `asset` check a play without rounds.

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

For recovery after abrupt termination, set `"ends": "killed"` on the play that makes progress
and name it in the next play's `continues`. Test that the restored state passes when progress is
saved during play and fails when the game writes only on shutdown.
