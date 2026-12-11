#!/usr/bin/env python3
"""PDX MCP server — exposes the pdx-* EU5 modding CLIs as MCP tools.

Thin wrapper: every tool shells out to the real pdx-* binary already on PATH,
so it stays in sync with the CLIs automatically. The CLIs locate the mod root
by walking up from cwd for a .metadata/ dir, so each tool takes a `mod`
argument that the server resolves to a dev-mod directory and uses as cwd.

Config (env, set in the MCP registration):
  PDX_DEVMODS_ROOT   base dir holding "<Name> Development" dev mods
                     (default: ~/Documents/Paradox Interactive/Europa Universalis V/mod/.dev-mods)
  PDX_GAME_ROOT      vanilla game dir (passed through to CLIs)
  PDX_VANILLA_REPO   vanilla-tracker bare repo (passed through)
"""
import os
import shutil
import subprocess
from pathlib import Path

from mcp.server.fastmcp import FastMCP

DEFAULT_DEVMODS = str(
    Path.home() / "Documents" / "Paradox Interactive"
    / "Europa Universalis V" / "mod" / ".dev-mods"
)
BASE = Path(os.environ.get("PDX_DEVMODS_ROOT", DEFAULT_DEVMODS))
LOCAL_BIN = Path.home() / ".local" / "bin"
MAX_OUTPUT = 40000

mcp = FastMCP("pdx")


# ---------------------------------------------------------------- helpers
def _bin(name: str) -> str:
    """Resolve a pdx-* binary, falling back to ~/.local/bin."""
    return shutil.which(name) or str(LOCAL_BIN / name)


def _resolve_mod(mod: str | None) -> Path | None:
    """Map a mod name / partial name / abs path to a dev-mod directory.

    Accepts: an absolute path; an exact "<Name>" or "<Name> Development";
    or a case-insensitive substring. Raises ValueError on miss/ambiguity.
    Returns None when mod is falsy (caller runs from BASE).
    """
    if not mod:
        return None
    p = Path(mod)
    if p.is_absolute():
        if p.exists():
            return p
        raise ValueError(f"path does not exist: {mod}")
    if ":" in mod or "\\" in mod:
        return _resolve_installed(mod)  # a Windows path
    if not BASE.is_dir():
        raise ValueError(
            f"PDX_DEVMODS_ROOT not found: {BASE}. Set the env var in the MCP config."
        )
    for cand in (BASE / mod, BASE / f"{mod} Development"):
        if cand.is_dir():
            return cand
    matches = [
        d for d in sorted(BASE.iterdir())
        if d.is_dir() and mod.lower() in d.name.lower()
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        names = ", ".join(m.name for m in matches[:12])
        raise ValueError(f"ambiguous mod '{mod}' — matches: {names}")
    return _resolve_installed(mod)


def _resolve_installed(mod: str) -> Path:
    """Not a dev mod: let pdx-nav look through workshop downloads and the
    game's local mod folder (by name, mod id, workshop id or Windows path)."""
    try:
        proc = subprocess.run(
            [_bin("pdx-nav"), "mods", "--resolve", mod],
            capture_output=True, text=True, timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        proc = None
    if proc and proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip().splitlines()[-1])
    detail = (proc.stderr.strip() if proc else "").removeprefix("Error: ")
    raise ValueError(
        detail or f"mod '{mod}' not found. Use pdx_list_mods to see valid names."
    )


def _run_raw(argv: list[str], mod: str | None = None, timeout: int = 180):
    """Run a pdx CLI with cwd = resolved mod dir: (stdout, stderr), or a
    str error message."""
    try:
        cwd = _resolve_mod(mod) or BASE
    except ValueError as e:
        return f"error: {e}"
    if not Path(cwd).is_dir():
        return f"error: working dir does not exist: {cwd}"
    env = {**os.environ, "NO_COLOR": "1", "TERM": "dumb"}
    try:
        proc = subprocess.run(
            argv, cwd=str(cwd), env=env,
            capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError:
        return f"error: binary not found: {argv[0]}"
    except subprocess.TimeoutExpired:
        return f"error: timed out after {timeout}s: {' '.join(argv)}"
    return proc.stdout or "", proc.stderr or ""


def _run(argv: list[str], mod: str | None = None, timeout: int = 180) -> str:
    """Run a pdx CLI with cwd = resolved mod dir; return combined output."""
    res = _run_raw(argv, mod, timeout)
    if isinstance(res, str):
        return res
    out, err = res[0].rstrip(), res[1].rstrip()
    text = out
    if err:
        text = (text + "\n[stderr]\n" + err) if text else err
    text = text.strip() or "(no output)"
    if len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + "\n...[truncated; narrow the query or use -n limit]"
    return text


def _opt(argv: list[str], flag: str, value) -> None:
    """Append `flag value` when value is set (truthy or explicit 0/'')."""
    if value is not None and value != "":
        argv.extend([flag, str(value)])


# Saved fanout walks and JSON files given as bare names land here, never in
# the mod folder the CLI runs in.
WORK_DIR = Path.home() / ".local" / "share" / "pdx-mcp" / "work"


def _work_path(name: str) -> str:
    p = Path(name).expanduser()
    if not p.is_absolute():
        WORK_DIR.mkdir(parents=True, exist_ok=True)
        p = WORK_DIR / p
    return str(p)


def _profile_opt(argv: list[str], profile: str) -> None:
    """profile: '' none; 'newest' the newest dump in the game's logs folder;
    anything else a dump file or a dump name in the logs folder."""
    if profile == "newest":
        argv.append("--profile")
    elif profile:
        argv.append(f"--profile={profile}")


def _run_json(argv: list[str], mod: str | None, json_file: str,
              timeout: int = 180) -> str:
    """Run with --json, write stdout to json_file (JSON easily exceeds the
    output cap) and report where it went."""
    path = _work_path(json_file)
    res = _run_raw(argv + ["--json"], mod, timeout)
    if isinstance(res, str):
        return res
    out, err = res
    if not out.strip():
        return err.strip() or "(no output)"
    Path(path).write_text(out, encoding="utf-8")
    note = f"\n[stderr]\n{err.strip()}" if err.strip() else ""
    return (f"wrote {len(out):,} bytes of JSON to {path}; read it with jq or "
            f"python, or Read it in parts{note}")


# ---------------------------------------------------------------- discovery
@mcp.tool()
def pdx_list_mods(filter: str = "", installed: bool = False) -> str:
    """List EU5 dev-mod names available to the pdx tools. Every other pdx
    tool's `mod` argument takes one of these names (the ' Development' suffix
    is optional). Pass `filter` to substring-match. Call this first when you
    don't know the exact mod name.

    installed=True lists every installed mod instead: Steam Workshop
    downloads and the game's local mod folder too, with mod ids and workshop
    ids. `mod` accepts any of those names or ids (or a path), so the pdx_nav
    tools work on other people's mods without setup; indexes are kept in
    pdx-nav's cache, never inside the mod."""
    if installed:
        argv = [_bin("pdx-nav"), "mods"]
        if filter:
            argv.append(filter)
        return _run(argv, None)
    if not BASE.is_dir():
        return f"error: PDX_DEVMODS_ROOT not found: {BASE}"
    names = sorted(
        d.name.removesuffix(" Development")
        for d in BASE.iterdir()
        if d.is_dir() and (d / ".metadata").is_dir()
    )
    if filter:
        names = [n for n in names if filter.lower() in n.lower()]
    if not names:
        return "(no matching mods)"
    return "\n".join(names)


# ---------------------------------------------------------------- pdx-nav (hot path)
@mcp.tool()
def pdx_nav_def(mod: str, name: str, kind: str = "") -> str:
    """Find where a symbol (effect, event, template, scripted trigger, GUI
    type, define, ...) is DEFINED. Returns file:line locations across mod,
    its dependency mods and vanilla. Defines resolve by key
    (AI_BUILDING_PROFIT_THRESHOLD or define:NAI|AI_...). `kind` narrows
    when a name exists as several kinds (e.g. 'static_modifier'). Use this
    before grep/Read: it knows definitions from references."""
    argv = [_bin("pdx-nav"), "def", name]
    _opt(argv, "--kind", kind or None)
    return _run(argv, mod)


@mcp.tool()
def pdx_nav_refs(mod: str, name: str, mod_only: bool = False) -> str:
    """Find every REFERENCE to a symbol across mod + vanilla. Set mod_only to
    restrict to the mod's own files."""
    argv = [_bin("pdx-nav"), "refs", name]
    if mod_only:
        argv.append("--mod-only")
    return _run(argv, mod)


@mcp.tool()
def pdx_nav_show(mod: str, name: str, all: bool = False, kind: str = "",
                 vanilla: bool = False) -> str:
    """Print the full definition block for a symbol (the actual script text)
    — the fastest way to read what a symbol does without opening the file.
    Shows the mod's copy first; all=True prints every copy (mod override,
    dependency, vanilla original) to compare them, vanilla=True only the
    vanilla one, `kind` picks among same-named kinds. `name` may also be a
    location pdx-nav printed: 'path/file.txt:120' (lines 110-130) or
    'path/file.txt:100-140'. For the block with its parent nesting
    hierarchy, use pdx_nav(command='context')."""
    argv = [_bin("pdx-nav"), "show", name]
    if all:
        argv.append("--all")
    if vanilla:
        argv.append("--vanilla")
    _opt(argv, "--kind", kind or None)
    return _run(argv, mod)


@mcp.tool()
def pdx_nav_grep(mod: str, pattern: str, kind: str = "", exclude: str = "",
                 limit: int = 0) -> str:
    """Search definition NAMES by regex across mod + vanilla (smart case:
    case-sensitive only when the pattern has a capital). Finds symbols whose
    name you half know. To search file TEXT (a field, a value, a usage
    pattern) use pdx_nav_search instead. `kind` keeps only those kinds and
    `exclude` drops them, comma separated and forgiving ('unit_type',
    'static_modifier', 'localization' or 'loc', 'gui'); `limit` caps results."""
    argv = [_bin("pdx-nav"), "grep", pattern]
    _opt(argv, "--kind", kind or None)
    _opt(argv, "--exclude", exclude or None)
    if limit:
        _opt(argv, "-n", limit)
    return _run(argv, mod)


@mcp.tool()
def pdx_nav_search(mod: str, pattern: str, kind: str = "", path: str = "",
                   mod_only: bool = False, vanilla_only: bool = False,
                   count: bool = False, tally: bool = False,
                   context: int = 0, limit: int = 100) -> str:
    """Regex search over the TEXT of every script, GUI and English loc file
    in the mod, its dependencies and vanilla (including packed vanilla that
    shell grep can't reach). Each hit names its enclosing definition, so
    `pattern='^\\s*icon = ', kind='building'` lists every building's icon.
    Use this instead of grepping the game folder. Smart case; grep-style
    `a\\|b` alternation works. `kind` filters by the enclosing definition's
    kind, `path` by file path (glob or substring). count=True gives per-file
    counts instead of lines; tally=True lists each distinct matched string
    with its count (e.g. pattern='modifier:\\w+' to see which modifiers are
    read and how often); context=N adds N lines around each hit. `limit`
    caps printed hits (0 = all)."""
    argv = [_bin("pdx-nav"), "search", "-e", pattern, "-n", str(limit)]
    _opt(argv, "--kind", kind or None)
    _opt(argv, "--path", path or None)
    if mod_only:
        argv.append("--mod-only")
    if vanilla_only:
        argv.append("--vanilla-only")
    if count:
        argv.append("--count")
    if tally:
        argv.append("--tally")
    if context:
        argv.extend(["-C", str(context)])
    return _run(argv, mod)


@mcp.tool()
def pdx_nav_diff(mod: str, name: str, from_version: str = "",
                 to_version: str = "", ignore_space: bool = False) -> str:
    """Diff one definition. Without versions: the mod's copy (or a
    dependency's) against vanilla, i.e. what the override changes. With
    from_version (a tracker tag like '1.3.11') and optionally to_version
    (default: current): what a game patch changed in that vanilla
    definition. Use this instead of git show/grep on the tracker repo."""
    argv = [_bin("pdx-nav"), "diff", name]
    _opt(argv, "--from", from_version or None)
    _opt(argv, "--to", to_version or None)
    if ignore_space:
        argv.append("-w")
    return _run(argv, mod)


@mcp.tool()
def pdx_nav_callers(mod: str, name: str) -> str:
    """Direct callers of an effect/event/trigger — shows every place that
    invokes this symbol. For the full transitive caller tree (callers of
    callers, all the way to the root), use pdx_nav(command='stack')."""
    return _run([_bin("pdx-nav"), "callers", name], mod)


@mcp.tool()
def pdx_nav_vars(mod: str, name: str) -> str:
    """Show every write and read site of a script variable — the only safe way
    to understand a variable's full lifecycle before changing it."""
    return _run([_bin("pdx-nav"), "vars", name], mod)


@mcp.tool()
def pdx_nav_graph(mod: str, name: str = "", profile: str = "", up: bool = False,
                  depth: int = 0, kind: str = "", json_file: str = "",
                  all_threads: bool = False) -> str:
    """Map the mod's architecture — shows the full dependency graph of
    definitions. Start here when orienting in an unfamiliar mod. Omit `name`
    for the complete tree, or pass a name to drill into one subtree (`up`:
    its callers instead; `depth`: levels shown, default 2 for the full graph and 6 for
    a drill-down; `kind`: comma list
    of kinds to show).
    profile: overlay a script profiler dump. 'newest' = the newest dump in
    the game's logs folder; or a dump file / dump name. Every line then shows
    blocking and all-thread inclusive time ('blocking 12ms of 240ms'), runs and
    self time (over all callers), and children sort by blocking time, so the
    branches that slow the game come first. Blocking time: rows that ran
    serially on the main thread; parallel rows do not slow the game.
    all_threads: sort by the time of all threads instead.
    json_file: write the shown definitions as JSON to this file instead
    (kind, file and lines, calls, called_by, tags, profile numbers, sections);
    a bare name lands in ~/.local/share/pdx-mcp/work/."""
    argv = [_bin("pdx-nav"), "graph"]
    if name:
        argv.append(name)
    if up:
        argv.append("--up")
    if depth:
        _opt(argv, "--depth", depth)
    _opt(argv, "--kind", kind)
    _profile_opt(argv, profile)
    if all_threads:
        argv.append("--all-threads")
    if json_file:
        return _run_json(argv, mod, json_file)
    return _run(argv, mod)


@mcp.tool()
def pdx_nav_fanout(mod: str = "", name: str = "", profile: str = "",
                   save: str = "", from_file: str = "", kind: str = "",
                   exclude: str = "", min_time: str = "", min_runs: int = 0,
                   min_worst: str = "", rule: str = "", path: str = "",
                   verbose: bool = False, detail: bool = False,
                   tree: bool = False, all: bool = False, scope: str = "",
                   json_file: str = "", all_threads: bool = False) -> str:
    """Find script performance problems: walks the mod's call tree down from
    every root (on_actions, events, engine-loaded definitions) tracking scope,
    and reports hotspots plus findings: BUG (temporary list never cleared),
    FUSE (loops over one list that could be one loop), TWICE (same walk and
    filter twice), NEST (a loop over a type an outer loop already walks),
    LINK (a loop that only finds what a scope link reaches).
    name: one root's tree instead of all roots. profile: 'newest' or a dump
    file/name; adds blocking and all-thread inclusive time on every node
    ('blocking 12ms of 240ms'), runs and worst call, and ranks roots, branches
    and findings by blocking time (rows that ran serially on the main thread;
    parallel rows do not slow the game). all_threads: rank and filter by the
    time of all threads instead.
    The walk is slow on big mods (minutes); the view is instant. So walk once
    with save='x.pkl', then view many ways with from_file='x.pkl' (mod is not
    needed then) plus filters. With from_file, profile/scope cannot change.
    Root filters: kind/exclude (comma lists), min_time (blocking time, or
    all-thread time with all_threads) and min_worst ('50ms', '1.5s'), min_runs
    (the min_* need a profile). Finding filters: rule
    ('BUG,FUSE'), path (glob or substring of a site's file). All combine.
    verbose: minor rows too; detail: multipliers and passes; tree: every
    root's tree; all: open every branch. json_file: write JSON there instead.
    Bare file names land in ~/.local/share/pdx-mcp/work/."""
    argv = [_bin("pdx-nav"), "fanout"]
    if name:
        argv.append(name)
    if from_file:
        argv += ["--from", _work_path(from_file)]
    # With from_file the CLI refuses these rather than silently ignoring them.
    _profile_opt(argv, profile)
    _opt(argv, "--scope", scope)
    if save:
        argv += ["--save", _work_path(save)]
    _opt(argv, "--kind", kind)
    _opt(argv, "--exclude", exclude)
    _opt(argv, "--min-time", min_time)
    if min_runs:
        _opt(argv, "--min-runs", min_runs)
    _opt(argv, "--min-worst", min_worst)
    _opt(argv, "--rule", rule)
    _opt(argv, "--path", path)
    for flag, on in (("-v", verbose), ("--detail", detail), ("--tree", tree),
                     ("--all", all), ("--all-threads", all_threads)):
        if on:
            argv.append(flag)
    timeout = 180 if from_file else 600
    if json_file:
        return _run_json(argv, None if from_file else mod, json_file, timeout)
    return _run(argv, None if from_file else mod, timeout)


@mcp.tool()
def pdx_nav_outline(mod: str, file: str) -> str:
    """Show the nested structure of a .gui file (types/templates/blocks).
    `file` is relative to the mod dir or absolute."""
    return _run([_bin("pdx-nav"), "outline", file], mod)


@mcp.tool()
def pdx_nav(mod: str, command: str, target: str = "", extra: str = "") -> str:
    """Rename symbols, trace full call stacks, and more. `command` is the
    subcommand, `target` its main argument, `extra` any additional flags.
      rename <old> <new>   cross-file rename of a symbol across ALL mod files
                           (the only safe way to rename — updates every def and ref;
                           extra='--derived --dry-run' also lists names built from
                           it, like old_desc and local_old_output_modifier)
      stack <name>     full transitive caller tree (callers of callers, all the
                       way up — use this when pdx_nav_callers' direct list isn't enough)
      context <name>   definition with parent hierarchy (shows where a block sits
                       in the file's nesting — use when pdx_nav_show's flat block
                       isn't enough context)
      list <glob>      list definitions by name glob (or: --file <path or folder>;
                       --kind K lists every definition of a kind)
      files <folder>   indexed files across mod, dependencies and vanilla (use
                       instead of ls on the game folder); flags mod files
                       that replace a vanilla file of the same path
      mods [filter]    installed mods (dev, local, Workshop) `mod` can name
      rebuild          re-verify indexes now; rarely needed, since every call
                       already picks up file edits (extra='--full' discards
                       caches and reparses everything)"""
    argv = [_bin("pdx-nav"), command]
    if target:
        argv.extend(target.split())
    if extra:
        argv.extend(extra.split())
    return _run(argv, mod)


# ---------------------------------------------------------------- pdx-syntax
@mcp.tool()
def pdx_syntax(args: str, mod: str = "") -> str:
    """EU5 engine token lookup. Verify every effect, trigger, iterator, scope
    link, modifier, on_action and GUI/loc data function BEFORE writing it:
    names change between patches and must never be recalled from memory.
    Not found here = not an engine token (vanilla/mod scripted effects,
    triggers and values are reported with their file). `args` is the
    pdx-syntax command line:
      'add_gold every_owned_location'   full entry for each name, any kind
      'check add_gold has_gold -s country --as effect'   one line per name:
                                         ok / BAD (wrong scope/block) / MOD / MISS
      'check -f <path.txt>'              every token in a script file, prints
                                         only problems (path relative to `mod`)
      'search "at war" -k trigger -s country'   ranked search; kinds: effect
                                         trigger iterator link modifier on_action
                                         data custom_loc scope_type
      'chain owner.capital.province -s location'   validate a scope chain
      'chain [GetPlayer.GetCapital.GetName]'       validate a GUI/loc binding
      'route location country'  'type Location market'  'returns Market'
      'scopes location'  (links, iterators)   'info'  (full guide)
    `mod` (optional dev-mod name) adds that mod's scripted effects, triggers
    and values to lookups and resolves relative -f paths."""
    import shlex
    try:
        argv = [_bin("pdx-syntax")] + shlex.split(args)
    except ValueError as e:
        return f"error: cannot parse args: {e}"
    return _run(argv, mod or None)


# ---------------------------------------------------------------- pdx-gui
@mcp.tool()
def pdx_gui(mod: str, command: str, file: str = "") -> str:
    """Work with .gui files — MANDATORY for GUI work, never raw-grep .gui.
    `command`: list | check | diff | open | save (open/save manage the gui
    workspace; save is DESTRUCTIVE — writes the .gui). `file` relative to the
    mod dir or absolute."""
    argv = [_bin("pdx-gui"), command]
    if file:
        argv.append(file)
    return _run(argv, mod)


# ---------------------------------------------------------------- pdx-format
@mcp.tool()
def pdx_format(mod: str, file: str, check: bool = False, brace: bool = False) -> str:
    """Format a .txt/.gui file (adds required UTF-8 BOM, normalizes). Run after
    editing. check=True validates without writing; brace=True reports brace
    balance. With neither flag it WRITES the formatted file. `file` relative to
    the mod dir or absolute."""
    argv = [_bin("pdx-format"), file]
    if check:
        argv.append("--check")
    if brace:
        argv.append("--brace")
    return _run(argv, mod)


# ---------------------------------------------------------------- pdx-lint
@mcp.tool()
def pdx_lint(mod: str, full: bool = False, skip: str = "") -> str:
    """Catch mod script errors before launching the game — checks variable
    usage, broken references, missing localization, and mod-specific rules.
    full=True runs every check; `skip` is a comma-separated list of checks
    to exclude."""
    argv = [_bin("pdx-lint")]
    if full:
        argv.append("--full")
    _opt(argv, "--skip", skip or None)
    return _run(argv, mod)


# ---------------------------------------------------------------- pdx-audit
@mcp.tool()
def pdx_audit(mod: str, mode: str = "", snapshot_version: str = "") -> str:
    """Detect overrides broken by a game patch — compares the mod's files
    against vanilla to find stale overrides, missing dependencies, and GUI
    drift. `mode`: '' (override audit), 'deps' (dependency check), or 'gui'
    (GUI audit). Set snapshot_version to record a post-patch baseline
    (e.g. '1.5.x') instead of auditing."""
    argv = [_bin("pdx-audit")]
    if snapshot_version:
        argv.extend(["--commit", snapshot_version])
    elif mode:
        argv.append(f"--{mode}")
    return _run(argv, mod)


# ---------------------------------------------------------------- pdx-logs
@mcp.tool()
def pdx_logs(command: str = "sweep", pattern: str = "", errors_only: bool = False) -> str:
    """Debug runtime errors and warnings from the game engine. Stitches
    rotated logs, scopes to the current session, and groups errors by pattern.
    `command`: 'sweep' (full session log), 'error' (actionable errors ranked
    by severity; errors_only=True for high-priority only), or 'grep' (search
    for a specific `pattern`). No `mod` needed — reads from the user's log dir."""
    argv = [_bin("pdx-logs"), command]
    if command == "grep" and pattern:
        argv.append(pattern)
    if command == "error" and errors_only:
        argv.append("-p")
    return _run(argv, None)


# ---------------------------------------------------------------- pdx-profiling
@mcp.tool()
def pdx_profiling(command: str = "", extra: str = "",
                  all_threads: bool = False) -> str:
    """Find script performance bottlenecks — ranks effects/triggers, files and
    systems by blocking self time (rows that ran serially on the main thread;
    parallel rows such as building max_level values do not slow the game), with
    blocking, uncertain and all-thread self time side by side. Empty command
    for the default report, or 'compare A B' via `extra` to diff two profiling
    runs (compare diffs blocking time too). all_threads: rank and compare by
    the self time of all threads instead. To see where the time goes in a mod's call tree use
    pdx_nav_graph(profile='newest'); for the loops behind it (BUG, FUSE, ...)
    use pdx_nav_fanout."""
    argv = [_bin("pdx-profiling")]
    if command:
        argv.append(command)
    if extra:
        argv.extend(extra.split())
    if all_threads:
        argv.append("--all-threads")
    return _run(argv, None)


# ---------------------------------------------------------------- pdx-deploy
@mcp.tool()
def pdx_deploy(mod: str, command: str = "") -> str:
    """[DESTRUCTIVE] Deploy the mod: copy dev sources to the deployed mod root
    the game reads. `command`: '' deploys; 'status' shows deploy state;
    'lock'/'unlock' block or allow deploys. Only deploy when the user asks."""
    argv = [_bin("pdx-deploy")]
    if command:
        argv.append(command)
    return _run(argv, mod)


# ---------------------------------------------------------------- generic runner
@mcp.tool()
def pdx_run(tool: str, args: str = "", mod: str = "") -> str:
    """Run any pdx-* CLI directly with arbitrary arguments. `tool` is the
    binary name (e.g. 'pdx-nav'), `args` a plain string of arguments, `mod`
    the dev-mod name for cwd (optional). Use this when a dedicated tool
    doesn't expose the exact flag or subcommand you need."""
    if not tool.startswith("pdx-"):
        return "error: tool must be a pdx-* binary name"
    argv = [_bin(tool)] + (args.split() if args else [])
    return _run(argv, mod or None)


# ---------------------------------------------------------------- feedback
import json
from datetime import datetime, timezone

FEEDBACK_PATH = Path.home() / ".local" / "share" / "pdx-mcp" / "feedback.jsonl"
VALID_SIGNALS = {"friction", "win", "false_positive", "missing_data", "suggestion"}
VALID_SEVERITIES = {"low", "medium", "high"}


@mcp.tool()
def pdx_feedback(
    tool: str,
    signal: str,
    severity: str,
    summary: str,
    mod: str = "",
    context: str = "",
    query: str = "",
    session_task: str = "",
) -> str:
    """Record structured feedback about a pdx tool's behavior during this
    session. Call after completing a major task or hitting notable friction.

    tool: which pdx tool (e.g. 'pdx_nav_def', 'pdx_syntax', 'pdx_logs'), or
          'none' for a general observation.
    signal: 'friction' | 'win' | 'false_positive' | 'missing_data' | 'suggestion'
    severity: 'low' | 'medium' | 'high'
    summary: one-sentence description of what happened.
    context: what you were trying to do when this happened (optional).
    query: the tool arguments that caused the issue, for reproduction (optional).
    session_task: brief label for the overall task (optional)."""
    if signal not in VALID_SIGNALS:
        return f"error: signal must be one of {sorted(VALID_SIGNALS)}"
    if severity not in VALID_SEVERITIES:
        return f"error: severity must be one of {sorted(VALID_SEVERITIES)}"
    if not summary.strip():
        return "error: summary is required"
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "tool": tool,
        "signal": signal,
        "severity": severity,
        "summary": summary.strip(),
    }
    if mod:
        entry["mod"] = mod
    if context:
        entry["context"] = context
    if query:
        entry["query"] = query
    if session_task:
        entry["session_task"] = session_task
    FEEDBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(FEEDBACK_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, separators=(",", ":")) + "\n")
    return f"Recorded feedback: {signal}/{severity} on {tool}"


@mcp.tool()
def pdx_feedback_report(tool: str = "", signal: str = "", limit: int = 20,
                        status: str = "open") -> str:
    """Read accumulated feedback entries. Filter by tool name and/or signal
    type. Returns newest first. Use this to check known issues before
    investigating a tool misbehavior.

    status: 'open' (default: entries nobody has resolved yet), 'resolved', or
            'all'. A resolved entry carries a `resolved` record: the date, and
            what fixed it or why no change was made."""
    if status not in ("open", "resolved", "all"):
        return "error: status must be 'open', 'resolved' or 'all'"
    if not FEEDBACK_PATH.exists():
        return "(no feedback recorded yet)"
    entries = []
    for line in FEEDBACK_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if tool and entry.get("tool", "") != tool:
            continue
        if signal and entry.get("signal", "") != signal:
            continue
        if status != "all" and bool(entry.get("resolved")) != (status == "resolved"):
            continue
        entries.append(entry)
    if not entries:
        filters = []
        if tool:
            filters.append(f"tool={tool}")
        if signal:
            filters.append(f"signal={signal}")
        if status != "all":
            filters.append(f"status={status}")
        return f"(no feedback matching {', '.join(filters) or 'any'})"
    entries.reverse()
    entries = entries[:limit]
    lines = [f"Feedback ({len(entries)} entries, newest first):\n"]
    for e in entries:
        ts = e.get("ts", "?")[:19]
        lines.append(
            f"[{ts}] {e.get('signal','?')}/{e.get('severity','?')} "
            f"on {e.get('tool','?')}"
        )
        lines.append(f"  {e.get('summary','')}")
        if e.get("context"):
            lines.append(f"  context: {e['context']}")
        if e.get("query"):
            lines.append(f"  query: {e['query']}")
        if e.get("mod"):
            lines.append(f"  mod: {e['mod']}")
        if e.get("session_task"):
            lines.append(f"  task: {e['session_task']}")
        if e.get("resolved"):
            r = e["resolved"]
            lines.append(f"  RESOLVED {r.get('on', '?')}: {r.get('note', '')}")
        lines.append("")
    return "\n".join(lines)


@mcp.tool()
def pdx_feedback_resolve(ts: str, note: str) -> str:
    """Mark feedback entries resolved. ts: the timestamp that pdx_feedback_report
    prints for the entry (a prefix is enough, e.g. '2026-09-29T18:18'). note:
    what fixed it (tool and commit), or why no change was made. Every entry
    whose timestamp starts with `ts` is marked; nothing else changes."""
    if not ts or not note:
        return "error: ts and note are both required"
    if not FEEDBACK_PATH.exists():
        return "(no feedback recorded yet)"
    today = datetime.now(timezone.utc).date().isoformat()
    lines = FEEDBACK_PATH.read_text(encoding="utf-8").splitlines()
    out, marked = [], 0
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            out.append(line)
            continue
        if entry.get("ts", "").startswith(ts):
            entry["resolved"] = {"on": today, "note": note}
            marked += 1
        out.append(json.dumps(entry, ensure_ascii=False))
    if not marked:
        return f"(no feedback entry has a timestamp starting with {ts})"
    tmp = FEEDBACK_PATH.with_suffix(".jsonl.tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    tmp.replace(FEEDBACK_PATH)
    return f"Marked {marked} entr{'y' if marked == 1 else 'ies'} resolved"


if __name__ == "__main__":
    mcp.run()
