# Advocacy workspace plugin

The whole [Self-Improving AI Agent for Advocacy](../README.md) workspace, installed as a Claude Code plugin: no
terminal, no git. You add the plugin once, open an empty folder, and Claude sets the workspace up there. After that,
the folder works exactly like a downloaded workspace, with its instructions, ask-first rules (nothing is sent
without your OK), helpers, fact-checking and your own files. When a new version is published, Claude offers it at
the start of a session.

Tried by the maintainer in the Claude app on Windows; please open an issue if something doesn't work for you.

## Install

You need a Claude Pro plan (or higher) and the [Claude app](https://claude.com/download) on your computer (Mac or
Windows), or Claude Code in a terminal (the way to go on Linux). The workspace's helpers use Python 3.10 or newer; if it's
missing, Claude offers to install it.

**In the Claude app:** click the **</>** button at the top of the side panel to switch to Claude Code
([picture](../docs/images/code-button.png)). Click **Explore** in the side panel, then the black **Add** button to the
right of the search bar, and choose **Add marketplace**, then **Add from a repository**. Paste
`SentienceProject/Self-Improving-AI-Agent-for-Advocacy` and click **Sync**. The app opens the new marketplace: click
**Add to this computer** next to **Advocacy workspace**, and **Continue** when it says the plugin may run code.

**In Claude Code in a terminal:**

    /plugin install advocacy --marketplace SentienceProject/Self-Improving-AI-Agent-for-Advocacy

(On older versions: `/plugin marketplace add SentienceProject/Self-Improving-AI-Agent-for-Advocacy`, then
`/plugin install advocacy@sentience-project`.)

## Use

1. In the app, click **+ New**, then **Start from scratch** below the message box
   ([picture](../docs/images/open-a-folder.png)). (Or open a new, empty folder with **Open a folder**; in a terminal,
   run `claude` in one.)
2. Type *Please set up the advocacy workspace* (or `/advocacy:start`). Claude checks Python, makes a folder for your
   work (`Advocacy` in your Documents, unless you choose another), downloads the workspace (about 1 MB) into it and
   sets it up. When the app asks whether to trust the folder, say yes.
3. Start a new session in the same folder. Claude asks three short questions about your work, offers the optional
   extras, and you're ready.

Updates: Claude checks once a day and asks before updating (`/advocacy:update` any time). Your `my/` and
`workspace/` folders are never touched; files you changed yourself are saved in `.advocacy-backups/` first.

## How it works, and what it doesn't do

- The plugin is small: two skills (`start`, `update`), a start-up hook and `scripts/workspace_sync.py`. The workspace
  itself is downloaded from this repository on GitHub (only its `ai-welfare-workspace/` folder is written to disk),
  so the plugin never falls behind it. GitHub is the only site contacted, with a generic name and nothing about you.
- The plugin is on in every folder you open, so its hook stays silent except in an empty folder (one line telling
  Claude it can offer the workspace) and in a workspace it set up (the once-a-day update check). It adds nothing
  to your other projects.
- **Cowork** accepts the same plugin format, but whether Cowork applies a folder's own Claude Code settings (the
  workspace's ask-first rules and hooks) isn't documented, so use Claude Code (in the Claude app or a terminal) for now.
- Hardened mode, tech watch and the eval harness are there as in any download; they're for people who want them.

Tests: `python3 -m unittest discover -s tests` in this folder.
