"""normalize_corpus.py: cleaned corpus copies for grep, with the same line numbers as the originals."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "normalize_corpus.py"

SOURCE = (
    "# T\r\n_Extracted from t.pdf, 2 pages._\r\n"
    "<!-- page 1 -->\r\n"
    "A signi\ue002cant result, and a signi\ue002cant one, in the \ue003eld of scienti\ue002c work.\r\n"
    "The \ufb01eld is wide; this is significant and the field is scientific and welfare-relevant.\r\n"
    "These results are signifi-\r\n"
    "cant, and welfare-\r\n"
    "relevant, and self-\r\n"
    "conception is fine, but promi-\r\n"
    "nence is unknown. See https://example.org/some-\r\n"
    "path for more. He said \ue010quoted\ue011 words.\r\n"
    "<!-- page 2 -->\r\n"
    "Blah self conception.\r\n"
)


def run(*a):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *a], capture_output=True, text=True)


class TestNormalizeCorpus(unittest.TestCase):
    def test_fixes_and_guarantees(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp, "in"), Path(tmp, "out")
            src.mkdir()
            (src / "t.md").write_bytes(SOURCE.encode("utf-8"))
            (Path(tmp) / "map.json").write_text(json.dumps({"*": {"E010": "\u201c", "E011": "\u201d"}}))
            r = run(str(src), str(out), "--map", str(Path(tmp) / "map.json"))
            self.assertEqual(r.returncode, 0, r.stderr)
            got = (out / "t.md").read_bytes().decode("utf-8")
            checks = {
                "line count preserved": got.count("\n") == SOURCE.count("\n"),
                "CRLF preserved": got.count("\r\n") == SOURCE.count("\r\n"),
                "PUA fi resolved": "A significant result" in got and "scientific work" in got,
                "PUA fl resolved by dictionary": "the field of" in got,
                "Unicode ligature fixed": "The field is wide" in got,
                "split word joined": "These results are significant,\r\n" in got,
                "known compound kept": "and welfare-relevant,\r\n" in got,
                "two known halves kept as compound": "and self-conception\r\n" in got,
                "unknown split left alone": "but promi-\r\n" in got,
                "URL left alone": "https://example.org/some-\r\n" in got,
                "punctuation map applied": "“quoted”" in got,
                "no private-use chars left": not any(0xE000 <= ord(c) <= 0xF8FF for c in got),
                "page markers kept": got.count("<!-- page") == 2,
                "index written": (out / "INDEX.md").exists(),
            }
            checks["--check passes"] = run(str(src), str(out), "--check").returncode == 0
            self.assertEqual([k for k, ok in checks.items() if not ok], [], got)

    def test_default_folders_skip_non_papers_and_drop_stale_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, "corpus")
            src.mkdir()
            (src / "a.md").write_text("# A\n\n- Source: https://example.org/a.pdf\n\nThe \ufb01eld.\n")
            (src / "b.txt").write_text("Plain \ufb02ow.\n")
            (src / "SOURCES.md").write_text("# Corpus sources\n")
            out = src / "normalized"
            out.mkdir()
            (out / "gone.md").write_text("a paper that was removed")
            r = run(str(src))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(sorted(p.name for p in out.iterdir()),
                             ["INDEX.md", "a.md", "b.txt", "normalization_report.json"])
            self.assertIn("The field.", (out / "a.md").read_text())
            self.assertIn("Plain flow.", (out / "b.txt").read_text())
            self.assertIn("https://example.org/a.pdf", (out / "INDEX.md").read_text())


if __name__ == "__main__":
    unittest.main()
