# Advocacy workspace plugin

The whole [Self-Improving AI Agent for Advocacy](../README.md) workspace, installed as a Claude Code plugin: no
terminal, no git. You add the plugin once, open an empty folder, and Claude sets the workspace up there. After that,
the folder works exactly like a downloaded workspace, with its instructions, ask-first rules (nothing is sent
without your OK), helpers, fact-checking and your own files. When a new version is published, Claude offers it at
the start of a session.

**New, and not yet tested in the desktop app's interface.** It's tested in Claude Code in a terminal, where the
desktop app's Code tab runs the same plugins. Please open an issue if something doesn't work.

## Install

You need a Claude Pro plan (or higher), the [Claude desktop app](https://claude.com/download) or Claude Code, and
Python 3.10 or newer (on a Mac or Linux it's usually there already; on Windows, Claude offers to install it).

**In the Claude desktop app:** open the plugin settings (Customize, then Plugins, or the **+** beside the message
box, then Plugins), choose to add a marketplace, and enter `SentienceProject/Self-Improving-AI-Agent-for-Advocacy`.
Then install **Advocacy workspace** from it.

**In Claude Code in a terminal:**

    /plugin install advocacy --marketplace SentienceProject/Self-Improving-AI-Agent-for-Advocacy

(On older versions: `/plugin marketplace add SentienceProject/Self-Improving-AI-Agent-for-Advocacy`, then
`/plugin install advocacy@sentience-project`.)

## Use

1. Make an empty folder somewhere you'll find it again, such as `Advocacy` in your Documents.
2. Start a session in it (in the desktop app's Code tab, choose that folder) and say hello, or type
   `/advocacy:start` (on Windows, type that the first time: until Python's `python3` command exists, the plugin
   can't notice the empty folder). Claude checks Python, downloads the workspace (about 1 MB) into the folder and
   sets it up.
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
  workspace's ask-first rules and hooks) isn't documented, so use the desktop app's Code tab or Claude Code for now.
- Hardened mode, tech watch and the eval harness are there as in any download; they're for people who want them.

Tests: `python3 -m unittest discover -s tests` in this folder.
