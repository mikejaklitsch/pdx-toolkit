# pdx-toolkit

**Developer tooling and AI-agent integration for a programming language that has no IDE, no real documentation, and no presence in any AI model's training data.**

This repository is the front door to a suite of 11 tools and a shared library. It holds the overview, the [MCP server](mcp) that connects the tools to AI coding agents, and the [guardrail hooks](hooks) that keep those agents on the tools. Each tool lives in its own repository, linked below.

![The pdx-audit desktop app auditing a mod against game patch 1.4.1: a value the game changed from 20 to 30, shown side by side with the mod's copy](docs/pdx-audit-app.png)

## In 30 seconds

*Europa Universalis V* (Paradox Interactive, 2025) is a strategy game. Everything it simulates, from trade to war, is written in a scripting language unique to the game, and players change the game ("mod" it) by writing code in that language.

When I started building mods, that language had:

- **no editor support**: no "go to definition", no autocomplete, no formatter, no linter
- **no documentation** beyond raw text dumps the game writes on request
- **no stability**: every game patch silently changes code that mods depend on
- **no AI support**: the game shipped after current AI models were trained, so coding assistants confidently invent commands that do not exist

So I built the missing toolchain, the way an engineering-productivity team would for a company's internal language: a reference database, code navigation, formatting, linting, a deploy pipeline, a patch-impact auditor, log and performance analysis, and a test harness that drives the running game. Then I connected all of it to AI coding agents, and gave the agents a way to report when a tool lets them down.

I use it every day to build and maintain my published mods, which have 10,850 current Steam Workshop subscribers combined (October 20, 2026), and a core economic system I contribute to *MEIOU and Taxes*, an overhaul mod built by a volunteer team of 20+.

## By the numbers

| | |
|---|---|
| **Tools** | 11 command-line tools, 1 shared library, 1 MCP server, 5 agent guardrail hooks |
| **Code** | about 37,000 lines of Python |
| **Automated tests** | 1,153 |
| **Agent reports** | 30 filed by AI agents through the feedback tool; 16 resolved |
| **Timeline** | January to October 2026 |

## How it fits together

```mermaid
flowchart LR
    dev(["Developer"]) -->|"command line, VS Code"| suite
    agent(["AI coding agent"]) -->|"MCP"| mcp["pdx MCP server"]
    mcp --> suite
    hooks["Guardrail hooks"] -.->|"redirect or block shortcuts"| agent
    mcp -->|"pdx_feedback"| log[("Agent feedback log")]
    log -.->|"drives fixes"| suite

    subgraph suite ["Tool suite"]
        direction TB
        subgraph understand ["Understand"]
            syntax["pdx-syntax"]
            nav["pdx-nav"]
        end
        subgraph write ["Write"]
            format["pdx-format"]
            gui["pdx-gui"]
            lint["pdx-lint"]
        end
        subgraph ship ["Ship and maintain"]
            deploy["pdx-deploy"]
            audit["pdx-audit"]
            maint["pdx-maint"]
        end
        subgraph observe ["Observe and test"]
            logs["pdx-logs"]
            prof["pdx-profiling"]
            game["pdx-game"]
        end
    end

    suite --> util["pdx-utilities: shared parser, paths, file I/O"]
```

## The tools

| Tool | What it does | Industry equivalent | Tests |
|---|---|---|---|
| **Understand the code** | | | |
| [pdx-syntax](https://github.com/mikejaklitsch/pdx-syntax) | Searchable reference of every command the game accepts, built from the game's own documentation dumps. On a typo it offers the real names instead of failing. | Grounding for LLMs | 65 |
| [pdx-nav](https://github.com/mikejaklitsch/pdx-nav) | Go to definition, find all references, "who calls this", dependency graphs, and safe rename, across a mod and the full game source. | Language server, static analysis | |
| **Write it safely** | | | |
| [pdx-format](https://github.com/mikejaklitsch/pdx-format) | Formatter and VS Code extension. Refuses malformed input and pinpoints the bad brace instead of truncating the file. Builds on F1r3Pr1nc3's [paradox-formatter](https://github.com/F1r3Pr1nc3/paradox-formatter) (MIT). | Code formatter | |
| [pdx-gui](https://github.com/mikejaklitsch/pdx-gui) | Edit 5,000-line UI layout files by named block instead of by counting braces. Checks a byte-for-byte round trip before it allows an edit. | Structural editing | |
| [pdx-lint](https://github.com/mikejaklitsch/pdx-lint) | Runs each project's own checks on changed files only, and blocks a deploy on failure. | Lint runner, pre-commit gate | |
| **Ship and maintain** | | | |
| [pdx-deploy](https://github.com/mikejaklitsch/pdx-deploy) | Copies the development tree to where the game reads it, incrementally, behind the lint gate. | Deploy pipeline | |
| [pdx-audit](https://github.com/mikejaklitsch/pdx-audit) | When the game patches, finds which parts of each mod the patch broke, ranks them, proposes renamed replacements, and runs a three-way merge that keeps the author's deliberate edits. Desktop app and CLI. | Upgrade-impact analysis, three-way merge | 962 |
| [pdx-maint](https://github.com/mikejaklitsch/pdx-maint) | Tracks which generated files are stale or were edited by hand, and what earlier agent sessions concluded about each system. | Build provenance | |
| **Observe and test** | | | |
| [pdx-logs](https://github.com/mikejaklitsch/pdx-logs) | Stitches rotated logs together, scopes them to the current session, groups repeats, and ranks them by how actionable they are. | Log triage | 10 |
| [pdx-profiling](https://github.com/mikejaklitsch/pdx-profiling) | Turns the game's 60,000-row profiler dump into a short report by mod and system, with a before/after compare. | Performance profiling | |
| [pdx-game](https://github.com/mikejaklitsch/pdx-game) | Remote-controls the running game (run code, pause, save, profile, screenshot), although the game has no remote API. | Integration-test harness | 116 |
| **Shared and agent layer** | | | |
| [pdx-utilities](https://github.com/mikejaklitsch/pdx-utilities) | Comment- and string-aware parser, Windows/WSL path handling, and encoding-safe file I/O, shared by every tool. | Shared library | |
| [mcp/](mcp) | Exposes every tool to AI agents, plus the agent feedback log. | Agent platform (MCP) | |
| [hooks/](hooks) | Claude Code hooks that redirect or block agent shortcuts at the moment of action. | Agent guardrails | |

## Design decisions worth a look

### 1. Give the model a source of truth, not a longer prompt

The game is absent from model training data, so agents guess. pdx-syntax builds a SQLite full-text index from the game's own documentation dumps, warns when a patch has made the index stale, and answers a miss with the closest real names:

```
$ pdx-syntax effect add_gol
Effects (10 results)

add_gold  [scope_type: country, international_organization | category: add]
    Adds gold

add_gold_to_estate  [scope_type: country | category: add]
    Changes the gold of an estate
...
```

pdx-nav does the same for the mod's own code. Every result carries the enclosing definition and its exact line span, so the agent's next step is a targeted read instead of another broad search. `pdx-nav stack` traces a function back to the engine event that triggers it:

```
sul_estate_wages_pay_all (effect .../sul_estate_wages.txt:19-25, mod)
^ sul_wealth_monthly_update (effect .../sul_wealth_core.txt:292-329, mod)
  ^ sul_economy.10 (event .../sul_economy_events.txt:6-14, mod)
    ^ sul_monthly_country_pulse (on_action .../sul_parallel_on_actions.txt:5-14, mod) [entry point]
      ^ monthly_country_pulse (on_action .../sul_hardcoded.txt:59-65, mod) [entry point]
```

### 2. Enforce at the moment of action, because written instructions get ignored

The project's instructions told agents to use pdx-nav before grep. They grepped anyway. From the hook that fixed it:

> Prose lost repeatedly; the .gui equivalent is enforced by a hook and is obeyed. This is that hook for navigation.

The [hooks](hooks) deny hand edits to generated files, redirect raw text searches to the indexed navigator, load the project's dependency graph into the agent's context at the start of each session, and run the linter before an agent may end its turn.

### 3. Let the agents file the bug reports

The MCP server includes `pdx_feedback`. When a tool gives an agent a wrong, incomplete, or confusing answer, the agent records a structured report: the tool, the kind of problem, the severity, and how to reproduce it. Later sessions read the open reports before they investigate, and each fix is recorded against its report with the commit that resolved it.

| Reported by an agent | Fix |
|---|---|
| pdx-logs ranked about 1,000 firings of a mod's own invariant check below one-off engine errors, so they were missed | Script error output always keeps error priority (pdx-logs `e1b5864`) |
| pdx-format reported success on a `.json` file and left 3 bytes behind | Unsupported file types are refused with a message and exit code 1 (pdx-format `4935b28`) |
| pdx-audit missed 50 game changes in a whole-file override outside the folders it scanned | A new `--files` audit compares every same-path file, definition by definition (pdx-audit `91a3b65`) |
| pdx-game hung after a few hundred commands, when the game stopped reloading its command file | Command IDs, a start marker, bounded retries, then a clear error (pdx-game `78d19e7`) |

More in [docs/agent-feedback-loop.md](docs/agent-feedback-loop.md).

### 4. Remote control for a game with no API

pdx-game drives a running game through two file channels the game already watches: a small UI file whose widgets poll a command file, and the console's `run` command, which executes a script file. Results come back through the debug log. That is enough for scripted tests, profiling runs, and screenshots, driven by a person or by an agent.

### 5. Find what a patch broke, and why

A mod overrides pieces of the game's code. When the game patches, those copies go stale without any error. pdx-audit stores each game version as a commit in a git history, works out which version each copied block was taken from, and classifies every difference as either the mod author's edit or a change the game made since. Changes that collide with the author's own edits rank highest. When the game renames something, pdx-audit reads the patch history to propose the replacement name, for review only. See [HOW_IT_WORKS.md](https://github.com/mikejaklitsch/pdx-audit/blob/master/HOW_IT_WORKS.md).

### 6. Never corrupt the source

Every tool that writes refuses rather than guesses. pdx-gui checks that tagging and untagging reproduces each file byte for byte before it allows an edit. pdx-format refuses mismatched braces and points at them. pdx-audit never writes into a mod.

## What it supports

- **Published mods** with 10,850 current Steam Workshop subscribers combined, including *War Momentum* and *Land Value Reforms for Local Governors*. The subscriber counts belong to the mods, not to these tools.
- **[Nested Variable Maps](https://github.com/mikejaklitsch/eu5-nested-variable-maps)**, a library that adds nested data structures and dynamic allocation to a scripting language that has neither.
- **MEIOU and Taxes**, an overhaul mod built by a volunteer team, where I build and maintain the wage and local-wealth system.

## How it was built

These tools were built with AI coding agents, and AI coding agents are also their main users. I set the architecture, specified the behavior of each tool, and reviewed the changes. The agents' failures, captured in the feedback log, decided much of what got built next.

## Getting started

Requirements: Python 3.10 or later and an install of *Europa Universalis V*. pdx-game also needs Windows with WSL2.

Install any tool with [pipx](https://pipx.pypa.io):

```bash
pipx install "pdx-nav @ git+https://github.com/mikejaklitsch/pdx-nav.git"
pipx install "pdx-syntax @ git+https://github.com/mikejaklitsch/pdx-syntax.git"
```

Connect the suite to Claude Code:

```bash
pip install mcp
claude mcp add pdx \
    -e PDX_DEVMODS_ROOT="$HOME/Documents/Paradox Interactive/Europa Universalis V/mod/.dev-mods" \
    -- python3 /path/to/pdx-toolkit/mcp/pdx_mcp_server.py
```

Each tool's README covers its own setup and commands.
