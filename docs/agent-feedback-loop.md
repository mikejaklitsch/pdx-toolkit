# The agent feedback loop

AI agents are the main users of these tools, so they are also the best source of bug reports. Between August and October 2026, agents filed 30 structured reports through the `pdx_feedback` MCP tool. 16 are resolved, each with a note naming the commit that fixed it or the reason no change was made.

## Why agents report instead of working around

An agent that hits a bad tool result usually works around it: it greps the raw files, or it designs around a gap that is not real. The workaround succeeds once and teaches nothing. The feedback tool turns each workaround into a record: what the agent was doing, which call misbehaved, and the arguments that reproduce it. The next session reads the open reports before it investigates, so it does not rediscover the same gap.

## What came in

| Signal | Count | Meaning |
|---|---|---|
| friction | 16 | the tool worked, but slowly, awkwardly, or with a misleading message |
| missing_data | 5 | the tool's answer was incomplete |
| false_positive | 4 | the tool reported a problem that was not one, or ranked one wrong |
| win | 3 | the tool did something notably well (kept as a regression baseline) |
| suggestion | 2 | a feature the agent needed |

## Resolved reports

| Tool | Reported | Resolution |
|---|---|---|
| pdx-logs | A mod's invariant check fired about 1,000 times, but the report ranked it as low-priority info below one-off engine errors, so it was missed. | `e1b5864`: lines from script `error_log` output always keep error priority. |
| pdx-logs | Grouped errors dropped the type name in "wanted context of type ..." messages, so the agent had to grep the raw log. | `e1b5864`: the type name stays in the group key. |
| pdx-logs | Requested a machine-readable export of unlocalized keys and unset variables. | `e1b5864`: `pdx-logs keys`, with `--json` and `--names-only`. |
| pdx-syntax | UI-function lookups were fuzzy and capped at five results, which hid exact matches. | `9ed60b1`: exact names first, full member lists, no silent truncation. |
| pdx-syntax | A scope lookup showed one link where the engine has two, so the agent designed around a link that existed. | `9ed60b1`: results are no longer de-duplicated by name. |
| pdx-format | Reported success on a `.json` file and left a 3-byte file. The damage surfaced later as a crash in pdx-deploy. | `4935b28`: unsupported file types are refused with exit code 1. |
| pdx-audit | Whole-file overrides outside two folders were not checked; 50 game changes went unreported. | `91a3b65`: a `--files` audit compares every same-path file, definition by definition. |
| pdx-profiling | The default reference point named a file from another project, and compare ranked by cost per call, so one-off events crowded the lists. | `15ca542`: the reference point is found by name in the game source; compare ranks by milliseconds per game month. |
| pdx-game | Hung after a few hundred commands, once the game stopped reloading its command file. | `78d19e7`: command IDs, a start marker, bounded retries, then a clear error. |
| pdx-game | Startup sometimes never confirmed that the lobby closed, and the caller missed the timeout. | Start marker and retries on the lobby step; the report's claim that the tool exited 0 was corrected (it exited 2; the caller ignored it). |
| pdx-nav | Batch rename of 287 symbols across 37 files worked first time (a win). | `4f35d88`: rename now also lists game-source lines that still use each old name. |
| pdx-lint stop hook | Three reports on path parsing and dismiss behavior. | Fixed in `hooks/pdx-stop-lint.sh`. |

The remaining resolved entry is a report about a project script rather than a tool. It was not fixed, because another agent had uncommitted edits in that file; it was moved to that project's issue list.
