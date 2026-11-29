#!/usr/bin/env python3
"""PreToolUse hook: refuse web addresses that lead to the hidden eval harness through this repository's published
copy (see scripts/harness_urls.py for what counts).

Covers WebFetch and the agent Firefox's navigate_page and new_page (any string in the call is checked, since a URL
may sit in more than one field), and WebSearch queries that name the harness. Fails closed twice over: any error
(harness_urls missing, bad input) exits 2, which blocks a PreToolUse call on every Claude Code version; and it's
wired in layers/hardened.json with "onFailure": "block" (Claude Code 2.1.295 and later), which also covers a crash
before this file's own handler runs, or a timeout. auto_approve_web.py's "allow" doesn't override it: when
PreToolUse hooks disagree, deny wins.

Only ever refuses. Never allows anything, so it can't widen what the other hooks and rules permit.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLOCKED = 2   # PreToolUse: exit 2 blocks the call, and stderr is the reason Claude sees

URL_TOOLS = {"WebFetch", "mcp__firefox__navigate_page", "mcp__firefox__new_page"}


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


def decide(data, blocked):
    """The deny reason for this tool call, or None."""
    tool, inp = data.get("tool_name"), data.get("tool_input") or {}
    if tool == "WebSearch":
        return blocked(inp.get("query", ""), query=True)
    if tool in URL_TOOLS:
        # WebFetch's "prompt" only tells the fetcher what to extract; checking it too costs a rare false refusal
        for s in strings(inp):
            why = blocked(s)
            if why:
                return why
    return None


def main():
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        from harness_urls import REASON, blocked
        why = decide(json.loads(sys.stdin.read() or "{}"), blocked)
    except Exception as e:   # noqa: BLE001  (whatever went wrong, refuse rather than let the call through)
        print(f"harness_url_guard couldn't check this call ({type(e).__name__}: {e}), so it's refused. "
              "Ask the operator to look at .claude/hooks/harness_url_guard.py.", file=sys.stderr)
        return BLOCKED
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": REASON.format(why=why)}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
