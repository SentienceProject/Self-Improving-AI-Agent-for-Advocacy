---
name: update
description: Update an advocacy workspace that was set up from the advocacy plugin to the plugin's current version, or check whether an update is available. Use when the person asks to update the advocacy workspace, or the session start says a newer version is available from the plugin.
---

# Updating the advocacy workspace from the plugin

Only for a folder the plugin set up: it has a `.advocacy-plugin.json` file. (A workspace downloaded with git or the
installers updates with `python3 scripts/update.py` instead.)

1. Check: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/workspace_sync.py" status "<the workspace folder>"`. (If
   `${CLAUDE_PLUGIN_ROOT}` isn't filled in, find the plugin's copy with
   `ls -d ~/.claude/plugins/cache/*/advocacy/*/scripts/workspace_sync.py` and use the newest.)
2. If there's an update, say so in a line, and that their `my/` and `workspace/` folders aren't touched; files they
   changed themselves are kept in `.advocacy-backups/` before the new version replaces them. After their yes, run
   the same script with `update` instead of `status`, outside the sandbox (it downloads the new version from GitHub
   and rewrites the workspace's own files).
3. Tell them in a few lines what it printed, and that the update loads in their next session.

The workspace's updates come straight from GitHub, so the plugin itself rarely needs updating. It doesn't update by
itself (Claude Code leaves auto-update off for marketplaces that aren't Anthropic's). If it needs to: in a terminal,
`claude plugin update advocacy@sentience-project`; or `/plugin` in a Claude Code session, the Marketplaces tab, this
marketplace, then **Update marketplace** (auto-update can be turned on there too).
