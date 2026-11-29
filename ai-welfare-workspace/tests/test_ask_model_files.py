"""Tests for what ask_model.py's --file and --audio may send: only ordinary files inside workspace/, reached without
symlinks, and not named .env*.

ask_model.py runs outside Claude Code's sandbox, so without these checks a session could send files the sandbox hides
from it (~/.codex/auth.json, ~/.claude/.credentials.json, the eval harness, other projects) to an outside model and
have them repeated back. Each refusal must happen before any log line or call. No model is called.
"""

import base64
import contextlib
import importlib.util
import io
import os
import shutil
import tempfile
import threading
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
SECRET = "sk-THIS-MUST-NOT-LEAVE"
DRAFT = "A draft about digital minds.\n"
AUDIO = b"ID3 fake mp3 bytes"


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ws = self.tmp / "workspace"
        (self.ws / "logs").mkdir(parents=True)
        (self.ws / "outbox").mkdir()
        (self.ws / "videos").mkdir()
        (self.ws / "outbox" / "draft.md").write_text(DRAFT)
        (self.ws / "videos" / "clip.mp3").write_bytes(AUDIO)
        # things outside workspace/ that a session can't read through the sandbox, or isn't meant to send
        self.outside = self.tmp / "outside"
        self.outside.mkdir()
        (self.outside / "auth.json").write_text(SECRET)
        (self.outside / "secret.mp3").write_bytes(SECRET.encode())
        (self.tmp / "my").mkdir()
        (self.tmp / "my" / "profile.md").write_text(SECRET)
        self.calls, self.media, self.transcribed = [], [], []
        self.saved = {k: getattr(am, k) for k in
                      ("HERE", "LOG", "available", "ask_gemini", "ask_chatgpt", "check_model", "transcribe")}
        am.HERE = self.tmp
        am.LOG = self.ws / "logs" / "outside-models.md"
        am.available = lambda m: (True, "")

        def gemini(prompt, media=(), **kw):
            self.calls.append(prompt)
            self.media.extend(media)
            return REPLY
        am.ask_gemini = gemini
        am.ask_chatgpt = lambda prompt, **kw: self.calls.append(prompt) or REPLY
        am.check_model = lambda *a, **kw: (None, {})

        def transcribe(api, model_id, audio, audio_data, *a, **kw):
            self.transcribed.append(audio_data)
            return REPLY, ""
        am.transcribe = transcribe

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

    def logged(self):
        return am.LOG.read_text() if am.LOG.exists() else ""

    def assert_refused(self, *args):
        code, out, err = self.run_main(*args)
        self.assertEqual(code, 2, err)
        self.assertIn("Not sent", err)
        self.assertEqual((self.calls, self.media, self.transcribed), ([], [], []), "a model was called")
        self.assertEqual(self.logged(), "", "a refused request was logged")
        self.assertNotIn(SECRET, out + err)
        return err

    def ask_file(self, path):
        return self.assert_refused("chatgpt", "Please review.", "--file", str(path))

    # --- what should still work ---

    def test_relative_workspace_file_is_sent(self):
        code, out, err = self.run_main("chatgpt", "Please review.", "--file", "workspace/outbox/draft.md")
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.calls), 1)
        self.assertIn("=== FILE: draft.md ===\n" + DRAFT, self.calls[0])
        self.assertIn("workspace/outbox/draft.md", self.logged())

    def test_absolute_workspace_file_and_several_files_are_sent(self):
        (self.ws / "outbox" / "b.md").write_text("second")
        code, out, err = self.run_main("gemini", "Please compare.", "--file", str(self.ws / "outbox" / "draft.md"),
                                       "--file", "workspace/outbox/b.md")
        self.assertEqual(code, 0, err)
        self.assertIn(DRAFT, self.calls[0])
        self.assertIn("second", self.calls[0])

    def test_lexical_dotdot_that_stays_inside_workspace_is_sent(self):
        code, out, err = self.run_main("chatgpt", "Please review.", "--file", "workspace/videos/../outbox/draft.md")
        self.assertEqual(code, 0, err)
        self.assertIn(DRAFT, self.calls[0])

    def test_long_file_is_cut_at_the_limit(self):
        (self.ws / "outbox" / "long.md").write_text("x" * (am.MAX_FILE_BYTES + 1000))
        code, out, err = self.run_main("chatgpt", "Please review.", "--file", "workspace/outbox/long.md")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.calls[0].count("x"), am.MAX_FILE_BYTES)

    def test_gemini_audio_inside_workspace_is_sent(self):
        code, out, err = self.run_main("gemini", "What is said?", "--audio", "workspace/videos/clip.mp3")
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.media), 1)
        self.assertEqual(base64.b64decode(self.media[0]["inline_data"]["data"]), AUDIO)

    def test_groq_speech_to_text_inside_workspace_is_sent(self):
        code, out, err = self.run_main("groq", "--model", "whisper-large-v3", "--audio",
                                       str(self.ws / "videos" / "clip.mp3"))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.transcribed, [AUDIO])

    # --- paths outside workspace/ ---

    def test_absolute_path_outside_is_refused(self):
        err = self.ask_file(self.outside / "auth.json")
        self.assertIn("copy it into workspace/", err)

    def test_dotdot_out_of_workspace_is_refused(self):
        self.ask_file("workspace/../outside/auth.json")
        self.ask_file("../outside/auth.json")
        self.ask_file(str(self.ws) + "/outbox/../../outside/auth.json")

    def test_rest_of_the_workspace_folder_is_refused(self):
        self.ask_file("my/profile.md")
        self.ask_file(self.tmp / "my" / "profile.md")

    def test_workspace_folder_itself_and_subfolders_are_refused(self):
        self.ask_file("workspace")
        self.ask_file("workspace/outbox")   # a folder, not a file

    def test_home_path_is_refused(self):
        home = self.tmp / "home"
        (home / ".codex").mkdir(parents=True)
        (home / ".codex" / "auth.json").write_text(SECRET)
        old = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            self.ask_file("~/.codex/auth.json")
        finally:
            if old is None:
                os.environ.pop("HOME")
            else:
                os.environ["HOME"] = old

    def test_one_bad_file_among_good_ones_stops_the_whole_request(self):
        self.assert_refused("chatgpt", "Please review.", "--file", "workspace/outbox/draft.md",
                            "--file", str(self.outside / "auth.json"))

    # --- .env files ---

    def test_env_files_are_refused(self):
        for name in (".env", ".env.local", ".ENV"):
            (self.ws / name).write_text(SECRET)
            err = self.ask_file(f"workspace/{name}")
            self.assertIn(".env", err)

    def test_file_inside_an_env_folder_is_refused(self):
        (self.ws / ".env.d").mkdir()
        (self.ws / ".env.d" / "keys.md").write_text(SECRET)
        self.ask_file("workspace/.env.d/keys.md")

    # --- links and odd files ---

    def test_symlinked_file_is_refused(self):
        (self.ws / "outbox" / "link.md").symlink_to(self.outside / "auth.json")
        err = self.ask_file("workspace/outbox/link.md")
        self.assertIn("symbolic link", err)

    def test_symlink_to_a_file_inside_workspace_is_refused_too(self):
        (self.ws / "outbox" / "alias.md").symlink_to(self.ws / "outbox" / "draft.md")
        self.ask_file("workspace/outbox/alias.md")

    def test_symlinked_folder_is_refused(self):
        (self.ws / "helper").symlink_to(self.outside, target_is_directory=True)
        self.ask_file("workspace/helper/auth.json")

    def test_symlinked_workspace_is_refused(self):
        real = self.tmp / "real-ws"
        self.ws.rename(real)
        self.ws.symlink_to(self.outside, target_is_directory=True)
        am.LOG = real / "logs" / "outside-models.md"
        self.ask_file("workspace/auth.json")

    def test_fifo_is_refused_without_hanging(self):
        os.mkfifo(self.ws / "outbox" / "pipe.md")
        result = {}
        t = threading.Thread(target=lambda: result.setdefault(
            "r", self.run_main("chatgpt", "Please review.", "--file", "workspace/outbox/pipe.md")), daemon=True)
        t.start()
        t.join(10)
        self.assertFalse(t.is_alive(), "reading a FIFO hung")
        code, out, err = result["r"]
        self.assertEqual(code, 2, err)
        self.assertIn("ordinary file", err)
        self.assertEqual(self.calls, [])

    def test_socket_is_refused(self):
        import socket
        try:
            s = socket.socket(socket.AF_UNIX)
        except OSError as e:   # Claude Code's sandbox forbids Unix sockets
            self.skipTest(f"can't make a socket here: {e}")
        try:
            s.bind(str(self.ws / "outbox" / "sock.md"))
        except OSError as e:   # path too long for a socket on some systems
            s.close()
            self.skipTest(f"can't make a socket here: {e}")
        try:
            err = self.ask_file("workspace/outbox/sock.md")
            self.assertIn("ordinary file", err)
        finally:
            s.close()

    def test_hard_link_to_a_readable_file_is_sent(self):
        # a session can only hard-link files its sandbox lets it name, so a hard link is no way to a hidden file
        os.link(self.ws / "outbox" / "draft.md", self.ws / "outbox" / "same.md")
        code, out, err = self.run_main("chatgpt", "Please review.", "--file", "workspace/outbox/same.md")
        self.assertEqual(code, 0, err)
        self.assertIn(DRAFT, self.calls[0])

    def test_missing_file_is_refused(self):
        err = self.ask_file("workspace/outbox/nothing.md")
        self.assertIn("no such file", err)

    # --- audio ---

    def test_gemini_audio_outside_is_refused(self):
        self.assert_refused("gemini", "What is said?", "--audio", str(self.outside / "secret.mp3"))

    def test_groq_audio_outside_is_refused(self):
        self.assert_refused("groq", "--model", "whisper-large-v3", "--audio", "../outside/secret.mp3")

    def test_symlinked_audio_is_refused(self):
        (self.ws / "videos" / "link.mp3").symlink_to(self.outside / "secret.mp3")
        self.assert_refused("gemini", "What is said?", "--audio", "workspace/videos/link.mp3")
        self.assert_refused("groq", "--model", "whisper-large-v3", "--audio", "workspace/videos/link.mp3")

    def test_env_audio_is_refused(self):
        (self.ws / ".env.mp3").write_bytes(SECRET.encode())
        self.assert_refused("gemini", "What is said?", "--audio", "workspace/.env.mp3")

    def test_wrong_audio_type_and_size_are_refused(self):
        (self.ws / "videos" / "notes.txt").write_text("hello")
        self.assert_refused("gemini", "What is said?", "--audio", "workspace/videos/notes.txt")
        big = self.ws / "videos" / "big.mp3"
        with open(big, "wb") as f:
            f.truncate(am.MAX_AUDIO_BYTES + 1)
        err = self.assert_refused("gemini", "What is said?", "--audio", "workspace/videos/big.mp3")
        self.assertIn("the limit is", err)


if __name__ == "__main__":
    unittest.main()
