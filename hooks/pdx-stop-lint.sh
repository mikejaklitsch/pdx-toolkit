#!/bin/bash
# PDX Stop Lint Hook for Claude Code
# Stop hook: when a turn ends inside a PDX mod (detected via .metadata/),
# run the incremental pdx-lint pass. If it finds problems, block the stop and
# hand the findings back so they get fixed before the turn ends. Enforces the
# CLAUDE.md rules that pdx-lint encodes (formatting after edits, brace
# balance, encoding, duplicate keys, ...).
#
# pdx-lint sees every changed file in the tree, including files another agent
# is still editing. A session can dismiss a finding for such a file with
#     pdx-lint-dismiss <session_id> <mod-relative path> [reason]
# The dismissal applies to that session only; other sessions still see the
# finding. Dismissals live in ~/.claude/state/pdx-lint-dismiss/<session_id>.
# A finding hides when its first path is dismissed: that is the file the
# finding is about (the tool path in a pdx-maint STALE or EDITED line). It
# also hides when every other path on its line is dismissed, for example the
# changed inputs or edited outputs that another agent wrote.
#
# Outside a mod directory, or when lint passes, this is silent.

INPUT=$(cat)

# Only act inside a mod (walk up looking for .metadata/)
dir="$PWD"
found=""
while [[ "$dir" != "/" ]]; do
    if [[ -d "$dir/.metadata" ]]; then found="$dir"; break; fi
    dir="$(dirname "$dir")"
done
[[ -z "$found" ]] && exit 0

command -v pdx-lint >/dev/null 2>&1 || exit 0

OUTPUT=$(cd "$found" && pdx-lint 2>&1)
STATUS=$?
[[ $STATUS -eq 0 ]] && exit 0

python3 - "$INPUT" "$OUTPUT" <<'PYEOF'
import json, os, re, sys

try:
    session = json.loads(sys.argv[1]).get("session_id") or "unknown"
except ValueError:
    session = "unknown"
output = sys.argv[2]

dismiss_file = os.path.expanduser(f"~/.claude/state/pdx-lint-dismiss/{session}")
dismissed = set()
if os.path.exists(dismiss_file):
    for line in open(dismiss_file, encoding="utf-8"):
        path = line.split("\t", 1)[0].strip()
        if path:
            dismissed.add(path)

# A path ends at whitespace or at list and clause punctuation, so the ';' in
# "outputs changed since the last run: <path>; the next run ..." is not kept.
PATH_RE = re.compile(r"((?:in_game|main_menu|loading_screen|tools|docs)/[^\s:,;()'\"]+)")

# pdx-lint prints "  [check] (N issues)" headers, each followed by indented findings
kept, skipped, header, pending = [], 0, None, []
def flush():
    if header is not None and pending:
        kept.append(header)
        kept.extend(pending)
for line in output.splitlines():
    if re.match(r"^\s{2}\[\w+\]", line):
        flush()
        header, pending = line, []
    elif header is not None and line.startswith("    "):
        paths = PATH_RE.findall(line)
        rest = paths[1:]
        if paths and (paths[0] in dismissed or (rest and all(p in dismissed for p in rest))):
            skipped += 1
        else:
            pending.append(line)
    elif header is not None and line.strip():
        flush()
        header, pending = None, []
flush()

if not kept:
    sys.exit(0)

reason = ("pdx-lint failed on changed files. Fix them before finishing, or configure "
          ".pdx-lint.json / pdx-lint --skip for intentional deviations. If a finding is in a "
          "file another agent is editing right now, dismiss it for this session only with:\n"
          f"    pdx-lint-dismiss {session} <path> [reason]\n"
          "A finding hides when you dismiss its first path (the tool path on a STALE or "
          "EDITED line), or every other path on its line.\n"
          + (f"({skipped} dismissed finding(s) hidden.)\n" if skipped else "")
          + "\n".join(kept[-30:]))
print(json.dumps({"decision": "block", "reason": reason}))
PYEOF
exit 0
