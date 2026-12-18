#!/usr/bin/env python3
"""Run a workspace script every hour on this computer: cron (Linux, WSL), launchd (macOS) or Task Scheduler
(Windows). Used by scripts/cloud_sync.py; the same pattern as followups.py's and backlog.py's own schedule code.

    from scheduler import hourly
    hourly("on" | "off" | "status", name="cloud-sync", args=["scripts/cloud_sync.py"], log=Path(...), minute=11)

Each entry is tagged with the name and this workspace's folder, so copies of the workspace on one computer don't
replace each other's entries.
"""
import hashlib
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

WS = Path(__file__).resolve().parent.parent
KEY = hashlib.sha256(WS.as_posix().encode()).hexdigest()[:8]


def _path_env():
    claude = shutil.which("claude")
    return f"{Path(claude).parent if claude else '/usr/local/bin'}:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin"


# A Windows .cmd file: cmd.exe reads it in the console's code page, so switch to UTF-8 first (paths like
# C:\Users\José), and double any % in a path (cmd would read %x% as a variable).
CMD_HEAD = "@echo off\r\nchcp 65001 >nul\r\n"


def cmd_quote(s):
    return '"' + str(s).replace("%", "%%") + '"'


def hourly(action, name, args, log, minute=0, label=None):
    """Turn an hourly run of `python3 <args>` (run in the workspace folder) on or off, or print its status.
    Returns 0 on success."""
    label = label or name
    py = sys.executable
    script = [(WS / args[0]).as_posix(), *args[1:]]
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        plist = Path.home() / "Library" / "LaunchAgents" / f"org.welfare-workspace.{name}.{KEY}.plist"
        if action == "on":
            plist.parent.mkdir(parents=True, exist_ok=True)
            argv = "".join(f"<string>{a}</string>" for a in [py, *script])
            plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{plist.stem}</string>
  <key>ProgramArguments</key><array>{argv}</array>
  <key>WorkingDirectory</key><string>{WS.as_posix()}</string>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>{_path_env()}</string></dict>
  <key>StartInterval</key><integer>3600</integer>
  <key>StandardOutPath</key><string>{log.as_posix()}</string>
  <key>StandardErrorPath</key><string>{log.as_posix()}</string>
</dict></plist>
""", encoding="utf-8")
            subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
            subprocess.run(["launchctl", "load", "-w", str(plist)], check=False)
            print(f"{label}: runs hourly with launchd while your Mac is awake.")
        elif action == "off":
            subprocess.run(["launchctl", "unload", "-w", str(plist)], capture_output=True)
            plist.unlink(missing_ok=True)
            print(f"{label}: unscheduled.")
        else:
            print(f"{label}: " + ("scheduled (launchd)" if plist.exists() else "not scheduled"))
        return 0
    if os.name == "nt":
        task = f"{name}-{KEY}"
        if action == "on":
            runner = log.parent / f".{name}-run.cmd"     # keeps schtasks' /TR short and free of nested quotes
            runner.write_text(f"{CMD_HEAD}cd /d {cmd_quote(WS)}\r\n{cmd_quote(py)} "
                              + " ".join(cmd_quote(a) for a in script) + f" >> {cmd_quote(log)} 2>&1\r\n",
                              encoding="utf-8")
            r = subprocess.run(["schtasks", "/Create", "/F", "/SC", "HOURLY", "/TN", task, "/TR", f'"{runner}"'],
                               capture_output=True, text=True)
            print(f"{label}: runs hourly with Task Scheduler ({task})." if r.returncode == 0
                  else f"Task Scheduler refused: {(r.stderr or r.stdout).strip()}")
            return r.returncode
        if action == "off":
            subprocess.run(["schtasks", "/Delete", "/F", "/TN", task], capture_output=True)
            print(f"{label}: unscheduled.")
        else:
            q = subprocess.run(["schtasks", "/Query", "/TN", task], capture_output=True).returncode == 0
            print(f"{label}: " + ("scheduled (Task Scheduler)" if q else "not scheduled"))
        return 0
    if not shutil.which("crontab"):
        print("No `crontab` command here. Install cron (e.g. sudo apt install cron), then try again.")
        return 1
    tag = f"# {name}:{WS.as_posix()}"
    cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
    keep = [ln for ln in cur.splitlines() if not ln.endswith(tag)]
    if action == "status":
        print(f"{label}: " + ("scheduled (cron)" if len(keep) < len(cur.splitlines()) else "not scheduled"))
        return 0
    if action == "on":
        q = shlex.quote
        keep.append(f"{minute} * * * * cd {q(WS.as_posix())} && PATH={q(_path_env())} {q(py)} "
                    + " ".join(q(a) for a in script) + f" >> {q(log.as_posix())} 2>&1 {tag}")
    subprocess.run(["crontab", "-"], input="\n".join(keep) + "\n", text=True, check=True)
    print(f"{label}: runs hourly with cron." if action == "on" else f"{label}: unscheduled.")
    if action == "on" and subprocess.run(["pgrep", "-x", "cron"], capture_output=True).returncode != 0:
        print("Note: the cron service doesn't seem to be running. On WSL: sudo service cron start "
              "(or enable systemd so it starts by itself).")
    return 0
