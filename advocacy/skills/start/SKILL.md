---
name: start
description: Set up the advocacy workspace (a research, writing and fact-checking assistant for people working on the welfare of animals, digital minds and other neglected beings) in the current folder. Use when the person asks to set up or start the advocacy workspace, or wants help with advocacy work in an empty folder.
background: false
---

# Setting up the advocacy workspace in this folder

This downloads the workspace from GitHub into the folder this session is in, where it then works like a downloaded
copy: its own instructions, ask-first rules and hooks load from there, in a new session. No git needed.

1. **Check the folder.** It should be empty or new, and somewhere the person will find again (for example a folder
   called "Advocacy" in their Documents). If it holds other files (their Documents folder, say), offer to make a new
   folder `Advocacy` inside it and set up there: use that folder's full path in step 3, and in step 4 tell them to
   open that folder in the new session. If it looks like another project, ask before anything. Never set it up in
   their home folder itself. **A temporary folder** (the Claude app's "Start from scratch" without a folder gives the
   session a scratch folder that is deleted with the session; the app tells you when that's the case): ask where the
   workspace should live, suggesting `Advocacy` in their Documents, make that folder, and use its full path in step
   3. If you have a tool to move this session to another folder (in the app, `change_directory`), move there too;
   the app then asks them to trust the folder, and they should say yes.
2. **Check Python.** The workspace's hooks run `python3`. Run `python3 --version`. If that fails, or the version is
   below 3.10: on Windows, offer to install Python with `winget install -e --id Python.Python.3.13 --scope user`
   (after their yes) and then make the `python3` command, as the repository's `install.ps1` does (copy
   `python.exe` to `python3.exe` in the same folder, and put that folder first on their user PATH). The new PATH
   only reaches programs started afterwards, so in this session use `python3.exe`'s full path in step 3, and in step
   4 tell them to quit the Claude app completely (including from the system tray) and open it again before the new
   session, or the workspace's hooks won't find `python3`. If Python is installed for all users (under Program
   Files), the copy needs administrator rights: offer the per-user winget install above instead, and make
   `python3.exe` in its folder (`%LOCALAPPDATA%\Programs\Python\Python3*`). On a Mac, point them to python.org's macOS installer; on
   Linux, `sudo apt install python3` (they type it themselves: it asks for their password). Then continue.
3. **Tell them in two lines what happens**: the workspace (about 1 MB) is downloaded from GitHub into this folder
   and set up; nothing about them is sent anywhere, and their work stays on their computer. Then run, outside the
   sandbox (it downloads and writes the workspace's settings folder, which the sandbox protects):

       python3 "${CLAUDE_PLUGIN_ROOT}/scripts/workspace_sync.py" install "<this folder's full path>"

   If `${CLAUDE_PLUGIN_ROOT}` isn't filled in above, find the plugin's copy with
   `ls -d ~/.claude/plugins/cache/*/advocacy/*/scripts/workspace_sync.py` (on Windows, the same under
   `%USERPROFILE%\.claude\plugins\cache`) and use the newest one.
4. **Then tell them, briefly:** it's set up; start a new session in this folder so the workspace's instructions and
   safety rules load (in the Claude app: **+ New**, then under **Start from scratch** pick this folder, or **Open a folder**; in a terminal, /exit then `claude`); in
   that session Claude asks three short questions about their work and offers the optional extras. When a new
   version is published, Claude offers it at the start of a session (it checks at most once a day).

Don't start on an advocacy task in this session: the workspace's rules (nothing goes out without their OK, fact
checks, their ethics) only load in the new one.
