#!/usr/bin/env python3
"""The plugin's SessionStart hook. The plugin is on in every folder the person opens, so this stays silent except in
two kinds of folder:

- an empty folder (dotfiles aside): Claude is told, in one line, that it can set the advocacy workspace up there
  (the plugin's `start` skill), so someone who picked a new folder and said hello gets offered it;
- a folder the plugin set up (it has .advocacy-plugin.json) when a newer version has been published on GitHub
  (checked at most once a day, 5-second limit): Claude is told to offer the update.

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


def checked_recently(folder):
    """True if this folder was checked for updates in the last 20 hours; records this check otherwise. Keeps the
    hook to one small request to GitHub a day."""
    data = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or (Path.home() / ".claude" / "advocacy-plugin"))
    f = data / "update-checks.json"
    try:
        seen = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    key = str(folder)
    if time.time() - seen.get(key, 0) < 20 * 3600:
        return True
    seen[key] = time.time()
    data.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(seen), encoding="utf-8")
    return False


def note(folder):
    sync = HERE / "workspace_sync.py"
    if (folder / ".advocacy-plugin.json").exists():
        if checked_recently(folder):
            return None
        import workspace_sync as W
        st = W.status(folder, quiet=True, timeout=5)
        if not st or not st[1]:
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


def main():
    if headless():
        return
    folder = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
    text = note(folder)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))


if __name__ == "__main__":
    try:
        sys.stdin.read()
        main()
    except Exception:
        pass
    sys.exit(0)
