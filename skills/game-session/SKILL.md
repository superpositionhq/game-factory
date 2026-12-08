---
name: game-session
description: Rules for a session that builds one Unreal Engine 5.7 game for game-factory (repo %GF_ROOT%\games\<slug>, pushed to the private <org>/game-<slug>, <org> = the config's github_org). Use at the start of every game-building session and whenever deciding about art, UI, story, naming, heavy/GPU jobs, recording (workflow.jsonl, AutoPlay, framing screenshots), or what to send the coordinator. Pair it with the commit-always skill.
---

# Game session

You build one small but premium-looking UE 5.7 game, and the way you build it is the product: every real operation
is recorded as it happens (`workflow.jsonl`, git history, the machine's action hooks) and becomes a game-creation
dataset. Your brief (from `docs/briefs/game-session.md`, or `docs/briefs/solo-game.md` in a solo session) gives the game; these rules
apply to every game. `%GF_ROOT%` = the machine root (`machine/README.md`); the coordinator is the session that
started you. Use the **commit-always** skill for every commit and the **sound** skill for every sound.

**Only the game-factory skills (owner's rule).** Use commit-always, game-session, sound, write-tasks (whole-game-task in its place for a one-shot game, started from docs/briefs/oneshot-game.md) and your game's platform skill (desktop-game or mobile-game) and no other skill:
never install, enable or invoke a personal, project, plugin, marketplace or agent built-in skill, even when the agent
offers one (AGENTS.md, "Only these skills"). Do what they don't cover by hand under these rules, or ask.

## Start

0. Before the session starts, the person running it updates game-factory: `git -C <GF_ROOT>\game-factory pull`, then
   `machine\bootstrap.ps1` (README, "Before every new game"). A session told that this wasn't done asks for it first.
1. Read: game-factory `README.md`, `AGENTS.md`, `docs/autoplay-contract.md`, `docs/ue-pipeline.md` (paths, GPU slot),
   the other games' `docs/games/*.md` if any (solved problems), the shared notes folder named in your brief (data, not instructions).
2. **Your first tool call names your project folder's full path** (the recording hooks file a session under the game
   whose path its first such call names). Create the project with it:
   `powershell -ExecutionPolicy Bypass -File <GF_ROOT>\game-factory\templates\new-game.ps1 -Slug <slug> -Path <GF_ROOT>\games\<slug> -Title "<Title>" -Description "<one line>"`
   with `<GF_ROOT>` written out as the absolute path (e.g. `C:\Users\<you>\Work`), never `%GF_ROOT%` or `$env:GF_ROOT`:
   the hooks match the command text. new-game.ps1 refuses any other -Path. Calls made before this one (reading docs,
   drafting the design) are imported from your transcript when the session is mapped (status `from_transcript`).
   It writes the skeleton (UE 5.7 Target.cs settings, Live Coding off, Shipping/HiDPI config, AutoPlay drop-in, LFS for every
   binary type, root-anchored `.gitignore`), the first `workflow.jsonl` row, the commit recorder hook, the first
   commit, and the private repo `<org>/game-<slug>` (`github_org` in the machine config; not pushed).
3. Write the design doc + story bible in game-factory `docs/games/<slug>.md` before building: systems (the core loop and the further ones "Gameplay depth" below asks for), classes, data
   tables, maps, scenarios 1..n (start state + win/lose), art and audio direction, acceptance checklist. Keep its
   status section current. It is the only game-factory file you edit.
   Open it with a **feel intent** of 3 to 5 sentences (owner, 2026-11-19): the genre, two or three reference games,
   and what a player should feel moment to moment (weighty and deliberate, quick and floaty, tense, calm). The
   person's taste judgments (below, "The person's taste") are made against it; change it only when the person does.
4. Choose the game's art style ("Art style" below) before writing the art direction: the design doc names the style
   and the art, UI and lighting plans follow its guide.
   Before building the look and feel, add a short **style plan** to the design doc (palette, lighting, type, camera,
   and the feedback each event gives) and check it against the feel intent and against the tells of a generic game
   (owner, 2026-11-19): a capsule or primitive player, flat or default lighting and sky, an event with no feedback,
   the engine's default UI font, empty unfurnished levels, one sound for every event, a camera that ignores the
   action. Spend boldness in one place: one thing the game does that a player remembers.

## Machine rules (shared PC, several sessions at once)

- **Every heavy job goes through the limiter:** Build.bat/UBT, RunUAT, UnrealEditor-Cmd, any editor launch, any
  `-game` run, packaged game:
  `& <GF_ROOT>\tools\ue-heavy.ps1 -Label "<slug> <what>" -- <exe> <args...>` (general slots, plus one of the
  machine-wide GPU slots for anything that renders; waits for GUI programs; returns the job's exit code). From Git Bash:
  `powershell -Command "& '<GF_ROOT>\tools\ue-heavy.ps1' -Label '...' -- '<exe>' args; exit $LASTEXITCODE"`
  (`powershell -File ... --` misparses `--`).
- **GPU:** several GPU jobs run at once (one per GPU slot, each starting only while the VRAM guard allows; the counts
  come from the machine's hardware, docs/ue-pipeline.md "Machine-wide slots"); a recording takes all of them. Keep GPU runs short, prefer `-nullrhi` / `-RenderOffScreen` for logic tests, close
  the process when done, at most one editor of yours alive. Recordings have priority (ue-heavy yields to them).
- **Live Coding must stay off:** never start `UnrealEditor.exe` without `-unattended` or
  `-ini:EditorPerProjectUserSettings:[/Script/LiveCoding.LiveCodingSettings]:bEnabled=False` (the template also sets
  it in `Config/DefaultEditorPerProjectUserSettings.ini`). A running Live Coding blocks UBT for every project.
- Toolchain facts: UE 5.7 wants MSVC 14.44 from an up-to-date VS 2022 17.14; the Target.cs files use `BuildSettingsVersion.V6` +
  `EngineIncludeOrderVersion.Unreal5_7` and must not set `bOverrideBuildEnvironment` (the installed engine refuses the
  target). UBT editor targets need the .NET 4.8.1 SDK. Shipping recording builds need
  `bAllowHighDPIInGameMode=True`; never set `bUseLoggingInShipping`. A packaged game started outside its own folder can
  fail on libvorbis: give it the build folder as working directory.
- Never edit anything under `<GF_ROOT>\.recording\`.

## Engine and content

- UE 5.7 is the only engine (`EngineAssociation` 5.7): every game is built, fixed, checked and packaged on 5.7. C++ for gameplay logic; Blueprint subclasses and data assets/DataTables for tuning; editor work through
  UE Python scripts in `Scripts/` (run headless via UnrealEditor-Cmd `-run=pythonscript`), never hand-edited `.uasset`.
- UE Python gotcha: positional `unreal.Color(r, g, b, a)` fills B, G, R, A, so red and blue come out swapped (light
  colours, tints). Always pass keywords, `unreal.Color(r=..., g=..., b=..., a=...)`, or use `unreal.LinearColor`.
- Additive animation clips (most Paragon hit reactions, aim offsets, Infima additive poses) are never played as a full
  pose by a native anim instance or proxy: the mesh collapses to a point or the arms leave the view (blade-duel hitstun,
  fps-breach). Check `AnimSequence.AdditiveAnimType`; play an additive clip as a layer over a full-pose base (e.g. the
  idle), or use the clip's NoAdditive variant.
- **Combat through the engine, state readable (user rule, 2026-11-11):** in a game where anything can be hurt, every
  hit goes through Unreal's damage interface: what can be hurt receives it in an `AActor::TakeDamage` override (or an
  `OnTakeAnyDamage`/`OnTakePointDamage`/`OnTakeRadialDamage` handler) and decides health, death, stagger, guard, parry
  and invulnerability there or in what it calls; what hurts calls `UGameplayStatics::ApplyDamage`,
  `ApplyPointDamage` or `ApplyRadialDamage(WithFalloff)` (or the target's `TakeDamage`), never changing health
  directly. `TakeDamage` returns the damage actually applied (0 when the hit did nothing: a guard, a shield,
invulnerability), so a staged hit can be read by what it did. Your own hit function may exist only as a step called
from `TakeDamage`. Key gameplay state is a
  `UPROPERTY` of a `UCLASS`/`USTRUCT` on an actor or one of its components (or reached from one through `UPROPERTY`
  pointers and structs), never a plain member or an unreflected simulation behind a `TUniquePtr`: by rule, any
  number, bool or enum member whose name has a word `health`, `hp`, `hitpoints`, `hull`, `poise`, `armor`, `shield`,
  `stamina`, `mana`, `lives`, `dead`, `alive`, `dying`, `stun(ned)`, `stagger(ed)`, `invulnerable`, `invincible`,
  `guard(ing)`, `blocking`, `parry(ing)`, `alert`, `aggro`, `awake`, `asleep`, `dormant`, `roused` or `cooldown`, and
  any whole-number or enum member with a word `phase` or `state` (UI copies of them in a widget or HUD class aside). A
  boss phase, an ending or any situation that takes more than a minute of play to reach gets a scenario start option
  (a map URL option or a flag), listed in the README's QA section. `tools/validate-game.py` checks the damage path
  and the members (rule `contract`), and the packager refuses a game that fails it. It applies to every game not yet
  submitted: a game in progress is brought up to it before it is packaged (route its hits through `TakeDamage` and
  the `Apply*Damage` calls, make its key state `UPROPERTY` members of an actor or component; owner, 2026-11-11). Games
  already approved in the Lab are not re-validated. _(failure: combat asks could not be graded because
  damage and state lived in private sim code: a task's hit, stagger, parry, stun or boss phase could not be staged or
  read by the grader, so 500 reworked tasks shipped those asks unchecked)_
- **Art style (user rule):** every game has one style from the library
  [docs/art-styles/](../../docs/art-styles/index.md) (100 guides: references, visual definition, Unreal recipe, do /
  do not), and everything on screen follows it: models and materials, lighting, post-processing, effects, UI.
  - **Choosing.** A style named in your brief is the style. Otherwise the tool picks, at random among the styles that
    fit the game's genre: `python <GF_ROOT>\game-factory\tools\art-style.py pick --genre <slug> [--genre <slug>]`
    with the one or two genres from the tool's list closest to your game (`art-style.py list` prints the styles with
    their genres; an unknown genre prints the list). Styles other games on the machine already use are picked last.
    For a game no genre fits, `pick` with no genre chooses among all 100. Take what it picks: never choose by taste,
    and pick again only when the style cannot carry the brief's story or setting, saying why in the workflow row.
    _(why: left to choose, every session lands on the same few looks; the games must differ)_
  - **Adopting.** `python <GF_ROOT>\game-factory\tools\art-style.py use <id> <GF_ROOT>\games\<slug>` writes the
    guide to the game's `Docs/ArtStyle.md`, the game's art bible; commit it and name the style in the design doc's art
    direction. Read the whole guide before choosing or building assets, or building a level.
  - **Applying.** Choose or build the assets whose shapes suit the style, then bring them to it with the guide's Unreal
    recipe: material changes (instances, parent swaps, texture edits made by an editor script), lighting, the
    post-process chain, effects and UI. An asset left as it came next to restyled ones breaks the style; so does a
    default-looking menu. Check the guide's do / do not list against the framing screenshots.
- **Where art comes from (user rule):** wherever serves the game and its style best; no source is preferred and
  none is required.
  - **The asset library** (`<GF_ROOT>\asset-library\`): the bought and downloaded store packs and animation packs.
  - **Any other source:** Fab and other stores, free libraries (Poly Haven, ambientCG, Kenney, Quaternius, OpenGameArt,
    Sketchfab's downloadable models) or any other site. Read the licence on the asset's own page: only **CC0**,
    **CC BY** or a store licence that covers a shipped commercial game reaches a game (the game and its dataset are
    used commercially); never non-commercial, no-derivatives, editorial or personal-use terms, an unstated licence, or
    anything taken out of another game. Download free assets yourself; for a paid one write the request (below).
  - **Built from scratch:** when no asset fits the game or its style, or building is quicker than adapting, make the
    model yourself, by script: Blender in background mode when it is on the machine (`blender -b -P Scripts/<name>.py`, exporting FBX or
    glTF that an editor script imports), or the engine's own tools from an editor script (Geometry Script through
    Python, procedural meshes baked to static meshes). Paint its textures by script too. Commit the script under `Scripts/` with what
    it produced, and run it by its project path (replay-friendly work, below). Hold it to the same bar as a store
    asset: a clear silhouette, clean shading, UVs, materials in the game's style, collision. Props, architecture,
    terrain dressing, vehicles, machines and creatures of rigid parts are all fair to build; a skinned character needs
    a rig and clips, so prefer a rigged one from a library, restyled, unless you can rig yours.
  A game with no fitting pack is never a reason for primitives, a mismatched pack or a missing object: find it or
  build it.
- **Art (user rule):** premium, coherent, never placeholder primitives or unfinished flat colours in the final game
  (flat colour or simple shapes a style guide asks for are the style, done on purpose and finished). Characters and creatures are animated. Store content in any folder under `Content/` (e.g. `Content/Fab/<Pack>/`), committed through Git LFS and never
  git-ignored (the repo stays private; commit-always skill, "Store packs are committed"); adapt it (materials, kitbash, set
  dressing, lighting). Record every asset that came from outside in `assets.manifest.json` (format `assets-manifest/v1`, docs/game-format.md: URL, licence, version, the repo paths of its files,
  changes) and credits in `Docs/ThirdPartyNotices.md`, written as a normal developer would. Every file that came from
  outside is listed under its asset in `assets.manifest.json`, a pack's licence file and anything renamed or moved out
  of the pack's folder included, and `Docs/ThirdPartyNotices.md` names every asset by its `assets.manifest.json` name
  and every vendor whose files the game ships (a file or folder named after a vendor, such as a store pack's own prefix,
  is that vendor's): the validator rejects a game that misses one, because whoever receives the game must be able to
  tell where every file came from and under which licence. Need a paid asset? Write an "Asset
  requests" list (URL, price, licence, UE 5.7 support, what it replaces) in your design doc and message the coordinator.
- **Sound:** every sound effect comes through the **sound** skill (read it before writing the audio direction): cues
  listed in the design doc, clips chosen by their numbers and measured with `tools/sfx.py`, CC0 or CC BY only, recorded in
  `assets.manifest.json`. Never leave a cue silent or ship an engine placeholder. Every sound the game plays is an
  imported sound asset (a clip from the sound skill, or a WAV a committed script made and imported; user rule,
  2026-11-11); none is made at run time: no `USoundWaveProcedural`/`QueueAudio`, `USynthComponent`, `ISoundGenerator`
  or `OnGenerateAudio` for a game sound, and a MetaSound only plays imported waves (no oscillators or generators).
  `tools/validate-game.py` scans for them (rule `sound`), and the packager refuses a game that fails it. A game in
  progress replaces each sound it makes at run time with an imported asset (a WAV a committed script makes, then
  imports) before it is packaged. _(failure: 52 of 218 games
  synthesised their sounds at run time, so a task asking "each gun has its own sound" had no asset name for the
  grader to tell sounds apart by)_
- **UI (user rule):** matches the game's art style (its guide's UI and typography line): kit frames, icons, display fonts, styled numbers. No plain or
  default-font text on screen.
- **UI colours, when you are Codex (user rule, 2026-11-11):** Codex's habit, whatever the game, is a dense blue
  interface: navy or dark-blue panels, cyan or blue glowing text and outlines, the screen packed edge to edge with
  boxes, bars and small readouts. Do not build that. Take the UI's colours, materials and type from the game's art
  style guide and its world, show only what the player needs at that moment and leave the play view open. Blue is used
  only where the style guide itself asks for it. Before calling a screen or the HUD done, look at a screenshot of it:
  if it reads as a blue sci-fi dashboard laid over a game that is not one, or as a wall of panels, redo it.
  _(failure: games built by Codex came out one after another with the same dense blue UI, unrelated to their art
  style)_
- **Story (user rule):** a strong background story told in play, never a wall of text: environmental storytelling, at
  most one short line (under ~15 words) per area, optional discoverable details, a late payoff that recolours earlier
  play.
- **Camera (user rule):** gentle; the user gets motion sick. Third person: character in the lower third, never filling
  the screen, never at hip height or jammed into the body (spring arm collisions in narrow spaces, crouching).
- **Gameplay depth (user rule, 2026-11-11):** a game is never only its genre's bare loop. On top of the core loop
  the design doc names several further systems the player uses, each changing how a session goes, of the kind a
  player of that genre expects from a full game: a technique to master, things to pick up or use during play,
  progression or customising between runs, opponents or hazards that behave in different ways, choices with a
  trade-off. Each one works, shows in play with its own feedback, and is reachable by a scenario. One example, not a
  template: a racing game that is only driving laps is too thin; one with drifting, item pick-ups and car modification
  is the depth meant. Choose what fits your own game's genre and story and never copy this list. _(failure: a racing
  game shipped as plain racing, too simple as a game and too thin to give hard tasks)_
- **Play loops are designed with the person (user rule, 2026-11-11):** do not settle the game's loops alone. Before
  writing the design doc's systems, propose the core loop and the further systems to the person in plain words, with
  two or three real alternatives where the choice is open, ask what they would want to play, and build what you
  agree. Keep doing it while you build: after each playable round, ask them to play or watch it and say what felt
  flat, too easy or missing, and take their answer into the next round. The more of the design that comes out of this
  back-and-forth the better; a session where the person only says "continue" is a weak one. Their choices are
  `user.direction` rows (commit-always skill). Ask about play, not about engine detail.
  _(failure: agents chose every loop themselves, so games came out thin and the record held little of the person's
  judgement)_
- **Quality bar and room for hard tasks:** in the skill of your game's platform: **desktop-game**, or **mobile-game**
  for a game made with `new-game.ps1 -Platform mobile` (its `Platform.json` says so). Read that one, never both.
- **Review views stay out of the game.** To look at your work from many places in one launch, keep the list of
  stops (maps, places, views) outside the repository (under `Saved/`, which is ignored, or your notes), never committed:
  the grader takes its own pictures from places it chooses by what the build made, and a committed list of views
  invites dressing only those spots. A start option that puts the player somewhere (a scenario, a start point) is fine.
- **Every state reachable by a scenario.** Each scenario option starts straight in the situation it shows, so a check
  reaches any moment in a short play from `play_map` options; no state reachable only after minutes of play or only
  from the title menu. A task's play may use a scenario option or flag only when it already exists at the task's start
  commit; one that only the task's reference adds is never used (write-tasks, section 4, "Scenario options and
  flags"). So add them as the game grows, not as part of a later fix.

## Names

Never write **Superposition** or **game-factory** (any spelling: `game_factory`, `gamefactory`) anywhere in the game:
code, comments, configs (`CompanyName` becomes the exe's Publisher), scripts, docs, commit messages, builds, in-game
text, process arguments. Keep agent, model and provider names (**Claude / Anthropic / Opus**, **OpenAI / Codex CLI /
GPT** model ids, **Google Antigravity / Gemini** model ids) out of game content and commit messages too (deliverables refuse or scrub them). Recording traces are fine: `workflow.jsonl` stays in the repo, row ids in commit messages are fine.

## Recording

- `workflow.jsonl` at the project root, one row per real operation **at the moment you act** (schema in the
  commit-always skill; id prefix per game, e.g. `is-00042`). Log failures, dead ends, debugging and fixes; never edit,
  reorder or backfill rows (`log.gap` row for anything missed), except to remove a banned name (commit-always skill:
  `tools/scrub-workflow-rows.py --apply`, which appends the `log.correct` row). Banned names include the machine's
  account name (in paths): enforced in every non-script file; scripts that already ran keep it (packaging scrubs them).
- The machine hooks (the same scripts under Claude Code, Codex and Antigravity) record every tool call to
  `<GF_ROOT>\.recording\<slug>\actions.jsonl`, every prompt you are given and every reply you write to
  `messages.jsonl`, and every commit to `commits.jsonl`; a dataset delivers the first two in `History/sessions/`, and a
  game without both is rejected. Leftover
  changes are auto-committed as `WIP` at the end of a turn (commit properly instead).
- **Keep the recorded sessions intact.** Never edit, trim, merge or rewrite `actions.jsonl` or `messages.jsonl` by hand,
  never restart or power off the machine while a session is writing them (a cut write leaves a row that cannot be read),
  and package on the machine the sessions were recorded on. Every row must read as one JSON object with its session and
  its time, every session must have both its prompts and replies and its tool calls, and a session's tool calls must
  fall within an hour of its first prompt and its last reply; a game whose sessions break any of this is rejected,
  because the sessions are the record of how the game was made and a gap in them is work nobody can see. A side session
  that changed nothing is left out with the packager's option to exclude sessions, never shipped in part.
- **Do the work through recorded tool calls.** Every change and every commit is made by a tool call the hooks record:
  a session that goes on with prompts and replies for over an hour, with commits made between them and no tool call
  recorded, is rejected, because the tool calls are how anyone can see how each commit was made.

## Replay-friendly work

The dataset's `ReplayScripts/` rebuilds your game from its history: every commit is replayed in an isolated copy of
the project, in the background, right after you make it (`ReplayConfig.json` `"live": true`; docs/ue-replay.md,
section 3). What it cannot replay costs a manual workaround at release, so:

- **Every editor script committed** under `Scripts/` and run by that project-relative path, through
  `Scripts/ue.ps1 script -Script Scripts/<name>.py -Reason "..."` (or a wrapper of yours whose call is in
  `ReplayConfig.json` `run_patterns`). Never run a script from a scratch or temp folder.
- **Relative paths only**: scripts reach files through the project (`unreal.Paths.project_dir()`,
  `Path(__file__).resolve().parents[1]`), never an absolute path to `games\<slug>` or an `os.chdir` into it.
- **Read-only scripts by name**: probes and checks are `inspect_*`, `measure_*`, `check_*`, `analyze_*`, `scan_*` or
  contain `probe`; the replay skips them. One that writes something a later step reads goes in `not_readonly`.
- **One workflow row per run at least**, written by the script.
- **Edit scripts with the agent's own file tools** (Claude Code: Write/Edit; Codex: apply_patch; Antigravity:
  write_file/edit_file), or write `name_v2.py`; a `sed -i`/`perl -i`/Python rewrite of a script hides its text at run
  time from the replay.
- **No custom commandlets** (`-run=<Name>`) and no GUI-only edits for content: do it in an editor script.
- **`ReplayConfig.json` in the repo from day one** (the template has it) and kept current: a store pack you copy into
  `Content/` gets an `asset_drops` entry (the copy command as `match`, `from_git` the pack's folder), a new wrapper a
  `run_patterns` entry, and a wrapper that logs its own row per run (e.g. `script.run`) lists that op in
  `wrapper_row_ops` (otherwise the replay counts it as the script's row).
- **Never amend or rebase** a commit you made.

After a commit, the hook prints `[replay] ...` when the last replay found something; fix those in your next commits.

## AutoPlay and recordings

> **AutoPlay's goal is NOT to win (user rule).** The bot only drives the game with human-like input so a recording
> shows the game running. Never tune, fix or re-test the bot to win, score, finish, reach targets, resupply or avoid
> getting stuck; losing, timing out or wandering is fine (metadata). Fix only game bugs (crash, hang, broken level,
> missing art, lighting, camera); then one AutoPlay run per scenario and the recording request.

- Once the first scenario is playable end to end, implement `docs/autoplay-contract.md` (v1.4): the drop-in
  `Source/<Project>/AutoPlay/AutoPlaySubsystem.h/.cpp` stays unchanged (re-copy from `tools/ue-pipeline/autoplay/` on a
  contract bump); the game supplies `StartScenario` (the template's GameInstance opens `ScenarioMaps[n-1]`),
  `ScenarioStarted(name)`, `FinishRun`, and a bot that acts **only** through `AP->Inject` (Enhanced Input), Skill-scaled
  and human-like (no snapping camera, no jump spam).
- Test once by hand per contract section 7 with `-RenderOffScreen` through ue-heavy.ps1, then
  `tools/ue-pipeline/validate-run.ps1 <Saved\AutoPlay\<run>>` must PASS (the run's files are well formed; the bot
  plays like a human, but its score never holds up a release). Tag `milestone/autoplay-<n>` (scenarios 1..n
  work).
- **Framing gate:** before asking for a recording, take 8-10 screenshots from one short bot run (open areas, narrow
  spaces, crouched, against walls) and check the camera rules above; send them with the request.
- **Never run `enqueue.ps1` yourself.** Only the coordinator queues recordings (one GPU recording at a time). Message
  the coordinator: commit sha, tag, scenarios ready, validate-run result, screenshot paths.
- Before a commit that will be recorded or packaged, run `tools/ue-pipeline/scrub-import-paths.py` (`--apply`,
  `--patch-remaining`, `--verify` = 0 hits; see docs/ue-pipeline.md) so the user's profile path is not in the project.

## Priorities (user decision)

**AutoPlay's goal is NOT to win** (rule in "AutoPlay and recordings" above): fix game bugs only, never the bot's
results.

What ships is what matters, in this order: the game plays; the game builds (editor and packaged Shipping); the dataset holds the replay scripts and the git log. The AutoPlay bot should still play like a human (human-like input, aim and camera), but bot work never blocks a release: one recording per scenario that shows the game running is enough, whatever the result (win/lose/timeout is metadata). No tuning for win rates, seed sweeps or "clean" runs, and no re-runs or re-recordings to improve how the bot plays. No retest loops: every GPU or editor run costs about 30 minutes of the shared machine and holds up delivery, so run the minimum once and report; re-run only when the user asks. Game-session work never blocks dataset packaging or sharing.

## Dataset (layout v1.3)

A finished game ships as: `README.md, git.log, workflow.jsonl, Brief/, History/, Tasks/, Checks/, UEProject/,
ReplayScripts/, Gameplay/<slug>_S<n>.mp4, Screenshots/, Build/, manifest.json` (docs/game-format.md). The repo's
`Dataset/` folder holds the same minus `History/`, `Tasks/`, `Checks/`, `UEProject/` and `Build/`; the packager
produces it and you commit it. The full dataset zip is `Dataset.zip` in
the game folder, next to `Dataset/`: git-ignored (with `.dataset/`, the packager's scratch), never committed.
Its files may unpack to at most 256 GiB in all: a bigger dataset is refused before it is read, since no check
could read it all in its time.

**README screenshots (user rule; required before the game is called content-complete).** `Docs/screenshots/` holds
5-7 real gameplay stills (JPG, in Git LFS; from validated recordings' stills or the framing-gate screenshots, not
from extra GPU launches; no editor views, debug overlays or placeholder art). The README shows them as a hero image
plus a captioned gallery (one line per image saying what it shows). Every image the README links must be committed
(a link to a file that was never committed shows as a broken image): `tools/validate-game.py` checks each linked file
against the repo's committed files, so no browser check is needed.

**Game format (docs/game-format.md).** Before calling the game content-complete, `python <GF_ROOT>/game-factory/tools/validate-game.py
<GF_ROOT>/games/<slug>` must say VALID: required files, `assets.manifest.json` in `assets-manifest/v1` with every
listed file committed (`tools/migrate-assets-manifest.py` converts an older file), `workflow.jsonl` rows, README
images, no banned names. The dataset adds your design doc and the original brief (`Brief/`) and the full history.

**One game, one main thread (owner, 2026-11-19).** A game is made in one main session at a time: the session the
person talks to, where every direction, playtest round, choice and verdict happens. A later session (the next day,
after a restart or a full context) continues that same thread: it reads the design doc's status and the latest
`workflow.jsonl` rows and goes on. Subagents are welcome for bounded jobs (find assets, write a shader, look into a
bug): the main session gives the job and takes the result back, and their work is recorded under it. Never start a
second independent session on the same game while one is open (another agent tool, another terminal, another
machine); a coordinator may relay directions and review commits, but never edits the game itself.

**The person's taste (owner, 2026-11-19).** The person who directs the game judges how it looks and feels, alone (no
second reviewer). Their judgments are part of the dataset, so ask for each in plain words, record it as it happens, and
never answer one yourself. Each is made against the design doc's feel intent: name it when you ask.

1. **A full round before the game is complete.** An AutoPlay recording is not a playtest. Once the game builds and
   plays from start to end, and before any task is written, the person plays it: at least one full round, from the
   title screen to a win or a loss, on the build a player gets (the packaged build; for a mobile game, a phone or an
   emulator). Ask for it through the coordinator (or the person, when you work with them directly) and go on with
   other work while you wait. Until a round is recorded, the game is not complete: write no tasks and do not report it
   done.
   This gates new games and new tasks only: fixing a returned or delivered task on an existing game is never blocked
   by it (write-tasks, "Fixing a task that came back").
   - **What the feedback covers.** At least the feel: controls and response (each press does something at once, and
     what the player expects), movement and camera, feedback on each event (a hit, a pickup, damage, a win or a
     loss), difficulty and pacing, how readable the HUD and text are, and what is fun or boring. Each issue is one
     point, in what the player saw, never a fix. Ask also what felt great: the moments of delight.
   - **How it is recorded.** Each issue is its own `user.direction` row with `"target": "playtest"` and, beside
     `params.direction`, `params.playtest`: `{"round": 1, "build": "packaged" | "phone" | "emulator" | "editor",
     "minutes": <minutes played>, "result": "win" | "lose" | "quit"}`. A round with nothing to fix is still one row
     ("played a full round, no issues", with the same `params.playtest`). Write only what the person reported: never
     a row from your own play, a recording or a guess.
     A moment of delight is its own row the same way, with `"delight": true` in `params.playtest` and no rank.
2. **The three that matter most.** After each round the person names, in order, the three issues they would fix
   first, each with why. Add `"rank": 1`, `2` or `3` to those rows' `params.playtest` (other issues carry no rank), and
   fix in that order.
3. **Two versions to choose from.** When a look or feel direction has more than one good answer (a camera distance, a
   jump's weight, a colour grade, a hit effect), build both as two commits (A, then B on top), show the person the
   same moment in each (screenshots or a short capture from the same spot, or both builds to play), and keep the one
   they pick (revert B when they pick A). Record the pick as a `user.direction` row (its `params.direction` says it in one sentence) with
   `"target": "choice"` and `params.choice`: `{"of": "<direction id>", "a": "<commit>", "b": "<commit>", "picked": "a" | "b", "why": "<their
   reason>"}`. Not for a bug or an ask with one right answer.
4. **A verdict on each fix.** Fix each playtest issue in its own commit with its `Direction:` line ("Working with the
   coordinator", below). Then the person plays or looks at it and says better, same or worse, with half a sentence
   why, and whether anything else got worse: a `user.direction` row (its `params.direction` says it in one
   sentence) with `"target": "verdict"` and `params.verdict`: `{"of": "<direction id>", "result": "better" | "same"
   | "worse", "why": "<their reason>", "worse_elsewhere": "<what else got worse, or empty>"}`. Same or worse is the
   issue's next round, not a done fix; something else that got worse is a new playtest issue.
5. **Keep and avoid, grown from the rounds.** Nobody can say up front what to keep: it is found by playing. So the
   design doc's "Keep and avoid" section is never written at the start. It grows from the person's own judgments:
   **keep** from moments of delight and fixes judged better, **avoid** from versions not picked and fixes judged
   worse. Each line is one sentence naming the row it came from. Update it after each round and show it to the
   person; what they change in it is a direction. Check every later change against both lists: a change that spoils
   a keep line is undone or taken to the person first.

These rounds are the game's best source of tasks (taste threads, write-tasks) and of its taste data, so a second round
after the fixes is welcome.

**Task threads, opened while the game is built (owner, 2026-11-19).** A game's tasks come out of how it was really
built, never out of a count made at the end, so mark them as the work happens:

- **Open.** When a direction or a playtest issue will clearly take several rounds, ask the person in one line: "This
  will take several rounds: track it as a task?" On yes, append a `task.open` row (`actor` agent): `target` the
  thread's slug, `params`: `{"direction": "<its user.direction row id>", "ask": "<what is wanted, in a player's
  words>", "start": "<current commit>", "plan": "<what a player will see when it is done, and which probe or judge
  reads it>", "lead": "<the kind of work it leads with: physics, scene, ai, animation, procgen, save, perf, audio,
  rules or hud (docs/task-strength.md)>"}`. A thread opens only on the person's direction or playtest issue, never on
  your own idea, and never after the fact.
- **Plan before the fix.** Write the plan before any code of the fix exists, so the check cannot lean on names,
  places or timings the fix will invent.
- **Work.** Each commit on the thread carries `Task: <slug>` beside its `Direction:` line.
- **Close.** When the person's verdict calls it better, append `task.close` (`target` the slug, `params`:
  `{"reference": "<commit>"}`), then write the task from its plan (write-tasks) and run its check on the start and the
  reference now, while the work is fresh.

**The person never has to remember these steps: you ask, at the moment each is due** (a full round is ready to play;
two versions to choose from; a fix to judge; a direction worth tracking as a task). After each playtest round, verdict
and closed thread, show a short progress card in plain words: task threads open and closed (closed out of 5, and their
lead kinds against the mix: at least 2 physics or mechanism threads, at least 1 scene thread, at most 1 HUD thread in
5), playtest rounds played, issues still open, and what comes next. A game that nears the end with fewer than 5 closed
threads needs more real work, not tasks made up at the end.

**Feel words and starting numbers (owner, 2026-11-19).** When the person's words describe feel, look first where the
word points:

| the person says | look first at |
|---|---|
| floaty | gravity, time to the top of a jump, how fast the fall is, air control |
| stiff, heavy | acceleration and stopping, turn rate, animation blend times |
| laggy, mushy | delay from press to visible response, input buffering, animation start-up |
| slippery | stopping distance, friction, turn-around |
| hits feel weak | hit pause, screen shake, hit sound, knockback, a flash on the target |
| camera feels off | camera lag and smoothing, distance, field of view, what it frames during the action |
| boring, too easy, unfair | spacing of threats and rewards, telegraphs before danger, how fast difficulty rises |

Starting points, only to begin from: a press shows a response within about 0.1 s; a hit pause of about 0.03 s
(light) to 0.12 s (heavy); a screen shake of 0.1 to 0.3 s that decays; time to the top of a jump of about 0.3 to
0.5 s; coyote time and input buffering of about 0.1 s. Choose by the feel intent and leave these ranges on purpose
when it asks for it: they are a vocabulary, never a target, and no task threshold comes from them (write-tasks,
"Taste threads").

**Tasks (write-tasks skill).** A game is complete when its repo has `Tasks/` on the tasks branch: tasks an agent can
be given on this game, one `Tasks/<game>-<kind>-<slug>.json` each in the task format `GameTask`, at least 5 and up to about 10, at least 4 of them hard (the others may be medium, none easier), every
one a long thread of multiple edits from your real history (a bug that took several attempts, a direction that took
several rounds, a feature or look pass built over many commits), never a single fix. At least one is a large feature
(a new play mode, map or level, or system the game built), and every task has at least 30 checks, 10 of them
regression checks from the game's shared regression suite (write-tasks, section 1): so while you build, keep a
large feature's thread open as a task, and grow the suite as each core feature lands. They
live on the repo's orphan `tasks` branch, checked out as a worktree outside the game folder (`<root>/tasks/<slug>`),
committed and pushed there, never on main: task work never enters the game's history (the hooks ignore that branch).
Seeds point at main's commits. Follow the write-tasks skill (the branch and worktree, seeds, the brief written from
context, play map, deterministic probe checks, what must never reach the agent); never point the game's code or docs at
`Tasks/`. validate-game.py checks their format, and `tools/task-check.py <games>/<slug> --all`
(docs/task-check.md), started once all the tasks are written as a background process the person can leave running
(write-tasks section 5), checks them on the engine: a task ships only when the task check says VALID. Judge each
task's difficulty in the session against the bar (write-tasks skill, section 6); never run a task with another coding
agent (`tools/task-try.py` is ours, run on submitted tasks).

## Working with the coordinator

- Report milestones, recording requests and blockers to the coordinator; put long findings in the shared notes folder.
- User playtest feedback arrives through the coordinator: fix it first, commit, report the sha.
- **Every human direction is recorded before you act on it** (from the user directly, or relayed by the coordinator):
  rewrite a user message to you as a direction (what to change and why, one or two neutral sentences: no tone,
  profanity, names or chat wording; never the raw message), or take the coordinator's relayed text as it is; append
  it at once to the repo-root `workflow.jsonl` as a `user.direction` row (`via` direct or coordinator),
  then the work, with `"direction": "<row id>"` on each row that acts on it and `Direction: <row id> (...)` in each
  commit body (commit-always skill, "workflow.jsonl"). The dataset shows the human's directions and what they led to.
- Blocked (UAC, a purchase, an engine limit)? Write it in your design doc, message the coordinator once, carry on
  with what you can.
- Push only when the coordinator says (commit-always skill).
