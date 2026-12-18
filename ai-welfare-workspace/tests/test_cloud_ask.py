""".claude/hooks/cloud_ask.py: the ask-first rules prompt in cloud sessions (auto mode) through a hook."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
HOOK = HERE / ".claude" / "hooks" / "cloud_ask.py"
spec = importlib.util.spec_from_file_location("cloud_ask", HOOK)
ca = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ca)


class CloudAskTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".claude").mkdir()
        casual = json.loads((HERE / "layers" / "casual.json").read_text(encoding="utf-8"))
        rules = [r.replace("{{WORKSPACE}}", str(self.root)) for r in casual["permissions"]["ask"]]
        (self.root / ".claude" / "settings.local.json").write_text(json.dumps({"permissions": {"ask": rules}}))

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, tool, inp, cloud=True, mode="auto"):
        env = {"CLAUDE_CODE_REMOTE": "true"} if cloud else {}
        with mock.patch.dict(os.environ, env, clear=False):
            if not cloud:
                os.environ.pop("CLAUDE_CODE_REMOTE", None)
            return ca.decide({"tool_name": tool, "tool_input": inp, "cwd": str(self.root),
                              "permission_mode": mode}, self.root)

    def asks(self, tool, inp, **kw):
        out = self.decide(tool, inp, **kw)
        return bool(out) and out["hookSpecificOutput"]["permissionDecision"] == "ask"

    def test_sending_and_posting_ask(self):
        for tool in ("mcp__claude_ai_Gmail__send_message", "mcp__claude_ai_Slack__slack_send_message",
                     "mcp__x__create_post", "mcp__claude_ai_Gmail__forward"):
            self.assertTrue(self.asks(tool, {}), tool)
        self.assertFalse(self.asks("mcp__claude_ai_Gmail__search_threads", {}))
        self.assertFalse(self.asks("mcp__claude_ai_Gmail__create_draft", {}))

    def test_bash_rules_check_each_part_of_a_command(self):
        self.assertTrue(self.asks("Bash", {"command": "git push origin main"}))
        self.assertTrue(self.asks("Bash", {"command": "cd x && git add -A && git push"}))
        self.assertTrue(self.asks("Bash", {"command": "FOO=1 pip install requests"}))
        self.assertTrue(self.asks("Bash", {"command": "echo hi; sudo rm -rf /tmp/x"}))
        self.assertFalse(self.asks("Bash", {"command": "git status"}))
        self.assertFalse(self.asks("Bash", {"command": "python3 scripts/cloud.py save 'draft'"}))
        self.assertFalse(self.asks("Bash", {"command": "echo 'git push is how you publish'"}))

    def test_other_ways_of_writing_a_command_still_ask(self):
        for cmd in ("git -C /repo push origin main", "git -c user.name=x push", "git --no-pager push",
                    "bash -c 'git push'", 'sh -c "cd x && git push"', "eval 'git push'", "(git push)",
                    "echo $(git push)", "echo `git push`", "env git push", "env -i FOO='a b' git push",
                    "command pip install x", "nohup git push &", "timeout 60 git push", "/usr/bin/git push",
                    "python3 -m pip install x", "python -m pip install x", "./venv/bin/pip install x",
                    "if true; then git push; fi", "X=\"a b\" pip install x", "{ git push; }",
                    "bash -lc 'pip install x'", "sh -ec 'git push'", "git --git-dir .git push",
                    "git --work-tree . push", "python3 -I -m pip install x", "py -3 -m pip install x",
                    "python3 ./setup.py --allow x", "doas git push", "pkexec pip install x", f"python3 {self.root}/./setup.py --allow x"):
            self.assertTrue(self.asks("Bash", {"command": cmd}), cmd)
        for cmd in ("git -C /repo status", "git log --grep push", "echo 'git push is how you publish'",
                    "python3 -m pytest", "env | sort"):
            self.assertFalse(self.asks("Bash", {"command": cmd}), cmd)

    def test_powershell_rules(self):
        self.assertTrue(self.asks("PowerShell", {"command": "Send-MailMessage -To a@example.com"}))
        self.assertTrue(self.asks("PowerShell", {"command": "send-mailmessage -To a@example.com"}))
        self.assertTrue(self.asks("PowerShell", {"command": "Get-Date; schtasks /Create /TN x"}))
        self.assertFalse(self.asks("PowerShell", {"command": "Get-ChildItem"}))

    def test_rules_named_for_any_edit_tool(self):
        rules = [f"Write(/{n}.md)" for n in ("a",)] + ["MultiEdit(/b.md)"]
        for tool, rel in (("Edit", "a.md"), ("Write", "a.md"), ("NotebookEdit", "b.md")):
            inp = {"file_path": str(self.root / rel)} if tool != "NotebookEdit" else {"notebook_path": str(self.root / rel)}
            self.assertTrue(ca.matching_rule(tool, inp, rules, str(self.root), self.root), (tool, rel))
        self.assertIsNone(ca.matching_rule("Read", {"file_path": str(self.root / "a.md")}, rules, str(self.root),
                                           self.root))

    def test_grep_and_glob_follow_the_read_rules(self):
        home = str(Path.home())
        for tool, inp in (("Grep", {"pattern": ".", "path": home + "/.ssh"}),
                          ("Grep", {"pattern": "KEY", "path": str(self.root / ".env")}),
                          ("Grep", {"pattern": "KEY", "glob": ".env*"}),
                          ("Grep", {"pattern": "KEY", "glob": "**/*.env"}),
                          ("Grep", {"pattern": "KEY", "path": home, "glob": ".ssh/*"}),
                          ("Grep", {"pattern": "token", "path": home, "glob": "**/.aws/**"}),
                          ("Glob", {"pattern": "**/.env"}),
                          ("Glob", {"pattern": "*", "path": home + "/.ssh"})):
            self.assertTrue(self.asks(tool, inp), (tool, inp))
        for tool, inp in (("Grep", {"pattern": "welfare"}),
                          ("Grep", {"pattern": "x", "glob": "*.md"}),
                          ("Grep", {"pattern": "x", "glob": ".claude/skills/**"}),
                          ("Grep", {"pattern": "x", "path": str(self.root / "workspace")}),
                          ("Glob", {"pattern": "**/*.py"}),
                          ("Glob", {"pattern": "**/*"})):
            self.assertFalse(self.asks(tool, inp), (tool, inp))

    def test_the_settings_send_every_checked_tool_to_the_hook(self):
        d = json.loads((HERE / ".claude" / "settings.json").read_text(encoding="utf-8"))
        matchers = [h["matcher"] for h in d["hooks"]["PreToolUse"]
                    if any("cloud_ask.py" in x["command"] for x in h["hooks"])]
        self.assertEqual(len(matchers), 1)
        import re
        for tool in ("Bash", "PowerShell", "Edit", "Write", "MultiEdit", "NotebookEdit", "Read", "Grep", "Glob",
                     "mcp__claude_ai_Gmail__send_message"):
            self.assertTrue(re.fullmatch(matchers[0], tool), tool)

    def test_edits_to_instructions_and_my_ask_but_drafts_do_not(self):
        for rel in ("CLAUDE.md", "my/profile.md", ".claude/settings.json", "scripts/x.py", "ETHICS_FULL.md"):
            self.assertTrue(self.asks("Edit", {"file_path": str(self.root / rel)}), rel)
        self.assertTrue(self.asks("Write", {"file_path": "my/profile.md"}))            # relative to cwd
        self.assertFalse(self.asks("Write", {"file_path": str(self.root / "workspace/drafts/a.md")}))

    def test_reading_secrets_asks(self):
        self.assertTrue(self.asks("Read", {"file_path": str(self.root / ".env")}))
        self.assertTrue(self.asks("Read", {"file_path": str(self.root / "sub" / ".env")}))
        self.assertTrue(self.asks("Read", {"file_path": str(Path.home() / ".ssh" / "id_ed25519")}))
        self.assertFalse(self.asks("Read", {"file_path": str(self.root / "CLAUDE.md")}))

    def test_quiet_on_a_computer_of_ones_own_and_under_bypass(self):
        self.assertIsNone(self.decide("Bash", {"command": "git push"}, cloud=False))
        self.assertIsNone(self.decide("Bash", {"command": "git push"}, mode="bypassPermissions"))

    def test_fails_closed_in_the_cloud(self):
        env = {**os.environ, "CLAUDE_CODE_REMOTE": "true"}
        r = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True, env=env)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "ask")
        env.pop("CLAUDE_CODE_REMOTE")
        r = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True, env=env)
        self.assertEqual(r.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
