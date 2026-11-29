"""Tests for ask_model.py --save: the reply lands in a file under workspace/, and nowhere else.

ask_model.py runs outside Claude Code's sandbox, so these check that --save can't be used to write outside
workspace/ (paths, '..', symlinks, a symlink swapped in during the call) or to overwrite anything. No model is called.
"""

import contextlib
import importlib.util
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path

if os.name == "nt":
    raise unittest.SkipTest("the symlink checks use Linux and macOS file features; hardened mode needs those too")

HERE = Path(__file__).resolve().parent
CANDIDATES = [HERE.parent / "scripts" / "ask_model.py", HERE / "ask_model.py"]
spec = importlib.util.spec_from_file_location("ask_model", next(p for p in CANDIDATES if p.exists()))
am = importlib.util.module_from_spec(spec)
spec.loader.exec_module(am)

REPLY = "Score: 7/10\n\nThe draft's second claim is unsupported."


class SaveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ws = self.tmp / "workspace"
        self.ws.mkdir()
        self.outside = self.tmp / "outside"
        self.outside.mkdir()
        self.calls = []
        self.saved = {k: getattr(am, k) for k in ("HERE", "LOG", "available", "ask_gemini", "ask_chatgpt",
                                                  "ask_api", "check_model")}
        am.HERE = self.tmp
        am.LOG = self.ws / "logs" / "outside-models.md"
        am.available = lambda m: (True, "")
        am.ask_gemini = lambda prompt, **kw: self.calls.append(prompt) or REPLY
        am.ask_chatgpt = lambda prompt, **kw: self.calls.append(prompt) or REPLY
        am.check_model = lambda *a, **kw: (None, {})
        am.ask_api = lambda api, prompt, mid, mt: self.calls.append(prompt) or (REPLY, "[groq x: 1 in, 2 out]")

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(am, k, v)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = am.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_reply_saved_and_still_printed_and_logged(self):
        code, out, err = self.run_main("gemini", "Judge this, please.", "--save", "workspace/evals/judge-1.md")
        self.assertEqual(code, 0)
        self.assertEqual((self.ws / "evals" / "judge-1.md").read_text(encoding="utf-8"), REPLY + "\n")
        self.assertIn(REPLY, out)
        self.assertIn("reply saved to workspace/evals/judge-1.md", err)
        self.assertIn("reply saved to workspace/evals/judge-1.md", am.LOG.read_text(encoding="utf-8"))

    def test_every_route_saves(self):
        for i, args in enumerate((["chatgpt", "q"], ["groq", "--model", "m", "q"], ["openrouter", "--model", "m", "q"])):
            code, _, err = self.run_main(*args, "--save", f"workspace/r{i}.md")
            self.assertEqual(code, 0, err)
            self.assertEqual((self.ws / f"r{i}.md").read_text(encoding="utf-8"), REPLY + "\n")

    def test_absolute_path_inside_workspace_works(self):
        code, _, _ = self.run_main("gemini", "q", "--save", str(self.ws / "a.md"))
        self.assertEqual(code, 0)
        self.assertTrue((self.ws / "a.md").exists())

    def test_existing_file_is_not_overwritten(self):
        (self.ws / "j.md").write_text("earlier reply")
        self.run_main("gemini", "q", "--save", "workspace/j.md")
        self.run_main("gemini", "q", "--save", "workspace/j.md")
        self.assertEqual((self.ws / "j.md").read_text(), "earlier reply")
        self.assertEqual((self.ws / "j-2.md").read_text(), REPLY + "\n")
        self.assertEqual((self.ws / "j-3.md").read_text(), REPLY + "\n")

    def test_paths_outside_workspace_are_refused_before_any_call(self):
        for bad in (str(self.outside / "x.md"), "scripts/x.md", "workspace/../scripts/x.md", "x.md",
                    "workspace", "workspace/.env", "workspace/sub/.env.local"):
            code, _, err = self.run_main("gemini", "q", "--save", bad)
            self.assertEqual(code, 2, bad)
            self.assertIn("Not sent", err)
        self.assertEqual(self.calls, [])
        self.assertEqual(list(self.outside.iterdir()), [])
        self.assertFalse((self.tmp / "scripts").exists())

    def test_protected_folders_are_refused(self):
        for folder in am.SAVE_PROTECTED:
            (self.ws / folder).mkdir(exist_ok=True)
        for bad in ("workspace/logs/preflight-2026-11-28.json", "workspace/logs/sub/x.md", "workspace/Logs/x.md",
                    "workspace/index/x", "workspace/staging/x", "workspace/repos/x", "workspace/corpus/fake.txt",
                    "workspace/evals/../logs/x.md"):
            code, _, err = self.run_main("gemini", "q", "--save", bad)
            self.assertEqual(code, 2, bad)
            self.assertIn("protected", err)
        self.assertEqual(self.calls, [])
        for folder in am.SAVE_PROTECTED:
            self.assertEqual(list((self.ws / folder).iterdir()), [], folder)

    def test_protected_list_covers_hardened_mode(self):
        """Every workspace/ folder hardened mode keeps Claude from writing must be in SAVE_PROTECTED."""
        import json
        import re
        layer = next((p / "layers" / "hardened.json" for p in HERE.parents
                      if (p / "layers" / "hardened.json").exists()), None)
        if not layer:
            self.skipTest("layers/hardened.json not found")
        text = layer.read_text(encoding="utf-8")
        cfg = json.loads(text)
        paths = list(cfg["sandbox"]["filesystem"]["denyWrite"])
        paths += [m for r in cfg["permissions"]["deny"] for m in re.findall(r"^Edit\((.*)\)$", r)]
        folders = {m.group(1) for p in paths if (m := re.match(r"^\.?/?workspace/([^/*]+)", p))}
        self.assertTrue(folders, "found no workspace/ entries: has hardened.json's layout changed?")
        self.assertEqual(folders - set(am.SAVE_PROTECTED), set())

    def test_symlinked_file_is_not_followed(self):
        target = self.outside / "bashrc"
        target.write_text("original")
        (self.ws / "j.md").symlink_to(target)
        code, _, _ = self.run_main("gemini", "q", "--save", "workspace/j.md")
        self.assertEqual(code, 0)
        self.assertEqual(target.read_text(), "original")
        self.assertEqual((self.ws / "j-2.md").read_text(), REPLY + "\n")

    def test_symlinked_folder_is_refused(self):
        (self.ws / "evals").symlink_to(self.outside)
        code, _, err = self.run_main("gemini", "q", "--save", "workspace/evals/j.md")
        self.assertEqual(code, 2)
        self.assertEqual(self.calls, [])
        self.assertEqual(list(self.outside.iterdir()), [])

    def test_symlinked_workspace_is_refused(self):
        shutil.rmtree(self.ws)
        self.ws.symlink_to(self.outside)
        code, _, _ = self.run_main("gemini", "q", "--save", "workspace/j.md")
        self.assertEqual(code, 2)
        self.assertEqual(list(self.outside.iterdir()), [])

    def test_folder_swapped_for_a_symlink_during_the_call_does_not_redirect_the_write(self):
        (self.ws / "evals").mkdir()

        def swap(prompt, **kw):   # a long call: meanwhile the folder is moved and a link put in its place
            (self.ws / "evals").rename(self.ws / "moved")
            (self.ws / "evals").symlink_to(self.outside)
            return REPLY
        am.ask_gemini = swap
        code, _, _ = self.run_main("gemini", "q", "--save", "workspace/evals/j.md")
        self.assertEqual(code, 0)
        self.assertEqual(list(self.outside.iterdir()), [])
        self.assertEqual((self.ws / "moved" / "j.md").read_text(), REPLY + "\n")

    def test_failed_call_leaves_no_file(self):
        def fail(prompt, **kw):
            raise RuntimeError("Gemini failed: HTTP 503")
        am.ask_gemini = fail
        code, _, err = self.run_main("gemini", "q", "--save", "workspace/evals/j.md")
        self.assertEqual(code, 1)
        self.assertIn("Not answered", err)
        self.assertFalse((self.ws / "evals" / "j.md").exists())

    def test_env_names_refused_in_any_case(self):
        for bad in ("workspace/.ENV", "workspace/x/.Env.local"):
            code, _, _ = self.run_main("gemini", "q", "--save", bad)
            self.assertEqual(code, 2, bad)
        self.assertEqual(self.calls, [])

    def test_empty_path_is_an_error(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            am.main(["gemini", "q", "--save", ""])

    def test_failed_call_does_not_delete_a_file_put_in_its_place(self):
        def swap_then_fail(prompt, **kw):
            (self.ws / "j.md").rename(self.ws / "moved.md")
            (self.ws / "j.md").write_text("someone else's file")
            raise RuntimeError("Gemini failed: HTTP 503")
        am.ask_gemini = swap_then_fail
        code, _, _ = self.run_main("gemini", "q", "--save", "workspace/j.md")
        self.assertEqual(code, 1)
        self.assertEqual((self.ws / "j.md").read_text(), "someone else's file")

    def test_failed_write_leaves_no_partial_file(self):
        real_write = am.os.write

        def half_then_fail(fd, data):
            if not hasattr(half_then_fail, "done"):
                half_then_fail.done = True
                return real_write(fd, data[:5])
            raise OSError(28, "No space left on device")
        am.os.write = half_then_fail
        try:
            code, out, err = self.run_main("gemini", "q", "--save", "workspace/j.md")
        finally:
            am.os.write = real_write
        self.assertEqual(code, 1)
        self.assertIn(REPLY, out)   # the reply is still shown
        self.assertIn("couldn't be saved", err)
        self.assertFalse((self.ws / "j.md").exists())

    def test_interrupted_call_leaves_no_file(self):
        def interrupt(prompt, **kw):
            raise KeyboardInterrupt
        am.ask_gemini = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_main("gemini", "q", "--save", "workspace/j.md")
        self.assertFalse((self.ws / "j.md").exists())

    def test_save_needs_a_question(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            am.main(["--status", "--save", "workspace/s.md"])

    def test_without_save_nothing_changes(self):
        code, out, _ = self.run_main("gemini", "q")
        self.assertEqual(code, 0)
        self.assertIn(REPLY, out)
        self.assertNotIn("saved", am.LOG.read_text(encoding="utf-8"))
        self.assertEqual(sorted(p.name for p in self.ws.iterdir()), ["logs"])


if __name__ == "__main__":
    unittest.main()
