#!/usr/bin/env python3
"""The plugin's SessionStart hook. The plugin is on in every folder the person opens, so this stays silent except in
two kinds of folder:

- an empty folder (dotfiles aside): Claude is told, in one line, that it can set the advocacy workspace up there
  (the plugin's `start` skill), so someone who picked a new folder and said hello gets offered it;
- a folder the plugin set up (it has .advocacy-plugin.json) when a newer version has been published on GitHub
  (checked at most once a day, 5-second limit): Claude is told to offer the update, and once more after the first
  /clear that day, which wipes the offer from its context.

Never in headless runs (claude -p, the workspace's own backlog and eval runs). Never blocks or fails a session.
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def headless():
    return bool(os.environ.get("AI_WELFARE_EVAL") or os.environ.get("AI_WELFARE_BACKLOG_RUN")
                or os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli")


def empty(folder):
    try:
        return not any(not p.name.startswith(".") for p in folder.iterdir())
    except OSError:
        return False


def last_check(folder, owed=None):
    """None if this folder wasn't checked for updates in the last 20 hours (this check is then recorded, which keeps
    the hook to one small request to GitHub a day); otherwise whether one more offer is owed: that check found a
    newer version, and the installed one is still the same. owed=True or False records that."""
    data = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or (Path.home() / ".claude" / "advocacy-plugin"))
    f = data / "update-checks.json"
    try:
        seen = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    key, installed = str(folder), json.loads((folder / ".advocacy-plugin.json").read_text(encoding="utf-8")).get("id")
    if owed is None and time.time() - seen.get(key, 0) < 20 * 3600:
        return bool(installed) and seen.get(key + " owed") == installed
    seen[key + " owed"] = installed if owed else None
    if owed is None:
        seen[key] = time.time()
    data.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(seen), encoding="utf-8")
    return None


def note(folder, cleared=False):
    sync = HERE / "workspace_sync.py"
    if (folder / ".advocacy-plugin.json").exists():
        waiting = last_check(folder)
        if waiting is None:
            import workspace_sync as W
            st = W.status(folder, quiet=True, timeout=5)
            waiting = bool(st and st[1])
            if waiting:
                last_check(folder, owed=True)
        elif waiting and cleared:   # offered at a session start today; /clear wiped that, so once more
            last_check(folder, owed=False)
        else:
            waiting = False
        if not waiting:
            return None
        return ("A newer version of the advocacy workspace in this folder has been published. Near the start of "
                "your first reply, ask the person in one line whether to update now (their my/ and workspace/ "
                f"folders aren't touched). If yes, run  python3 \"{sync.as_posix()}\" update \"{folder.as_posix()}\""
                "  outside the sandbox (it downloads from GitHub and rewrites the workspace's own files), tell them "
                "in a few lines what it printed, and that the update loads in their next session. If they say no, "
                "don't ask again this session.")
    if empty(folder):
        return ("The advocacy plugin is installed and this folder is empty. If the person wants help with advocacy "
                "work (or just says hello and seems to be starting out), offer in one line to set up the advocacy "
                "workspace here: the plugin's start skill does it. Otherwise ignore this.")
    return None


def main(cleared):
    if headless():
        return
    folder = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
    text = note(folder, cleared)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))


if __name__ == "__main__":
    try:
        main('"source":"clear"' in sys.stdin.read().replace(" ", ""))   # SessionStart's input says what started it
    except Exception:
        pass
    sys.exit(0)
