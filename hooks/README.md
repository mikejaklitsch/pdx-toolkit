# Guardrail hooks

[Claude Code hooks](https://docs.claude.com/en/docs/claude-code/hooks) that keep AI agents on the pdx tools.

Instructions in a project guide are advice. An agent weighs them against everything else in its context, and under pressure it falls back to habits such as grep and hand edits. A hook runs at the moment the agent acts, so the right tool is offered, or the wrong action is refused, every time.

| Hook | Event | Effect |
|---|---|---|
| `pdx-nav-init.sh` | PreToolUse, once per session | Loads the mod's dependency graph from `pdx-nav graph` into the agent's context, so it starts oriented. |
| `pdx-nav-guard.sh` | PreToolUse on Bash | When a grep or find hunts for a definition in a mod or the game source, reminds the agent to use pdx-nav. Advisory. |
| `pdx-gui-guard.sh` | PreToolUse on Bash | When a command parses `.gui` files with grep, sed, awk, or Python, points to the pdx-gui workspace. Advisory. |
| `pdx-edit-guard.sh` | PreToolUse on Edit and Write | Denies hand edits to generated files (edit the generator and run it again); warns on direct `.gui` edits outside the workspace. |
| `pdx-stop-lint.sh` | Stop | Runs the incremental pdx-lint pass when a turn ends inside a mod. Findings block the stop and go back to the agent to fix. |
| `pdx-nav-cleanup.sh` | Stop | Removes the session marker that `pdx-nav-init.sh` writes. |

pdx-maint adds its own hooks (`pdx-maint hook session-start`, `pre-edit`, `post-edit`, `post-bash`) to record generator runs and flag stale outputs. See [pdx-maint](https://github.com/mikejaklitsch/pdx-maint).

## Install

Copy the scripts somewhere stable, make them executable, and register them in `~/.claude/settings.json`. [settings.example.json](settings.example.json) holds the full block; replace `/path/to/hooks` with the folder you chose.

The hooks need Python 3 and no other dependencies. They exit silently outside a mod folder (a folder with `.metadata/` above it), so they are safe to install globally.
