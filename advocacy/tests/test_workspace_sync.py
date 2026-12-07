"""The advocacy plugin: installing and updating a workspace folder without git, and the start-up hook.

Run: python3 -m unittest discover -s tests   (in advocacy/; no network: sources are local zips and folders)
"""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


W = load("workspace_sync")

SETUP = "import sys\nopen('setup-ran', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
FILES = {"CLAUDE.md": "rules", "VERSION": "1.0.0", "setup.py": SETUP, "scripts/a.py": "a", "GUARDRAILS.md": "g",
         "my/README.md": "yours", "workspace/outbox/.gitkeep": ""}


def github_zip(files, extra=None):
    """A zip shaped like GitHub's: one top folder, the workspace under ai-welfare-workspace/, the harness beside."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for rel, text in files.items():
            z.writestr(f"Repo-abc123/ai-welfare-workspace/{rel}", text)
        for rel, text in (extra or {}).items():
            z.writestr(f"Repo-abc123/{rel}", text)
    return buf.getvalue()


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.src = self.d / "source.zip"
        self.write_source(FILES)
        self.env = mock.patch.dict(os.environ, {"ADVOCACY_SOURCE": str(self.src)})
        self.env.start()
        self.dest = self.d / "Advocacy"

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def write_source(self, files, extra=None):
        self.src.write_bytes(github_zip(files, extra))

    def quiet(self, fn, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            fn(*args)
        return out.getvalue()


class TestInstall(Sandbox):
    def test_installs_only_the_workspace_and_runs_setup(self):
        self.write_source(FILES, {"ai-welfare-eval-harness/evals/tasks.md": "secret task", "README.md": "repo"})
        self.quiet(W.install, self.dest)
        self.assertEqual((self.dest / "CLAUDE.md").read_text(), "rules")
        self.assertTrue((self.dest / "workspace" / "outbox" / ".gitkeep").exists())
        self.assertFalse(any("harness" in str(p) or "tasks" in p.name for p in self.dest.rglob("*")))
        self.assertEqual((self.dest / "setup-ran").read_text().strip(), "")
        self.assertEqual(json.loads((self.dest / W.MARKER).read_text())["version"], "1.0.0")

    def test_never_writes_private_files_even_if_the_source_has_them(self):
        self.write_source({**FILES, ".env": "KEY=1", "my/profile.md": "me", "workspace/outbox/draft.md": "d",
                           "techwatch/state/x.json": "{}", "scripts/__pycache__/a.pyc": "x"})
        self.quiet(W.install, self.dest)
        for rel in (".env", "my/profile.md", "workspace/outbox/draft.md", "techwatch/state/x.json"):
            self.assertFalse((self.dest / rel).exists(), rel)
        self.assertTrue((self.dest / "my" / "README.md").exists())

    def test_never_writes_outside_the_folder(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for rel, text in FILES.items():
                z.writestr(f"Repo-abc123/ai-welfare-workspace/{rel}", text)
            for evil in ("../escaped.txt", "scripts/../../escaped2.txt", "/abs.txt", "C:/drive.txt", "a\\..\\b.txt"):
                z.writestr(f"Repo-abc123/ai-welfare-workspace/{evil}", "x")
        self.src.write_bytes(buf.getvalue())
        self.quiet(W.install, self.dest)
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["Advocacy", "source.zip"])
        written = {p.relative_to(self.dest).as_posix() for p in self.dest.rglob("*") if p.is_file()}
        self.assertFalse(any("escaped" in r or "abs" in r or "drive" in r or "b.txt" in r for r in written))
        with self.assertRaises(SystemExit):
            W.write(self.dest, "../x.txt", b"x")

    def test_a_broken_download_says_so(self):
        with mock.patch.dict(os.environ, {"ADVOCACY_SOURCE": ""}), \
                mock.patch.object(W, "latest_commit", return_value="abc"), \
                mock.patch.object(W, "get", return_value=github_zip(FILES)[:500]):
            with self.assertRaises(SystemExit) as e:
                W.fetch()
        self.assertIn("incomplete", str(e.exception))

    def test_refuses_a_folder_with_clashing_files(self):
        self.dest.mkdir()
        (self.dest / "CLAUDE.md").write_text("someone else's")
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            W.install(self.dest)
        self.assertEqual((self.dest / "CLAUDE.md").read_text(), "someone else's")

    def test_a_local_folder_source_takes_only_what_git_tracks(self):
        ws = Path(__file__).resolve().parents[2] / "ai-welfare-workspace"
        if not (ws / ".git").exists() and not (ws.parent / ".git").exists():
            self.skipTest("not a git checkout")
        files = W.from_folder(ws)
        self.assertIn("CLAUDE.md", files)
        self.assertFalse(any(rel.startswith("my/") and rel != "my/README.md" for rel in files))
        self.assertNotIn(".env", files)


class TestUpdate(Sandbox):
    def test_update_keeps_your_work_and_backs_up_your_edits(self):
        self.quiet(W.install, self.dest)
        (self.dest / "GUARDRAILS.md").write_text("g + my note")           # the person's edit
        (self.dest / "scripts" / "a.py").unlink()                          # the person deleted it
        (self.dest / "my" / "profile.md").write_text("me")                 # their own file
        new = {**FILES, "CLAUDE.md": "rules v2", "GUARDRAILS.md": "g v2", "scripts/b.py": "b", "scripts/a.py": "a2"}
        del new["VERSION"]
        new["VERSION"] = "1.1.0"
        self.write_source(new)
        self.assertTrue(W.status(self.dest, quiet=True)[1])
        out = self.quiet(W.update, self.dest)
        self.assertEqual((self.dest / "CLAUDE.md").read_text(), "rules v2")
        self.assertEqual((self.dest / "GUARDRAILS.md").read_text(), "g v2")
        backup = next((self.dest / ".advocacy-backups").iterdir())
        self.assertEqual((backup / "GUARDRAILS.md").read_text(), "g + my note")
        self.assertFalse((self.dest / "scripts" / "a.py").exists())        # stays deleted
        self.assertTrue((self.dest / "scripts" / "b.py").exists())
        self.assertEqual((self.dest / "my" / "profile.md").read_text(), "me")
        self.assertIn("--reapply", (self.dest / "setup-ran").read_text())
        self.assertIn("1.1.0", out)
        self.assertFalse(W.status(self.dest, quiet=True)[1])

    def test_removes_dropped_files_only_if_unchanged(self):
        self.quiet(W.install, self.dest)
        (self.dest / "GUARDRAILS.md").write_text("mine now")
        self.write_source({k: v for k, v in FILES.items() if k not in ("GUARDRAILS.md", "scripts/a.py")})
        self.quiet(W.update, self.dest)
        self.assertFalse((self.dest / "scripts" / "a.py").exists())
        self.assertEqual((self.dest / "GUARDRAILS.md").read_text(), "mine now")

    def test_published_files_in_your_folders_are_only_added_never_replaced(self):
        files = {**FILES, "workspace/corpus/SOURCES.md": "template"}
        self.write_source(files)
        self.quiet(W.install, self.dest)
        (self.dest / "workspace" / "corpus" / "SOURCES.md").write_text("template + my papers")
        (self.dest / "my" / "README.md").unlink()
        self.write_source({**files, "workspace/corpus/SOURCES.md": "template v2", "my/README.md": "yours v2",
                           "workspace/proposals/README.md": "new"})
        self.quiet(W.update, self.dest)
        self.assertEqual((self.dest / "workspace" / "corpus" / "SOURCES.md").read_text(), "template + my papers")
        self.assertFalse((self.dest / "my" / "README.md").exists())               # you deleted it
        self.assertEqual((self.dest / "workspace" / "proposals" / "README.md").read_text(), "new")
        self.assertFalse((self.dest / ".advocacy-backups").exists())

    def test_the_integrity_manifest_takes_the_update(self):
        self.quiet(W.install, self.dest)
        (self.dest / "GUARDRAILS.md").write_text("changed some other way")
        manifest = {"CLAUDE.md": W.digest(b"rules"), "GUARDRAILS.md": W.digest(b"g")}
        (self.dest / "scripts" / "integrity.json").write_text(json.dumps(manifest))
        self.write_source({**FILES, "CLAUDE.md": "rules v2", "GUARDRAILS.md": "g v2"})
        out = self.quiet(W.update, self.dest)
        data = json.loads((self.dest / "scripts" / "integrity.json").read_text())
        self.assertEqual(data["CLAUDE.md"], W.digest(b"rules v2"))                # blessed
        self.assertEqual(data["GUARDRAILS.md"], W.digest(b"g"))                   # drifted before: still flagged
        self.assertIn("GUARDRAILS.md", out)

    def test_status_without_a_recorded_commit_compares_contents(self):
        self.quiet(W.install, self.dest)
        m = json.loads((self.dest / W.MARKER).read_text())
        m["commit"] = None
        (self.dest / W.MARKER).write_text(json.dumps(m))
        files = W.from_zip(self.src.read_bytes())
        with mock.patch.dict(os.environ, {"ADVOCACY_SOURCE": ""}), \
                mock.patch.object(W, "latest_commit", return_value="abc"), \
                mock.patch.object(W, "fetch", return_value=(files, "abc")):
            self.assertFalse(W.status(self.dest, quiet=True)[1])   # same contents: nothing to offer
            m["commit"] = "old"
            (self.dest / W.MARKER).write_text(json.dumps(m))
            self.assertTrue(W.status(self.dest, quiet=True)[1])    # a recorded commit: compared with GitHub's

    def test_not_a_plugin_folder(self):
        self.dest.mkdir()
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            W.update(self.dest)


class TestHook(Sandbox):
    def note(self, folder, cleared=False, **env):
        H = load("plugin_hook")
        clean = {k: v for k, v in os.environ.items() if k not in ("AI_WELFARE_EVAL", "AI_WELFARE_BACKLOG_RUN")}
        with mock.patch.dict(os.environ, {**clean, "CLAUDE_PLUGIN_DATA": str(self.d / "data"),
                                          "CLAUDE_CODE_ENTRYPOINT": "cli", **env}, clear=True):
            return None if H.headless() else H.note(folder, cleared)

    def test_empty_folder_gets_the_offer_other_folders_nothing(self):
        empty = self.d / "empty"
        empty.mkdir()
        (empty / ".DS_Store").write_text("")
        self.assertIn("start skill", self.note(empty))
        other = self.d / "project"
        other.mkdir()
        (other / "main.py").write_text("")
        self.assertIsNone(self.note(other))

    def test_update_offer_at_most_once_a_day(self):
        self.quiet(W.install, self.dest)
        self.assertIsNone(self.note(self.dest))                         # up to date (and now checked today)
        self.write_source({**FILES, "CLAUDE.md": "rules v2"})
        self.assertIsNone(self.note(self.dest))                         # already checked today
        (self.d / "data" / "update-checks.json").write_text(json.dumps({str(self.dest.resolve()): time.time() - 86400}))
        self.assertIn("newer version", self.note(self.dest))
        self.assertIsNone(self.note(self.dest))                         # offered once today
        self.assertIn("newer version", self.note(self.dest, cleared=True))   # /clear wiped the offer: made again
        self.assertIsNone(self.note(self.dest, cleared=True))           # but once only: they may have said no
        (self.d / "data" / "update-checks.json").write_text(json.dumps({str(self.dest.resolve()): time.time() - 86400}))
        self.assertIn("newer version", self.note(self.dest))            # the next day
        self.quiet(W.update, self.dest)
        self.assertIsNone(self.note(self.dest, cleared=True))           # installed since: nothing to offer

    def test_silent_in_headless_runs(self):
        empty = self.d / "empty"
        empty.mkdir()
        self.assertIsNone(self.note(empty, CLAUDE_CODE_ENTRYPOINT="sdk-cli"))
        self.assertIsNone(self.note(empty, AI_WELFARE_EVAL="1"))


if __name__ == "__main__":
    unittest.main()
