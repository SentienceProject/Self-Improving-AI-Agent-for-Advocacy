"""context_nudge.py: the /clear tip counts what the session has grown by, not its size at the start."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "context_nudge", Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "context_nudge.py")
N = importlib.util.module_from_spec(spec)
spec.loader.exec_module(N)


class TestTip(unittest.TestCase):
    def tip(self, d, *sizes):
        t = Path(d) / "t.jsonl"
        t.write_text("".join(json.dumps({"message": {"usage": {"input_tokens": n}}}) + "\n" for n in sizes))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            N.prompt({"transcript_path": str(t), "session_id": "s"})
        return out.getvalue()

    def test_a_large_start_is_not_a_long_session(self):
        with tempfile.TemporaryDirectory() as d:
            N.STATE = Path(d) / "state.json"
            self.assertEqual(self.tip(d), "")                               # the first message: nothing recorded yet
            self.assertEqual(self.tip(d, 78_000, 92_000), "")               # the Claude app starts near 80k
            self.assertIn("138k", self.tip(d, 78_000, 92_000, 138_000))     # grown by 60k: the tip
            self.assertEqual(self.tip(d, 78_000, 138_000, 150_000), "")     # not again until another 60k
            self.assertIn("199k", self.tip(d, 78_000, 138_000, 199_000))


if __name__ == "__main__":
    unittest.main()
