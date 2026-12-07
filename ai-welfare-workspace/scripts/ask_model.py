#!/usr/bin/env python3
"""Ask an outside model (ChatGPT, Gemini, or a model on OpenRouter or Groq) one question: second opinions,
critiques, cross-checks, or help with a task. Claude uses this during tasks; see OUTSIDE_MODELS.md for when and how.

    python3 scripts/ask_model.py chatgpt "Please critique this draft. Thank you!" --file workspace/outbox/x.md
    python3 scripts/ask_model.py gemini  "..." --file workspace/a.md --file workspace/b.md --purpose "fact check of the op-ed"
    python3 scripts/ask_model.py gemini  "..." --video <public YouTube link> [--start 0:00 --end 10:00] --purpose "..."
    python3 scripts/ask_model.py gemini  "..." --audio workspace/videos/clip.mp3 --purpose "..."   (Gemini only)
    python3 scripts/ask_model.py openrouter --model <id> "..." --purpose "..."
    python3 scripts/ask_model.py groq --model <id> "..." --purpose "..."
    python3 scripts/ask_model.py groq --model <speech-to-text id> --audio workspace/videos/clip.mp3 ["names, spellings"] [--timestamps] [--language en] --purpose "..."
    python3 scripts/ask_model.py --models [words]   Groq's and OpenRouter's current chat models and prices (calls no
                                                    model); add --all-models for speech-to-text and other models
    python3 scripts/ask_model.py --status        which models are set up (calls nothing)
    Any question can add --save workspace/<folder>/<name>.md to keep the full reply in a file as well (inside
    workspace/ only; an existing name gets -2, -3... rather than being overwritten).

It uses the same logins as the eval harness's judges (python3 setup.py, or the harness's setup_judges.py):
  - ChatGPT through the Codex CLI, signed in with your ChatGPT account (a free account works): `codex login`.
  - Gemini through its API, with a free key from https://aistudio.google.com/apikey, which setup saves in this
    workspace's .env file (GEMINI_API_KEY=...). A GEMINI_API_KEY environment variable works too.
  - OpenRouter (paid, prepaid credits; hundreds of models from many companies), with a key from
    https://openrouter.ai/keys in this workspace's .env (OPENROUTER_API_KEY=...) or the environment. There's no
    default model on purpose: models change fast, so the caller picks one from --models each time. Costs are kept
    down by a ceiling on reply length that only stops runaways (--max-tokens), a refusal of models priced above
    PRICEY_PER_M per million output tokens unless --allow-pricey, and the cost of each call printed and logged.
  - Groq (fast; a free tier with daily rate limits, and paid only if you add billing there), with a key from
    https://console.groq.com/keys in this workspace's .env (GROQ_API_KEY=...) or the environment. It works like
    OpenRouter (same flags, no default model); its few models are listed first by --models.
This script runs outside Claude Code's sandbox, so it can use those logins; Claude itself can't read them: .env is
git-ignored, and the workspace's settings keep Claude's file tools and sandboxed commands out of it. The key is never
put in Claude's environment. For the same reason --file and --audio send only files inside workspace/, reached
without symlinks and not named .env*: nothing the sandbox hides from Claude can be sent (copy a file into workspace/
first if the person wants it sent).

By default Claude may run it without asking you, files from workspace/ included (setup says so). To be asked before
every call: python3 setup.py --ask-outside-models. To go back: python3 setup.py --no-ask-outside-models.
Every call is logged in workspace/logs/outside-models.md: when, which model, why, what was sent (a summary and the
file names). Codex runs in an empty folder, read-only, so ChatGPT sees only what's sent.
"""
import argparse
import errno
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
LOG = HERE / "workspace" / "logs" / "outside-models.md"
ENV_FILE = HERE / ".env"   # GEMINI_API_KEY=... (setup writes it; git-ignored; Claude can't read it)
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
# Thinking level sent with every Gemini call, so a change to Google's default can't quietly change the critic
# (low | medium | high | xhigh; "" = the model's own default). Hydrogen's default measured close to high.
GEMINI_THINKING = os.environ.get("GEMINI_THINKING", "high")
MAX_FILE_BYTES = 400_000
MAX_AUDIO_BYTES = 14_000_000   # sent inline (base64), which keeps a request under Gemini's inline size limit
AUDIO_TYPES = {".mp3": "audio/mp3", ".wav": "audio/wav", ".flac": "audio/flac", ".ogg": "audio/ogg",
               ".opus": "audio/ogg", ".aac": "audio/aac", ".aiff": "audio/aiff", ".m4a": "audio/mp4"}
MAX_TRANSCRIBE_BYTES = 25_000_000   # Groq's upload limit on its free tier
TRANSCRIBE_TYPES = (".flac", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".ogg", ".wav", ".webm")
APIS = {   # OpenAI-style chat APIs: name -> (base URL, key variable, name shown to people)
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "OpenRouter"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "Groq"),
}
KEY_PAGES = {"openrouter": "https://openrouter.ai/keys", "groq": "https://console.groq.com/keys"}
OPENROUTER_MAX_TOKENS = 32_000   # a ceiling against runaway replies, not a length budget: real replies are far shorter
PRICEY_PER_M = 20.0              # USD per million output tokens; above this needs --allow-pricey


def node_on_path():
    """Windows: Node.js installed after this window opened isn't on its PATH yet; the Codex CLI needs it."""
    if os.name != "nt":
        return
    have = os.environ.get("PATH", "").lower().split(os.pathsep)
    for d in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "nodejs",
              Path(os.environ.get("APPDATA", "~")) / "npm"):
        if d.is_dir() and str(d).lower() not in have:
            os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")


node_on_path()


def codex():
    for p in (shutil.which("codex"), Path.home() / ".npm-global" / "bin" / "codex",
              Path(os.environ.get("APPDATA", "~")) / "npm" / "codex.cmd"):
        if p and Path(p).exists():
            return str(p)
    return None


def env_file():
    """(the .env file's settings, whether it exists but couldn't be read). Unreadable means this is running inside
    Claude Code's sandbox, which keeps sandboxed commands out of .env."""
    try:
        text = ENV_FILE.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}, False
    except OSError:
        return {}, True
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.removeprefix("export ").split("=", 1)
            out[k.strip()] = v.strip().strip("'\"")
    return out, False


def gemini_key():
    return env_file()[0].get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY") or ""


def api_key(api):
    var = APIS[api][1]
    return env_file()[0].get(var) or os.environ.get(var) or ""


def sandboxed():
    """Signs that this is running inside Claude Code's sandbox, where the logins can't be reached."""
    if env_file()[1]:
        return True
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or ""
    return "localhost" in proxy or "127.0.0.1" in proxy


def sandbox_hint():
    """For Claude: the run-it-outside-the-sandbox form, when this call looks like it ran sandboxed. Only the exact
    full-path command is let out of the sandbox (in hardened mode); 'cd ...;' or a relative path keeps it in."""
    if not (sandboxed() or not os.path.isabs(sys.argv[0])):
        return ""
    return (f"\n(If you're Claude: this may have run inside the sandbox, where the logins can't be reached. Run it "
            f"again exactly as\n  python3 {HERE / 'scripts' / 'ask_model.py'} ...\non one line, with nothing "
            "before it: no cd, no &&, no environment variables.)")


CLOUD = os.environ.get("CLAUDE_CODE_REMOTE") == "true"   # a claude.ai/code cloud session: no .env, no browser login
CLOUD_HOW = " (cloud session: see OUTSIDE_MODELS.md, 'In a cloud session')"


def available(which):
    """(True, "") or (False, what to do)."""
    if which == "chatgpt":
        c = codex()
        if not c:
            if CLOUD:
                return False, ("the Codex CLI isn't installed here: with the person's OK, npm install -g "
                               "@openai/codex, then codex login --device-auth" + CLOUD_HOW)
            return False, "the Codex CLI isn't installed (npm install -g @openai/codex, then codex login)"
        try:
            r = subprocess.run([c, "login", "status"], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return False, "the Codex CLI didn't answer" + sandbox_hint()
        if r.returncode == 0:
            return True, ""
        if CLOUD:
            return False, "Codex isn't signed in this session (codex login --device-auth" + CLOUD_HOW + ")"
        hint = sandbox_hint()
        return False, ("Codex couldn't confirm a sign-in" + hint) if hint else "Codex isn't signed in (run: codex login)"
    if which == "gemini":
        if gemini_key():
            return True, ""
        if CLOUD:
            return False, ("no Gemini key: the person adds GEMINI_API_KEY=... (free from https://aistudio.google.com/"
                           "apikey) to the cloud environment's Environment variables" + CLOUD_HOW)
        if sandbox_hint():
            return False, "no Gemini key found from here" + sandbox_hint()
        return False, ("no Gemini key yet: run python3 setup.py, which saves a free key "
                       "(https://aistudio.google.com/apikey) in this workspace's .env")
    if which in APIS:
        base, var, name = APIS[which]
        if api_key(which):
            return True, ""
        if CLOUD:
            return False, (f"no {name} key: the person adds {var}=... (from {KEY_PAGES[which]}) to the cloud "
                           "environment's Environment variables" + CLOUD_HOW)
        if sandbox_hint():
            return False, f"no {name} key found from here" + sandbox_hint()
        return False, f"no {name} key yet: put {var}=... (from {KEY_PAGES[which]}) in this workspace's .env"
    return False, f"unknown model {which!r} (chatgpt, gemini, {' or '.join(APIS)})"


KIND_NAMES = {"chat": "chat", "safety": "safety classifier", "transcription": "speech-to-text",
              "speech": "text-to-speech"}


def model_kind(m):
    """chat, safety (guard models: called like chat, but they classify), transcription (audio in, text out; use
    --audio), speech (text to speech), or the model's own output type."""
    ins, outs = m.get("input_modalities") or ["text"], m.get("output_modalities") or ["text"]
    if "transcription" in outs or ("audio" in ins and "text" not in ins):
        return "transcription"
    if "text" not in outs:
        return "speech" if "speech" in outs else "/".join(outs)
    return "safety" if "guard" in m["id"] else "chat"


def api_models(api, everything=False):
    """The API's current models (listing costs nothing): chat models only, unless `everything`. OpenRouter's list
    is public; Groq's needs the key."""
    headers = {"User-Agent": "ask_model.py"}   # Groq refuses Python's default one
    key = api_key(api)
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(f"{APIS[api][0]}/models", headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.load(resp)["data"]
    data = [m for m in data if m.get("active", True)]
    if not everything:   # Groq also serves speech-to-text, text-to-speech and safety models
        data = [m for m in data if model_kind(m) == "chat"]
    return data


def per_million(m, kind):
    try:
        return float(m.get("pricing", {}).get(kind) or 0) * 1e6
    except ValueError:
        return 0.0


def model_row(m, show_kind):
    kind = model_kind(m)
    if kind == "transcription":
        detail = "give it an audio file with --audio; priced per hour of audio"
    elif "completion" not in (m.get("pricing") or {}):
        detail = "price not listed" + ("" if kind == "speech" else
                                       f"{'':21}context {m.get('context_length') or m.get('context_window') or '?'}")
    else:
        detail = (f"in ${per_million(m, 'prompt'):6.2f}/M  out ${per_million(m, 'completion'):6.2f}/M  "
                  f"context {m.get('context_length') or m.get('context_window') or '?'}")
    return f"{m['id']:55} " + (f"{KIND_NAMES.get(kind, kind):17}  " if show_kind else "") + detail


def list_models(words, everything=False):
    """Print each set-up API's current models matching all of `words`, newest first, with prices and context size:
    chat models only, unless `everything`. If no chat model matches but other models do, those are shown instead.
    Groq comes first: its list is short and its free tier costs nothing."""
    words = [w.lower() for w in words]
    for api in ("groq", "openrouter"):
        name = APIS[api][2]
        if api == "groq" and not api_key(api):
            print(f"== {name}: not set up (no {APIS[api][1]}), skipped\n")
            continue
        try:
            models = api_models(api, everything=True)
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
            print(f"== {name}: couldn't fetch its model list: {e!r}{sandbox_hint()}\n")
            continue
        models.sort(key=lambda m: -m.get("created", 0))
        matching = [m for m in models if all(w in (m["id"] + " " + (m.get("name") or "")).lower() for w in words)]
        chat = [m for m in matching if model_kind(m) == "chat"]
        others = sorted({KIND_NAMES.get(model_kind(m), model_kind(m)) for m in models if model_kind(m) != "chat"})
        rows, fallback = (matching, False) if everything else (chat, False) if chat or not matching else (matching, True)
        print(f"== {name} (use: {api} --model <id>)"
              + ("; free tier: no charge, within daily rate limits, unless billing was added at Groq. Prices are "
                 "what a paid plan would charge." if api == "groq" else "; paid from credits, except :free ids."))
        if fallback:
            print("No chat models match those words; these other models do:")
        for m in rows[:60]:
            print(model_row(m, everything or fallback))
        more = " (showing the newest 60; add words to narrow it)" if len(rows) > 60 else ""
        print(f"{len(rows)} models{more}. Prices are USD per million tokens.")
        if others and not (everything or fallback):
            print(f"{name} also has models that aren't for chat ({', '.join(others)}): add --all-models to see them.")
        print()


# --log may name only a file like this, in workspace/logs/ or a folder below it. Hardened mode keeps Claude from
# writing workspace/logs/, so this script is the only thing that can add to it; this script runs outside the sandbox,
# so it must hold itself there. The name keeps it to logs of its own kind: it can't append a line to a run log, a
# preflight record or anything else another script trusts.
LOG_NAME = re.compile(r"outside-models[A-Za-z0-9_.-]*\.md")
LOG_HEADER = ("# Outside models log\n\nEvery question sent to an outside model (ChatGPT, Gemini, OpenRouter, Groq).\n\n"
              "| Date and time | Model | Purpose | Prompt (start) | Files |\n|---|---|---|---|---|\n")


def log_path(path):
    """--log PATH -> the log file it names, or ValueError. Relative paths are taken from the workspace folder, as
    --file and --save are."""
    logs = HERE / "workspace" / "logs"
    p = Path(path).expanduser()
    p = Path(os.path.normpath(p if p.is_absolute() else HERE / p))
    try:
        parts = p.relative_to(logs).parts
    except ValueError:
        parts = ()
    if not parts or not LOG_NAME.fullmatch(parts[-1]):
        raise ValueError(f"--log takes a file in {logs} named outside-models<anything>.md "
                         "(e.g. workspace/logs/outside-models-eval-3.md)")
    return p


def open_log(path):
    """Open the log for appending, creating it and its folders if need be. No symlink below workspace/ is followed
    (workspace/ itself included), and the file must be an ordinary file with no other names (hard links), so a link
    planted anywhere on the way can't send the line somewhere else. Returns (descriptor, whether it's empty)."""
    root = HERE / "workspace"
    parts = Path(path).relative_to(root).parts
    flags = os.O_WRONLY | os.O_APPEND | getattr(os, "O_NONBLOCK", 0)   # NONBLOCK: a FIFO fails at once, not hangs
    if os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW"):
        dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        dfd = os.open(root, dir_flags)
        try:
            for d in parts[:-1]:
                try:
                    os.mkdir(d, dir_fd=dfd)
                except FileExistsError:
                    pass
                nfd = os.open(d, dir_flags, dir_fd=dfd)   # a symlink here fails (ELOOP/ENOTDIR): refused
                os.close(dfd)
                dfd = nfd
            fd = os.open(parts[-1], flags | os.O_CREAT | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
        finally:
            os.close(dfd)
    else:   # native Windows (no dir_fd): a backstop only, as in SavedReply; there's no sandbox there to escape
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        if not Path(path).resolve().is_relative_to(root.resolve()):
            raise OSError(f"{path} leads outside {root}")
        fd = os.open(path, flags | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o644)
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
        os.close(fd)
        raise OSError(f"{path} isn't an ordinary file with a single name; not writing to it")
    return fd, st.st_size == 0


def log(model, prompt, files, purpose):
    clean = lambda t, n: " ".join(str(t).split()).replace("|", "/")[:n]
    line = (f"| {datetime.now().astimezone():%Y-%m-%d %H:%M %Z} | {model} | {clean(purpose, 120)} | "
            f"{clean(prompt, 200)} | {clean(', '.join(files), 300) or '-'} |\n")
    if not Path(LOG).is_relative_to(HERE / "workspace"):
        # Only reachable from code that imports this module and sets LOG itself (the command line's --log is held to
        # workspace/logs/ by log_path, and the default is there). Such code runs under its own sandbox, not as the
        # unsandboxed `python3 .../ask_model.py` command, so a plain append is no way out.
        Path(LOG).parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write((LOG_HEADER if f.tell() == 0 else "") + line)
        return
    fd, empty = open_log(LOG)
    with os.fdopen(fd, "a", encoding="utf-8") as f:   # closes fd, even if the write fails
        f.write((LOG_HEADER if empty else "") + line)


# Folders under workspace/ that hardened mode keeps Claude from writing (sandbox denyWrite and Edit denials in
# layers/hardened.json): records other scripts trust, such as run logs and preflight results. --save runs outside the
# sandbox, so it must refuse them itself. tests/test_ask_model_save.py checks this list against hardened.json.
SAVE_PROTECTED = ("logs", "index", "staging", "repos", "corpus")


class SavedReply:
    """A file reserved under workspace/ for the reply, before the call, so a bad path costs nothing and the log can
    name it. This script runs outside Claude Code's sandbox, so the path is held to workspace/, outside the folders
    hardened mode protects (SAVE_PROTECTED): no '..', no symlinks followed anywhere below workspace/ (each folder is
    opened in turn without following one, so a link swapped in during a long call can't redirect the write), no .env
    names, and nothing overwritten: if the name is taken, it gets -2, -3... as drafts do.

    The reply is written through the descriptor opened at reservation. If the file is moved during the call, the
    reply follows it, but only to places the sandbox already lets Claude write (moving it into a protected folder
    is a write there, and the sandbox refuses it)."""

    def __init__(self, path):
        self.fd = self.dir_fd = self.name = None
        root = HERE / "workspace"
        p = Path(path).expanduser()
        p = Path(os.path.normpath(p if p.is_absolute() else HERE / p))
        try:
            parts = p.relative_to(root).parts
        except ValueError:
            raise ValueError(f"--save takes a path inside {root} (e.g. workspace/evals/judge-1.md)")
        if not parts:
            raise ValueError("--save needs a file name, not the workspace folder")
        if any(x.casefold().startswith(".env") for x in parts):
            raise ValueError("--save won't write a .env file")
        if len(parts) > 1 and parts[0].casefold() in SAVE_PROTECTED:
            raise ValueError(f"--save won't write in workspace/{parts[0]}/: that folder is protected. Use another "
                             "folder, e.g. workspace/evals/ or workspace/helper/")
        stem, suffix = os.path.splitext(parts[-1])
        names = [parts[-1]] + [f"{stem}-{n}{suffix}" for n in range(2, 1000)]
        if os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW"):
            dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            fd = os.open(root, dir_flags)
            try:
                for d in parts[:-1]:
                    try:
                        os.mkdir(d, dir_fd=fd)
                    except FileExistsError:
                        pass
                    nfd = os.open(d, dir_flags, dir_fd=fd)   # a symlink here fails (ELOOP/ENOTDIR): refused
                    os.close(fd)
                    fd = nfd
                for name in names:
                    try:
                        self.fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644,
                                          dir_fd=fd)
                        self.name = name
                        break
                    except FileExistsError:
                        continue
            except BaseException:
                os.close(fd)
                raise
            self.dir_fd = fd
        else:   # native Windows (no dir_fd): check where it really lands, then create without overwriting. A link
            # swapped in between the check and the open could still redirect it, but native Windows has no Claude
            # Code sandbox for this to escape (hardened mode needs Linux, macOS or WSL2): this is a backstop only.
            self.parent = p.parent
            self.parent.mkdir(parents=True, exist_ok=True)
            if not self.parent.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"--save: {self.parent} leads outside {root}")
            for name in names:
                try:
                    self.fd = os.open(self.parent / name,
                                      os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o644)
                    self.name = name
                    break
                except FileExistsError:
                    continue
        if self.fd is None:
            self.close()
            raise ValueError(f"--save: {parts[-1]} and its -2 to -999 versions all exist")
        self.shown = Path("workspace", *parts[:-1], self.name).as_posix()
        self.id = (os.fstat(self.fd).st_dev, os.fstat(self.fd).st_ino)

    def write(self, text):
        data = (text if text.endswith("\n") else text + "\n").encode("utf-8")
        try:
            while data:
                data = data[os.write(self.fd, data):]
        except OSError:
            self.discard()   # don't leave half a reply that looks like a whole one
            raise
        self.close()

    def discard(self):
        """The call or the write failed: remove the file reserved for it, if that name is still that file (not
        something put there since)."""
        try:
            if self.dir_fd is not None:
                st = os.stat(self.name, dir_fd=self.dir_fd, follow_symlinks=False)
                if (st.st_dev, st.st_ino) == self.id:
                    os.unlink(self.name, dir_fd=self.dir_fd)
            elif self.name:
                st = os.stat(self.parent / self.name, follow_symlinks=False)
                if (st.st_dev, st.st_ino) == self.id:
                    os.unlink(self.parent / self.name)
        except OSError:
            pass
        self.close()

    def close(self):
        for attr in ("fd", "dir_fd"):
            if getattr(self, attr) is not None:
                os.close(getattr(self, attr))
                setattr(self, attr, None)


def open_to_send(path, what):
    """Open a --file or --audio file for reading, held to what Claude's sandbox already lets a session read. This
    script runs outside the sandbox, so without this it could read files the sandbox hides (~/.codex/auth.json,
    ~/.claude/.credentials.json, the eval harness, other projects) and send them to an outside model.

    The path must be inside workspace/ (relative paths are taken from the workspace folder, as --save's are; my/ and
    the rest of the folder are outside it: copy a file in first if the person wants it sent). No part of it may be
    named .env* (the sandbox hides those everywhere). No symlink is followed below workspace/, workspace/ itself
    included: the sandbox would follow a link to a hidden file and fail, but this script would read it. A hard link
    needs no check: to make one, a session must name the file inside its sandbox, where hidden paths are covered over,
    so it can only link files it could already read. Nor do mounts: one made inside the sandbox isn't seen out here.
    Devices, sockets and FIFOs are refused (looked at before opening, and checked again once open). Returns a
    read-only descriptor of an ordinary file; raises ValueError saying what's wrong."""
    root = HERE / "workspace"
    p = Path(path).expanduser()
    p = Path(os.path.normpath(p if p.is_absolute() else HERE / p))
    try:
        parts = p.relative_to(root).parts
    except ValueError:
        parts = ()
    if not parts:
        raise ValueError(f"{what} sends only files inside {root}, and {path} isn't one. If the person wants it sent, "
                         "copy it into workspace/ first (e.g. workspace/helper/)")
    if any(x.casefold().startswith(".env") for x in parts):
        raise ValueError(f"won't send {path}: .env files hold keys")
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)   # a FIFO opens at once (and is then refused), not hangs
    try:
        if os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW"):
            dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            dfd = os.open(root, dir_flags)
            try:
                for d in parts[:-1]:
                    nfd = os.open(d, dir_flags, dir_fd=dfd)   # a symlink here fails (ELOOP/ENOTDIR): refused
                    os.close(dfd)
                    dfd = nfd
                # look before opening, so a device or socket is never opened at all (the fstat below still decides)
                mode = os.stat(parts[-1], dir_fd=dfd, follow_symlinks=False).st_mode
                if stat.S_ISLNK(mode):
                    raise OSError(errno.ELOOP, "symbolic link")
                if not stat.S_ISREG(mode):
                    raise ValueError(f"won't send {path}: it isn't an ordinary file")
                fd = os.open(parts[-1], flags | os.O_NOFOLLOW, dir_fd=dfd)
            finally:
                os.close(dfd)
        else:   # native Windows (no dir_fd): a backstop only, as in SavedReply; there's no sandbox there to escape
            if not p.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"{what} {path} leads outside {root}")
            fd = os.open(p, flags | getattr(os, "O_BINARY", 0))
    except FileNotFoundError:
        raise ValueError(f"no such file: {path}")
    except OSError as e:
        if e.errno in (errno.ELOOP, errno.ENOTDIR, getattr(errno, "EMLINK", -1)):
            raise ValueError(f"won't send {path}: it, or a folder on the way to it, is a symbolic link (or not a "
                             "folder). Copy the file itself into workspace/ to send it")
        raise ValueError(f"can't read {path}: {e.strerror or e}")
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError(f"won't send {path}: it isn't an ordinary file")
    return fd


def read_file_to_send(path):
    """The start of a --file file (up to MAX_FILE_BYTES), read through open_to_send."""
    with os.fdopen(open_to_send(path, "--file"), "rb") as f:
        return f.read(MAX_FILE_BYTES)


def read_audio(audio, speech_to_text):
    """The bytes of the --audio file, read through open_to_send, once its type and size suit where it's going
    (Groq's speech-to-text, or Gemini)."""
    if speech_to_text:
        types, limit = TRANSCRIBE_TYPES, MAX_TRANSCRIBE_BYTES
        wrong = f"speech-to-text takes {', '.join(TRANSCRIBE_TYPES)} files"
        cut = "Cut it into shorter pieces, or lower the bitrate (e.g. ffmpeg -i in.mp3 -ac 1 -b:a 32k out.mp3)."
    else:
        types, limit = AUDIO_TYPES, MAX_AUDIO_BYTES
        wrong = f"--audio takes {', '.join(AUDIO_TYPES)} files"
        cut = "Cut a shorter clip, or a lower bitrate (about 10 minutes of mp3 fits)."
    if Path(audio).suffix.lower() not in types:
        raise ValueError(wrong)
    with os.fdopen(open_to_send(audio, "--audio"), "rb") as f:
        size = os.fstat(f.fileno()).st_size
        if size > limit:
            raise ValueError(f"{audio} is {size / 1e6:.0f} MB; the limit is {limit / 1e6:.0f} MB. {cut}")
        return f.read(limit)


def ask_chatgpt(prompt, timeout=900, search=False):
    """search=True turns on Codex's live web search (OpenAI's own search tool; nothing runs locally)."""
    with tempfile.TemporaryDirectory(prefix="ask-chatgpt-") as d:
        out = Path(d) / "reply.md"
        r = subprocess.run([codex(), *(["--search"] if search else []), "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-o",
                            str(out), "-"], input=prompt, cwd=d, capture_output=True, encoding="utf-8", timeout=timeout)
        if r.returncode:
            raise RuntimeError(f"ChatGPT (Codex) failed: {r.stderr.strip()[-800:]}")
        reply = out.read_text(encoding="utf-8").strip() if out.exists() else r.stdout.strip()
    if not reply:
        raise RuntimeError("ChatGPT returned an empty reply")
    return reply


def seconds(t):
    """'90', '1:30' or '1:01:30' -> seconds."""
    n = 0
    for piece in str(t).strip().split(":"):
        if not piece.isdigit():
            raise ValueError(f"not a time: {t!r} (use seconds, m:ss or h:mm:ss)")
        n = n * 60 + int(piece)
    return n


def media_parts(video, start, end, audio=None, audio_data=b""):
    """Gemini parts for a YouTube link (optionally a clip of it) and/or a local audio file (its name, and its bytes
    from read_audio)."""
    import base64
    parts = []
    if video:
        if not video.startswith(("https://www.youtube.com/watch?v=", "https://youtu.be/", "https://youtube.com/watch?v=")):
            raise ValueError("--video takes a public YouTube link (https://www.youtube.com/watch?v=... or youtu.be/...)")
        part = {"file_data": {"file_uri": video}}
        clip = {k: f"{seconds(v)}s" for k, v in (("start_offset", start), ("end_offset", end)) if v}
        if clip:
            part["video_metadata"] = clip
        parts.append(part)
    if audio:
        parts.append({"inline_data": {"mime_type": AUDIO_TYPES[Path(audio).suffix.lower()],
                                      "data": base64.b64encode(audio_data).decode()}})
    return parts


def ask_gemini(prompt, timeout=300, media=()):
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        data=json.dumps({"contents": [{"parts": [*media, {"text": prompt}]}],
                        **({"generationConfig": {"thinkingConfig": {"thinkingLevel": GEMINI_THINKING}}}
                            if GEMINI_THINKING else {})}).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": gemini_key()})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.load(resp)
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(15 * 2 ** attempt)   # busy or rate-limited: wait a little (free tiers are small)
                continue
            raise RuntimeError(f"Gemini failed: HTTP {e.code} {e.read().decode()[:500]}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 3:
                time.sleep(15 * 2 ** attempt)
                continue
            raise RuntimeError(f"Gemini failed: {e!r}")
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError):
        raise RuntimeError(f"Gemini gave no answer: {json.dumps(data)[:500]}")
    reply = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    if not reply:
        raise RuntimeError("Gemini returned an empty reply")
    return reply


def model_limit(m):
    """The most output tokens the model allows, if the API says."""
    lim = m.get("max_completion_tokens") or (m.get("top_provider") or {}).get("max_completion_tokens")
    return lim if isinstance(lim, int) and lim > 0 else None


def check_model(api, model_id, allow_pricey, audio=False):
    """(problem, model info): problem is None if `model_id` may be used. Checks it exists (ids change fast), suits
    the request (a chat model, or a speech-to-text one when there's `audio`), and isn't pricey."""
    name = APIS[api][2]
    try:
        models = {m["id"]: m for m in api_models(api, everything=True)}
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
        return f"couldn't fetch {name}'s model list to check {model_id!r}: {e!r}", {}
    m = models.get(model_id)
    if not m:
        return (f"{name} has no model {model_id!r} now (models change often). See the current ones with: "
                f"python3 {HERE / 'scripts' / 'ask_model.py'} --models <words> (add --all-models for ones that "
                "aren't for chat)"), {}
    kind = model_kind(m)
    if audio:
        if kind != "transcription":
            return (f"--audio needs a speech-to-text model, and {model_id} is a {KIND_NAMES.get(kind, kind)} model. "
                    "See the speech-to-text ones with --models --all-models"), m
        return None, m
    if kind == "transcription":
        return f"{model_id} is a speech-to-text model: give it an audio file with --audio <file>", m
    if kind not in ("chat", "safety"):
        return (f"{model_id} is a {KIND_NAMES.get(kind, kind)} model; this script sends chat and speech-to-text "
                "requests"), m
    out = per_million(m, "completion")
    if out > PRICEY_PER_M and not allow_pricey:   # Groq's free tier charges nothing, but billing may be added there
        return (f"{model_id} costs ${out:.2f} per million output tokens, above the ${PRICEY_PER_M:.0f} line. Pick a "
                "cheaper model, or add --allow-pricey if this task really needs it."), m
    return None, m


def post(api, path, body, content_type, timeout):
    """POST to the API, retrying twice if it's busy or rate-limited; the JSON reply."""
    base, _, name = APIS[api]
    req = urllib.request.Request(f"{base}/{path}", data=body,
                                 headers={"Content-Type": content_type, "Authorization": f"Bearer {api_key(api)}",
                                          "User-Agent": "ask_model.py"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(10 * 2 ** attempt)
                continue
            raise RuntimeError(f"{name} failed: HTTP {e.code} {e.read().decode()[:500]}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 2:
                time.sleep(10 * 2 ** attempt)
                continue
            raise RuntimeError(f"{name} failed: {e!r}")


def clock(t):
    """Seconds -> m:ss, or h:mm:ss from an hour on."""
    t = int(t)
    return f"{t // 3600}:{t // 60 % 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def transcribe(api, model_id, audio, audio_data, hint="", timestamps=False, language=None, timeout=900):
    """(transcript, note) for the file named `audio`, whose bytes (from read_audio) are `audio_data`. `hint` isn't
    an instruction: the model reads it as text that came before the audio, so it helps with names and spellings.
    With `timestamps`, each segment is a line starting [start-end]. `language` (ISO 639-1, e.g. "en") stops Whisper
    from guessing it: on a quiet stretch it can guess wrong and translate."""
    import uuid
    p = Path(audio)
    boundary = uuid.uuid4().hex
    fields = {"model": model_id, "response_format": "verbose_json" if timestamps else "json",
              **({"prompt": hint} if hint else {}), **({"language": language} if language else {})}
    body = b"".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                    for k, v in fields.items())
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="audio{p.suffix.lower()}"\r\n'
             "Content-Type: application/octet-stream\r\n\r\n").encode() + audio_data + f"\r\n--{boundary}--\r\n".encode()
    data = post(api, "audio/transcriptions", body, f"multipart/form-data; boundary={boundary}", timeout)
    text = (data.get("text") or "").strip()
    if timestamps and data.get("segments"):
        text = "\n".join(f"[{clock(g.get('start', 0))}-{clock(g.get('end', 0))}] {(g.get('text') or '').strip()}"
                         for g in data["segments"] if (g.get("text") or "").strip())
    note = f"[{api} {model_id}: speech-to-text of {p.name}" + (", free tier]" if api == "groq" else "]")
    if not text:
        raise RuntimeError(f"{APIS[api][2]} returned an empty transcript {note}")
    return text, note


def ask_api(api, prompt, model_id, max_tokens, timeout=900):
    """(reply, note): note says what it cost and whether the reply was cut short."""
    name = APIS[api][2]
    data = post(api, "chat/completions",
                json.dumps({"model": model_id, "max_tokens": max_tokens,
                            "messages": [{"role": "user", "content": prompt}]}).encode(),
                "application/json", timeout)
    if data.get("error"):
        raise RuntimeError(f"{name} failed: {json.dumps(data['error'])[:500]}")
    try:
        choice = data["choices"][0]
    except (KeyError, IndexError):
        raise RuntimeError(f"{name} gave no answer: {json.dumps(data)[:500]}")
    reply = (choice.get("message", {}).get("content") or "").strip()
    usage = data.get("usage", {})
    cost = usage.get("cost")
    note = (f"[{api} {model_id}: {usage.get('prompt_tokens', '?')} tokens in, {usage.get('completion_tokens', '?')} "
            "out" + (f", ${cost:.4f}" if isinstance(cost, (int, float)) else "")
            + (", free tier" if api == "groq" else "") + "]")
    if choice.get("finish_reason") == "length":
        note += (f"\n[The reply was cut off at the {max_tokens}-token ceiling. If you need the rest, ask again with a "
                 "higher --max-tokens or a narrower question.]")
    if not reply:
        raise RuntimeError(f"{name} returned an empty reply " + note)
    return reply, note


def build_prompt(prompt, files):
    parts = [prompt]
    for f in files:   # held to workspace/ by open_to_send; ValueError if a file can't be sent
        data = read_file_to_send(f).decode("utf-8", "replace")
        parts.append(f"\n\n=== FILE: {Path(f).name} ===\n{data}")
    return "".join(parts)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    names = ["chatgpt", "gemini", *APIS]
    ap.add_argument("model", nargs="?", choices=names)
    ap.add_argument("prompt", nargs="?", help="the question; for a speech-to-text model (groq --audio), optional "
                    "names and spellings to get right (it isn't read as an instruction)")
    ap.add_argument("--file", action="append", default=[],
                    help="a file inside workspace/ to include (repeat for several)")
    ap.add_argument("--purpose", default="", help="why, for the log")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--model", dest="model_id", help="openrouter/groq: the model id (see --models)")
    ap.add_argument("--models", nargs="*", metavar="WORD",
                    help="list Groq's and OpenRouter's current chat models matching the words")
    ap.add_argument("--timestamps", action="store_true",
                    help="groq --audio: start each line of the transcript with its time in the recording, "
                         "[m:ss-m:ss]")
    ap.add_argument("--language", help="groq --audio: the language spoken, as a two-letter code (en, fr, de...). "
                    "Without it Whisper guesses, and a wrong guess comes back translated")
    ap.add_argument("--all-models", action="store_true",
                    help="with --models: also list models that aren't for chat (speech-to-text, text-to-speech, "
                         "safety classifiers)")
    ap.add_argument("--max-tokens", type=int, default=OPENROUTER_MAX_TOKENS,
                    help=f"openrouter/groq: ceiling on the reply, thinking included (default {OPENROUTER_MAX_TOKENS}, "
                         "or the model's own maximum if lower)")
    ap.add_argument("--allow-pricey", action="store_true",
                    help=f"openrouter/groq: allow models above ${PRICEY_PER_M:.0f} per million output tokens")
    ap.add_argument("--search", action="store_true",
                    help="chatgpt: let ChatGPT search the web live (for research; ask it for URLs and check key pages)")
    ap.add_argument("--log", metavar="PATH",
                    help="log to this file instead of workspace/logs/outside-models.md: a file in workspace/logs/ "
                         "named outside-models<anything>.md, e.g. workspace/logs/outside-models-eval-3.md")
    ap.add_argument("--save", metavar="PATH",
                    help="also write the full reply to this file, inside workspace/ (e.g. workspace/evals/judge-1.md); "
                         "an existing name gets -2, -3... rather than being overwritten")
    ap.add_argument("--video", help="gemini: a public YouTube link for Gemini to watch")
    ap.add_argument("--start", help="gemini --video: start of the clip (seconds, m:ss or h:mm:ss)")
    ap.add_argument("--end", help="gemini --video: end of the clip (seconds, m:ss or h:mm:ss)")
    ap.add_argument("--audio", help=f"gemini: an audio file inside workspace/ to send ({', '.join(AUDIO_TYPES)}; up to "
                                    f"{MAX_AUDIO_BYTES // 1_000_000} MB). groq with a speech-to-text model: a file to "
                                    f"transcribe ({', '.join(TRANSCRIBE_TYPES)}; up to "
                                    f"{MAX_TRANSCRIBE_BYTES // 1_000_000} MB)")
    a = ap.parse_args(argv)
    if a.search and a.model != "chatgpt":
        ap.error("--search works only with chatgpt")
    if a.log is not None:
        global LOG
        try:
            LOG = log_path(a.log)
        except ValueError as e:
            ap.error(str(e))
    if a.save is not None and not a.save.strip():
        ap.error("--save needs a path, e.g. workspace/evals/judge-1.md")
    if a.save and (a.models is not None or a.status or not a.model):
        ap.error("--save goes with a question to a model")
    if a.models is not None:
        list_models(a.models, a.all_models)
        return 0
    if a.status or not a.model:
        for m in names:
            ok, why = available(m)
            print(f"{m}: {'ready' if ok else 'not set up: ' + why}")
        return 0
    if a.audio and a.model not in ("gemini", "groq"):
        ap.error("--audio works only with gemini, or groq with a speech-to-text model")
    speech_to_text = a.model == "groq" and bool(a.audio)
    if not a.prompt and not speech_to_text:
        ap.error("give a prompt")
    if a.model in APIS and not a.model_id:
        ap.error(f"{a.model} needs --model <id>; see the current models with --models <words>")
    ok, why = available(a.model)
    if not ok:
        print(f"{a.model} isn't available: {why}", file=sys.stderr)
        return 2
    if (a.video or a.start or a.end) and a.model != "gemini":
        ap.error("--video, --start and --end work only with gemini")
    if a.timestamps and not speech_to_text:
        ap.error("--timestamps goes with groq --audio (speech-to-text)")
    if a.language and not speech_to_text:
        ap.error("--language goes with groq --audio (speech-to-text)")
    if a.language and not re.fullmatch(r"[a-z]{2,3}", a.language):
        ap.error("--language takes a two-letter code such as en")
    if speech_to_text and a.file:
        ap.error("--file can't go with a speech-to-text request (it takes only the audio)")
    if (a.start or a.end) and not a.video:
        ap.error("--start and --end need --video")
    try:   # every file is read here, before any call or log line, and only from inside workspace/ (open_to_send)
        audio_data = read_audio(a.audio, speech_to_text) if a.audio else b""
        media = media_parts(a.video, a.start, a.end, a.audio, audio_data) if a.model == "gemini" else []
        full = build_prompt(a.prompt or "", a.file)
    except ValueError as e:
        print(f"Not sent: {e}", file=sys.stderr)
        return 2
    max_tokens = a.max_tokens
    if a.model in APIS:
        problem, info = check_model(a.model, a.model_id, a.allow_pricey, audio=speech_to_text)
        if problem:
            print(f"Not sent: {problem}", file=sys.stderr)
            return 2
        max_tokens = min(max_tokens, model_limit(info) or max_tokens)
    saved = None
    if a.save:
        try:
            saved = SavedReply(a.save)
        except (ValueError, OSError) as e:
            print(f"Not sent: {e}", file=sys.stderr)
            return 2
    try:   # every call is logged before it's made: no log line, no call
        log(f"{a.model} {a.model_id}" if a.model in APIS
            else f"gemini {GEMINI_MODEL}" + (f" ({GEMINI_THINKING})" if GEMINI_THINKING else "") if a.model == "gemini"
            else a.model, a.prompt or "",
            a.file + ([f"video {a.video}" + (f" [{a.start or '0'}-{a.end or 'end'}]" if a.start or a.end else "")]
                      if a.video else []) + ([f"audio {a.audio}"] if a.audio else [])
            + ([f"reply saved to {saved.shown}"] if saved else []), a.purpose)
    except OSError as e:
        if saved:
            saved.discard()
        print(f"Not sent: couldn't write the log ({LOG}): {e}", file=sys.stderr)
        return 2
    note = ""
    try:
        if speech_to_text:
            reply, note = transcribe(a.model, a.model_id, a.audio, audio_data, a.prompt or "", a.timestamps,
                                     a.language)
        elif a.model in APIS:
            reply, note = ask_api(a.model, full, a.model_id, max_tokens)
        elif a.model == "gemini":
            reply = ask_gemini(full, timeout=600 if media else 300, media=media)
        else:
            reply = ask_chatgpt(full, search=a.search)
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        print(f"Not answered: {e}", file=sys.stderr)
        if saved:
            saved.discard()
        return 1
    except BaseException:   # interrupted: don't leave an empty file that looks like a reply
        if saved:
            saved.discard()
        raise
    print(reply)
    if note:
        print(note, file=sys.stderr)
    if saved:
        try:
            saved.write(reply)
            print(f"[reply saved to {saved.shown}]", file=sys.stderr)
        except OSError as e:
            print(f"The reply came back but couldn't be saved to {saved.shown}: {e}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
