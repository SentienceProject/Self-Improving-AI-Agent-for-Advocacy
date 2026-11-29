#!/usr/bin/env python3
"""PreToolUse hook (hardened mode): keep Read, Grep and Glob out of eval runs' Claude Code transcripts, and ask the
person before reading the maintainer's.

~/.claude/projects/ holds a folder of session transcripts per project folder. scripts/transcript_rules.py sorts
them: eval runs are refused (they show eval tasks, judge notes and earlier attempts); the maintainer's sessions (the
eval harness folder, the repository's root, and my/transcripts.json "ask") need the person's OK each time;
everything else, this workspace's own sessions and other workspaces included, is readable. Bash is covered
separately, by the hardened layer's sandbox (it may read only the readable folders that existed at the last
setup.py run).

A Grep or Glob that starts at ~/.claude/projects or above it (~, ~/.claude, /) is refused, since it would search the
eval runs too: search one project's folder instead. Symlinks are followed first. Fails closed: any error exits 2,
which blocks the call; the layer also sets "onFailure": "block". Never allows anything other rules refuse.
"""
import json
import os
import re
import sys
from pathlib import Path

BLOCKED = 2
GLOB_CHARS = re.compile(r"[*?\[{]")
DENY = ("Refused: {path} is an eval run's Claude Code transcript (~/.claude/projects/), which hardened sessions "
        "don't read: it would show the eval tasks.")
ASK = ("{path} is the maintainer's Claude Code transcript, which can hold eval tasks. Reading it needs the person's "
       "OK.")
WIDE = ("Refused: a {tool} starting at {path} would also search eval runs' Claude Code transcripts "
        "(~/.claude/projects/), which hardened sessions don't read. Search one project's folder instead.")


def literal_root(s):
    """The part of a path or glob before its first wildcard, cut back to a whole folder name."""
    m = GLOB_CHARS.search(s)
    if not m:
        return s
    head = s[:m.start()]
    return head[:head.rfind("/") + 1] if "/" in head else ""


def check(data, T):
    """(decision, reason) for this call: ("deny"|"ask", why), or None to leave it to the other rules."""
    tool, inp = data.get("tool_name"), data.get("tool_input") or {}
    if tool not in ("Read", "Grep", "Glob"):
        return None
    projects = T.projects_dir()
    workspace = Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()).resolve()
    r = T.rules(workspace)
    own = None
    t = data.get("transcript_path")
    if t:
        tp = Path(os.path.realpath(os.path.expanduser(t)))
        if tp.is_relative_to(projects) and tp != projects:
            own = tp.relative_to(projects).parts[0]
    cwd = Path(data.get("cwd") or os.getcwd())
    if tool == "Read":
        paths = [inp.get("file_path") or ""]
    else:
        paths = [inp.get("path") or "."]
        if tool == "Glob" and inp.get("pattern"):
            paths.append(os.path.join(inp.get("path") or ".", literal_root(inp["pattern"])) or ".")
    worst = None
    for raw in paths:
        if not raw:
            continue
        p = Path(os.path.expanduser(raw))
        p = Path(os.path.realpath(p if p.is_absolute() else cwd / p))
        if p.is_relative_to(projects) and p != projects:
            parts = p.relative_to(projects).parts
            if r[1] and parts[0] == r[1] and len(parts) > 1 and parts[1] == "memory":
                continue   # the repository's shared auto-memory
            k = T.kind(parts[0], own=own, r=r)
            if k == "deny":
                return "deny", DENY.format(path=raw)
            if k == "ask":
                worst = ("ask", ASK.format(path=raw))
        elif projects.is_relative_to(p) and tool != "Read":
            return "deny", WIDE.format(tool=tool, path=raw)
    return worst


def main():
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
        import transcript_rules as T
        result = check(json.loads(sys.stdin.read() or "{}"), T)
    except Exception as e:   # noqa: BLE001  (whatever went wrong, refuse rather than let the call through)
        print(f"transcript_guard couldn't check this call ({type(e).__name__}: {e}), so it's refused. "
              "Ask the person to look at .claude/hooks/transcript_guard.py.", file=sys.stderr)
        return BLOCKED
    if result:
        decision, why = result
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                                 "permissionDecisionReason": why}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
