# Changelog

Each release has a version number (in `VERSION`) and the Claude Code version it was tested with. `python3
scripts/update.py` shows you the new entries when you update. Numbers follow `major.minor.patch`: a new major
number means something you set up may need redoing, and the entry says what.

## Unreleased

- **Your task list.** Everything sessions leave for you to do now also goes into `workspace/tasks/current.md`, and
  moves to `done.md` when you say it's done (or tick it yourself; half done and "waiting on someone" work too).
  `python3 scripts/tasks.py list` shows it. Follow-up briefs can be built from this list alone, for free with no
  Claude run: setup asks, or set `"followups_source": "tasks"` in `my/notify.json`.
- **Shorter setup.** `python3 setup.py` now asks three questions (your cause, who you are, what you want help with)
  and nothing else. The rest is optional and waits for you: `python3 setup.py --more` shows a menu (bringing in other
  AI tools' history, phone notifications, the safety mode, your paper corpus, phone access, the backlog, tech watch,
  the eval harness's judges), and you pick by number. Setup lists them in a few words each and asks whether to set
  any up now; Claude offers the same list in your first session. Setup no longer sets up the eval harness's judges unless you
  pick them, and no longer asks about the action table (turn it on in `my/profile.md`). Already set up? Nothing
  changes for you.
- **Setup by conversation.** No terminal needed after downloading: open the folder in Claude and say hello. The
  first session sets itself up, and Claude welcomes you and asks about your work. A new skill, `setup-extras`, sets up
  each optional extra in conversation when you ask "what else can you set up?" (only the eval harness's judges still
  need a terminal).
- **Your files from your chats.** After you import your ChatGPT, Claude or Gemini history, `/import-context` now drafts
  your profile, your own ethics file, notes on your writing style (`my/voice-style.md`) and the memory from what you
  wrote there, and shows you each before saving. So you can skip setup's questions and `/my-ethics` if you import.
- **One-line installers.** `install.ps1` (Windows) and `install.sh` (macOS, Linux, WSL2), at the top of the
  repository, install what's missing (Claude Code, git, Python, and on Linux the sandbox's bubblewrap and socat),
  asking first, then download the workspace, run setup and offer to start Claude. On Windows the installer also makes
  the `python3` command work, which the hooks need and Python's Windows installer doesn't provide.
- **The desktop app first.** The READMEs and setup now suggest opening the workspace in the Claude desktop app's Code
  tab (the terminal still works the same). It isn't tested by the maintainer yet; reports welcome.
- **Updates without the terminal.** When the maintainer has published updates, Claude now offers to get them at the
  start of a session (at most once a day) and runs `scripts/update.py` after your yes. In hardened mode it gives you
  the line to type instead.
- **The workspace as a plugin.** The repository's marketplace now has `advocacy`, a Claude Code plugin that sets the
  workspace up in a folder you choose (downloaded from GitHub, no git or terminal needed) and offers updates once a
  day. A workspace set up that way updates through the plugin: `scripts/update.py` and the session-start update
  check leave it (and any git repository around it) alone. It's now the main way to start: the main README walks
  through it in the Claude app, button by button, with pictures, and the terminal installers are the alternative.
- **Ask-first rules in cloud sessions.** claude.ai/code runs sessions in auto mode, where the permission rules' own
  "ask" may not prompt (a pip install went through in testing). A new hook, `.claude/hooks/cloud_ask.py`, asks in
  their place there: sending and posting, `git push`, installs, edits to the instructions, `my/` and the scripts, and
  reading key files (with Grep and Glob too). It also catches the usual other ways of writing a command (`git -C x
  push`, `bash -c '...'`, `python3 -m pip`). On your own computer it does nothing.
- **Computer and cloud together.** `scripts/cloud_sync.py` keeps `my/` and `workspace/` on your computer in step
  with your private cloud copy (`init <URL>` once, then `schedule on` for hourly). It copies what changed on one side,
  keeps both versions when a file changed in both, never deletes outright, and touches nothing outside those two
  folders. `scripts/scheduler.py` holds the hourly-scheduling code it uses.
- **Scheduled follow-up briefs in the cloud.** `python3 scripts/cloud.py job followups` is for a claude.ai/code
  scheduled task (README, "Scheduled follow-up briefs"). It skips while your computer syncs and runs follow-ups
  itself, so briefs aren't written twice, and gives files their last commit's time first, so the brief sees what really changed.
- **Paper search by meaning.** `scripts/search_papers.py --source openalex-sem` searches OpenAlex by meaning
  rather than keywords, so `/add-papers` also finds papers that use other words for the topic ("model welfare",
  "digital minds", "moral patiency"). Paste a key paper's abstract as the query (up to 2,000 characters) to find
  work like it. It's part of `--source all`. Short, ambiguous queries can drift to loosely related papers.
- **Backlog: quiet hours and a question before the reset.** New settings in `my/backlog.md`: `Quiet hours:` (e.g.
  `00:00-06:00`; new items start only then, so runs don't take usage while you work), `Most of each 5-hour session
  (%):` (90 as before, now yours to change) and `Ask me the day before the reset:` (yes). The day before the reset
  you're told the plan, on your phone with buttons to use all the usage left now or skip the week, or at the next
  session start; `python3 scripts/backlog.py answer all|skip|normal` does the same. Existing settings files keep
  working: no quiet hours means any hour, as before.
- **Backlog: safer readings.** Quiet hours can be written `10pm-6am`, `0000-0600`, `1am to 5am` or `22h-6h`
  (setup turns them into `HH:MM-HH:MM`); quiet hours that can't be read now stop runs instead of meaning "any
  hour". An empty 5-hour window (nothing used in the last 5 hours, e.g. at night) now counts as 0% instead of
  making usage unreadable, in the backlog and in the eval harness. If paid extra usage is on, "use it all" isn't
  offered and keeps the normal caps, since the plan's limit wouldn't stop a run. Unclear quiet hours like "10-6"
  (10am or 10pm?) are refused instead of guessed. A reset time that has passed is ignored, and one worked out from
  the setting stays right in a week when the clocks change. Claude Code's saved login expires a few hours after it
  last ran, which made night-time usage readings fail; reading usage now renews it first (`claude auth status`,
  or else a one-line Haiku reply).
- **Backlog: one usage cap, watched during runs.** `Start below weekly usage` and `Stop at weekly usage` are now
  one setting, `Weekly usage cap (%):` (90): items start only below it, and usage is checked every two minutes while
  an item runs, which is stopped if usage reaches the cap (before, a run that started just under the line could go
  past it). A stopped item keeps its place for the next run. An older `my/backlog.md` keeps working: its `Stop at`
  value becomes the cap, and `Start below` is ignored.

- **Tech watch's new default: short scans 3 days a week.** A new `my/techwatch.md` now says `Scans: 3 days a week
  and weekly`: the weekly scan plus a short scan on three other days (roughly $10-25 of usage a month). Daily scans
  ran past the $45 monthly cap in a month with several prepared changes. `daily and weekly` and `weekly only` are
  still there, and your current setting is kept. New optional setting `Monthly cap:` in `my/techwatch.md` sets your
  own cap instead of the $45 in `techwatch/config.json`.
- **Fixes for the Claude app, mostly on Windows.** Found by testing a plugin install in the app:
  - Hooks also run on a Windows PC without Git, where Claude Code runs them in PowerShell: their commands now use
    `${CLAUDE_PROJECT_DIR}`, which works in both shells. Before, the welcome, the session notes, the ratings and
    the helper agents' guards all failed there. In hardened mode, run `python3 setup.py --reapply` once after
    updating, or the `/clear` tip appears twice.
  - The `/clear` tip appears once a session has grown by 60k tokens, not at 60k in total. Sessions now start near
    that size (more in the app, with its connectors), so the tip showed at the second message.
  - ChatGPT second opinions, follow-up briefs, tech-watch runs, run-log names and exports through pandoc no longer
    fail on Windows when the text has curly quotes, dashes or other characters outside Windows' own encoding.
  - The usage backlog and the eval judges are offered only where the eval harness sits beside the workspace. A
    folder set up by the advocacy plugin has no harness, and both need it.
  - `followups.py schedule on` and `backlog.py schedule on` now say when the `claude` command is missing. Scheduled
    runs need Claude Code for the terminal; the Claude app's own copy can't be used for them.
  - New ask-first rules (blocks in hardened mode) for connector tools that schedule a message or a task, and for
    the Claude app's terminal tool, which the rules for shell commands don't reach. A plugin folder gets them with
    its update; in a git download, run `python3 setup.py --reapply` after updating.
  - The plugin offers a waiting update once more after a `/clear`, which used to lose the offer for the day.
  - `notify.py --setup` no longer stops with an error at "Press Enter" when there's no terminal.
- **Drafts on your other device.** When you follow a session from your phone or another computer, you can't open
  files on the computer the session runs on. Claude now sends you each finished draft, and any file you ask to see,
  as a file card in the conversation (Claude Code's `SendUserFile` tool, where the session has it). Drafts are still
  saved in the outbox.

## 1.0.0 — 2026-11-24

The repository is now public. Tested with Claude Code 2.1.331 on Linux (WSL2) and Windows; macOS is
untested. The jump from 0.1.0 marks the public release: nothing you set up needs redoing beyond what the entries
below say.

- **Leaner way of working, with wider research.** The `researcher` and `critic` presets are gone: the `helper`
  agent takes any role, and its instructions now carry their key lines. CLAUDE.md's "How to work" asks for many
  parallel Haiku researchers, a researcher of its own for the facts a draft stands on, one or two passes to close
  gaps before drafting, the verifier on Opus, a critical review from an outside model (rather than a flaw-hunting
  critic), and a Claude critic for major public pieces; required steps come before extra research. Helpers can
  download PDFs from research and government sites (`scripts/fetch_pdf.py` now accepts government domains in many
  countries) and convert them with `pdftotext`. ChatGPT can search the web as a researcher:
  `scripts/ask_model.py chatgpt "..." --search`. Helper returns are saved to `.helper.md` in `workspace/logs/`.
  On eight animal-advocacy test tasks this version scored above both the previous one and the October version.
  If you allowed `Agent(researcher)` or `Agent(critic)` in your own settings, those lines now do nothing.
- **Logs are named like drafts.** In hardened mode a run's log files now carry the name of its draft:
  `2026-11-22-05-heat-stress-oped.log.md`, with `.prompts.md`, `.findings.md`, `.critique.md`, `.review.md` and
  `.ideation.md` beside it, instead of `2026-11-22-05.md` and `2026-11-22-05-findings.md`. A run with no draft is
  named by a quick Haiku call (a fraction of a cent, at most once per run; the request's first words if that
  fails), and a later draft's name replaces it. Earlier logs keep their names. The eval harness reads both kinds,
  and no longer mistakes a draft whose name ends in `-review` for a verifier's review.
- **Easier to start from claude.ai.** The cloud copy is now a GitHub template: one link makes your private copy
  (README, "Using it from claude.ai"), instead of GitHub's importer. `scripts/cloud.py update` handles such copies,
  whose history starts separately: the first update finds the version the copy was made from by its files and
  merges from there. Copies made by import or as a fork keep working as before. A cloud session whose network
  access is Limited now says so at the start, since research fails there. The cloud copy has a short front page of
  its own (`.github/README.md`, which GitHub shows only there), and outside-model keys moved out of the setup steps.
- **Use it from claude.ai, with nothing installed.** You can now run the workspace in cloud sessions at
  [claude.ai/code](https://claude.ai/code), from your browser or phone: import the cloud copy
  (github.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy-Cloud, the workspace on its own) as your own
  private GitHub repository, and start sessions from it. A cloud computer is cleared after a session, so Claude
  saves `my/` and `workspace/` to your private copy after each task (the new `scripts/cloud.py save`, pre-approved;
  it refuses public repositories). Each cloud session re-applies the ask-first rules (`setup.py --reapply`), and
  Claude passes on the session-start notes, which the web app doesn't show. Setup steps, including the network
  setting research needs: README, "Using it from claude.ai". Nothing changes on your own computer.
- **More of the workspace works from claude.ai.** ChatGPT works there with your own ChatGPT account, no key or new
  account: turn on device-code sign-in for Codex in ChatGPT's settings once, and Claude gives you a link and a code
  to enter in each session that uses it (OUTSIDE_MODELS.md). The web app can't run `!` commands, so in a cloud
  session Claude runs those itself once you've said yes; installs and `setup.py` commands are now ask-first rules
  in casual mode everywhere. Files you attach in the chat are copied into your saved folders. `/video` works on
  attached files there (YouTube refuses cloud computers), `/connect` suggests claude.ai connectors, and
  `scripts/update.py` hands over to `cloud.py update`. Missing keys now get cloud-specific instructions.
  Cloud sessions also get a browser: headless Chrome through Microsoft's Playwright MCP server (`.mcp.json`,
  `scripts/cloud_browser.py`, pinned to 0.0.86). On your own computer that entry offers no tools, so nothing
  changes there. Clicking and typing there ask first with a readable description (the same
  `.claude/hooks/browser_guard.py` as at home), and the new `cloud-browser-haiku`, `-sonnet` and `-opus` agents
  browse on cheaper models with the same check-ins.
- **Ratings are caught even when Claude adds a line after the question.** `.claude/hooks/rating.py` now looks for
  the rating question in all of Claude's last turn, not only its very last message.
- **Fixes:** the analyst asked Docker for `--memory 0m` (and `compat_check.py` failed) where Docker reports no
  memory, as some containers do; it now keeps its usual limits there. `scripts/draw_card.py --help` works.

- **A browser Claude can drive (optional, Linux and WSL2).** `python3 scripts/browser_setup.py` installs a
  separate Firefox, sandboxed so it can't read your files or act through your SSH agent, D-Bus or Docker, and
  connects it to Claude Code through Mozilla's MCP server. Clicking and typing ask first, with a prompt that says
  what's being clicked (`.claude/hooks/browser_guard.py`). The new `browser-haiku`, `browser-sonnet` and
  `browser-opus` agents browse on a cheaper model and check in with the main session as they go. Many sites ban
  accounts for automated browsing: read the README section "A browser Claude can drive" before you use it.
- **Drafts are rated 1 to 10 instead of yes/no, and Claude never sees the rating.** Claude now ends a reply that
  delivers a draft with "How useful was this, 1 to 10?" and the draft's path. Answer with the number first, then a
  word on why if you like, ending with `*` ("8 good sources, too long*"). The new `.claude/hooks/rating.py` saves
  it to `workspace/feedback.jsonl` and stops the message there: Claude doesn't see it, react to it or spend usage
  on it, so you can be frank. A note says what was saved and where to fix it. Anything you type after the `*`
  isn't sent either (a hook can block a message but not shorten it); the note shows it so you can send it again.
  Only your first message after the question counts, so a later "3 more fixes" goes through as usual. `feedback.py
  summary` and `review.py` now show the average rating before and after each tech-watch change, with older yes/no
  answers counted separately.
- **PDF downloads no longer ask first (hardened mode).** `scripts/fetch_pdf.py` is now allowed without a prompt,
  like `corpus_search.py`, so `/fetch-sources` works the same in Manual and Auto mode. The preflight hook still
  accepts only its exact form, and the script still downloads only from its fixed list of research sites. Run
  `python3 setup.py --hardened` to pick this up. When a publisher refuses the download (Springer and Taylor &
  Francis often do, even for open-access papers), `/fetch-sources` now looks up an arXiv copy through Semantic
  Scholar before adding the paper to `workspace/requests/pdfs.md`.
- **Optional action table.** With `**Action table:** on` in `my/profile.md` (setup asks; off if the line is
  missing), Claude ends its final reply with a short table of what was researched, drafted or decided and what's
  left: ✅ done, ❌ failed, ❗️ needs you, ⏳ still running, 🔵 deliberately not done. It's left out when there's too
  little to list or the reply doesn't break down into rows, and never goes into drafts or files.
- **Tech watch is off by default, and we recommend leaving it off.** The maintainer runs it, tests what it finds,
  and ships what suits everyone through `scripts/update.py`; running it yourself mostly repeated that work with
  your own usage, and the tests (roughly $10-40 each) were the expensive part. New setting `Proposals:` in
  `my/techwatch.md`: `only ones for me` (the default) files only changes your own `my/` settings call for, plus
  urgent ones for everyone (`"urgent": true`); `all` files everything. New defaults for a new `my/techwatch.md`:
  `Scans: weekly only`, `When a change is ready: ask me`. **If your tech watch already runs**, your settings are
  kept, but it now proposes only changes for you unless you add `**Proposals:** all`; Claude tells you once at the
  start of a session. To turn it off: `Tech watch runs: off`, then `python3 techwatch/scripts/techwatch.py schedule
  off`. Claude also says (at most weekly) when the maintainer hasn't updated the workspace in 60 days.
- Tech watch catches new model generations faster. The daily scout runs on Opus (up to $1.50; the monthly cap
  goes from $30 to $45), and both scouts are told to read a new top model's launch post and model page before
  judging it, and that a lesson or rejection about an earlier version doesn't settle a new one. Before this, a
  daily scout saw a new model generation launch, didn't read the launch post, and filed nothing.
- Major changes can be applied before their test (`Major changes before their test: yes` in
  `my/techwatch-auto.md`, the default). The scout marks a major change `apply_first` when strong evidence shows
  gains across many kinds of tasks. If every reviewer agrees (a new sixth question, STRONG_EVIDENCE), the change is
  applied at once, without waiting for the 7-day spacing. The eval harness then tests it against a baseline with
  the change undone. The change is kept if the test finds no clear harm and rolled back if the test shows it does
  worse. This only works with "test it, apply if it passes" or "apply it" and the harness set up, and runs one
  change at a time. The session-start note says when such a change is rolled back. Existing installs: add the line
  to `my/techwatch-auto.md` to see it (it's on by default without it).
- `review.py apply-first <id>`: you can ask for any waiting change to be applied first. Tech watch applies it as
  soon as it's prepared and checked, then tests it, and rolls it back if the test shows it does worse. The
  never-automatic rules still apply.
- A phone notification when a scout files a major change, with that command
  (`Tell me about major changes: yes` in `my/techwatch-auto.md`; needs notifications on).
- Proposals say who they're for (`audience`): "everyone", or "me" when only your `my/` settings make the change
  worth doing. This matters only if you publish your copy. A "me" change is applied to your copy and is never
  committed. `techwatch/scripts/personal.py add <file>` stages a file without your personal changes and keeps
  every other change in it. The leak check refuses a commit or push that still holds one.
- The eval harness tests major changes first. While a major test is unfinished, other tests run no agents; their
  judging and reports still go ahead.

- `/add-papers` can now search the scholarly indexes: `scripts/search_papers.py` (OpenAlex by title and abstract,
  Semantic Scholar, arXiv, Europe PMC) prints a short list instead of the APIs' huge raw responses, and is on the
  allow list. Before, the skill asked for API calls that the hardened mode's curl ban blocked.
  `scripts/compat_check.py` and the new script are executable.
- Fix: tech watch's tests no longer send real phone notifications (one test reached your real `scripts/notify.py`
  and sent three "a major change" notes per run).

- Weekly docs sync (`scripts/docs_sync.py run`, called by tech watch's hourly run, every 7 days; off by default,
  since it edits tracked files and would clash with updates: turn it on in `my/docs_sync.json` if you keep your own
  fork. README.md, "Keeping the docs in step", lists the settings). Free checks
  first: committed files that a doc mentions, and scripts or hooks no doc mentions (`scripts/docs_internal.txt`
  lists the ones that need none). Only if something turns up, one Sonnet call with no tools (cap $0.50, counted in
  tech watch's monthly cap) suggests exact edits, which the script checks. Edits of up to 20 words each to the
  docs and to agent and skill files are applied to your working copy; CLAUDE.md edits, and bigger ones, wait for
  your OK: a new hook
  (`.claude/hooks/docs_pending.py`) has your next workspace session show them and ask, and
  `docs_sync.py apply <id>` (which Claude Code also asks you about) applies one. GUARDRAILS.md, the ethics files and
  frontmatter are never edited. Settings: `docs_sync` in `techwatch/config.json`. Commit reminders now also look
  in agent and skill files (outside their frontmatter).

- Ideator: about 20 angles by default, scaled by the profile's Creativity setting (low about 12, high 25+), written
  in any order with a closing `Strongest:` line rather than best-first. Ideas that work by deception or by clearly
  breaking major laws may be explored but are marked `[deceitful/illegal]`, with why they'd work and an honest
  version; `CLAUDE.md` keeps marked angles out of plans, drafts and memory. New examples for "the complex one".

- `scripts/docs_sync.py`: keeps the README from drifting. Facts the code holds (which subagent may write and run
  what, the agent and skill lists) are generated into it, and `tests/test_docs_sync.py` fails when they're out of
  date (`--fix` rewrites them). Before each commit, the leak-check hook also brings those parts up to date in your
  working copy and names docs that mention the files you're committing. Mechanical, no model: it never uses
  Claude, and never blocks a commit.

- Subagent guard (`agent_guard.py`): the `helper` agent can now write files in `workspace/helper/` and, like the
  verifier, run `scripts/check_citations.py` on a draft. The read-only search (`find_text.py`) now takes regex
  escapes such as `\b`, `\d` and `\.`, and `$` as an end anchor (`"^---$"`), which bash leaves untouched inside
  double quotes. The guard matches commands exactly as given, like the preflight gate. Hardened mode: the allow
  rule for the semantic search now matches the command the hooks require, so it no longer asks every time
  (re-run `python3 setup.py --hardened` to pick it up).

- `scripts/check_frontmatter.py` (and `tests/test_frontmatter.py`): finds agent, skill and command files whose
  frontmatter Claude Code can't load, such as an unquoted description containing ": " ("mapping values are not
  allowed in this context"); `--fix` quotes the value. Fixed: the `helper` agent's description.

- Tech watch: a **check run** after every staging. A fresh Opus run (up to $2, `runs.check` in
  `techwatch/config.json`) reviews the prepared change before it's tested, fixes or widens it, and writes
  `CHECK.md` with a verdict. Nothing automatic happens to a change until its check finishes; the reviewers, the four
  criteria and the never-automatic rules judge the checked change. `techwatch.py check <id>` runs one by hand.

- `scripts/leak_check.py`: git hooks (`--install`) that refuse a commit or push carrying your own files, keys, your
  home folder's path, email addresses, held-out task text, or strings you list in `.git/info/leak-patterns`.
- `scripts/private_backup.py`: back up `my/`, `workspace/`, tech watch's findings and the harness's results to a
  private repository of your own (without the runs' raw transcripts).
- Everything an agent creates in `workspace/` is now ignored by git, not only the listed folders (a new folder there
  could otherwise end up in a commit).
- `Default ethics: none` in your `my/ETHICS_SHORT.md`: once your own ethics files are complete, the default isn't
  used at all.
- Fixes for Claude Code 2.1.319, which gives subagents no Grep or Glob tool and has them deliver their report
  with a `SubagentHandback` tool:
  - `scripts/find_text.py`: a read-only text search and file listing, kept inside the workspace. The researcher,
    helper, critic, verifier, ideator, drafter and analyst may run it (in one exact form, enforced by their guards),
    so they can search the corpus again.
  - The analyst's guard no longer blocks `SubagentHandback`, so its reports reach the main session.
  - `save_returns.py` saves reports delivered with `SubagentHandback`; the findings, critique, review and ideation
    logs were being saved empty.
- The analyst now reads the image's package list from `sandbox/requirements.in` and `requirements.txt` instead
  of a list in its instructions that had fallen behind (it was missing pypdf and pyarrow), so approving a package
  request no longer needs a matching edit to `analyst.md`. Its description of the container's folders is also
  tidied up.
- Tech watch: scouts no longer keep Claude Code auto-memory, and a refused save into that memory no longer marks a
  run as failed (a stage run that did its job was reported as a problem).

## 0.1.0 — 2026-11-03

First public version. Tested with Claude Code 2.1.317 on Linux (WSL2); macOS and Windows are untested.

- Casual mode (no stricter than plain Claude Code) and an opt-in hardened mode, set up by `setup.py`.
- Research, critique, verification and ideation agents; a local paper corpus (`/add-papers`, Zotero import);
  a citation checker; export to Word, PDF or a web page.
- Tech watch: automatic scans, prepared changes, optional testing with the eval harness, and settings for what may
  happen automatically (`my/techwatch.md`, `my/techwatch-auto.md`). Test results are kept as facts (what a test
  could tell, and how deep it was), not just verdicts: `reject` says whether you mean "not as it is" or "not this
  kind", `shelve` keeps an idea for later, `test <id> --deeper` runs every task three times, and `trial <id>` applies
  a change and checks it at the next checkup. Proposals say whether they open or close future options, and can
  build on earlier ones.
- Phone notifications with ntfy (`scripts/notify.py`): `setup.py` offers follow-up briefs every few days
  (`scripts/followups.py`, a read-only Claude run capped at $0.50).
- `scripts/update.py` for updates that keep your changes; `scripts/compat_check.py` after Claude Code updates.
- Safeguards: the researcher has no shell and the ideator and drafter write only to their own folders;
  never-automatic and reviewer-gated kinds of tech-watch change; reviewers protected against text planted in
  proposals; a change that would run code during its test waits until you've read it.
- Ships in one repository with the eval harness (`../ai-welfare-eval-harness`).
- Setup: asks whether tech watch's ready changes are tested and applied automatically (the default) or wait for you;
  prepares the eval harness (unlocks its tasks, sets up its judges); offers to bring in what other AI tools know
  about you (`/import-context`); never schedules anything itself, but lists the commands; then offers more options
  (safety mode, paper corpus, `/remote-control`), with "not now" reminding you the next day (`setup.py --more`).
- The agents' write guards work on Windows (paths with spaces or backslashes, Git Bash and WSL path forms) and with
  casual mode's run IDs. README: "If something goes wrong".
- Windows: absolute paths in permission rules are now written the way Claude Code reads them (`//c/Users/...`).
  Before, tech watch's scouts couldn't save their notes or proposals there, and the read-block rules for scouts,
  follow-up briefs, the eval harness's runs and the layers' harness rules did nothing. A run whose saves were
  refused is now reported as a problem, not "ok", and `techwatch.py doctor` tries a real save. After updating,
  run `python3 setup.py` once to refresh your settings.
- `creator-notes/`: lessons from the creator's earlier workspaces (read by tech watch before every proposal, and by
  the reviewers of automatic changes) and verified AI-welfare research memory (read for digital-minds work only; left
  out of eval runs). Delete the folder to start without them.
- Backlog (optional, `setup.py --more`): ideas and unfinished work run with the usage left near the end of each
  weekly cycle (`scripts/backlog.py`). Starts when the reset is within 24 hours and weekly usage is below 85%,
  stops at 90%, lets tech watch and the eval harness go first; every session sees the short list and records
  finished items or progress; unattended runs can't send or post. All settings in `my/backlog.md`.
- `/plain-prose`: a final editing pass for outward-facing writing that removes AI writing patterns without
  adding facts or dropping hedges (adapted from humanizer and avoid-ai-writing, both MIT). In a small blind test
  (three advocacy pieces, seven blind judgments by ChatGPT and Gemini), a draft plus this revision pass did best
  overall; drafting with the guide in mind was weaker for its audience and added unsupported claims, so it's a
  pass on finished drafts only.
- Ethics: your own `my/ETHICS_SHORT.md` no longer replaces the default. Yours comes first and wins wherever it says
  something; the default (now labelled as the project creator's view, with its controversial parts flagged and the
  main alternatives) fills in where yours is silent or unsure. `Default ethics: reference only` in your file keeps
  only the default's survey of other frameworks. `/my-ethics` is shorter and lighter (about 10 minutes; "not sure"
  is fine), asks which parts of the default you reject, and offers a fuller, framework-based version only if you
  want one.
- Chat history import: `scripts/import_chats.py` reads ChatGPT and Claude.ai data exports, Google Takeout's
  Gemini activity, and your Claude Code sessions (not automated runs) into one file per chat plus an index in
  `my/imports/`; setup explains how to download each, and `/import-context` picks the chats about your work.
- Easier to read: setup and the scripts use bold headings, coloured questions, green ticks and yellow warnings,
  chosen to read on dark, light and PowerShell's blue backgrounds (no dim grey). `NO_COLOR=1` turns colour off.
- Windows: signing in to ChatGPT right after setup installs Node.js works (it failed with '"node" is not
  recognized', because the window's PATH predated the install). Gemini's key is checked in seconds without using
  its free quota, and a slow or busy Google no longer counts as a bad key.
- Judge setup no longer hangs: each connection test gives up within a minute or two, Ctrl+C skips any step, and a
  busy server keeps the judge instead of failing. Step-by-step help for installing Node.js (offered via winget on
  Windows) and for setting the Gemini key on Windows.
- Outside models during tasks: once ChatGPT or Gemini is set up (the eval harness's logins), Claude can ask them for
  second opinions, critiques and cross-checks (`scripts/ask_model.py`, `OUTSIDE_MODELS.md`). No prompt by default,
  even with files from `workspace/`; every call is logged in `workspace/logs/outside-models.md`;
  `setup.py --ask-outside-models` makes each call ask. `scripts/cross_check.py` now uses the same logins.
