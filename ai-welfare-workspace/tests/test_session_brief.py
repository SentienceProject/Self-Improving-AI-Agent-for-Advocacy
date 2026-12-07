"""session_brief.py: the person's first session tells Claude to welcome them and offer the extras, and waiting
updates make Claude offer them; never in headless runs such as evals."""
import contextlib
import importlib.util
import io
import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PARTS = ("first_run", "applied_lines", "checkup_lines", "disagreement_lines", "techwatch_lines", "update_lines",
         "compat_lines", "setup_lines", "backlog_lines", "cloud_lines")
HEADLESS_VARS = ("CLAUDE_CODE_REMOTE", "AI_WELFARE_EVAL", "AI_WELFARE_BACKLOG_RUN", "CLAUDE_CODE_ENTRYPOINT")


def load():
    spec = importlib.util.spec_from_file_location("session_brief_t", ROOT / ".claude" / "hooks" / "session_brief.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def env(**extra):
    clean = {k: v for k, v in os.environ.items() if k not in HEADLESS_VARS}
    return mock.patch.dict(os.environ, {**clean, **extra}, clear=True)


def fake_root(d, outbox_file=False, more=None):
    root = Path(d) / "ws"
    (root / "my").mkdir(parents=True)
    (root / "my" / ".setup-state.json").write_text("{}")
    (root / "workspace" / "outbox").mkdir(parents=True)
    (root / "workspace" / "outbox" / ".gitkeep").write_text("")   # a fresh download has this
    if outbox_file:
        (root / "workspace" / "outbox" / "draft.md").write_text("x")
    if more:
        (root / "my" / ".more-setup.json").write_text(json.dumps({"status": more}))
    (root / "setup.py").write_text((ROOT / "setup.py").read_text())   # extras_brief() reads it, and its style.py
    (root / "scripts").mkdir()
    (root / "scripts" / "style.py").write_text((ROOT / "scripts" / "style.py").read_text())
    return root


def run(b, lines=(), **extra):
    """main()'s JSON output, with every part of the brief stubbed out."""
    out = io.StringIO()
    with env(**extra), mock.patch.object(b, "mark_seen", lambda: None), contextlib.ExitStack() as stack, \
            contextlib.redirect_stdout(out):
        for n in PARTS:
            stack.enter_context(mock.patch.object(b, n, (lambda: list(lines)) if n == "first_run" else (lambda: [])))
        b.main()
    return json.loads(out.getvalue()) if out.getvalue().strip() else {}


def brief_for(d, **kw):
    b = load()
    b.ROOT = fake_root(d, **{k: kw.pop(k) for k in ("outbox_file", "more") if k in kw})
    b.WELCOMED = b.ROOT / "my" / ".welcomed"
    return b


class TestFirstSession(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(Path, "home", lambda: Path(self.home.name))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.home.cleanup()

    def test_first_session_welcomes_and_lists_the_extras_once(self):
        with tempfile.TemporaryDirectory() as d:
            b = brief_for(d)
            ctx = run(b, CLAUDE_CODE_ENTRYPOINT="cli")["hookSpecificOutput"]["additionalContext"]
            self.assertIn("first session", ctx)
            self.assertIn("import AI chats, phone notifications", ctx)
            self.assertNotIn("usage backlog", ctx)   # no eval harness beside this folder: the extras that need it are left out
            self.assertTrue(b.WELCOMED.exists())
            self.assertEqual(run(b, CLAUDE_CODE_ENTRYPOINT="cli"), {})

    def test_no_extras_offer_after_the_menu_was_done(self):
        with tempfile.TemporaryDirectory() as d:
            b = brief_for(d, more="done")
            ctx = run(b, CLAUDE_CODE_ENTRYPOINT="cli")["hookSpecificOutput"]["additionalContext"]
            self.assertIn("first session", ctx)
            self.assertNotIn("phone notifications", ctx)

    def test_someone_who_used_it_before_isnt_welcomed(self):
        with tempfile.TemporaryDirectory() as d:
            b = brief_for(d, outbox_file=True)
            self.assertEqual(run(b, CLAUDE_CODE_ENTRYPOINT="cli"), {})
            self.assertTrue(b.WELCOMED.exists())

    def test_earlier_sessions_count_except_the_plugins_setup_chat(self):
        with tempfile.TemporaryDirectory() as d:
            b = brief_for(d)
            t = Path(self.home.name) / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(b.ROOT))
            t.mkdir(parents=True)
            (t / "a.jsonl").write_text("")
            (t / "b.jsonl").write_text("")
            (b.ROOT / ".advocacy-plugin.json").write_text("{}")   # set up by the plugin, in a chat in this folder
            self.assertIn("first session", run(b, CLAUDE_CODE_ENTRYPOINT="cli")["hookSpecificOutput"]["additionalContext"])
            b2 = brief_for(Path(d) / "other")                   # a git download with two earlier sessions
            t2 = Path(self.home.name) / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(b2.ROOT))
            t2.mkdir(parents=True)
            (t2 / "a.jsonl").write_text("")
            (t2 / "b.jsonl").write_text("")
            self.assertEqual(run(b2, CLAUDE_CODE_ENTRYPOINT="cli"), {})

    def test_not_in_eval_or_headless_runs(self):
        for e in ({"AI_WELFARE_EVAL": "1"}, {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, {"AI_WELFARE_BACKLOG_RUN": "1"}):
            with tempfile.TemporaryDirectory() as d:
                b = brief_for(d)
                self.assertEqual(run(b, **e), {}, e)
                self.assertFalse(b.WELCOMED.exists())

    def test_cloud_keeps_its_relay_and_adds_the_welcome(self):
        with tempfile.TemporaryDirectory() as d:
            b = brief_for(d)
            ctx = run(b, lines=["Cloud session: ..."], CLAUDE_CODE_REMOTE="true")["hookSpecificOutput"][
                "additionalContext"]
            self.assertIn("Session-start notes", ctx)
            self.assertIn("first session", ctx)


class TestUpdateOffer(unittest.TestCase):
    @unittest.skipIf((ROOT / ".advocacy-plugin.json").exists(), "a folder the plugin set up updates through the plugin")
    def test_claude_offers_updates_once_a_day(self):
        b = load()
        with tempfile.TemporaryDirectory() as d, env(CLAUDE_CODE_ENTRYPOINT="cli"):
            b.CHECK = Path(d) / "update-check.json"
            b.CHECK.write_text(json.dumps({"at": time.time(), "behind": 3}))
            self.assertIn("Ask Claude to get them", b.update_lines()[0])
            self.assertEqual(b.UPDATES, [3])
            b.UPDATES.clear()
            b.update_lines()   # a second session the same day: the line stays, the offer doesn't
            self.assertEqual(b.UPDATES, [])

    def test_note_depends_on_the_mode(self):
        b = load()
        with tempfile.TemporaryDirectory() as d:
            b.ROOT = Path(d)
            (b.ROOT / "my").mkdir()
            self.assertIn("run  python3 scripts/update.py", b.update_note(2))
            (b.ROOT / "my" / ".setup-state.json").write_text(json.dumps({"mode": "hardened"}))
            self.assertIn("! python3 scripts/update.py", b.update_note(2))
            self.assertNotIn("run  python3", b.update_note(2))


if __name__ == "__main__":
    unittest.main()
