# Advocacy workspace plugin

The whole [Self-Improving AI Agent for Advocacy](../README.md) workspace, installed as a Claude Code plugin: no
terminal, no git. You add the plugin once, open an empty folder, and Claude sets the workspace up there. After that,
the folder works exactly like a downloaded workspace, with its instructions, ask-first rules (nothing is sent
without your OK), helpers, fact-checking and your own files. When a new version is published, Claude offers it at
the start of a session.

Tried by the maintainer in the Claude app on Windows; please open an issue if something doesn't work for you.

## Install

You need a Claude Pro plan (or higher) and the [Claude app](https://claude.com/download) on your computer (Mac or
Windows; Linux in beta), or Claude Code in a terminal. The workspace's helpers use Python 3.10 or newer; if it's
missing, Claude offers to install it.

**In the Claude app:** click the **</>** button at the top of the side panel to switch to Claude Code
([picture](../docs/images/code-button.png)). Click **Plugins** in the side panel, then the black **Add** button to the
right of the search bar, and choose **Add marketplace**. Paste `SentienceProject/Self-Improving-AI-Agent-for-Advocacy`
and add it. Then click the new marketplace, and click **Add to this computer** next to **Advocacy workspace**.

**In Claude Code in a terminal:**

    /plugin install advocacy --marketplace SentienceProject/Self-Improving-AI-Agent-for-Advocacy

(On older versions: `/plugin marketplace add SentienceProject/Self-Improving-AI-Agent-for-Advocacy`, then
`/plugin install advocacy@sentience-project`.)

## Use

1. Open a new, empty folder: in the app, click **+ New**, then **Start from scratch** below the message box, then
   **Open a folder** ([picture](../docs/images/open-a-folder.png)); in the window that opens, click **New folder**
   (for example `Advocacy` in your Documents) and choose it. Already opened a folder with other files? Claude can
   make an `Advocacy` folder inside it instead.
2. Say hello, and say yes when Claude offers to set up the workspace (no offer? type `/advocacy:start`; that
   happens on Windows computers without Python). Claude checks Python, downloads the workspace (about 1 MB) into the
   folder and sets it up.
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
