"""scripts/cloud_sync.py: keeping a computer's my/ and workspace/ in step with a private cloud copy, with a local
bare repository standing in for GitHub and a second clone standing in for cloud sessions."""
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("cloud_sync", HERE / "scripts" / "cloud_sync.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)


def run(cwd, *args):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(f"{args}: {r.stderr}")
    return r.stdout.strip()


def write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.remote = t / "remote.git"
        run(t, "git", "init", "-q", "--bare", "-b", "main", str(self.remote))
        self.cloud = t / "cloud"                       # a cloud session's checkout
        run(t, "git", "clone", "-q", str(self.remote), str(self.cloud))
        run(self.cloud, "git", "config", "user.name", "t")
        run(self.cloud, "git", "config", "user.email", "t@example.com")
        write(self.cloud / "my" / "README.md", "public readme\n")
        write(self.cloud / "CLAUDE.md", "instructions\n")
        write(self.cloud / ".gitignore", "my/*\nworkspace/*\n!my/README.md\n")
        run(self.cloud, "git", "add", "-A")
        run(self.cloud, "git", "commit", "-q", "-m", "template")
        run(self.cloud, "git", "push", "-q", "origin", "HEAD:main")
        self.local = t / "local"                       # the workspace on the person's computer
        write(self.local / "my" / "README.md", "public readme, newer version\n")
        write(self.local / "my" / "profile.md", "me\n")
        write(self.local / "workspace" / "drafts" / "a.md", "draft a\n")
        write(self.local / "workspace" / "index" / "vectors.bin", "rebuilt per computer\n")
        write(self.local / "my" / ".setup-state.json", "{}\n")
        write(self.local / "workspace" / ".env", "KEY=secret\n")
        self.s = cs.Sync(root=self.local, home=t / "sync")
        env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.com"}
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()
        self.sent = []
        self.quiet = mock.patch.object(cs, "notify_phone", lambda root, msg: self.sent.append(msg))
        self.quiet.start()
        cs.ENV.update(env)
        with redirect_stdout(io.StringIO()):
            self.s.init(str(self.remote), check_public=False)

    def tearDown(self):
        self.quiet.stop()
        self.env.stop()
        self.tmp.cleanup()

    def sync(self):
        with redirect_stdout(io.StringIO()):
            return self.s.run()

    def cloud_save(self, files=(), remove=()):
        run(self.cloud, "git", "pull", "-q", "origin", "main")
        for rel, text in files:
            write(self.cloud / rel, text)
            run(self.cloud, "git", "add", "-f", rel)
        for rel in remove:
            run(self.cloud, "git", "rm", "-q", rel)
        run(self.cloud, "git", "commit", "-q", "-m", "Save: cloud work")
        run(self.cloud, "git", "push", "-q", "origin", "HEAD:main")

    def cloud_tree(self):
        return set(run(self.cloud.parent, "git", "--git-dir", str(self.remote), "ls-tree", "-r", "--name-only",
                       "main").splitlines())

    def cloud_text(self, rel):
        return run(self.cloud.parent, "git", "--git-dir", str(self.remote), "show", f"main:{rel}") + "\n"

    def test_first_sync_uploads_and_skips_per_computer_files(self):
        self.sync()
        tree = self.cloud_tree()
        self.assertIn("my/profile.md", tree)
        self.assertIn("workspace/drafts/a.md", tree)
        for left_out in ("workspace/index/vectors.bin", "my/.setup-state.json", "workspace/.env",
                         "my/cloud-sync.json"):
            self.assertNotIn(left_out, tree)
        self.assertEqual(self.cloud_text("my/README.md"), "public readme\n")   # updates own the public files

    def test_cloud_change_comes_down_and_local_change_goes_up(self):
        self.sync()
        self.cloud_save([("workspace/drafts/a.md", "draft a, edited in the cloud\n"),
                         ("workspace/drafts/b.md", "new in the cloud\n")])
        write(self.local / "my" / "profile.md", "me, edited here\n")
        counts = self.sync()
        self.assertEqual(counts, {"down": 2, "up": 1})
        self.assertEqual((self.local / "workspace/drafts/a.md").read_text(), "draft a, edited in the cloud\n")
        self.assertEqual((self.local / "workspace/drafts/b.md").read_text(), "new in the cloud\n")
        self.assertEqual(self.cloud_text("my/profile.md"), "me, edited here\n")
        self.assertEqual(self.sync(), {})                                   # settled

    def test_both_changed_keeps_local_and_the_cloud_version_beside_it(self):
        self.sync()
        self.cloud_save([("workspace/drafts/a.md", "cloud version\n")])
        write(self.local / "workspace" / "drafts" / "a.md", "local version\n")
        self.assertEqual(self.sync(), {"conflict": 1})
        self.assertEqual((self.local / "workspace/drafts/a.md").read_text(), "local version\n")
        copies = list((self.local / "workspace" / "drafts").glob("a.cloud-*.md"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_text(), "cloud version\n")
        self.assertEqual(self.cloud_text("workspace/drafts/a.md"), "local version\n")
        self.assertIn(copies[0].relative_to(self.local).as_posix(), self.cloud_tree())
        self.assertEqual(len(self.sent), 1)

    def test_removed_in_the_cloud_is_moved_aside_here_not_deleted(self):
        self.sync()
        self.cloud_save(remove=["workspace/drafts/a.md"])
        self.assertEqual(self.sync(), {"remove_local": 1})
        self.assertFalse((self.local / "workspace/drafts/a.md").exists())
        kept = list((self.s.home / "removed").rglob("a.md"))
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].read_text(), "draft a\n")

    def test_removed_here_is_removed_in_the_cloud(self):
        self.sync()
        (self.local / "workspace" / "drafts" / "a.md").unlink()
        self.assertEqual(self.sync(), {"remove_cloud": 1})
        self.assertNotIn("workspace/drafts/a.md", self.cloud_tree())

    def test_removed_here_but_changed_in_the_cloud_comes_back(self):
        self.sync()
        self.cloud_save([("workspace/drafts/a.md", "cloud kept working on it\n")])
        (self.local / "workspace" / "drafts" / "a.md").unlink()
        self.assertEqual(self.sync(), {"down": 1})
        self.assertEqual((self.local / "workspace/drafts/a.md").read_text(), "cloud kept working on it\n")

    def test_a_file_grown_too_big_is_left_alone_not_removed(self):
        self.sync()
        with mock.patch.object(cs, "TOO_BIG", 5):
            self.assertEqual(self.sync(), {})
        self.assertIn("workspace/drafts/a.md", self.cloud_tree())

    def test_a_cloud_save_during_the_sync_is_not_lost(self):
        self.sync()
        write(self.local / "my" / "profile.md", "local edit\n")
        real_push = self.s.git
        raced = []

        def git(*args, **kw):
            if args[:1] == ("push",) and not raced:
                raced.append(1)
                self.cloud_save([("workspace/drafts/c.md", "saved by a cloud session meanwhile\n")])
            return real_push(*args, **kw)

        with mock.patch.object(self.s, "git", side_effect=git):
            self.sync()
        self.assertEqual(self.cloud_text("my/profile.md"), "local edit\n")
        self.assertEqual(self.cloud_text("workspace/drafts/c.md"), "saved by a cloud session meanwhile\n")
        self.assertEqual((self.local / "workspace/drafts/c.md").read_text(), "saved by a cloud session meanwhile\n")

    def test_a_file_that_came_down_then_changed_again_in_the_cloud_is_no_conflict(self):
        self.sync()
        self.cloud_save([("workspace/drafts/a.md", "cloud v1\n")])
        write(self.local / "my" / "profile.md", "local edit\n")
        real_git = self.s.git
        raced = []

        def git(*args, **kw):
            if args[:1] == ("push",) and not raced:      # the first push fails: a cloud session saved again
                raced.append(1)
                self.cloud_save([("workspace/drafts/a.md", "cloud v2\n")])
            return real_git(*args, **kw)

        with mock.patch.object(self.s, "git", side_effect=git):
            counts = self.sync()
        self.assertNotIn("conflict", counts)
        self.assertEqual((self.local / "workspace/drafts/a.md").read_text(), "cloud v2\n")
        self.assertEqual(self.cloud_text("workspace/drafts/a.md"), "cloud v2\n")
        self.assertEqual(self.cloud_text("my/profile.md"), "local edit\n")
        self.assertEqual(self.sent, [])

    def test_line_endings_are_kept_as_they_are(self):
        # as on Windows with core.autocrlf=true: the clone must not turn LF into CRLF (or back)
        run(self.s.clone, "git", "config", "core.autocrlf", "true")
        self.sync()
        self.cloud_save([("workspace/drafts/lf.md", "one\ntwo\n")])
        write(self.local / "workspace" / "drafts" / "crlf.md", "x")
        (self.local / "workspace" / "drafts" / "crlf.md").write_bytes(b"one\r\ntwo\r\n")
        self.sync()
        self.assertEqual((self.local / "workspace/drafts/lf.md").read_bytes(), b"one\ntwo\n")
        self.assertEqual(self.s.plan(), [])                 # nothing looks changed afterwards
        self.cloud_save([("workspace/drafts/lf.md", "one\ntwo\nthree\n")])
        counts = self.sync()
        self.assertNotIn("conflict", counts)
        self.assertEqual((self.local / "workspace/drafts/lf.md").read_bytes(), b"one\ntwo\nthree\n")

    def test_the_sync_commit_says_when_this_computer_runs_followups(self):
        with mock.patch.object(cs, "runs_here", lambda root: ["followups"]):
            self.sync()
        body = run(self.cloud.parent, "git", "--git-dir", str(self.remote), "log", "-1", "--format=%B", "main")
        self.assertIn("\n\nRuns here: followups", body)
        write(self.local / "my" / "profile.md", "changed\n")
        with mock.patch.object(cs, "runs_here", lambda root: []):
            self.sync()
        body = run(self.cloud.parent, "git", "--git-dir", str(self.remote), "log", "-1", "--format=%B", "main")
        self.assertNotIn("Runs here", body)

    def test_names_with_accents_sync_both_ways(self):
        write(self.local / "workspace" / "drafts" / "café.md", "local\n")
        self.sync()
        self.assertEqual(self.cloud_text("workspace/drafts/café.md"), "local\n")
        self.cloud_save([("workspace/drafts/résumé.md", "cloud\n")])
        self.sync()
        self.assertEqual((self.local / "workspace/drafts/résumé.md").read_text(), "cloud\n")
        self.assertEqual(self.s.plan(), [])

    def test_the_heartbeat_counts_only_this_computers_syncs(self):
        self.sync()
        self.assertGreater(self.s.last_sync(), 0)
        with mock.patch.object(cs.socket, "gethostname", lambda: "another-computer"):
            self.assertEqual(self.s.last_sync(), 0)

    def test_heartbeat_fits_inside_the_cloud_jobs_window(self):
        spec2 = importlib.util.spec_from_file_location("cloud_mod", HERE / "scripts" / "cloud.py")
        c = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(c)
        self.assertLessEqual(cs.HEARTBEAT + 3600 + 15 * 60, c.COMPUTER_ON_HOURS * 3600)

    def test_heartbeat_commit_only_when_the_last_sync_is_old(self):
        self.sync()
        n = run(self.cloud.parent, "git", "--git-dir", str(self.remote), "rev-list", "--count", "main")
        self.sync()                                   # nothing changed, synced just now: no new commit
        self.assertEqual(run(self.cloud.parent, "git", "--git-dir", str(self.remote), "rev-list", "--count",
                             "main"), n)
        with mock.patch.object(cs, "HEARTBEAT", -1):
            self.sync()
        self.assertEqual(int(run(self.cloud.parent, "git", "--git-dir", str(self.remote), "rev-list", "--count",
                                 "main")), int(n) + 1)

    def test_works_when_the_workspace_is_inside_a_git_repository(self):
        # as on a real computer: the workspace is a folder of the public repository, which ignores my/ and workspace/
        repo = self.local.parent / "repo"
        (repo / "ai-welfare-workspace").parent.mkdir(parents=True, exist_ok=True)
        self.local.rename(repo / "ai-welfare-workspace")
        self.local = repo / "ai-welfare-workspace"
        run(repo, "git", "init", "-q")
        write(repo / ".gitignore", "ai-welfare-workspace/my/*\nai-welfare-workspace/workspace/*\n")
        self.s.root = self.local
        self.s.config_file = self.local / "my" / "cloud-sync.json"
        self.sync()
        self.assertIn("workspace/drafts/a.md", self.cloud_tree())
        self.assertEqual((self.local / "workspace/drafts/a.md").read_text(), "draft a\n")

    def test_an_unreadable_local_file_stops_the_sync(self):
        self.sync()
        write(self.local / "workspace" / "drafts" / "a.md", "changed\n")
        with mock.patch.object(cs.subprocess, "run", return_value=subprocess.CompletedProcess([], 128, "", "boom")):
            with self.assertRaises(RuntimeError):
                self.s.plan()

    def test_skip_list(self):
        write(self.local / "my" / "cloud-sync-skip.txt", "# mine\nworkspace/drafts/*\n")
        self.sync()
        self.assertNotIn("workspace/drafts/a.md", self.cloud_tree())

    def test_refuses_a_public_repository(self):
        fake = mock.Mock(PUBLIC=set(), is_public=lambda slug: True)
        with mock.patch.object(cs, "_cloud", return_value=fake), self.assertRaises(SystemExit):
            cs.Sync(root=self.local, home=Path(self.tmp.name) / "sync2").init("https://github.com/a/b.git")


if __name__ == "__main__":
    unittest.main()
