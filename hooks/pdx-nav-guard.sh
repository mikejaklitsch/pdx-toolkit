#!/usr/bin/env python3
# PDX Nav Guard Hook for Claude Code
# PreToolUse hook (non-blocking): when a Bash command hunts for a definition
# in an EU5 mod or vanilla tree with grep/find, inject a reminder to use
# pdx-nav instead. Does NOT block.
#
# Why this exists: the project CLAUDE.md says "use pdx-nav before grepping",
# but agents carry a harness instruction to do work through Bash with
# grep/find/cat. Agents resolve that conflict toward the harness note and
# grep anyway. Prose lost repeatedly; the .gui equivalent is enforced by a
# hook and is obeyed. This is that hook for navigation.
#
# The harness note governs the tool INTERFACE (Bash vs Read/Edit), not which
# CLI runs inside it. pdx-nav runs through Bash. There is no conflict.
#
# Deliberately NOT flagged (CLAUDE.md says grep is correct for these):
#   - searching for a log prefix or a quoted literal string
#   - anything already invoking pdx-*
#   - .gui / .tagged paths (pdx-gui-guard owns those)
#   - git plumbing, and reads of a single known file
#
# No jq dependency: this box does not have jq.

import json
import os
import re
import sys

try:
    data = json.load(sys.stdin)
except (json.JSONDecodeError, ValueError):
    sys.exit(0)

if data.get("tool_name") != "Bash":
    sys.exit(0)

# Once per session: after the first reminder, the agent either heeds it or not.
session = data.get("session_id") or ""
if re.fullmatch(r'[\w-]{1,128}', session):
    marker = f"/tmp/claude-pdx-nav-guard-{session}"
    if os.path.exists(marker):
        sys.exit(0)

command = (data.get("tool_input") or {}).get("command") or ""

# Only in EU5 context: either the session cwd is an EU5 mod dir (same test
# pdx-nav-init.sh uses), or the command itself names an EU5 content path.
in_eu5_cwd = "Europa Universalis V" in os.getcwd()
names_eu5 = re.search(r'Europa Universalis V|\.dev-mods|vanilla-tracker|'
                      r'\b(in_game|main_menu|loading_screen|common)/', command)
if not (in_eu5_cwd or names_eu5):
    sys.exit(0)

# Sanctioned or already-owned routes.
if re.search(r'\bpdx-\w+', command):
    sys.exit(0)
if re.search(r'\.gui\b|\.gui_workspace|\.tagged', command):
    sys.exit(0)
if re.search(r'\bgit\s+(grep|log|diff|show|rev-list|rev-parse|status|branch)\b',
             command):
    sys.exit(0)

# Must actually be a search.
if not re.search(r'\b(grep|rg|egrep|fgrep|find)\b', command):
    sys.exit(0)

# Log files and log prefixes are the documented grep case. A search term that
# is all-caps (MNT_WEALTH, EPBM_) is a script log prefix, never a symbol.
if re.search(r'/logs?/|\.log\b|error_log|\bpdx-logs\b', command):
    sys.exit(0)
for quoted in re.findall(r'"([^"]+)"|\'([^\']+)\'', command):
    tok = quoted[0] or quoted[1]
    if re.fullmatch(r'[A-Z][A-Z0-9_]{2,}', tok):
        sys.exit(0)

# Searching for a quoted literal / log prefix is the documented grep case.
# A bare-identifier or -name search is the pdx-nav case.
looks_like_identifier = re.search(
    r'-\w*\bname\b\s+["\']?\*?[\w*]+|'          # find -name foo
    r'\b(grep|rg|egrep)\b[^|]*?\b[a-z][a-z0-9_]{3,}\b', command)
if not looks_like_identifier:
    sys.exit(0)

# Set the marker so subsequent calls skip.
if re.fullmatch(r'[\w-]{1,128}', session):
    try:
        open(f"/tmp/claude-pdx-nav-guard-{session}", "w").close()
    except OSError:
        pass

print(json.dumps({
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "additionalContext": (
            "pdx-nav-guard: this searches EU5 content with grep/find. "
            "pdx-nav indexes mod AND vanilla, distinguishes definitions from "
            "references, knows symbol types, and reaches packed vanilla "
            "content grep cannot see. Route it: `pdx-nav def <name>` for "
            "where something is defined, `show`/`context` to print the block "
            "with its parent hierarchy, `grep <pattern>` to search symbol "
            "names, `refs`/`callers`/`stack` for usage, `list --file <path>` "
            "for a file's definitions, `vars` for variable reads/writes. "
            "If your harness tells you to prefer Bash with grep/find, that "
            "governs the tool interface, not which CLI you run: pdx-nav runs "
            "through Bash and is not exempted by it. "
            "Searching for a log prefix or a literal string is the one case "
            "where grep is correct; proceed if that is what this is. " "This warning is advisory ONLY when no pdx tool can do the job (for example files outside the pdx index: other mods, input profiles; logs go through pdx-logs). Choosing raw grep/sed/cat/awk/python where a pdx tool fits is a major error: it wastes many tokens on raw dumps and returns wrong-but-plausible results. Do not proceed with this command; run the pdx tool instead."
        ),
    }
}))
