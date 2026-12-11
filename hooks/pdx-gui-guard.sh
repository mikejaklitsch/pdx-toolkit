#!/usr/bin/env python3
# PDX GUI Guard Hook for Claude Code
# PreToolUse hook (non-blocking): when a Bash command raw-parses .gui files
# with grep/sed/awk/python/diff, inject a reminder to use the pdx tooling
# instead. Does NOT block — plain existence checks are legitimate.
#
# Sanctioned flows that are deliberately NOT flagged:
#   - anything invoking pdx-tag / pdx-gui / pdx-format / pdx-brace /
#     pdx-lint / pdx-audit
#   - work on .gui_workspace/ .tagged files (the pdx-tag marker format is
#     designed to be grepped)
#
# No jq dependency: this box does not have jq, which silently killed the
# previous hook style (empty extraction -> exit 0).

import json
import re
import sys

try:
    data = json.load(sys.stdin)
except (json.JSONDecodeError, ValueError):
    sys.exit(0)

if data.get("tool_name") != "Bash":
    sys.exit(0)

command = (data.get("tool_input") or {}).get("command") or ""

if not re.search(r'\.gui\b', command):
    sys.exit(0)
if re.search(r'\.gui_workspace|\.tagged', command):
    sys.exit(0)
if re.search(r'\bpdx-(tag|gui|format|brace|lint|audit)\b', command):
    sys.exit(0)
if not re.search(r'\b(grep|rg|egrep|fgrep|sed|awk|gawk|perl|python3?|cut|diff)\b',
                 command):
    sys.exit(0)

print(json.dumps({
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "additionalContext": (
            "pdx-gui-guard: this command raw-parses a .gui file. Braces hide "
            "in comments (# }) and # lives inside strings (\"#high\"), so "
            "grep/sed/awk/python structural extraction returns "
            "wrong-but-plausible boundaries and has corrupted files before. "
            "Sanctioned routes: pdx-gui find/show/context/usages for "
            "definition lookup, pdx-tag for reading/editing/diffing/"
            "extracting structure (tag --stdout, then grep the Block_open:/"
            "Block_close: markers), pdx-format --brace for balance checks. "
            "A plain existence or filename check is fine to proceed with. " "This warning is advisory ONLY when no pdx tool can do the job (for example files outside the pdx index: other mods, input profiles; logs go through pdx-logs). Choosing raw grep/sed/cat/awk/python where a pdx tool fits is a major error: it wastes many tokens on raw dumps and returns wrong-but-plausible results. Do not proceed with this command; run the pdx tool instead."
        ),
    }
}))
