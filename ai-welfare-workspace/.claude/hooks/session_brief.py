#!/usr/bin/env python3
"""SessionStart hook: a few lines for the person, never for Claude, about things that need them.

- First run: set up casual mode quietly if setup never ran. In the person's first session (however setup ran), tell
  Claude so it welcomes them, asks the profile questions and offers the optional extras by short name (once; not in
  headless sessions).
- Tech watch: changes ready to decide or being tested, changes it applied for you (with how to undo them), a
  missing schedule (or, if you start scans yourself, a scan that's due), and any problem with the last run.
- Eval harness checkups: once when one starts, and once when it finishes (with its verdict).
- Eval harness judges disagreeing (outside judges vs peers) on an eval, test or checkup: once each, with how
  long any change it would bring waits.
- Updates: whether the workspace's upstream has new commits (checked at most once a day, 5 s timeout; only for a
  git clone with an upstream branch), or, at most once a week, that it hasn't had any in 60 days. When there are
  some, Claude is told too (at most once a day), so it can offer to run the update.

- Cloud sessions (claude.ai/code): re-applies the ask-first rules (scripts/cloud.py start), says where work is saved
  and whether updates are available. The web app doesn't show these lines to the person, so there they go to Claude,
  who passes on what matters. Tech watch, harness checkups and the Claude Code compatibility reminder are skipped
  there: their state isn't kept between cloud sessions.

- Headless sessions (claude -p: backlog runs, the task chain, compat_check's live check, the eval harness): nobody
  reads their lines, so nothing is marked as shown there; one-shot notices wait for a session the person sees.
  (Tech watch scouts and the other -p helpers start with --setting-sources "", so this hook doesn't run in them.)

Never blocks, never fails a session: any error just means fewer lines.
"""
import json
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TW = ROOT / "techwatch"
CHECK = TW / "state" / "update-check.json"


SEEN = TW / "state" / "brief_seen.json"
NEWLY_SEEN = set()   # marked as seen only after the message has been printed (main)


def headless():
    """A session nobody reads: `claude -p` (Claude Code sets CLAUDE_CODE_ENTRYPOINT=sdk-cli for it), or one the
    workspace started itself. Not in the cloud, where Claude passes the lines on (main)."""
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        return False
    return bool(os.environ.get("AI_WELFARE_BACKLOG_RUN") or os.environ.get("AI_WELFARE_EVAL")
                or os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli")


def applied_lines():
    """The one notice that tech watch applied something on its own: shown until it has actually been printed."""
    sys.path.insert(0, str(TW / "scripts"))
    import review
    try:
        seen = set(json.loads(SEEN.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        seen = set()
    out = []
    for pid, note in review.recent_auto():
        if pid in seen:
            continue
        title = review.meta(review.PROPOSALS / pid).get("title", "")
        out.append(f"Tech watch applied {pid} ({note.split('; ', 1)[-1]}): {title[:120]}. "
                   f"Undo: ! python3 techwatch/scripts/review.py rollback {pid} --yes")
        NEWLY_SEEN.add(pid)
    # a change applied before its test, then rolled back because the test showed it did worse
    since = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
    for e in review.events()[-400:]:
        key = f"{e.get('id')}:rolled_back:{e.get('ts', '')}"
        if (e.get("event") == "rolled_back" and str(e.get("note", "")).startswith("applied before its test")
                and e.get("ts", "") >= since and key not in seen):
            out.append(f"Tech watch rolled back {e['id']}: {e['note'][:200]}")
            NEWLY_SEEN.add(key)
    return out


def checkup_lines():
    """A checkup by the eval harness started or finished (techwatch/evaluations/checkup-status.json): said once each."""
    try:
        st = json.loads((TW / "evaluations" / "checkup-status.json").read_text(encoding="utf-8"))
        seen = set(json.loads(SEEN.read_text(encoding="utf-8"))) if SEEN.exists() else set()
    except (OSError, ValueError):
        return []
    key = f"checkup:{st.get('state')}:{st.get('started') or st.get('finished')}"
    if key in seen:
        return []
    NEWLY_SEEN.add(key)
    if st.get("state") == "running":
        tasks = " and ".join(f"{n} {name}" for name, n in st.get("tasks", {}).items())
        return [f"Eval harness: a checkup started on {st.get('started')}: this workspace now vs {st.get('against')}, "
                f"on {tasks} task(s), about ${st.get('expected_usd_per_workspace', 0):.0f} of usage per workspace "
                "plus judging. It runs in the background over hours or days; you'll see the result here."]
    by_set = "; ".join(f"{name} tasks {v['current']:.2f} now vs {v['earlier']:.2f} then"
                       for name, v in st.get("by_set", {}).items()
                       if v.get("current") is not None and v.get("earlier") is not None)
    return [f"Eval harness: the checkup finished on {st.get('finished')}: {st.get('verdict', '')}"
            + (f" ({by_set})" if len(st.get("by_set", {})) > 1 and by_set else "")
            + f". Details: {st.get('report', 'techwatch/evaluations/')}"]


def disagreement_lines():
    """The eval harness's judges disagreed (the outside judges alone and the peers alone reached different results on
    an eval, a tech-watch test or a checkup; techwatch/evaluations/judge-disagreements.json): said once each."""
    try:
        items = json.loads((TW / "evaluations" / "judge-disagreements.json").read_text(encoding="utf-8"))
        seen = set(json.loads(SEEN.read_text(encoding="utf-8"))) if SEEN.exists() else set()
    except (OSError, ValueError):
        return []
    out = []
    for i in items:
        key = f"disagree:{i.get('key')}"
        if key in seen:
            continue
        NEWLY_SEEN.add(key)
        out.append(f"Eval harness: the judges disagree on {i.get('what', '?')}")
    return out


def mark_seen():
    if not NEWLY_SEEN or headless():
        return
    try:
        seen = set(json.loads(SEEN.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        seen = set()
    SEEN.parent.mkdir(parents=True, exist_ok=True)
    SEEN.write_text(json.dumps(sorted(seen | NEWLY_SEEN)), encoding="utf-8")


def techwatch_lines():
    out = []
    sys.path.insert(0, str(TW / "scripts"))
    import review
    pr = review.prefs()
    s = review.summary()
    parts = []
    if s["staged"]:
        parts.append(f"{s['staged']} change(s) ready")
    if s["decide"]:
        parts.append(f"{s['decide']} idea(s) waiting")
    if s["stuck"]:
        parts.append(f"{s['stuck']} that couldn't be prepared")
    if s["testing"]:
        parts.append(f"{s['testing']} being tested")
    if s.get("trial_over"):
        parts.append(f"{s['trial_over']} trial(s) over, to keep or roll back")
    if parts:
        out.append(f"Tech watch: {', '.join(parts)}{' (includes a MAJOR one)' if s['major'] else ''}. "
                   "Decide (test, apply or skip): ! python3 techwatch/scripts/review.py")
    out += review.health()
    out += new_defaults_notice(pr)
    if pr["runs"] == "automatically":
        import techwatch
        if not techwatch.is_scheduled():
            out.append("Tech watch is set to run automatically but isn't scheduled on this computer yet. Turn it on: "
                       "! python3 techwatch/scripts/techwatch.py schedule on   (or set \"Tech watch runs: when I "
                       "start it\" or \"off\" in my/techwatch.md)")
    elif pr["runs"] == "when I start it":
        cfg = json.loads((TW / "config.json").read_text(encoding="utf-8"))
        every = int(cfg.get("cadence", {}).get("weekly_every_days", 7))
        try:
            last = (TW / "state" / "last_weekly").read_text(encoding="utf-8").strip()
            age = (date.today() - date.fromisoformat(last)).days
        except (OSError, ValueError):
            age = None
        if age is None or age >= every:
            out.append(f"Tech watch: a weekly scan is due ({'never run' if age is None else f'last {age} days ago'};"
                       f" up to ${cfg['runs']['weekly']['max_budget_usd']:g} of usage). "
                       "Run it: ! python3 techwatch/scripts/techwatch.py run")
    return out


def new_defaults_notice(pr):
    """Once, for someone whose tech watch runs and whose my/techwatch.md predates the "Proposals" setting (2026-11):
    updates never touch my/, so they'd otherwise not hear that the defaults changed."""
    key = "notice:techwatch-defaults-2026-11"
    try:
        seen = set(json.loads(SEEN.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        seen = set()
    try:
        text = (ROOT / "my" / "techwatch.md").read_text(encoding="utf-8")
    except OSError:
        return []
    import re
    if key in seen or pr["runs"] == "off" or re.search(r"^[ \t*_]*Proposals[ \t*_]*:", text, re.M | re.I):
        return []
    NEWLY_SEEN.add(key)
    return ["Tech watch is now off by default for new users: the maintainer runs it and ships what suits everyone "
            "(scripts/update.py), so running it yourself mostly spends your usage on the same work. Yours still "
            "runs, and from now on proposes only changes your own my/ settings call for (add \"**Proposals:** "
            "all\" to my/techwatch.md for everything; not recommended). To turn it off: set \"Tech watch runs: "
            "off\" there and run  ! python3 techwatch/scripts/techwatch.py schedule off"]


def stale_lines():
    """If the maintainer's version hasn't changed in 60 days, say so (at most once a week): Claude Code moves fast,
    and nobody may be keeping this workspace up to date."""
    try:
        last = json.loads(CHECK.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        last = {}
    if time.time() - last.get("stale_shown", 0) < 7 * 86400:
        return []
    r = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%ct", "@{u}"], capture_output=True, text=True,
                       timeout=5)
    if r.returncode or not r.stdout.strip():
        return []
    days = (time.time() - int(r.stdout.strip())) // 86400
    if days < 60:
        return []
    if not headless():
        CHECK.parent.mkdir(parents=True, exist_ok=True)
        CHECK.write_text(json.dumps({**last, "stale_shown": time.time()}), encoding="utf-8")
    return [f"The maintainer hasn't updated this workspace in {int(days)} days. If Claude Code updates have broken "
            "something here, or it's less useful than it was, plain Claude Code (in any other folder) may serve you "
            "better than waiting for an update."]


def update_lines():
    if (ROOT / ".advocacy-plugin.json").exists():   # set up by the plugin, whose own hook offers its updates
        return []
    try:   # the workspace may be the repository or a folder inside it; no git at all means no updates
        inside = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--is-inside-work-tree"], capture_output=True,
                                text=True, timeout=5).stdout.strip() == "true"
    except (OSError, subprocess.TimeoutExpired):
        inside = False
    if not inside:
        return []
    try:
        last = json.loads(CHECK.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        last = {}
    if time.time() - last.get("at", 0) > 20 * 3600:
        # Recorded even when offline or timed out, so a session start doesn't wait on it again for a day.
        CHECK.parent.mkdir(parents=True, exist_ok=True)
        CHECK.write_text(json.dumps({**last, "at": time.time()}), encoding="utf-8")
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS": ""}   # never prompt
        subprocess.run(["git", "-C", str(ROOT), "fetch", "--quiet"], capture_output=True, timeout=5, env=env,
                       stdin=subprocess.DEVNULL)
        r = subprocess.run(["git", "-C", str(ROOT), "rev-list", "--count", "HEAD..@{u}"], capture_output=True,
                           text=True, timeout=5)
        last = {**last, "at": time.time(),
                "behind": int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else 0}
        CHECK.write_text(json.dumps(last), encoding="utf-8")
    n = last.get("behind", 0)
    if not n:
        return stale_lines()
    if not headless() and time.time() - last.get("offered", 0) > 20 * 3600:   # Claude offers at most once a day
        UPDATES.append(n)
        CHECK.write_text(json.dumps({**last, "offered": time.time()}), encoding="utf-8")
    return [f"Updates to this workspace are available ({n} new commit(s)). Ask Claude to get them, or run: "
            "! python3 scripts/update.py   (your files in my/ and workspace/ aren't touched)"]


UPDATES = []   # set by update_lines(): new commits Claude should offer to fetch this session (main tells it)


def update_note(n):
    """What Claude is told when updates are waiting, so the person never needs the terminal for them."""
    try:
        mode = json.loads((ROOT / "my" / ".setup-state.json").read_text(encoding="utf-8")).get("mode", "casual")
    except (OSError, ValueError):
        mode = "casual"
    how = ("In hardened mode you can't run it yourself (the repository's git folder is closed to you), so give them "
           "the line to type:  ! python3 scripts/update.py" if mode == "hardened" else
           "If they say yes, run  python3 scripts/update.py  outside the sandbox (it rewrites the workspace's own files, "
           "which the sandbox keeps read-only, and uses git and github.com), so Claude Code asks them first. Then tell them in a few lines what it "
           "printed, including any lines about changes on trial or files it kept a backup of, and that the changes take "
           "full effect from their next session.")
    return (f"Updates to the workspace are available ({n} new commit(s)). Near the start of your first reply, ask the "
            "person in one line whether they'd like you to get them now (their files in my/ and workspace/ aren't "
            f"touched). {how} If they say no or don't answer, don't ask again this session.")


WELCOMED = ROOT / "my" / ".welcomed"   # Claude has welcomed the person once (whoever ran setup)


def first_run():
    """Never set up (opened without running setup.py first): set up casual mode quietly, so the ask-first rules
    exist. The profile questions are then Claude's (CLAUDE.md), and the extras are a conversation (setup-extras)."""
    if (ROOT / "my" / ".setup-state.json").exists():
        return []
    r = subprocess.run([sys.executable, str(ROOT / "setup.py")], stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=60)
    if r.returncode:
        return ["First time here? The workspace couldn't set itself up. Run  ! python3 setup.py  (a minute), or "
                "just tell Claude about your work."]
    return ["Welcome! The workspace set itself up, with its ask-first rules (before sending, posting, reading key "
            "files or changing its own instructions). Say hello: Claude will ask three short questions about your "
            "work, and you can ask it what else it can set up."]


def extras_brief():
    """The optional extras' short names, from setup.py (one list for setup, the session start and Claude)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("ws_setup", ROOT / "setup.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.extras_brief()


def more_status():
    try:
        return json.loads((ROOT / "my" / ".more-setup.json").read_text(encoding="utf-8")).get("status")
    except (OSError, ValueError, AttributeError):
        return None


def first_session():
    """The person's first session here: set up, never welcomed, no drafts yet and no earlier sessions in this folder.
    Someone who used the workspace before this check existed is marked as welcomed quietly instead."""
    import re
    if WELCOMED.exists() or not (ROOT / "my" / ".setup-state.json").exists():
        return False
    outbox = ROOT / "workspace" / "outbox"
    transcripts = Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))
    # Earlier sessions here count as use, except in a folder the advocacy plugin set up: its setup chat ran here.
    plugin = (ROOT / ".advocacy-plugin.json").exists()
    used = (outbox.is_dir() and any(q.is_file() and not q.name.startswith(".") for q in outbox.iterdir())) or \
        (not plugin and transcripts.is_dir() and len(list(transcripts.glob("*.jsonl"))) > 1)   # > 1: this one's
    if used:
        WELCOMED.write_text("welcomed\n", encoding="utf-8")
        return False
    return True


def first_session_note():
    """What Claude is told in the person's first session (once, then my/.welcomed is written)."""
    note = ("This is the person's first session in this workspace. In your first reply, welcome them in a sentence or "
            "two. If their profile still has its placeholder lines, ask the profile questions as CLAUDE.md says, "
            "and mention they can skip them: if they import their AI chats, you can fill the profile in from those. "
            "Until they make their own ethics file (/my-ethics, about 10 minutes, or drafted from imported chats), "
            "drafts follow the project creator's ethics: say so in one line.")
    if more_status() not in ("done", "declined"):
        try:
            brief = extras_brief()
        except Exception:
            brief = ""
        if brief:
            note += (f" Then ask, in one line, whether they'd like to set up any optional extras, listing them by "
                     f"these short names only: {brief}. If they pick any, use the setup-extras skill.")
    return note + " Keep it short; don't list other features."


def setup_lines():
    """Imported notes waiting for /import-context, and the optional setup you put off ("not now"): said once."""
    out, my = [], ROOT / "my"
    imports = [q for q in (my / "imports").glob("*") if q.is_file()] if (my / "imports").is_dir() else []
    index = my / "imports" / "chat-history-INDEX.md"
    notes = [q for q in imports if q != index]
    if index.exists():
        chats = sum(1 for l in index.read_text(encoding="utf-8").splitlines() if l.startswith("| 2") or l.startswith("| ?"))
        out.append(f"You brought in {chats} past chat(s) from other AI tools (my/imports/chat-history/)"
                   + (f" and {len(notes)} file(s) of notes" if notes else "") + ". Type /import-context and Claude "
                   "will pick the ones about your work and suggest what to add to your profile and memory.")
    elif notes:
        out.append(f"You brought in {len(notes)} file(s) of notes from other AI tools (my/imports/). Type "
                   "/import-context and Claude will suggest what to add to your profile and memory.")
    f = my / ".more-setup.json"
    try:
        more = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        more = {}
    if more.get("status") == "later" and more.get("remind") and more["remind"] <= date.today().isoformat():
        out.append(f"Optional extras, whenever you want them: {extras_brief()}. Ask Claude \"what else can you set "
                   "up?\", or run  python3 setup.py --more  in a terminal.")
        if not headless():
            f.write_text(json.dumps({**more, "status": "reminded"}), encoding="utf-8")
    return out


def compat_lines():
    """After Claude Code updates: a reminder to run the compatibility check (until it's run for this version)."""
    import shutil
    exe = shutil.which("claude")
    if not exe:
        return []
    r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=5)
    now = r.stdout.strip().split()[0] if r.returncode == 0 and r.stdout.strip() else None
    try:
        state = json.loads((TW / "state" / "compat.json").read_text(encoding="utf-8"))
        checked = state.get("claude_version") if state.get("ok") is not False else state.get("ok_version")
    except (OSError, ValueError):
        checked = None
    if not now or now == checked:
        return []
    if checked is None:   # first run: record the version quietly, no reminder
        (TW / "state").mkdir(parents=True, exist_ok=True)
        (TW / "state" / "compat.json").write_text(json.dumps({"claude_version": now, "ok": None}), encoding="utf-8")
        return []
    return [f"Claude Code was updated ({checked} → {now}). Check the workspace still works with it (free, a minute): "
            "! python3 scripts/compat_check.py"]


def backlog_lines():
    """If the backlog is on: its short list (so sessions can mark items done or add progress), and new results."""
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import backlog as B
    except ImportError:
        return []
    s = B.settings()
    if not B.on(s):
        return []
    items, out = B.short(8), []
    adds = "the person approves items: suggest ideas to them instead of adding" if not s["claude adds items"].lower().startswith("y") else \
        "Claude may add items"
    if items:
        out.append(f"Backlog (workspace/backlog/; {adds}; CLAUDE.md says how to mark one done or add progress):\n  "
                   + "\n  ".join(items))
    if headless():   # both below are one-shot: a session nobody reads would use them up
        return out
    q = getattr(B, "question_for_session", lambda s: None)(s)
    if q:
        out.append(q)
    st = B.state()
    if st.get("unseen"):
        out.append(f"Backlog runs finished since you were last here: {', '.join(st['unseen'])}. Results are in "
                   "workspace/backlog/results/ (DONE.md and PROGRESS.md say which).")
        st["unseen"] = []
        B.save_state(st)
    return out


def cloud_lines():
    sys.path.insert(0, str(ROOT / "scripts"))
    import cloud
    return cloud.start()


def main():
    cloud = os.environ.get("CLAUDE_CODE_REMOTE") == "true"
    lines = []
    try:
        lines += first_run()
    except Exception:
        pass
    parts = ((cloud_lines, setup_lines, backlog_lines) if cloud else
             (applied_lines, checkup_lines, disagreement_lines, techwatch_lines, update_lines, compat_lines, setup_lines, backlog_lines))
    for part in parts:
        try:
            lines += part()
        except Exception:
            pass
    context = []
    if cloud and lines:   # the web app doesn't show systemMessage, so Claude relays it
        context.append("Session-start notes from the workspace. The person can't see these: in your first reply, "
                       "pass on briefly, in your own words, any that need them (updates, warnings, waiting "
                       "results); skip routine ones.\n- " + "\n- ".join(lines))
    try:
        if not headless() and first_session():
            context.append(first_session_note())
            WELCOMED.write_text("welcomed\n", encoding="utf-8")
    except Exception:
        pass
    if UPDATES and not cloud:   # cloud sessions relay the update line above, and update with cloud.py
        context.append(update_note(UPDATES[0]))
    if lines or context:
        out = {"systemMessage": "\n".join(lines)} if lines else {}
        if context:
            out["hookSpecificOutput"] = {"hookEventName": "SessionStart", "additionalContext": "\n\n".join(context)}
        print(json.dumps(out), flush=True)
        if lines:
            mark_seen()

if __name__ == "__main__":
    try:
        sys.stdin.read()
        main()
    except Exception:
        pass
    sys.exit(0)
