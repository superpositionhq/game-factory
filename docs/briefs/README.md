# Session briefs

The prompts that start each session of game-factory (Claude Code, Codex or Antigravity), as reusable templates. The rules every
session follows are in the skills (`skills/`: commit-always, game-session, desktop-game or mobile-game, sound, write-tasks); the briefs carry the task.
The coordinator and its helper and game sessions use the Claude desktop app's side sessions; a solo game runs in a
terminal with any of the agents.

| File | For |
|---|---|
| [game-session.md](game-session.md) | template for a game-building session (placeholders) |
| [oneshot-game.md](oneshot-game.md) | one game directed by one person from an empty project, shipping with a single whole-game task (the whole-game-task skill, in place of write-tasks): paste and fill |
| [solo-game.md](solo-game.md) | one game with one plain `claude`, `codex` or `agy` session (terminal, no desktop app, no coordinator): paste and fill |

## Spawning a game session

1. Write the game's fill-in: title, project name, pitch, brief, scenarios, story, art packs, known facts.
2. Copy the `text` block of `game-session.md`, replace every `{{PLACEHOLDER}}` (the fill-in's sections go in as
   they are), set `{{MODE}}` to `NEW` or `CONTINUE`.
3. Start the session from the coordinator with a fresh context and the title `{{GAME_TITLE}}`.
