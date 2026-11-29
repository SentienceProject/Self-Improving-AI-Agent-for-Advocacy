"""transcript_guard.py: hardened sessions read only their own transcripts folder (and the repository's memory/),
never other projects' folders in ~/.claude/projects/. Runs the hook with a fake home folder."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "transcript_guard.py"


def name(p):
    return re.sub(r"[^A-Za-z0-9]", "-", str(p))


class TestTranscriptGuard(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve()
        self.repo = self.home / "repo"
        self.ws = self.repo / "ai-welfare-workspace"
        self.ws.mkdir(parents=True)
        (self.repo / ".git").mkdir()
        self.projects = self.home / ".claude" / "projects"
        self.own = self.projects / name(self.ws)
        self.other = self.projects / "-home-x-maintainer"
        self.repo_mem = self.projects / name(self.repo) / "memory"
        for d in (self.own / "s1" / "tool-results", self.other, self.repo_mem):
            d.mkdir(parents=True)
        (self.other / "t.jsonl").write_text("secret")
        (self.repo_mem / "MEMORY.md").write_text("m")
        (self.projects / name(self.repo) / "x.jsonl").write_text("repo-root session")
        self.transcript = self.own / "s1.jsonl"
        self.transcript.write_text("")

    def tearDown(self):
        shutil.rmtree(self.home)

    def run_hook(self, tool, inp, transcript=True, raw=None):
        data = raw if raw is not None else json.dumps(
            {"tool_name": tool, "tool_input": inp, "cwd": str(self.ws),
             **({"transcript_path": str(self.transcript)} if transcript else {})})
        env = {**os.environ, "HOME": str(self.home), "CLAUDE_PROJECT_DIR": str(self.ws)}
        r = subprocess.run([sys.executable, str(HOOK)], input=data, capture_output=True, text=True, env=env)
        if r.returncode:
            return "error"
        return "deny" if '"deny"' in r.stdout else "allow"

    def test_other_projects_refused(self):
        self.assertEqual(self.run_hook("Read", {"file_path": str(self.other / "t.jsonl")}), "deny")
        self.assertEqual(self.run_hook("Read", {"file_path": "~/.claude/projects/-home-x-maintainer/t.jsonl"}), "deny")
        self.assertEqual(self.run_hook("Grep", {"pattern": "key", "path": str(self.other)}), "deny")
        self.assertEqual(self.run_hook("Glob", {"pattern": str(self.other) + "/*.jsonl"}), "deny")
        self.assertEqual(self.run_hook("Read", {"file_path": str(self.projects / name(self.repo) / "x.jsonl")}),
                         "deny")   # the repository's folder: only its memory/

    def test_own_folder_and_repo_memory_allowed(self):
        self.assertEqual(self.run_hook("Read", {"file_path": str(self.own / "s1" / "tool-results" / "a.txt")}),
                         "allow")
        self.assertEqual(self.run_hook("Read", {"file_path": str(self.repo_mem / "MEMORY.md")}), "allow")
        self.assertEqual(self.run_hook("Grep", {"pattern": "x", "path": str(self.own)}), "allow")
        self.assertEqual(self.run_hook("Read", {"file_path": str(self.own / "a.jsonl")}, transcript=False), "allow")

    def test_wide_searches_refused_but_ordinary_ones_allowed(self):
        for p in (str(self.home), "~", str(self.home / ".claude"), "/"):
            self.assertEqual(self.run_hook("Grep", {"pattern": "key", "path": p}), "deny", p)
        self.assertEqual(self.run_hook("Glob", {"pattern": "**/*.jsonl", "path": str(self.home)}), "deny")
        self.assertEqual(self.run_hook("Grep", {"pattern": "x"}), "allow")             # the workspace
        self.assertEqual(self.run_hook("Glob", {"pattern": "workspace/**/*.md"}), "allow")
        self.assertEqual(self.run_hook("Read", {"file_path": str(self.home / "notes.md")}), "allow")

    def test_symlink_into_other_project_refused(self):
        link = self.ws / "innocent"
        link.symlink_to(self.other)
        self.assertEqual(self.run_hook("Read", {"file_path": "innocent/t.jsonl"}), "deny")

    def test_other_tools_untouched_and_errors_block(self):
        self.assertEqual(self.run_hook("Bash", {"command": f"cat {self.other}/t.jsonl"}), "allow")   # sandbox's job
        self.assertEqual(self.run_hook("Read", {}, raw="not json"), "error")


if __name__ == "__main__":
    unittest.main()
