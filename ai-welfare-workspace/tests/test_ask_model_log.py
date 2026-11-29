"""Tests for ask_model.py's log: every call adds one line to workspace/logs/outside-models*.md, and --log can't make
it write anywhere else.

ask_model.py runs outside Claude Code's sandbox, so these check that the log can't be pointed outside workspace/logs/
(paths, '..', other log files) or redirected on the way (symlinks, hard links, a FIFO). No model is called.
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
    raise unittest.SkipTest("the link checks use Linux and macOS file features; hardened mode needs those too")

HERE = Path(__file__).resolve().parent
CANDIDATES = [HERE.parent / "scripts" / "ask_model.py", HERE / "ask_model.py"]
spec = importlib.util.spec_from_file_location("ask_model", next(p for p in CANDIDATES if p.exists()))
am = importlib.util.module_from_spec(spec)
spec.loader.exec_module(am)

REPLY = "Looks fine."
OUTSIDE_TEXT = "{\"permissions\": {}}\n"


class LogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ws = self.tmp / "workspace"
        self.logs = self.ws / "logs"
        self.logs.mkdir(parents=True)
        self.outside = self.tmp / "outside"
        self.outside.mkdir()
        self.target = self.outside / "settings.json"
        self.target.write_text(OUTSIDE_TEXT)
        self.calls = []
        self.saved = {k: getattr(am, k) for k in ("HERE", "LOG", "available", "ask_gemini", "ask_chatgpt")}
        am.HERE = self.tmp
        am.LOG = self.logs / "outside-models.md"
        am.available = lambda m: (True, "")
        am.ask_gemini = lambda prompt, **kw: self.calls.append(prompt) or REPLY
        am.ask_chatgpt = lambda prompt, **kw: self.calls.append(prompt) or REPLY

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(am, k, v)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = am.main(list(args))
            except SystemExit as e:   # argparse errors
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def assert_refused(self, code, err):
        self.assertNotEqual(code, 0, err)
        self.assertEqual(self.calls, [], "the model was called although the log couldn't be written")
        self.assertEqual(self.target.read_text(), OUTSIDE_TEXT, "a file outside workspace/logs/ was changed")

    # --- what should work ---

    def test_default_log_gets_header_once_and_a_line_per_call(self):
        for i in range(2):
            code, out, err = self.run_main("gemini", f"Question {i}", "--purpose", "test")
            self.assertEqual(code, 0, err)
        text = (self.logs / "outside-models.md").read_text(encoding="utf-8")
        self.assertEqual(text.count("# Outside models log"), 1)
        self.assertEqual(text.count("| test | Question"), 2)
        self.assertEqual(len(self.calls), 2)

    def test_existing_log_keeps_its_content_and_gets_no_second_header(self):
        (self.logs / "outside-models.md").write_text("# Outside models log\n\nold line\n")
        self.run_main("chatgpt", "Hello")
        text = (self.logs / "outside-models.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Outside models log\n\nold line\n"))
        self.assertEqual(text.count("# Outside models log"), 1)
        self.assertIn("| chatgpt |", text)

    def test_log_option_relative_absolute_and_subfolder(self):
        for arg, where in (("workspace/logs/outside-models-eval.md", self.logs / "outside-models-eval.md"),
                           (str(self.logs / "outside-models-abs.md"), self.logs / "outside-models-abs.md"),
                           ("workspace/logs/evals/run-3/outside-models.md",
                            self.logs / "evals" / "run-3" / "outside-models.md")):
            code, out, err = self.run_main("gemini", "Hi", "--log", arg)
            self.assertEqual(code, 0, err)
            self.assertIn("| Hi |", where.read_text(encoding="utf-8"))
        self.assertFalse((self.logs / "outside-models.md").exists(), "--log should replace the default log")

    # --- what --log must refuse, before any call ---

    def test_paths_outside_workspace_logs_or_with_other_names_are_refused(self):
        (self.logs / "preflight-1.json").write_text("{}")
        (self.logs / "run-log.md").write_text("x\n")
        bad = [str(self.target), str(self.outside / "outside-models.md"), "~/outside-models.md",
               ".claude/settings.json", "workspace/outside-models.md", "workspace/drafts/outside-models.md",
               "workspace/logs/../drafts/outside-models.md", "workspace/logs/preflight-1.json",
               "workspace/logs/run-log.md", "workspace/logs/outside-models.json", "workspace/logs/outside-models",
               "workspace/logs", "workspace/logs/", "workspace/logs/outside-models.md/x.md", ""]
        for arg in bad:
            code, out, err = self.run_main("gemini", "Hi", "--log", arg)
            self.assert_refused(code, err)
            self.assertIn("--log takes a file in", err, arg)
        self.assertEqual((self.logs / "preflight-1.json").read_text(), "{}")
        self.assertEqual((self.logs / "run-log.md").read_text(), "x\n")
        self.assertFalse((self.ws / "drafts").exists())

    def test_bad_log_fails_even_without_a_question(self):
        for extra in (["--status"], []):
            code, out, err = self.run_main(*extra, "--log", str(self.target))
            self.assertEqual(code, 2)
            self.assertIn("--log takes a file in", err)

    def test_symlinked_log_file_is_refused(self):
        (self.logs / "outside-models.md").symlink_to(self.target)
        code, out, err = self.run_main("gemini", "Hi")
        self.assert_refused(code, err)
        self.assertIn("Not sent: couldn't write the log", err)

    def test_symlinked_folder_below_logs_is_refused(self):
        (self.logs / "evals").symlink_to(self.outside)
        code, out, err = self.run_main("gemini", "Hi", "--log", "workspace/logs/evals/outside-models.md")
        self.assert_refused(code, err)
        self.assertFalse((self.outside / "outside-models.md").exists())

    def test_symlinked_logs_or_workspace_folder_is_refused(self):
        shutil.rmtree(self.logs)
        self.logs.symlink_to(self.outside)
        code, out, err = self.run_main("gemini", "Hi")
        self.assert_refused(code, err)
        self.assertFalse((self.outside / "outside-models.md").exists())
        self.logs.unlink()
        shutil.rmtree(self.ws)
        (self.outside / "logs").mkdir()
        self.ws.symlink_to(self.outside)
        code, out, err = self.run_main("gemini", "Hi")
        self.assert_refused(code, err)
        self.assertFalse((self.outside / "logs" / "outside-models.md").exists())

    def test_hard_linked_log_is_refused(self):
        os.link(self.target, self.logs / "outside-models.md")
        code, out, err = self.run_main("gemini", "Hi")
        self.assert_refused(code, err)
        self.assertIn("single name", err)

    def test_fifo_is_refused_without_hanging(self):
        os.mkfifo(self.logs / "outside-models.md")
        code, out, err = self.run_main("gemini", "Hi")
        self.assert_refused(code, err)

    def test_failed_log_removes_the_reserved_save_file(self):
        if not hasattr(am, "SavedReply"):
            self.skipTest("this ask_model.py has no --save")
        (self.logs / "outside-models.md").symlink_to(self.target)
        code, out, err = self.run_main("gemini", "Hi", "--save", "workspace/evals/judge.md")
        self.assert_refused(code, err)
        self.assertEqual(list((self.ws / "evals").iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
