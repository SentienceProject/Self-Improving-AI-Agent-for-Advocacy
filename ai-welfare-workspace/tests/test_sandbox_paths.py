#!/usr/bin/env python3
"""Sandbox filesystem paths in the layers must not be relative.

Claude Code resolves a relative sandbox path ("./my", "scripts") against the project root, or, for
.claude/settings.local.json in a git repository, against the session's primary working directory. setup.py writes
the layers into settings.local.json, so a relative entry's meaning depends on where the session sits. B17
(2026-11-28) found that a Bash `cd` doesn't move them, but writing {{WORKSPACE}}/... removes the question.

Usage: python3 tests/test_sandbox_paths.py [layer.json ...]   (default: layers/casual.json layers/hardened.json)
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
LISTS = ("denyWrite", "denyRead", "allowWrite", "allowRead")
FILES = ([Path(a) for a in sys.argv[1:]] if __name__ == "__main__" else []) or \
    [HERE / "layers" / "casual.json", HERE / "layers" / "hardened.json"]   # under unittest, argv is its own


def relative_entries(layer):
    fs = layer.get("sandbox", {}).get("filesystem", {})
    return [(k, p) for k in LISTS for p in fs.get(k, []) if not p.startswith(("/", "~", "{{"))]


class SandboxPaths(unittest.TestCase):
    def test_classifier(self):
        layer = {"sandbox": {"filesystem": {"denyWrite": ["./my", "scripts", "{{WORKSPACE}}/my", "/mnt/c", "~/.ssh"]}}}
        self.assertEqual(relative_entries(layer), [("denyWrite", "./my"), ("denyWrite", "scripts")])

    def test_layers_have_no_relative_sandbox_paths(self):
        for f in FILES:
            with self.subTest(layer=f.name):
                bad = relative_entries(json.loads(f.read_text(encoding="utf-8")))
                self.assertEqual(bad, [], f"{f}: write these as {{{{WORKSPACE}}}}/...")

    def test_guarded_paths_still_listed(self):
        for f in FILES:
            with self.subTest(layer=f.name):
                deny = json.loads(f.read_text(encoding="utf-8")).get("sandbox", {}).get("filesystem", {}).get("denyWrite", [])
                for p in ("CLAUDE.md", "GUARDRAILS.md", "ETHICS_SHORT.md", "ETHICS_FULL.md", ".claude", "scripts",
                          "sandbox", "tests", "layers", "setup.py", "my"):
                    self.assertIn("{{WORKSPACE}}/" + p, deny, f"{f}: denyWrite lost {p}")


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
