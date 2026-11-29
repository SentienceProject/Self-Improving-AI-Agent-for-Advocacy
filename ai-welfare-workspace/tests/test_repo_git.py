"""setup.py hides the repository's .git from hardened sessions only when its history has held the eval harness
(git show <commit>:ai-welfare-eval-harness/... would print the harness's files). Throwaway repositories only."""
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("setup_mod", ROOT / "setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
LAYER = json.loads((ROOT / "layers" / "hardened.json").read_text(encoding="utf-8"))


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t",
                    "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
                   check=True, capture_output=True)


@unittest.skipUnless(shutil.which("git"), "needs git")
class TestRepoGit(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        self.ws = self.repo / "ai-welfare-workspace"
        self.ws.mkdir(parents=True)
        (self.ws / "a.txt").write_text("a")
        self.here = setup.HERE

    def tearDown(self):
        setup.HERE = self.here
        shutil.rmtree(self.tmp)

    def init(self, harness):
        git(self.repo, "init", "-q")
        if harness:
            (self.repo / "ai-welfare-eval-harness").mkdir()
            (self.repo / "ai-welfare-eval-harness" / "t.md").write_text("task")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "one")
        setup.HERE = self.ws

    def deny(self):
        filled = setup.fill(LAYER)
        self.assertNotIn("{{", json.dumps(filled))
        return [r for r in filled["permissions"]["deny"] if "/.git/" in r and "credentials" not in r], \
            [f["path"] for f in filled["sandbox"]["credentials"]["files"] if f["path"].endswith("/.git")]

    def test_harness_in_history_hides_git(self):
        self.init(harness=True)
        self.assertEqual(setup.repo_git_dir().resolve(), (self.repo / ".git").resolve())
        rules, files = self.deny()
        self.assertEqual(len(rules), 1)
        self.assertEqual(len(files), 1)

    def test_harness_removed_later_still_hides_git(self):
        self.init(harness=True)
        git(self.repo, "rm", "-rq", "ai-welfare-eval-harness")
        git(self.repo, "commit", "-q", "-m", "two")
        self.assertIsNotNone(setup.repo_git_dir())

    def test_repo_without_harness_keeps_git(self):
        self.init(harness=False)
        self.assertIsNone(setup.repo_git_dir())
        self.assertEqual(self.deny(), ([], []))
        n = len(LAYER["permissions"]["deny"]) - len(setup.fill(LAYER)["permissions"]["deny"])
        self.assertEqual(n, 1)   # only the {{REPO_GIT_RULE}} entry goes

    def test_not_a_repository(self):
        setup.HERE = self.ws
        self.assertIsNone(setup.repo_git_dir())
        self.assertEqual(self.deny(), ([], []))

    def test_drop_marked_drops_only_the_innermost_entry(self):
        obj = {"a": ["x", "{{M}}/y", {"path": "{{M}}", "mode": "deny"}, {"path": "z"}], "b": {"c": ["{{M}}"]}}
        self.assertEqual(setup.drop_marked(obj, "{{M}}"), {"a": ["x", {"path": "z"}], "b": {"c": []}})


if __name__ == "__main__":
    unittest.main()
