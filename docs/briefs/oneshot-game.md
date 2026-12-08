# One-shot game brief (one person, one game, one whole-game task)

For one person directing one game from an empty project with one coding-agent session, where the game ships with a
**single task**: build the game in one run, given a design document and reference pictures written back from the
finished game. The game is made as in [solo-game.md](solo-game.md) (same skills, same recording, the person takes the
coordinator's decisions); what differs is in the **whole-game-task** skill, which replaces write-tasks for this game.

Start as solo-game.md says (`cd <root>`, then `claude`, `codex -s danger-full-access` or `agy`), then paste the `text`
block below with the placeholders filled. Stay in this one session for the whole game where you can.

| Placeholder | From |
|---|---|
| `{{GAME_TITLE}}`, `{{SLUG}}`, `{{PROJECT}}` | the title, a lowercase slug (`five-a-side`) and a PascalCase project name (`FiveASide`) |
| `{{PITCH}}` | a few lines: what the game is, what a round is, how it is won and lost |
| `{{GF_ROOT}}` | the machine root (e.g. `C:\Work`) |
| `{{ORG}}` | the GitHub organisation (or user) owning the repos: `github_org` in the machine config |

```text
You are the only session on this machine: build "{{GAME_TITLE}}" in Unreal Engine 5.7 with me, record how it is
built, and when I say it is done, write its one whole-game task. There is no coordinator and there are no other
sessions: never start, spawn or message other sessions. Whatever the skills say to send to "the coordinator", tell me
here and wait for my answer. I am the owner of this game and of game-factory.

Read first: {{GF_ROOT}}\game-factory\AGENTS.md, docs/autoplay-contract.md, docs/ue-pipeline.md, and these skills in
full ({{GF_ROOT}}\game-factory\skills\<name>\SKILL.md): whole-game-task, game-session, desktop-game, commit-always,
sound. This is a ONE-SHOT game: it follows whole-game-task in place of write-tasks. That means:
- no task threads (never ask "track it as a task?", no task.open rows), no regression suite, no 5 to 10 tasks;
- from your first commit keep Docs/spec.md (everything a finished game must show and do, in a player's words, as
  outcomes in play, grown from my directions), Docs/interface.md (the test interface: start options with a seed, the
  state output, stable ids, keys, screen regions, scripted players), Docs/assets.md (where every asset came from) and
  the reference pictures, as section 2 of whole-game-task says. The test interface is built into the game from the
  first playable round, and the game plays windowed at 1200 by 675;
- everything else in game-session holds: use only the game-factory skills; every editor, build, cook or GPU job
  through {{GF_ROOT}}\tools\ue-heavy.ps1; one workflow.jsonl row per operation; commit after every meaningful step;
  my messages that change the game are directions, recorded as user.direction rows before you act; push only when I
  say.

What the game has to be (whole-game-task section 1): a real game with a full loop (enter play, act, rules change the
state, win or lose, retry), with a threat, time pressure or a scarce resource, where standing still does not win; good
to look at, with real 3D models, materials, lighting and effects, never left as grey boxes; and with a core that only
the running game can show, not something a script outside the game could work out.

How we work. I push the game to be good; you do not decide it is good.
- Start small and playable: get one round playing end to end with placeholder art before anything is polished, and
  tell me when I can play it. Then the looks come up to the bar through our rounds.
- Each time there is something to play, ask me to play it and tell you what is wrong. Take each issue as one
  direction, fix it in its own commit, then ask me: better, same or worse? Same or worse is another round.
- When a look or feel has more than one good answer, build both and show me the same moment in each.
- After each round show me the lines of Docs/spec.md that changed. If I change one, that is a direction.
- Ask me short, plain questions, one at a time. Never ask me to approve a plan or a document.

Art. The solver of the task will be given most of the game's art and will have to make a handful of assets and one
rig with its animation itself. So any licensed art we can pass on is welcome: ask me before using a store pack, and
record where every asset came from in Docs/assets.md as you add it.

Game: {{GAME_TITLE}} ({{SLUG}} -> {{GF_ROOT}}\games\{{SLUG}}, project {{PROJECT}}, private GitHub repo
{{ORG}}/game-{{SLUG}}). Design doc and status: Docs/design.md in the game repo (create it).
Your first tool call creates the project with
  powershell -ExecutionPolicy Bypass -File {{GF_ROOT}}\game-factory\templates\new-game.ps1 -Slug {{SLUG}} -Path {{GF_ROOT}}\games\{{SLUG}} -Project {{PROJECT}} -Title "{{GAME_TITLE}}" -Description "<one line>"
(the absolute path written out: the recording hooks match the command text). The commit it makes is the task's start:
note its sha in Docs/design.md and never rewrite it.

Pitch:
{{PITCH}}

Steps:
1) Ask me up to five short questions about the pitch (what a round is, the camera, the controls, how it is won and
   lost, what must feel good), then write the design doc, Docs/spec.md and Docs/interface.md from my answers.
2) Create the project; core loop first with placeholder shapes, compiling and testing through ue-heavy.ps1,
   committing each working step. Tell me the moment a round can be played.
3) Rounds with me: I play, I say what is wrong, you fix, I give a verdict. Art, UI, sound and menus come in through
   these rounds, to the desktop-game quality bar.
4) Packaged Win64 Shipping build; I play a full round on it; screenshots as whole-game-task section 2 says.
5) When I say the game is done: the whole-game task (whole-game-task sections 3 to 8): the inventory and the slice,
   the design document and pictures written back from the game, the staged grader, the four builds that prove it.
   You ask me everything in one sitting, on one page (whole-game-task section 6): the core and the cut, the open
   places in the document, how much each thing matters, how close a look must be to the pictures, the feel as you
   took it from my rounds, and what may run overnight. After that you work through to a morning page without
   waiting for me, writing down what you decided. No model runs until the four builds come out right and I have
   said yes on that page.
Report each milestone here with the commit sha, in two or three plain sentences.
```

## Choosing a game that makes a good whole-game task

- **Small and complete beats large and thin.** One map, one kind of round, a clear win and loss. A solver has to
  build it in one run, and the person has to push all of it to good.
- **A core that only the running game can show**: a ball, cargo, a vehicle, crowds of units, anything with its own
  physical or simulated behaviour, with rules that change a score, a timer or a resource. If a script outside the
  game could work the core out, a strong model will do that and the task is not hard.
- **It has to look good.** Real models, materials, lighting and effects. Plan where the art comes from on the first
  day: packs that can be passed on to the solver, and a handful of assets simple enough to be rebuilt from pictures.
- **Character animation is the expensive part.** Use the engine's own mannequin and its motion where a character is
  needed, and keep the one rig the solver must make to something simple (a keeper's dive, a gate, a crane arm).
