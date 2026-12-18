---
name: setup-extras
description: Walk the operator through the workspace's optional extras in conversation, so they never need a terminal for them - importing their AI chats (and drafting their profile, ethics and writing style from them), phone notifications, the safety mode, their paper corpus, using sessions from their phone, the backlog, tech watch, and the eval harness's judges. Use when they ask what else can be set up, ask to set one of these up, or the session start mentions the optional extras.
background: false
---

# Setting up the extras in conversation

`python3 setup.py --more` offers these as a terminal menu. Many people would rather just talk, so you do the same here,
one extra at a time, in plain words. The main setup (the three profile questions) is in CLAUDE.md, not here.

**How to go about it**
- If they asked in general ("what else can you set up?"), list the extras by their short names (the bold words
  below), on one line: import AI chats, phone notifications, safety mode, paper library, phone access, usage backlog,
  tech watch, eval judges. Leave out usage backlog and eval judges when there's no `ai-welfare-eval-harness` folder beside
  this one (a folder the advocacy plugin set up never has one): both need it, as `python3 setup.py --more` knows.
  Ask which they'd like, and explain one only when they ask about it or pick it. Don't push
  any; all are optional, and most people need none of them at first.
- For the one they pick: say in a sentence or two what it does, what it costs (usage, money, privacy) and how to undo
  it, then do it after their yes. Run commands yourself where the item says so, and tell them which command and why.
  Where something has to be typed by them (a key, a password, a slash command), say exactly what to type and where.
- Hard constraints still apply: anything recurring needs their yes after you've said what it does and costs (2); you
  never see secret values (3); changes to `.claude/` and the other protected folders need their yes (4).
- In a cloud session (claude.ai/code), skip what the item says doesn't work there, and save afterwards as CLAUDE.md
  says.
- When you're done, mark the menu as seen so the session start stops mentioning it: write `{"status": "done"}` to
  `my/.more-setup.json`.

## The extras

1. **Import AI chats.** Their ChatGPT, Claude or Gemini chat history (or memory and notes) comes in, and you draft
   their own files from it: the profile (cause area, who they are, what they want help with), their ethics file,
   their writing-style notes and the memory, each shown to them before saving. Use the `/import-context` skill: it
   says how they download their history, how you bring it in, and how to draft each file.

2. **Phone notifications** (for follow-ups). Every few days, a short list of what's waiting on them, through the free
   ntfy app. Each brief is built from their task list alone (free), or is one read-only run (Sonnet, capped at $0.50)
   that also looks at what changed. Not in the cloud without a scheduled task (README, "Scheduled follow-up briefs").
   - After their yes: `python3 scripts/notify.py --setup`. It prints how to install the app and their private topic
     name. Show them those steps; the topic works like a password, so never copy it into a file, draft or message.
   - Once they've subscribed: `python3 scripts/notify.py --test`, and ask whether it arrived.
   - Ask what each follow-up should be based on: their task list only (what sessions left for them to do, in
     `workspace/tasks/current.md`; free, no Claude run), or the task list plus a look at what changed (the read-only
     run). Save the answer as `"followups_source": "tasks"` or `"both"` in `my/notify.json`.
   - The follow-ups' schedule is recurring: ask how many days apart (3 if they don't mind), then, after their yes,
     `python3 scripts/followups.py schedule on --days <N>`. Off again: `python3 scripts/followups.py schedule off`.

3. **Safety mode**: casual (the default) or hardened. Casual is fine for most people. Hardened adds strict rules, a
   preflight check, run logs and a Docker container for analysis code; it needs Linux, macOS or WSL2, never native
   Windows or the cloud. README, "Two modes", has the detail; give them the short version.
   - Switching changes `.claude/settings.local.json` (constraint 4: ask). After their yes:
     `python3 setup.py --hardened` (or `--casual`). Its output may list a line to add to their user settings
     (`~/.claude/settings.json`) for the strict network limit: show it, and add it only after their yes. The new mode
     takes effect from the next session.

4. **Paper library** (their corpus). Papers you can read and quote exactly, in `workspace/corpus/`. Two ways:
   - `/add-papers`: you find open-access papers on a topic they name, they pick, you add them.
   - From Zotero: they export a collection (right-click it, Export Collection, BibTeX, tick "Export Files") and tell
     you the folder; then `python3 scripts/import_zotero.py <folder>`.

5. **Phone access** (using a session from their phone). They type `/remote-control` (or `/rc`) in a session, then follow and steer it
   from the Claude app or claude.ai/code. To have it on in every session, `"remoteControlAtStartup": true` goes in
   their user settings (`~/.claude/settings.json`; it applies to all their Claude Code projects): add it only after
   their yes, keeping everything else in the file. Not needed in the cloud, where sessions are on claude.ai already.

6. **Usage backlog** (for leftover weekly usage). Ideas and unfinished work go on a list; near the end of each weekly usage
   cycle, if usage is left, they run one by one in unattended sessions that can't send or post anything, and results
   wait in `workspace/backlog/results/`. Not in the cloud. README, "A backlog for leftover usage", has the detail.
   - Ask two things: may you add ideas yourself, or only suggest them; and which hours they usually don't use Claude
     with the computer on (runs start only then; any hour is fine too).
   - Write `my/backlog.md` from `templates/backlog.md` with their answers (`**Claude adds items:** yes` or
     `suggest only`; `**Quiet hours:** 22:00-06:00` or empty).
   - The hourly check is recurring: after their yes, `python3 scripts/backlog.py schedule on`.
     `python3 scripts/backlog.py status` shows the settings.

7. **Tech watch** (on their own computer). Not recommended: the maintainer runs it and ships what suits everyone, and
   running it yourself costs roughly $10-25 a month plus $10-40 per tested change. If they still want it, use the
   `/techwatch` skill.

8. **Eval judges**: the eval harness's outside judges (ChatGPT and Gemini, for testing their own changes to the
   workspace). Only
   for people who change the workspace themselves. It needs a terminal, because they paste API keys, which you must
   never see: tell them to open a terminal in this folder and run `python3 setup.py --more`, then pick item 8.

If they ask about something that isn't here (connecting their email, a reference manager or a cloud drive), that's
the `/connect` skill. Their own ethics file is `/my-ethics`.
