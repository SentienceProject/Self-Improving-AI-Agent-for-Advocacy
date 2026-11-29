#!/usr/bin/env python3
"""PreToolUse hook (hardened mode): keep Read, Grep and Glob out of other projects' Claude Code transcripts.

~/.claude/projects/ holds a folder of session transcripts per project folder. Other projects' folders can hold eval
tasks and judge notes (the harness's runs, the maintainer's sessions), key-shaped strings and other private text,
so a hardened session may read only:
  - its own project folder: the one holding this session's transcript (its tool results and its auto-memory), and
  - memory/ of the folder named after the git repository around the workspace, where Claude Code may keep the
    repository's shared auto-memory.
Bash is covered separately, by the hardened layer's sandbox (denyRead ~/.claude/projects, allowRead these two).

Refused: a path that leads into any other folder there (symlinks are followed first), and a Grep or Glob that
starts above ~/.claude/projects (in ~, ~/.claude or /), since it would search every project's transcripts. Fails
closed: any error exits 2, which blocks the call; the layer also sets "onFailure": "block". Only ever refuses.
"""
import json
import os
import re
import sys
from pathlib import Path

BLOCKED = 2
GLOB_CHARS = re.compile(r"[*?\[{]")
REASON = ("Refused: {path} is in another project's Claude Code transcripts (~/.claude/projects/), which hardened "
          "sessions don't read. This session's own folder there is fine. If you need something from elsewhere, ask "
          "the person.")
WIDE = ("Refused: a {tool} starting at {path} would also search every other project's Claude Code transcripts "
        "(~/.claude/projects/), which hardened sessions don't read. Search a narrower folder.")


def folder_name(path):
    """Claude Code's name for a project folder in ~/.claude/projects/: every character that isn't a letter or digit
    becomes "-" (/home/a/ws -> -home-a-ws)."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def git_root(start):
    for d in (start, *start.parents):
        if (d / ".git").exists():
            return d
    return None


def allowed(data, projects):
    """The folders under projects this session may read."""
    out = []
    t = data.get("transcript_path")
    if t:
        p = Path(os.path.realpath(os.path.expanduser(t)))
        if p.is_relative_to(projects) and p != projects:
            out.append(projects / p.relative_to(projects).parts[0])
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()).resolve()
    out.append(projects / folder_name(project))
    root = git_root(project)
    if root:
        out.append(projects / folder_name(root) / "memory")
    return out


def literal_root(s):
    """The part of a path or glob before its first wildcard, cut back to a whole folder name."""
    m = GLOB_CHARS.search(s)
    if not m:
        return s
    head = s[:m.start()]
    return head[:head.rfind("/") + 1] if "/" in head else ""


def check(data):
    """The deny reason for this call, or None."""
    tool, inp = data.get("tool_name"), data.get("tool_input") or {}
    if tool not in ("Read", "Grep", "Glob"):
        return None
    home = Path(os.path.expanduser("~"))
    projects = Path(os.path.realpath(home / ".claude" / "projects"))
    ok = allowed(data, projects)
    cwd = Path(data.get("cwd") or os.getcwd())
    if tool == "Read":
        paths = [inp.get("file_path") or ""]
    else:
        paths = [inp.get("path") or "."]
        if tool == "Glob" and inp.get("pattern"):
            paths.append(os.path.join(inp.get("path") or ".", literal_root(inp["pattern"])) or ".")
    for raw in paths:
        if not raw:
            continue
        p = Path(os.path.expanduser(raw))
        p = Path(os.path.realpath(p if p.is_absolute() else cwd / p))
        if p.is_relative_to(projects) and p != projects:
            if not any(p.is_relative_to(a) for a in ok):
                return REASON.format(path=raw)
        elif projects.is_relative_to(p) and tool != "Read":
            return WIDE.format(tool=tool, path=raw)
        elif p == projects:
            return WIDE.format(tool=tool, path=raw) if tool != "Read" else REASON.format(path=raw)
    return None


def main():
    try:
        why = check(json.loads(sys.stdin.read() or "{}"))
    except Exception as e:   # noqa: BLE001  (whatever went wrong, refuse rather than let the call through)
        print(f"transcript_guard couldn't check this call ({type(e).__name__}: {e}), so it's refused. "
              "Ask the person to look at .claude/hooks/transcript_guard.py.", file=sys.stderr)
        return BLOCKED
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": why}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
