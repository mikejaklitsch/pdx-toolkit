#!/usr/bin/env python3
# Stop hook: remove this session's pdx-nav marker.
# Keyed on session_id to match pdx-nav-init.sh (was $PPID, which is unstable
# across hook invocations and never matched).

import json
import os
import re
import sys

try:
    data = json.load(sys.stdin)
except (json.JSONDecodeError, ValueError):
    sys.exit(0)

session = data.get("session_id") or ""
if re.fullmatch(r'[\w-]{1,128}', session):
    try:
        os.remove(f"/tmp/claude-pdx-nav-{session}")
    except OSError:
        pass

# Sweep markers with no live session left behind by older runs.
