# pdx MCP server

Exposes the pdx tool suite to AI coding agents over the [Model Context Protocol](https://modelcontextprotocol.io).

The server is a thin wrapper. Each MCP tool runs the real `pdx-*` command on PATH, so the agent and the human use the same code and the server never drifts from the CLIs. The CLIs find the mod root by walking up from the working directory, so each tool takes a `mod` argument, which the server resolves to a development mod folder by exact name, `<Name> Development`, or a unique substring.

## Tools

| MCP tool | Runs |
|---|---|
| `pdx_list_mods` | lists the development mods under `PDX_DEVMODS_ROOT` |
| `pdx_nav_def`, `pdx_nav_refs`, `pdx_nav_show`, `pdx_nav_grep`, `pdx_nav_search`, `pdx_nav_diff`, `pdx_nav_callers`, `pdx_nav_vars`, `pdx_nav_graph`, `pdx_nav_fanout`, `pdx_nav_outline`, `pdx_nav` | pdx-nav |
| `pdx_syntax` | pdx-syntax |
| `pdx_gui` | pdx-gui |
| `pdx_format` | pdx-format |
| `pdx_lint` | pdx-lint |
| `pdx_audit` | pdx-audit |
| `pdx_logs` | pdx-logs |
| `pdx_profiling` | pdx-profiling |
| `pdx_deploy` | pdx-deploy |
| `pdx_run` | any `pdx-*` command with arbitrary arguments |
| `pdx_feedback`, `pdx_feedback_report`, `pdx_feedback_resolve` | the agent feedback log |

Output is capped at 40,000 characters, with a note telling the agent to narrow the query. Each call has a timeout and returns an error string instead of raising, so a bad call never takes the session down.

## Feedback log

`pdx_feedback` appends one JSON line per report to `~/.local/share/pdx-mcp/feedback.jsonl`:

| Field | Values |
|---|---|
| `tool` | the tool the report is about, or `none` |
| `signal` | `friction`, `false_positive`, `missing_data`, `suggestion`, `win` |
| `severity` | `low`, `medium`, `high` |
| `summary` | one sentence: what happened |
| `context`, `query`, `mod`, `session_task` | optional: what the agent was doing, and the arguments that reproduce it |

`pdx_feedback_report` lists open reports, newest first, so an agent checks known issues before it investigates. `pdx_feedback_resolve` marks a report resolved with a note naming the fix. See [../docs/agent-feedback-loop.md](../docs/agent-feedback-loop.md).

## Setup

```bash
pip install mcp
claude mcp add pdx \
    -e PDX_DEVMODS_ROOT="$HOME/Documents/Paradox Interactive/Europa Universalis V/mod/.dev-mods" \
    -- python3 /path/to/pdx-toolkit/mcp/pdx_mcp_server.py
```

| Variable | Meaning |
|---|---|
| `PDX_DEVMODS_ROOT` | folder that holds the `<Name> Development` mods |
| `PDX_GAME_ROOT` | the game's `game` folder, passed through to the CLIs |
| `PDX_VANILLA_REPO` | the game-version history used by pdx-audit and pdx-nav, passed through |
