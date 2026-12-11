#!/usr/bin/env python3
# Force a local pdx-nav graph into context once per session in EU5 mod dirs.
# PreToolUse hook (no matcher): fires on any tool call, exits fast after first run.
#
# Two bugs fixed here, both previously invisible:
#  1. Output went to /dev/null, so the graph never reached the agent. It now
#     emits additionalContext, which is what actually lands in the transcript.
#  2. The marker was keyed on $PPID, which is NOT stable across hook
#     invocations, so the once-per-session guard never matched and
#     `pdx-nav graph` re-ran on every single tool call. Keyed on session_id
#     from the hook payload now, which is stable for the session.
#  3. The Stop hook deleted the marker, but Stop fires at the end of every
#     assistant TURN, not at session end, so the graph re-injected once per
#     turn. Markers are now swept here by age instead.
#
# No jq dependency: this box does not have jq.

import json
import os
import re
import subprocess
import sys

try:
    data = json.load(sys.stdin)
except (json.JSONDecodeError, ValueError):
    sys.exit(0)

if "Europa Universalis V" not in os.getcwd():
    sys.exit(0)

session = data.get("session_id") or ""
if not re.fullmatch(r'[\w-]{1,128}', session):
    sys.exit(0)

# Sweep markers older than 12h (sessions that ended without cleanup).
import time
try:
    for f in os.listdir("/tmp"):
        if f.startswith("claude-pdx-nav-"):
            fp = os.path.join("/tmp", f)
            if time.time() - os.path.getmtime(fp) > 43200:
                os.remove(fp)
except OSError:
    pass

marker = f"/tmp/claude-pdx-nav-{session}"
if os.path.exists(marker):
    sys.exit(0)

try:
    open(marker, "w").close()
except OSError:
    sys.exit(0)

try:
    graph = subprocess.run(["pdx-nav", "graph"], capture_output=True,
                           text=True, timeout=90).stdout
except (OSError, subprocess.SubprocessError):
    sys.exit(0)

graph = "\n".join(graph.split("\n")[:90]).strip()
if not graph:
    sys.exit(0)

print(json.dumps({
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "additionalContext": (
            "pdx-nav-init: dependency graph for this mod, indexed and ready. "
            "pdx-nav is the primary way to find and understand code here; it "
            "covers mod AND vanilla, separates definitions from references, "
            "and reaches packed vanilla content grep cannot. Use it before "
            "grep: def / show / context / grep / refs / callers / stack / "
            "vars / list --file. Output is not truncated; -n caps it if you "
            "ever want that.\n\n" + graph
        ),
    }
}))
