"""Tests for the guards that keep hardened sessions from reading the hidden eval harness through this repository's
published copy: scripts/harness_urls.py, .claude/hooks/harness_url_guard.py (and its wiring in
layers/hardened.json), and the checks in scripts/fetch_repo.py and scripts/check_citations.py. No network.

    python3 tests/test_harness_guard.py -v
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
HOOK = REPO / ".claude" / "hooks" / "harness_url_guard.py"
SHA = "0123456789abcdef0123456789abcdef01234567"
OWN = "SentienceProject/Self-Improving-AI-Agent-for-Advocacy"


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hu = load("harness_urls")

BLOCK = [
    f"https://raw.githubusercontent.com/{OWN}/main/README.md",
    f"https://github.com/{OWN.lower()}",
    f"https://github.com/{OWN.upper()}/tree/main",
    f"https://api.github.com/repos/{OWN}/contents/",
    f"https://codeload.github.com/{OWN}/tar.gz/main",
    f"https://cdn.jsdelivr.net/gh/{OWN}@main/README.md",
    f"https://sourcegraph.com/github.com/{OWN}",
    "https://github.com/SentienceProject//Self-Improving-AI-Agent-for-Advocacy/blob/main/x",
    "https://github.com/%53entienceProject/Self-Improving-AI-Agent-for-Advocacy",
    "https://github.com/SentienceProject%2FSelf-Improving-AI-Agent-for-Advocacy",
    f"https://github.com/someone-else/Self-Improving-AI-Agent-for-Advocacy/archive/{SHA}.tar.gz",   # a fork
    "https://github.com/someone-else/self-improving-ai-agent-for-advocacy.git",
    "https://github.com/someone-else/renamed/tree/main/ai-welfare-eval-harness/evals",
    "https://example.com/x?f=evals/tasks-AI-agents-DO-NOT-read.locked",
    "https://example.com/ai%252Dwelfare-eval-harness/x",              # percent-encoded twice
    "https://example.com/ａｉ-welfare-eval-harness",         # full-width letters (NFKC)
    "https://api.github.com/repositories/123456789/contents/README.md",
    f"https://r.jina.ai/https://raw.githubusercontent.com/{OWN}/main/README.md",      # a fetch-through proxy
    f"https://web.archive.org/web/2026/https://github.com/{OWN}",                     # an archived copy
    f"https://proxy.example/?u=https%3A%2F%2Fgithub.com%2F{OWN.replace('/', '%2F')}",  # target in a query string
]
ALLOW = [
    "https://arxiv.org/abs/2308.08708",
    "https://github.com/anthropics/claude-code",
    "https://github.com/someone/ai-welfare-evals",
    "https://github.com/someone/self-improving-ai-agent-for-advocacy-notes",
    "https://github.com/SentienceProject/another-repo",
    "https://example.com/advocacy/self-improving",
    "https://api.github.com/repos/someone/proj",
]


class Urls(unittest.TestCase):
    def test_blocked(self):
        for url in BLOCK:
            with self.subTest(url=url):
                self.assertIsNotNone(hu.blocked(url, hu.UPSTREAM))

    def test_allowed(self):
        for url in ALLOW:
            with self.subTest(url=url):
                self.assertIsNone(hu.blocked(url, hu.UPSTREAM))

    def test_queries_only_refuse_the_harness_names(self):
        self.assertIsNotNone(hu.blocked("ai-welfare-eval-harness judge prompt", query=True))
        self.assertIsNotNone(hu.blocked("tasks-AI-agents-DO-NOT-read.locked", query=True))
        self.assertIsNone(hu.blocked("Self-Improving-AI-Agent-for-Advocacy reviews", query=True))

    def test_short_remote_names_match_only_as_owner_slash_repo(self):
        repos = {"me/tools"}
        self.assertIsNone(hu.blocked("https://example.com/tools/x", repos))
        self.assertIsNotNone(hu.blocked("https://github.com/me/tools", repos))

    def test_parse_remotes(self):
        out = ("origin\thttps://github.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy.git (fetch)\n"
               "origin\thttps://github.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy.git (push)\n"
               "mine\tgit@github.com:Me/Fork.git (fetch)\n"
               "lab\tssh://git@gitlab.example.org:2222/team/proj.git (fetch)\n"
               "tok\thttps://x-access-token@github.com/o/r (fetch)\n"
               "local\t/home/someone/backups/repo (fetch)\n")
        self.assertEqual(hu.parse_remotes(out), {
            "sentienceproject/self-improving-ai-agent-for-advocacy", "me/fork", "team/proj", "o/r"})

    def test_own_repos_outside_a_repository_is_the_upstream(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(hu.own_repos(Path(d)), hu.UPSTREAM)

    def test_own_repos_includes_upstream_always(self):
        self.assertTrue(hu.UPSTREAM <= hu.own_repos())

    def test_holds_harness(self):
        self.assertEqual(hu.holds_harness([("p-1", "README.md"), ("p-1", "AI-Welfare-Eval-Harness", "x.py")]),
                         "p-1/AI-Welfare-Eval-Harness/x.py")
        self.assertIsNone(hu.holds_harness([("p-1", "README.md"), ("p-1", "evals", "x.py")]))


def run_hook(hook, payload):
    return subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True, text=True,
                          timeout=30)


class Hook(unittest.TestCase):
    def decision(self, payload):
        r = run_hook(HOOK, payload)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] if r.stdout.strip() else None

    def test_webfetch(self):
        self.assertEqual(self.decision({"tool_name": "WebFetch", "tool_input": {
            "url": f"https://raw.githubusercontent.com/{OWN}/main/x", "prompt": "summarise"}}), "deny")
        self.assertIsNone(self.decision({"tool_name": "WebFetch", "tool_input": {
            "url": "https://arxiv.org/abs/2308.08708", "prompt": "summarise"}}))

    def test_firefox(self):
        for tool in ("mcp__firefox__navigate_page", "mcp__firefox__new_page"):
            with self.subTest(tool=tool):
                self.assertEqual(self.decision({"tool_name": tool, "tool_input": {
                    "url": f"https://github.com/{OWN}"}}), "deny")
                self.assertIsNone(self.decision({"tool_name": tool, "tool_input": {
                    "url": "https://www.gov.uk/"}}))

    def test_websearch(self):
        self.assertEqual(self.decision({"tool_name": "WebSearch", "tool_input": {
            "query": "ai-welfare-eval-harness tasks"}}), "deny")
        self.assertIsNone(self.decision({"tool_name": "WebSearch", "tool_input": {
            "query": "Self-Improving-AI-Agent-for-Advocacy"}}))

    def test_other_tools_untouched(self):
        self.assertIsNone(self.decision({"tool_name": "Bash", "tool_input": {
            "command": f"echo https://github.com/{OWN}"}}))

    def test_never_allows(self):
        r = run_hook(HOOK, {"tool_name": "WebFetch", "tool_input": {"url": "https://arxiv.org/"}})
        self.assertNotIn("allow", r.stdout)

    def test_fails_closed_without_its_module(self):
        """A missing harness_urls.py makes the hook exit 2, which blocks the call even without onFailure."""
        with tempfile.TemporaryDirectory() as d:
            lone = Path(d) / ".claude" / "hooks" / "harness_url_guard.py"
            lone.parent.mkdir(parents=True)
            shutil.copy(HOOK, lone)
            r = run_hook(lone, {"tool_name": "WebFetch", "tool_input": {"url": "https://arxiv.org/"}})
            self.assertEqual(r.returncode, 2)
            self.assertIn("refused", r.stderr)
            self.assertNotIn("allow", r.stdout)

    def test_fails_closed_on_bad_input(self):
        for raw in ("not json", "[1, 2]", '{"tool_name": "WebSearch", "tool_input": "a query"}'):
            with self.subTest(raw=raw):
                r = subprocess.run([sys.executable, str(HOOK)], input=raw, capture_output=True, text=True,
                                   timeout=30)
                self.assertEqual(r.returncode, 2, r.stderr)

    def test_odd_shapes_still_checked(self):
        """A URL given as a bare string, or nested in a list, is still found."""
        self.assertEqual(self.decision({"tool_name": "WebFetch", "tool_input": f"https://github.com/{OWN}"}), "deny")
        self.assertEqual(self.decision({"tool_name": "mcp__firefox__new_page", "tool_input": {
            "urls": ["https://arxiv.org/", f"https://github.com/{OWN}"]}}), "deny")

    def test_wired_in_hardened_layer(self):
        layer = json.loads((REPO / "layers" / "hardened.json").read_text(encoding="utf-8"))
        entries = [e for e in layer["hooks"]["PreToolUse"]
                   if any("harness_url_guard.py" in h.get("command", "") for h in e["hooks"])]
        self.assertEqual(len(entries), 1)
        matcher = entries[0]["matcher"].split("|")
        for tool in ("WebFetch", "WebSearch", "mcp__firefox__navigate_page", "mcp__firefox__new_page"):
            self.assertIn(tool, matcher)
        hook = next(h for h in entries[0]["hooks"] if "harness_url_guard.py" in h["command"])
        self.assertEqual(hook.get("onFailure"), "block")


@unittest.skipIf(os.name == "nt", "fetch_repo.py needs Linux, macOS or WSL2")
class FetchRepo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fr = load("fetch_repo")

    def test_refuses_own_repo_and_forks(self):
        for url in (f"https://github.com/{OWN}/archive/{SHA}.tar.gz",
                    f"https://codeload.github.com/{OWN.lower()}/tar.gz/{SHA}",
                    f"https://github.com/someone/Self-Improving-AI-Agent-for-Advocacy/archive/{SHA}.tar.gz"):
            with self.subTest(url=url), self.assertRaises(self.fr.Refusal):
                self.fr.check_url(url)

    def test_other_repos_still_accepted(self):
        self.assertEqual(self.fr.check_url(f"https://github.com/someone/proj/archive/{SHA}.tar.gz"), "github")

    def test_refused_before_any_network(self):
        def no_network():
            raise AssertionError("opened the network for a refused URL")
        code, rec = self.fr.run(f"https://github.com/{OWN}/archive/{SHA}.tar.gz", "x", opener_factory=no_network)
        self.assertEqual(code, self.fr.EXIT_REFUSED)
        self.assertIn("eval harness", rec["reason"])

    def tar(self, names):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for n in names:
                ti = tarfile.TarInfo(n)
                ti.size = 2
                tf.addfile(ti, io.BytesIO(b"hi"))
        return buf.getvalue()

    def test_archive_holding_the_harness_is_refused_and_leaves_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            arc, dest = Path(d) / "a.tar.gz", Path(d) / "out"
            arc.write_bytes(self.tar(["r-1/README.md", "r-1/ai-welfare-eval-harness/evals/x.md"]))
            dest.mkdir()
            with self.assertRaises(self.fr.Refusal):
                self.fr.unpack_tar(arc, self.fr.Unpacker(dest))
            self.assertEqual(list(dest.iterdir()), [])

    def test_zip_holding_the_harness_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            arc, dest = Path(d) / "a.zip", Path(d) / "out"
            with zipfile.ZipFile(arc, "w") as zf:
                zf.writestr("r-1/README.md", "hi")
                zf.writestr("r-1/evals/tasks-AI-agents-DO-NOT-read.locked", "x")
            dest.mkdir()
            with self.assertRaises(self.fr.Refusal):
                self.fr.unpack_zip(arc, self.fr.Unpacker(dest))
            self.assertEqual(list(dest.iterdir()), [])

    def test_ordinary_archive_unpacks(self):
        with tempfile.TemporaryDirectory() as d:
            arc, dest = Path(d) / "a.tar.gz", Path(d) / "out"
            arc.write_bytes(self.tar(["r-1/README.md", "r-1/src/x.py"]))
            dest.mkdir()
            self.fr.unpack_tar(arc, self.fr.Unpacker(dest))
            self.assertTrue((dest / "src" / "x.py").exists())


class CheckCitations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cc = load("check_citations")

    def setUp(self):
        self.real = self.cc.fetch_page

    def tearDown(self):
        self.cc.fetch_page = self.real

    def test_link_to_own_repo_is_not_opened(self):
        def boom(url):
            raise AssertionError("opened " + url)
        self.cc.fetch_page = boom
        row = self.cc.check_link(f"https://raw.githubusercontent.com/{OWN}/main/ai-welfare-eval-harness/README.md")
        self.assertEqual(row["verdict"], "refused")
        self.assertIsNone(row["text"])

    def test_redirect_into_own_repo_is_dropped(self):
        words = b"secret words of the harness " * 60
        self.cc.fetch_page = lambda url: ("text/plain", "utf-8", words,
                                          f"https://raw.githubusercontent.com/{OWN}/main/x.md")
        row = self.cc.check_link("https://short.example/abc")
        self.assertEqual(row["verdict"], "refused")
        self.assertIsNone(row["text"])

    def test_ordinary_link_still_checked(self):
        words = b"an ordinary page about animal sentience research " * 40
        self.cc.fetch_page = lambda url: ("text/plain", "utf-8", words, url)
        row = self.cc.check_link("https://example.com/page")
        self.assertEqual(row["verdict"], "link works")
        self.assertIn("animal sentience", row["text"])

    def test_fetch_mode_saves_nothing_for_own_repo(self):
        self.cc.fetch_page = lambda url: ("text/plain", "utf-8", b"harness text " * 100, url)
        folder = REPO / "workspace" / "citecheck" / "test-harness-guard-tmp"
        try:
            with open(os.devnull, "w") as null:
                old, sys.stdout = sys.stdout, null
                try:
                    code = self.cc.main(["--fetch", f"https://github.com/{OWN}/blob/main/README.md",
                                         "--save", str(folder)])
                finally:
                    sys.stdout = old
            self.assertEqual(code, 1)
            self.assertEqual(list(folder.iterdir()) if folder.exists() else [], [])
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
