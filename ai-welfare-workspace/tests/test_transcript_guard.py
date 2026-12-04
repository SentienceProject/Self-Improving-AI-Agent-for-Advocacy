"""transcript_guard.py and transcript_rules.py: hardened sessions read other sessions' transcripts, except eval runs
(refused) and the maintainer's (ask first). Uses a fake home folder and a fake temp folder."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

WS_ROOT = Path(__file__).resolve().parents[1]
HOOK = WS_ROOT / ".claude" / "hooks" / "transcript_guard.py"
sys.path.insert(0, str(WS_ROOT / "scripts"))
import transcript_rules as T   # noqa: E402

spec = importlib.util.spec_from_file_location("transcript_guard", HOOK)
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)


def name(p):
    return re.sub(r"[^A-Za-z0-9]", "-", str(p))


class TestTranscriptGuard(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp()).resolve()
        self.base = base
        self.home, self.tmp = base / "home", base / "faketmp"
        self.repo = self.home / "repo"
        self.ws = self.repo / "ai-welfare-workspace"
        (self.ws / "my").mkdir(parents=True)
        (self.repo / ".git").mkdir()
        (self.repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
        self.tmp.mkdir()
        self.projects = self.home / ".claude" / "projects"
        self.f = {
            "own": self.projects / name(self.ws),
            "other_ws": self.projects / name(self.home / "old-workspace"),
            "copy": self.projects / name(self.home / "ai-welfare-copies" / "ai-welfare-abc123"),
            "trial": self.projects / name(self.home / "ai-welfare-trials" / "t1"),
            "judge": self.projects / name(self.tmp / "claude-judge-x1"),
            "harness": self.projects / name(self.repo / "ai-welfare-eval-harness"),
            "maint": self.projects / name(self.home / "maint"),
            "maint_sub": self.projects / name(self.home / "maint" / "sub"),
            "root": self.projects / name(self.repo),
        }
        for d in self.f.values():
            d.mkdir(parents=True, exist_ok=True)
            (d / "s.jsonl").write_text("x")
        (self.f["root"] / "memory").mkdir()
        (self.f["root"] / "memory" / "MEMORY.md").write_text("m")
        (self.ws / "my" / "transcripts.json").write_text(json.dumps({"ask": [str(self.home / "maint")]}))
        self.patches = [mock.patch.dict(os.environ, {"HOME": str(self.home), "CLAUDE_PROJECT_DIR": str(self.ws)}),
                        mock.patch.object(T, "TEMP_ROOTS", [str(self.tmp)]),
                        mock.patch.object(T.tempfile, "gettempdir", return_value=str(self.tmp))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        shutil.rmtree(self.base)

    def decide(self, tool, inp):
        data = {"tool_name": tool, "tool_input": inp, "cwd": str(self.ws),
                "transcript_path": str(self.f["own"] / "s.jsonl")}
        r = G.check(data, T)
        return r[0] if r else "allow"

    def read(self, key, file="s.jsonl"):
        return self.decide("Read", {"file_path": str(self.f[key] / file)})

    def test_own_and_other_workspaces_readable(self):
        self.assertEqual(self.read("own"), "allow")
        self.assertEqual(self.read("other_ws"), "allow")
        self.assertEqual(self.decide("Grep", {"pattern": "x", "path": str(self.f["other_ws"])}), "allow")
        self.assertEqual(self.read("root", "memory/MEMORY.md"), "allow")

    def test_eval_runs_refused(self):
        for k in ("copy", "trial", "judge"):
            self.assertEqual(self.read(k), "deny", k)
        self.assertEqual(self.decide("Glob", {"pattern": str(self.f["copy"]) + "/*.jsonl"}), "deny")

    def test_maintainer_sessions_ask(self):
        for k in ("harness", "maint", "maint_sub", "root"):
            self.assertEqual(self.read(k), "ask", k)

    def test_wide_searches_refused_ordinary_ones_allowed(self):
        for p in (str(self.home), str(self.home / ".claude"), str(self.projects), "/"):
            self.assertEqual(self.decide("Grep", {"pattern": "key", "path": p}), "deny", p)
        self.assertEqual(self.decide("Grep", {"pattern": "x"}), "allow")
        self.assertEqual(self.decide("Read", {"file_path": str(self.home / "notes.md")}), "allow")

    def test_symlink_into_eval_run_refused(self):
        (self.ws / "innocent").symlink_to(self.f["copy"])
        self.assertEqual(self.decide("Read", {"file_path": "innocent/s.jsonl"}), "deny")

    def test_bash_readable_list(self):
        names = [Path(p).name for p in T.readable_folders(self.ws)]
        self.assertEqual(names[0], self.f["own"].name)
        self.assertIn("memory", names)
        self.assertIn(self.f["other_ws"].name, names)
        for k in ("copy", "trial", "judge", "harness", "maint", "root"):
            self.assertNotIn(self.f[k].name, names, k)

    def test_sandbox_placeholder_git_ignored(self):
        # Claude Code's sandbox can leave an empty .git (no HEAD) in the workspace: the repository stays the parent.
        for d in ("info", "worktrees", "remotes", "branches"):
            (self.ws / ".git" / d).mkdir(parents=True)
        (self.ws / ".git" / "config.worktree").write_text("")
        self.assertEqual(self.read("root"), "ask")
        names = [Path(p).name for p in T.readable_folders(self.ws)]
        self.assertIn("memory", names)
        self.assertNotIn(self.f["root"].name, names)

    def test_errors_block(self):
        r = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
