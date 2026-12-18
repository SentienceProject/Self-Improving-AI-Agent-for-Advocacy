"""scripts/scheduler.py: the Windows runner file reads non-ASCII paths and % signs correctly."""
import io
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import scheduler  # noqa: E402


class WindowsRunnerTest(unittest.TestCase):
    def test_runner_switches_to_utf8_and_doubles_percent_signs(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "José 100%" / "sync.log"
            calls = []

            def fake_run(cmd, *a, **k):
                calls.append(cmd)
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(scheduler.sys, "platform", "win32"), \
                    mock.patch.object(scheduler, "os", types.SimpleNamespace(name="nt")), \
                    mock.patch.object(scheduler.subprocess, "run", side_effect=fake_run), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(scheduler.hourly("on", "cloud-sync", ["scripts/cloud_sync.py", "--scheduled"], log),
                                 0)
            text = (log.parent / ".cloud-sync-run.cmd").read_bytes().decode("utf-8")
            self.assertTrue(text.startswith("@echo off\r\nchcp 65001 >nul\r\n"))
            self.assertIn("José 100%%", text)
            self.assertNotIn("100%\\", text.replace("100%%", ""))
            self.assertEqual(calls[0][:3], ["schtasks", "/Create", "/F"])


if __name__ == "__main__":
    unittest.main()
