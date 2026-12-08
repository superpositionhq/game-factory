---
name: whole-game-task
description: A one-shot game, and the one task it ships with. Use in every session started from docs/briefs/oneshot-game.md: one person directs one game from an empty project, and when it is finished the session writes a single hard task, "build this whole game from the empty project", given a written spec and screenshots of the finished game. Covers what to keep while the game is built (the spec, the names list, the pictures), how the task's verifier is made for the whole game, the rows the person answers to set pass marks, and the runs with and without pictures. Replaces write-tasks for a one-shot game; never used together with it.
---

# A one-shot game and its whole-game task

A **one-shot game** is made like any solo game (game-session, commit-always, sound, and the platform skill): one
person directs it from an empty project and pushes on what is wrong until it is good. What differs is what it ships
with. It carries **one task, not five to ten**: the whole game, from the empty project to the finished game, for a
solver that is given a written spec and a few screenshots and nothing else. This skill is that task and what the
build has to keep so the task can be written.

A one-shot game follows this skill **in place of write-tasks**. It opens no task threads (`task.open` rows), keeps no
shared regression suite and has no `Regression/`. Everything else in game-session holds, above all "The person's
taste": the full round the person plays, their three issues in order, two versions to choose from, a verdict on each
fix. Those judgments are the task's raw material.

Marked _(why)_: the reason, from the first whole-scene tasks written this way.

## 1. What the task is

| | |
|---|---|
| Start | the game's **first commit**: the project as `new-game.ps1` made it, before any game work. It builds and boots and has nothing in it. |
| Reference | the finished game: main's head when the person has called it done. Never changed for the task. |
| The solver is given | the **spec** (the task's `instruction`) and the **pictures** (`inputs`), and where Unreal is. No history, no code, no video. |
| Scored by | checks the grader computes itself by building, booting and playing the result (docs/task-check.md), written for the whole game. |

One file on the tasks branch, `Tasks/<game>-feat-whole-game.json`, tags `["whole-game"]`, `"difficulty": "hard"`,
`seed.kind` `"feature"`, `seed.commit` the first commit, `seed.reference` the finished game. Both are on main, so no
`starts/` branch is needed. `tools/validate-game.py` knows the tag: such a task is not a thread, has no `still_works`
checks, and is the only task on its branch.

**The task is hard because a whole game has to be built and made to work, not because the solver has to guess what
is wanted.** The spec is a full account. Do not leave things out or make it vaguer to make the task harder: then a
check either accepts almost anything or marks down a fair build. _(why: a task that spelled out everything it wanted
was still failed outright by the buyer's model when the start was empty; a task with a working version to correct
was solved in ten minutes however it was worded)_

## 2. While the game is built: three things kept from the first day

The task is written at the end, but it can only be written well if these exist from the start. The brief has the
session read this section before its first commit.

### The spec ledger: `Docs/spec.md`

Everything a finished game must show, **in a player's words**, kept current as the game changes. It starts as the
pitch, the scenarios and the story. Then every direction, every playtest issue, every choice between two versions
and every verdict adds to it or changes it:

- a direction or playtest issue becomes one or two lines saying what is wanted (and, where the person said what was
  wrong, what to rule out), under the part of the game it is about;
- a pick between two versions becomes the line for the one picked;
- a verdict of "better" confirms the line; "same" or "worse" means the line is not settled yet;
- where a later direction overrides an earlier line, the later one stands and the earlier is taken out.

Each line names the `user.direction` row it came from. Lines the session added itself (what it built without being
asked, such as the layout of a level) are marked `(built)` so the person can see them. Show the person the ledger's
changed lines after each playtest round, as game-session does for "Keep and avoid"; what they change is a direction.
Numbers a player can feel (a jump's height, a timer, a range) are written as the number once the person has settled
them.

Never in the ledger: how anything is built. No class, function, Blueprint, asset or file name, no engine feature to
use.

### The names list: `Docs/names.md`

A check has to find things in a game someone else built: which actor is the ball, which level to open, which key
jumps. So the finished game and every solver's game use **one short list of names**, and the spec gives it. Decide
the names when each thing is first made, and never rename them afterwards:

| Kind | What goes on the list |
|---|---|
| the level a round is played in | its map path (`/Game/Maps/<Name>`) and any option a play needs to start a round |
| things in the world the checks must find | one **actor tag** each (`Ball`, `Goal_Home`, `Goal_Away`, `Keeper`): on the actor itself. Tags, never class or Blueprint names. |
| the player | nothing: the grader takes the player's pawn and camera as they are |
| controls | the keys, as a player is told them (W A S D to move, Space to shoot) |
| what is on screen | the words a control or a readout shows, exactly (`Play`, `Resume`, `Score`), and for a readout where on the screen it is |
| what the game saves | the save's file name under `Saved/`, when a check reads it |

Keep it as short as the checks need: a tag for a thing no check will find is a rule the solver has to follow for
nothing. The list says what to call a thing, never how to make it. _(why: without it the checks written for one
scene could not find anything in another; a name the solver is told to use is fair to every build)_

One rule for what a tag covers, so every game reads it the same way: the tag is on the thing's root actor, and the
thing is that actor with everything attached to it, less any other tagged thing attached to it.

### The pictures: `Docs/screenshots/`

game-session already asks for 5 to 7 real gameplay stills before the game is called content-complete. For a
one-shot game they are also the task's pictures, so take them to this rule: **one still for each state of the game a
player sees** (the title screen, a round under way, each kind of moment the spec describes, the pause menu, a win,
a loss), each at the frame that shows the most of what the spec says about that state, at the game's own resolution.
A second still of a state only for something the first cannot show; never more than three of one state. They are
frames of the finished game only: no mock-up, concept art, mood board or picture from another game.

## 3. Before the task is written

All of these, or the task is not started:

1. The game is content-complete by game-session's rules and `tools/validate-game.py` passes everything but tasks.
2. **The person has played a full round** on the packaged build and it is recorded (game-session, "The person's
   taste", point 1), and no playtest issue ranked 1 to 3 is still open.
3. The person has said, in words, that the game is done. Record it as a `user.direction` row.
4. `Docs/spec.md`, `Docs/names.md` and `Docs/screenshots/` are current: read the ledger against the game once more
   and fix what drifted.

## 4. The spec the solver gets

The task's `instruction`, assembled from the ledger, not written fresh:

1. two or three sentences on what the game is (the pitch);
2. the ledger, part by part, in the order a player meets the game: every line, in the person's words where they
   gave them. It is long. Do not shorten it;
3. the rules of play as a player would be told them: how a round starts, what the controls do, how it is won and
   lost, what the readouts show;
4. the names list, as its own closing section, with one sentence: "QA finds these by the names below; a game that
   calls them something else cannot be checked."

What it never has: how to build anything; a class, Blueprint, function, asset or file name beyond the names list;
anything about the checks, their marks or their weights; the words "reference" or "original".

What the solver cannot be asked for: anything it has no way to make. It gets the empty project and the engine's own
content. If the game uses store packs, list them in the task's `asset_packs` so the solver's start carries them, and
say in the spec which pack each named thing comes from; a look that depends on art the solver does not have is not
scored.

**The pictures** are listed in the task's `inputs` and committed on the tasks branch under
`Tasks/inputs/<task name>/`. They reach the solver as `Reference/<file>` beside the game. Pictures say how a thing
looks and where it is; what happens over time can only be in the spec.

**The blind reader's list.** Before any check is written, give a fresh subagent only the spec and the pictures and
ask it to list everything a finished game must show and do. Three times. Keep the lists
(`<tasks worktree>/Notes/readers.md`). A thing a check reads that none of the three lists names is a thing the
solver could not have known: say it in the spec, show it in a picture, or drop the check. A place where the three
lists disagree about what the spec means is a question for the person about their own words.

## 5. The verifier: made for the whole game

Checks are the pack's own (docs/task-check.md, docs/task-probes.md): `build`, `boot`, `log_absent`, `package`,
probes read while a play drives the game, and `judge` checks on screenshots. What is different here is where the
list comes from and how a check finds its thing.

1. **List every thing a result must show and do** (`Notes/checks-wanted.md`): the spec sentence by sentence, each
   picture, and the blind readers' lists. One line per thing, with where it is said or shown. One thing, one check.
2. **For each thing, look for a check that already exists.** If the game has other tasks or a regression suite (a
   game that was not one-shot from the start), read them first and start from the check that reads this thing. Then
   **expect to rework it**: a check written for a task that began from a working game usually finds its subject as
   "what changed since the start", by a name only that game has, or against a reading of the start. Here the start
   is empty: every subject is found by the names list or by what it does, and nothing is read relative to the start.
3. **Write the rest new.** Most of a one-shot game's checks are new.
4. **Every line ends as a check, part of another check, or unscored with a reason** in `Notes/known-gaps.md`.
   "Nothing covered it before" is not a reason. Unscored is for a thing no probe or judge can read fairly, and the
   hand-over says how much of the spec that is.

**How a check finds its thing.** Only by: a tag or map on the names list; the player's pawn and camera; on-screen
words the spec gives; a place the spec gives; or what a thing does (`has`, `near`, `ui` with a rect, `drawn`, `lit`).
Never by a class, Blueprint, widget, member or asset name: another fair build names those otherwise. Plays press the
keys the spec gives and click controls by the words they show.

**What carries the weight.** Most of the weight is on what a player can do and what then happens, read by probes
during plays: a round starts, the controls move the player, the thing the game is about works (the ball rolls,
bounces and can be kicked into a goal), the score and the timer change when they should, a round can be won and
lost, the pause menu pauses, the game returns to the title. Physics and mechanisms are checked over the whole play
(docs/task-probes.md, tracks and contact), since those are what a build gets wrong while looking right. Looks are
checked by `judge` items with fixed framings (write-tasks section 1 describes the framings; they apply here), one
required `looks_as_asked` item for each look the spec asks for. At most a quarter of the weight reads text on the
HUD.

**The no-op and the oracle.** The empty project must score nothing: with nothing built, every probe that could pay
must fail, so check each one for a reading that an empty level happens to meet (a "no errors in the log" or "the
player does not fall through the floor" is true of nothing at all: give it weight 0 or require a thing to exist
first). The finished game must pass every required check. `python tools/task-check.py <game> --task <name>` says
VALID when both are so.

**Other fair builds.** The largest risk in a whole-game task is a check that only the reference can pass. For each
positive check, write in `Notes/second-builds.md` one other way a competent build could meet the spec (a different
level layout, a physics ball instead of a kinematic one, a widget laid out otherwise) and say why the check would
still pass it. Where it would not, the check is reading how the reference was built: loosen it to what the spec
says. Where a second build is cheap to make from the reference (move the goals, rename every class, swap the HUD's
layout while keeping its words and places), make it on a scratch branch and grade it with `--as-solution`.

## 6. Pass marks: the person sets them on rows

A game is full of things with an amount: how high the jump is, how fast the ball slows, how far the camera sits,
how dark the level is. A number the spec states is its own mark. Every other amount gets its mark from the person,
on a **row**:

- A row is one thing, shown as versions of the **finished game with only that thing changed**, in coarse steps from
  a plainly wrong end to the game as it is, and past it when too much is also wrong (too little and too much are
  the two ends of one range, never two checks). Make the versions on scratch branches off the reference by changing
  the one number or setting; never commit them to main.
- Each step is shown by what shows the thing: a screenshot from a fixed framing for a look, a few seconds of capture
  from the same spot and the same inputs for a thing that moves. Show the thing, not the whole game.
- **Before the person sees a row**, three fresh subagents are each shown pairs of neighbouring steps, unlabelled,
  and asked which has more of the thing. A row whose neighbours cannot be told apart is too fine: space it wider.
- The question is one plain statement about the thing as it should be: "Which is the first one where the ball slows
  down as it should?" Never "which looks like the original". The person answers with a step, "all of them" or "none
  of them". "All of them" means the row did not go far enough: extend it toward the wrong end until a step fails.
  Never take an end of the row as the answer.
- The mark goes **midway between the last step they turned down and the first they accepted**, in the reading the
  check uses. Until a row is answered the check has a working mark midway between the empty project's reading and
  the finished game's, and the task is not handed over.
- One page per part of the game (moving and the camera; the thing the game is about; the level and its light; the
  HUD and menus), rows in the order a player meets them, so the person answers a part in one sitting.
- Record each answer as a `user.direction` row with `"target": "mark"` and `params.mark`: `{"check": "<name>",
  "steps": [...], "first_accepted": <n>, "why": "<their words>"}`. Never answer a row for the person, and never
  tell them what a check or a subagent made of a step before or just after they answer.

Checks that need no row: a fact with no amount (the score goes up by one when the ball crosses the line; the pause
menu opens on Escape), tested instead by a broken copy that must fail it; and a number the spec states.

**How much each check matters** is asked once, at the end, in words ("how much does it matter that the keeper
dives?": a deal-breaker, important, nice to have), never as numbers. Deal-breakers are required; the others share
the weight.

## 7. Trying it: with the pictures, then without

A whole-game task is tried by a solver before it is handed over. `tools/task-try.py` is the owner's tool: a session
runs it only when the person directing the game says they are the owner and says to run it. A try takes hours
(`limits`: the skill's long values, write-tasks section 6) and the PC stays usable but slow.

1. **With the pictures**: `python tools/task-try.py <game> --task <name> --agent claude`. Read the result check by
   check. A lost check whose thing the solver's game plainly has is a check that is too tight or finds its thing the
   wrong way: fix the check (never the mark the person set), run the task check again, and note it.
2. **When it is hard with the pictures**, the same task again without them:
   `python tools/task-try.py <game> --task <name> --agent claude --without-pictures`. Nothing in the task changes
   and the solver is not told pictures exist. In `Notes/checks-wanted.md` every check says whether its thing is in
   the spec, in a picture, or both; give each run two figures, its score on all the checks and its score on the
   checks whose thing the spec says. A run without pictures that loses only checks whose thing was in a picture
   alone lost them to the missing pictures, not to the work. Do not edit the spec between the two sets of runs.

## 8. Hand-over

- `tools/validate-game.py <game>` VALID and `tools/task-check.py <game> --task <name>` VALID.
- Every amount has the person's answered row or a number in the spec; every fact check has failed on a broken copy.
- `Notes/` on the tasks branch: `checks-wanted.md`, `readers.md`, `second-builds.md`, `known-gaps.md`, the rows and
  answers, and the tries with their two figures.
- A short message to the person, in plain words: what the solver is given, how many things are scored and how many
  are not and why, what the tries scored with and without pictures, and anything a try showed the checks get wrong
  that is not yet fixed.

## 9. What must never reach the solver

As write-tasks section 7: the solver sees the spec, the pictures and the empty project. Never the game's history,
`Tasks/`, `Notes/`, `Docs/` of the finished game, the checks, the marks, or the versions made for rows.
