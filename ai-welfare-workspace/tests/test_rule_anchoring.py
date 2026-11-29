#!/usr/bin/env python3
"""Path rules must not depend on the session's current directory (B14).

Claude Code reads "./x" and a bare "x/y" in Read/Edit rules from the shell's current directory, which drifts
when a Bash `cd` carries over. Then the allow rule for workspace/ stops matching, and the deny/ask rules that
guard CLAUDE.md, the ethics files, scripts/, workspace/corpus/ etc. point into the subfolder instead. "/x" is
anchored at the project folder. Bare names with no slash (".env", "**/.env") match at any depth and are fine.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = ".claude/settings.json"
FILES = [SETTINGS, "layers/casual.json", "layers/hardened.json"]
RULE = re.compile(r"^(Read|Edit|Write|NotebookEdit)\((.*)\)$")


def cwd_relative(rule):
    m = RULE.match(rule)
    if not m:
        return False
    path = m.group(2)
    if path.startswith("./"):
        return True
    return bool(path) and not path.startswith(("/", "~", "{{", "*")) and "/" in path.rstrip("/*")


class RuleAnchoring(unittest.TestCase):
    def test_no_cwd_relative_path_rules(self):
        for f in FILES:
            perms = json.loads((ROOT / f).read_text(encoding="utf-8")).get("permissions", {})
            for kind in ("allow", "ask", "deny"):
                bad = [r for r in perms.get(kind, []) if cwd_relative(r)]
                self.assertEqual(bad, [], f"{f} {kind}: use /path (project folder), not ./path or a bare path")

    def test_workspace_allow_is_anchored(self):
        allow = json.loads((ROOT / SETTINGS).read_text(encoding="utf-8"))["permissions"]["allow"]
        self.assertIn("Edit(/workspace/**)", allow)

    def test_guarded_files_keep_a_rule(self):
        for mode, kind in (("casual", "ask"), ("hardened", "deny")):
            rules = json.loads((ROOT / f"layers/{mode}.json").read_text(encoding="utf-8"))["permissions"][kind]
            for r in ("Edit(/CLAUDE.md)", "Edit(/GUARDRAILS.md)", "Edit(/ETHICS_SHORT.md)", "Edit(/ETHICS_FULL.md)",
                      "Edit(/.claude/**)", "Edit(/scripts/**)", "Edit(/workspace/corpus/**)", "Edit(/setup.py)"):
                self.assertIn(r, rules, f"{mode}: {r}")

    def test_classifier(self):
        for r in ("Edit(./workspace/**)", "Edit(workspace/repos/**)", "Read(./.env)"):
            self.assertTrue(cwd_relative(r), r)
        for r in ("Edit(/workspace/**)", "Read(//home/x/**)", "Read(~/.ssh/**)", "Read(**/.env)", "Read(.env)",
                  "Read({{HARNESS_RULE}}/evals/**)", "Bash(cd ./x)", "WebFetch"):
            self.assertFalse(cwd_relative(r), r)


if __name__ == "__main__":
    unittest.main()
