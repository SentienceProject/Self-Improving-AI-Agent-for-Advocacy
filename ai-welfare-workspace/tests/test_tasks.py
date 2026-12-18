"""scripts/tasks.py: the person's task list. Hand edits survive, ticked tasks move, nothing is added twice, and two
writers at once don't lose tasks."""
import contextlib
import io
import re
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import tasks  # noqa: E402


class TaskListCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            tasks.main(["--dir", str(self.dir), *args])
        return out.getvalue()

    def current(self):
        return (self.dir / "current.md").read_text(encoding="utf-8")

    def done(self):
        return (self.dir / "done.md").read_text(encoding="utf-8")


class TestTasks(TaskListCase):
    def test_add_numbers_tasks_and_skips_duplicates(self):
        self.assertIn("Added T1", self.run_cmd("add", "Rotate the Gemini key", "--do", "make a new one", "--due",
                                               "2026-12-12"))
        self.assertIn("Already on the list: T1", self.run_cmd("add", "rotate the  gemini KEY!"))
        self.assertIn("Added T2", self.run_cmd("add", "Reply to Constance"))
        text = self.current()
        self.assertEqual(len(re.findall(r"^## \[ \]", text, re.M)), 2)
        self.assertIn("## [ ] T1 · Rotate the Gemini key\nDue: 2026-12-12", text)
        self.assertIn("Do: make a new one", text)

    def test_done_moves_the_task_with_its_note(self):
        self.run_cmd("add", "Send the Salib email")
        self.run_cmd("add", "Delete the test repos")
        self.run_cmd("done", "salib", "--note", "sent it through the form")
        self.assertNotIn("Salib", self.current())
        self.assertIn("## [x] T1 · Send the Salib email", self.done())
        self.assertIn("sent it through the form", self.done())
        self.assertIn(f"Done: {date.today()}", self.done())

    def test_half_done_and_waiting_stay_open(self):
        self.run_cmd("add", "Rotate the voice keys")
        self.run_cmd("update", "T1", "--status", "half", "--note", "deleted secret.json")
        self.assertIn("## [~] T1", self.current())
        self.run_cmd("update", "1", "--status", "waiting", "--note", "phone needs the new key")
        text = self.current()
        self.assertIn("## […] T1", text)
        self.assertIn("deleted secret.json", text)
        self.assertIn("phone needs the new key", text)
        self.assertEqual(len(re.findall(r"^What happened:", text, re.M)), 1)

    def test_hand_edits_survive_and_are_tidied(self):
        self.run_cmd("add", "First")
        self.run_cmd("add", "Second")
        text = self.current().replace("## [ ] T1 · First", "## [X] T1 · First")
        text += "Extra note I wrote myself\n\n## [] My own task\nwith details\n"
        (self.dir / "current.md").write_text(text, encoding="utf-8")
        out = self.run_cmd("list")
        self.assertIn("T3 My own task", out)
        self.assertIn("Moved 1", out)
        cur = self.current()
        self.assertIn("Extra note I wrote myself", cur)
        self.assertIn("## [ ] T3 · My own task\nwith details", cur)
        self.assertNotIn("First", cur)
        self.assertIn("T1 · First", self.done())

    def test_a_title_starting_with_capitals_and_digits_keeps_its_words(self):
        self.run_cmd("add", "First")
        with open(self.dir / "current.md", "a", encoding="utf-8") as f:
            f.write("\n## [ ] COP30 - prepare briefing\n## [ ] Q4: report\n")
        self.run_cmd("tidy")
        text = self.current()
        self.assertIn("T2 · COP30 - prepare briefing", text)
        self.assertIn("T3 · Q4: report", text)
        self.assertIn("Done: T2", self.run_cmd("done", "2"))

    def test_an_unnumbered_task_shows_without_a_number(self):
        t = tasks.Task(" ", None, "Call the MP", "")
        self.assertEqual(tasks.summary_line(t), "Call the MP")

    def test_numbers_are_never_reused(self):
        self.run_cmd("add", "One")
        self.run_cmd("done", "T1")
        self.assertIn("Added T2", self.run_cmd("add", "Two"))

    def test_deadlines_come_first(self):
        self.run_cmd("add", "No deadline")
        self.run_cmd("add", "Later", "--due", (date.today() + timedelta(days=9)).isoformat())
        self.run_cmd("add", "Sooner", "--due", (date.today() + timedelta(days=1)).isoformat())
        lines = self.run_cmd("list").splitlines()
        self.assertEqual([l.split()[2] for l in lines], ["Sooner", "Later", "No"])
        self.assertIn("due tomorrow", lines[0])

    def test_unclear_ids_are_refused(self):
        self.run_cmd("add", "Reply to Ryota")
        self.run_cmd("add", "Reply to Lavra")
        with self.assertRaises(SystemExit):
            self.run_cmd("done", "reply")
        with self.assertRaises(SystemExit):
            self.run_cmd("done", "T9")
        with self.assertRaises(SystemExit):
            self.run_cmd("add", "Bad date", "--due", "next week")

    def test_two_writers_at_once_lose_nothing(self):
        def add(i):
            tasks.main(["--dir", str(self.dir), "add", f"Task number {i}"])
        with contextlib.redirect_stdout(io.StringIO()):
            threads = [threading.Thread(target=add, args=(i,)) for i in range(12)]
            [t.start() for t in threads]
            [t.join() for t in threads]
        self.assertEqual(len(re.findall(r"^## \[ \]", self.current(), re.M)), 12)
        self.assertFalse((self.dir / ".lock").exists())

    def test_another_list_can_use_its_own_prefix(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            tasks.main(["--dir", str(self.dir), "--prefix", "MT", "add", "Rotate keys"])
            tasks.main(["--dir", str(self.dir), "--prefix", "MT", "done", "mt1"])
        self.assertIn("Added MT1", out.getvalue())
        self.assertIn("## [x] MT1 · Rotate keys", self.done())
        with self.assertRaises(SystemExit):
            tasks.main(["--dir", str(self.dir), "--prefix", "../x", "list"])

    def test_counts_for_another_list(self):
        self.run_cmd("add", "Soon", "--due", (date.today() + timedelta(days=2)).isoformat())
        self.run_cmd("add", "Whenever")
        n, soon = tasks.counts(self.dir)
        self.assertEqual(n, 2)
        self.assertEqual([t.title for t in soon], ["Soon"])


if __name__ == "__main__":
    unittest.main()
