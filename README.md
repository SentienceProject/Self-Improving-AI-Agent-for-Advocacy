# Self-Improving AI Agent for Advocacy

An AI assistant for animal and digital-minds advocates that runs
on Claude. You ask for something in plain words (*"Draft an email to my state senator asking them to amend this
bill"*), and the assistant researches, writes the draft, fact-checks, and saves it for you to read. Nothing is sent,
posted or published without your OK. **No coding knowledge needed.**

## Getting started

You need a Claude Pro plan (or higher). Everything else is free.

1. **Install the Claude app** on your computer: [download it here](https://claude.com/download) (Mac or Windows).
   Open the downloaded file to install it (if Windows asks "Do you want to allow this app to make changes to your
   device?", say yes), then sign in to your Claude account.

   On Linux, use the terminal install below ("Prefer a terminal?") instead: the app's Linux version is a beta for
   Ubuntu and Debian only, and this setup hasn't been tested with it.

2. **Switch to Claude Code.** In the app, click the **</>** button at the top of the side panel, next to the
   chat-bubble button:

   ![The chat and </> buttons at the top of the Claude app's side panel](docs/images/code-button.png)

3. **Add the advocacy plugin** (once). Click **Explore** in the side panel (or click **Plugins** if you see the tab). Click the black
   **Add** button to the right of the search bar, choose **Add marketplace**, then **Add from a repository**. Paste
   this name and click **Sync**:

       SentienceProject/Self-Improving-AI-Agent-for-Advocacy

   The app opens the new marketplace. Click **Add to this computer** next to **Advocacy workspace**. When it says
   the plugin "may include components that run code", click **Continue**.

4. **Ask Claude to set it up.** Click **+ New** on the side panel, then **Start from scratch** below the message box,
   and type: *Please set up the advocacy workspace*

   ![The message box, with "This computer" and "Start from scratch" below it](docs/images/open-a-folder.png)

   (If Claude doesn't take it up, type `/advocacy:start`.) Claude makes a folder for your work (`Advocacy` in your
   Documents, unless you choose another), downloads the workspace (about 1 MB) into it and sets it up, asking before
   each step. When the app asks whether to trust the folder, say yes. If your computer needs Python, Claude
   installs it first and then asks you to close the app completely and open it again.

5. **Start a new session in that folder** (**+ New**, then under **Start from scratch** pick `Advocacy`), so the
   workspace's safety rules load in full, and say hello again. Claude asks three short questions about your work
   (skip any you like) and offers the optional extras. From then on, open this folder whenever you want to work on
   advocacy, and just ask for what you need.

Claude checks for new versions of the workspace once a day and asks before updating. Your own files are never
touched. More about the plugin: [advocacy/](advocacy/).

<details>
<summary>Prefer a terminal? One line installs everything</summary>

Open a terminal (Windows: click Start, type `PowerShell`, and open it; Mac: press Cmd+Space, type `Terminal`, and
open it; Linux or WSL2: open your terminal), paste one line and press Enter.

Windows:
```
irm https://raw.githubusercontent.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy/main/install.ps1 | iex
```
Mac, Linux or WSL2:
```
curl -fsSL https://raw.githubusercontent.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy/main/install.sh | bash
```
It installs what's missing (Claude Code, git, Python), asking you first, or tells you where to get them. Next, it
downloads the workspace and asks three short questions about your work: type an answer and press Enter, or just press
Enter to skip (Claude can fill them in later, even from your ChatGPT or Claude history). Then it lists a few optional
extras; it's fine to say no to all of them for now. It offers to start Claude in the terminal; you can also open the
folder it names (`ai-welfare-workspace`) in the Claude app as in step 4 above. A terminal install updates with
`python3 scripts/update.py` (Claude offers it), not through the plugin.
</details>

<details>
<summary>Rather do it by hand?</summary>

Install [Claude Code](https://code.claude.com/docs/en/setup) and sign in. You also need
[git](https://git-scm.com/downloads) and [Python](https://www.python.org/downloads/) 3.10 or newer. Then, in a
terminal:

```
git clone https://github.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy.git
cd Self-Improving-AI-Agent-for-Advocacy/ai-welfare-workspace
python3 setup.py
claude
```
</details>

**No computer of your own, or want it on your phone?** The [cloud version](https://github.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy-Cloud)
runs in your browser at claude.ai, with nothing to install (you also need a free GitHub account).

**Something not working?** See [If something goes wrong](ai-welfare-workspace/README.md#if-something-goes-wrong),
or ask Claude in any folder: it can usually tell you what an error means.

## What it can do

It can:
- Research a question and write the draft: letters, emails, briefs, op-eds, posts, campaign plans.
- Check the facts and sources in its drafts before you see them, and, if you set them up, get a second opinion from
  other companies' AI models.
- Make a draft sound less like AI, and come up with unusual ideas when you want more creativity.
- Learn about your work from your ChatGPT, Claude or Gemini history, if you want it to.
- Follow your own ethical views, once you've written them down with its help (`/my-ethics`, about 10 minutes).
- Save promising ideas in a backlog that uses leftover weekly usage.
- Get info from videos and navigate browsers.
- Post or send for you, always after your OK.

See [what it produces](ai-welfare-workspace/examples/): real, unedited results, with what each cost.

## Before you start
**This is version 1.0.0.** Currently, this workspace performs slightly better than a carefully prompted, guided default Claude Code session with access to ethics and instructions files. The maintainer has little coding/AI knowledge and is unsure if many of the workspace's features really help. My aim is to give advocates without a powerful AI setup access to one, and to give advocates with deeper AI knowledge a prototype to build off of.

**Updates come from one person with limited usage.** The workspace is maintained by a single individual, so
updates may be slow or stop. Future Claude Code updates may break the workspace or make it less useful than default
Claude Code. If you run into either problem, or anything else in the workspace breaks, I recommend switching to
default Claude Code (run `claude` in any other folder) rather than waiting for my updates.

**Please use caution when using this workspace for social media.** Clearly AI-generated advocacy content can damage the credibility of the animal- and digital-minds-advocacy fields.

## More, for the technically curious

- **Two safety modes.** Casual (the default) works on Windows, macOS and Linux. Hardened adds strict rules, run logs
  and a sandbox for analysis code; it needs Linux, macOS, or Windows with
  [WSL2](https://learn.microsoft.com/windows/wsl/install). On Windows without WSL2, Claude Code's sandbox doesn't
  run, so only its permission prompts stand guard (see [the workspace README](ai-welfare-workspace/README.md#two-modes-casual-and-hardened)).
- **It improves itself.** The maintainer's copy checks for new technology daily ("tech watch"), tests what might help
  with an evaluation workspace, and ships the improvements as updates. Claude tells you when one is ready.
- **The two folders.** [`ai-welfare-workspace/`](ai-welfare-workspace/) is the assistant;
  [`ai-welfare-eval-harness/`](ai-welfare-eval-harness/) tests changes to it and evaluates them (most people never
  need it). The [workspace README](ai-welfare-workspace/README.md) is the full reference.
- **Other features:** a paper corpus Claude can quote exactly, a citation checker run on drafts, writing code and building websites, and installing public repositories (with your consent).
- **The workspace as a plugin:** [`advocacy/`](advocacy/) sets the full workspace up in any folder without git, and
  updates it from GitHub.
- **Standalone pieces anyone can install:** the fact-checking ([`fact-check/`](fact-check/)), the backlog
  ([`backlog/`](backlog/), for Claude chat or Claude Code), and tech watch ([`tech-watch/`](tech-watch/)).
- **Status.** Version 1.0.0. Tested with Claude Code 2.1.331 on Linux (WSL2), and partly on Windows without WSL2.
  Setting up with the plugin in the Claude app was tried on Windows by the maintainer, with and without Python; macOS is untested so far.
  Reports are welcome: open an issue.

## License and intended use

[PolyForm Noncommercial 1.0.0](LICENSE): free for personal use, research, charities, education and public bodies;
not for commercial use. Please also read [INTENDED-USE.md](INTENDED-USE.md): this is built to help beings whose
welfare is neglected, and we ask that it not be used against their interests.
