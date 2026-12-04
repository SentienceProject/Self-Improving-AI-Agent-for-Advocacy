"""backlog.py: the item list, progress and done records, and when an unattended run may start (fake usage)."""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]


class TestBacklog(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for d in ("scripts", "templates", "my", "workspace", "techwatch/state"):
            (self.tmp / d).mkdir(parents=True)
        for f in ("backlog.py", "backlog_prompt.md", "style.py"):
            shutil.copy(REPO / "scripts" / f, self.tmp / "scripts")
        shutil.copy(REPO / "templates" / "backlog.md", self.tmp / "my" / "backlog.md")   # on, with the defaults
        spec = importlib.util.spec_from_file_location("backlog_t", self.tmp / "scripts" / "backlog.py")
        self.B = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.B)
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        os.environ.pop("CLAUDECODE", None)
        os.environ.pop("AI_WELFARE_BACKLOG_RUN", None)

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp)

    def cli(self, *args):
        return self.B.main(list(args))

    def test_settings_defaults_from_template(self):
        s = self.B.settings()
        self.assertTrue(self.B.on(s))
        self.assertEqual(self.B.num(s, "weekly usage cap (%)"), 90)
        self.assertEqual(self.B.num(s, "most of each 5-hour session (%)"), 90)
        self.assertEqual(s["quiet hours"], "")
        self.assertTrue(s["ask me the day before the reset"].startswith("yes"))
        self.assertTrue(s["claude adds items"].startswith("yes"))
        self.assertTrue(s["tech watch and evals first"].startswith("yes"))

    def test_add_ids_progress_done(self):
        self.cli("add", "Check whether the 2023 shrimp study was replicated", "--size", "small")
        os.environ["CLAUDECODE"] = "1"
        self.cli("add", "Second angle on the op-ed", "--details", "Try the farmers' view.")
        items = self.B.parse()
        self.assertEqual([i["id"] for i in items], ["B1", "B2"])
        self.assertEqual([i["by"] for i in items], ["me", "claude"])
        self.cli("progress", "B1", "--note", "found 1 of 3 sources", "--path", "workspace/drafts/x.md")
        self.assertIn("B1 (small, has progress)", "\n".join(self.B.short()))
        self.cli("done", "B1", "--result", "workspace/backlog/results/B1.md")
        self.assertEqual([i["id"] for i in self.B.parse()], ["B2"])
        self.assertIn("B1 · done", self.B.DONE.read_text())
        self.cli("add", "Third")                       # ids never reuse a finished one
        self.assertEqual(self.B.parse()[-1]["id"], "B3")

    def test_hand_written_items_get_ids(self):
        self.B.ITEMS.parent.mkdir(parents=True)
        self.B.ITEMS.write_text("# Backlog\n\n## Look into fish stunning costs\nSome details.\n", encoding="utf-8")
        items = self.B.parse()
        self.assertEqual(items[0]["id"], "B1")
        self.assertEqual(items[0]["details"], "Some details.")
        self.assertIn("## B1 · Look into fish stunning costs", self.B.ITEMS.read_text())

    def test_suggest_only_blocks_claude_but_not_the_person(self):
        f = self.tmp / "my" / "backlog.md"
        f.write_text(f.read_text().replace("**Claude adds items:** yes", "**Claude adds items:** suggest only"))
        os.environ["CLAUDECODE"] = "1"
        with self.assertRaises(SystemExit):
            self.cli("add", "An idea of Claude's")
        os.environ.pop("CLAUDECODE")
        self.cli("add", "My own idea")
        self.assertEqual(len(self.B.parse()), 1)

    def test_old_items_wait_for_keep(self):
        self.cli("add", "Old idea")
        items = self.B.parse()
        items[0]["added"] = (date.today() - timedelta(days=40)).isoformat()
        self.B.write(items)
        self.assertTrue(self.B.stale(self.B.parse()[0]))
        self.assertIn("still wanted?", self.B.short()[0])
        self.cli("keep", "B1")
        self.assertFalse(self.B.stale(self.B.parse()[0]))

    def test_when_a_run_starts(self):
        self.cli("add", "Something to run")
        s, now = self.B.settings(), datetime(2026, 11, 6, 12, tzinfo=timezone.utc)
        u = lambda week, hours, sess=10: {"seven_day": week, "five_hour": sess,
                                          "week_resets_at": (now + timedelta(hours=hours)).isoformat()}
        self.B.trusted = lambda: True
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.assertIsNone(self.B.why_not(s, u(60, 10), now))
            self.assertIn("hours away", self.B.why_not(s, u(60, 30), now))
            self.assertIsNone(self.B.why_not(s, u(89, 10), now))      # anywhere below the cap
            self.assertIn("weekly usage is at 90", self.B.why_not(s, u(90, 10), now))
            self.assertIn("5-hour session", self.B.why_not(s, u(60, 10, sess=95), now))
            self.assertIn("can't be read", self.B.why_not(s, None, now))
        with mock.patch.object(self.B, "others_busy", return_value="tech watch is running"):
            self.assertEqual(self.B.why_not(s, u(60, 10), now), "tech watch is running")
            f = self.tmp / "my" / "backlog.md"
            f.write_text(f.read_text().replace("**Tech watch and evals first:** yes", "**Tech watch and evals first:** no"))
            self.assertIsNone(self.B.why_not(self.B.settings(), u(60, 10), now))

    def setting(self, old, new):
        f = self.tmp / "my" / "backlog.md"
        f.write_text(f.read_text().replace(old, new, 1))

    def test_quiet_hours(self):
        local = lambda h, m=0: datetime(2026, 11, 6, h, m).astimezone()
        s = self.B.settings()
        self.assertIsNone(self.B.quiet(s))
        self.assertTrue(self.B.in_quiet(s, local(14)))             # none given: any hour
        self.setting("**Quiet hours:**", "**Quiet hours:** 00:00-06:00")
        s = self.B.settings()
        self.assertTrue(self.B.in_quiet(s, local(3)))
        self.assertFalse(self.B.in_quiet(s, local(6)))
        self.setting("**Quiet hours:** 00:00-06:00", "**Quiet hours:** 23:30 - 6")   # past midnight
        s = self.B.settings()
        self.assertTrue(self.B.in_quiet(s, local(23, 45)))
        self.assertTrue(self.B.in_quiet(s, local(5, 59)))
        self.assertFalse(self.B.in_quiet(s, local(23, 0)))

    def test_quiet_hours_spellings_and_unreadable_ones(self):
        for text, want in [("0000-0600", "00:00-06:00"), ("12am-6am", "00:00-06:00"), ("10pm-6am", "22:00-06:00"),
                           ("1am to 5am", "01:00-05:00"), ("22h-6h", "22:00-06:00"), ("", "")]:
            self.assertEqual(self.B.normal_quiet(text), want, text)
        self.cli("add", "Something to run")
        self.B.trusted = lambda: True
        self.setting("**Quiet hours:**", "**Quiet hours:** after dinner")
        s, day = self.B.settings(), datetime(2026, 11, 6, 14).astimezone()
        self.assertFalse(self.B.in_quiet(s, day))                   # never "any hour"
        u = {"seven_day": 10, "five_hour": None, "week_resets_at": (day + timedelta(hours=5)).isoformat()}
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.assertIn("can't be read", self.B.why_not(s, u, day, st={}))
        self.assertIn("until the quiet hours", self.B.plan(s))

    def test_unclear_quiet_hours_past_resets_and_clock_changes(self):
        for bad in ("10-6", "11-7"):
            with self.assertRaises(ValueError):
                self.B.parse_quiet(bad)
        self.assertEqual(self.B.normal_quiet("22-6"), "22:00-06:00")
        self.setting("**Weekly reset (if it can't be read):**", "**Weekly reset (if it can't be read):** Tuesday 09:00")
        s = self.B.settings()
        past = {"seven_day": 5, "week_resets_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}
        r = self.B.week_reset(past, s)                     # a passed reset is ignored: the setting is used
        self.assertEqual((r.weekday(), r.hour), (1, 9))
        with mock.patch.dict(os.environ, {"TZ": "Europe/London"}):
            time.tzset()
            try:
                class Fixed(datetime):
                    @classmethod
                    def now(cls, tz=None):
                        return datetime(2026, 10, 23, 12, tzinfo=tz) if tz else datetime(2026, 10, 23, 12)
                with mock.patch.object(self.B, "datetime", Fixed):
                    r = self.B.week_reset(None, s)         # clocks go back on Sunday 25 October
                self.assertEqual((r.day, r.hour, r.utcoffset()), (27, 9, timedelta(0)))
            finally:
                os.environ.pop("TZ", None)
        time.tzset()

    def test_use_it_all_keeps_the_caps_with_paid_extra_usage(self):
        s = self.B.settings()
        self.assertEqual(self.B.limits(s, "all", {"extra_usage": False}), (98, 98))
        self.assertEqual(self.B.limits(s, "all", {"extra_usage": True}), (90, 90))
        self.cli("add", "Something to run")
        self.B.trusted = lambda: True
        day = datetime(2026, 11, 6, 14).astimezone()
        u = {"seven_day": 93, "five_hour": 10, "extra_usage": True,
             "week_resets_at": (day + timedelta(hours=5)).isoformat()}
        allst = {"answer": {"for": self.B.week_key(day + timedelta(hours=5)), "choice": "all"}}
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.assertIn("cap is 90%", self.B.why_not(s, u, day, st=allst))
            self.assertIsNone(self.B.why_not(s, {**u, "extra_usage": False}, day, st=allst))

    def test_empty_session_window_and_reset_without_zone(self):
        self.cli("add", "Something to run")
        self.B.trusted = lambda: True
        s, now = self.B.settings(), datetime(2026, 11, 6, 12, tzinfo=timezone.utc)
        u = {"seven_day": 10, "five_hour": None, "week_resets_at": "2026-11-06T20:00:00"}   # no zone: UTC
        self.assertEqual(self.B.week_reset(u, s, now), datetime(2026, 11, 6, 20, tzinfo=timezone.utc))
        self.assertIsNotNone(self.B.parse_time("2026-11-06T20:00:00.01765Z"))
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.assertIsNone(self.B.why_not(s, u, now, st={}))

    def test_quiet_hours_session_share_and_answers(self):
        self.cli("add", "Something to run")
        self.B.trusted = lambda: True
        self.setting("**Quiet hours:**", "**Quiet hours:** 00:00-06:00")
        self.setting("**Most of each 5-hour session (%):** 90", "**Most of each 5-hour session (%):** 50")
        s = self.B.settings()
        night, day = datetime(2026, 11, 6, 2).astimezone(), datetime(2026, 11, 6, 14).astimezone()
        u = lambda now, week=60, sess=10: {"seven_day": week, "five_hour": sess,
                                           "week_resets_at": (now + timedelta(hours=10)).isoformat()}
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.assertIsNone(self.B.why_not(s, u(night), night, st={}))
            self.assertIn("quiet hours", self.B.why_not(s, u(day), day, st={}))
            self.assertIn("uses up to 50%", self.B.why_not(s, u(night, sess=55), night, st={}))
            key = self.B.week_key(night + timedelta(hours=10))
            allst = {"answer": {"for": self.B.week_key(day + timedelta(hours=10)), "choice": "all"}}
            self.assertIsNone(self.B.why_not(s, u(day, week=95, sess=55), day, st=allst))   # any hour, up to 98%
            self.assertIn("98%", self.B.why_not(s, u(day, week=98), day, st=allst))
            skip = {"answer": {"for": key, "choice": "skip"}}
            self.assertIn("skip", self.B.why_not(s, u(night), night, st=skip))
            old = {"answer": {"for": "2020-01-01", "choice": "skip"}}           # last cycle's answer doesn't count
            self.assertIsNone(self.B.why_not(s, u(night), night, st=old))

    def test_asks_once_a_cycle_outside_quiet_hours(self):
        self.cli("add", "Something to run")
        self.setting("**Quiet hours:**", "**Quiet hours:** 00:00-06:00")
        s = self.B.settings()
        tomorrow = datetime.now() + timedelta(days=1)    # in the future, so the session start still sees it
        night, day = (tomorrow.replace(hour=h, minute=0, second=0, microsecond=0).astimezone() for h in (2, 14))
        reset = (day + timedelta(hours=20)).isoformat()
        sent = []
        fake = type("N", (), {"load": staticmethod(lambda: {}), "ready": staticmethod(lambda cfg: True),
                              "send": staticmethod(lambda *a, **k: sent.append((a, k)))})
        with mock.patch.dict(sys.modules, {"notify": fake}):
            st = {}
            self.assertFalse(self.B.ask(s, {"seven_day": 60, "week_resets_at": (night + timedelta(hours=20)).isoformat()}, st, night))
            self.assertFalse(self.B.ask(s, {"seven_day": 95, "week_resets_at": reset}, st, day))   # nothing left
            self.assertFalse(self.B.ask(s, {"seven_day": 60, "week_resets_at": (day + timedelta(hours=40)).isoformat()}, st, day))
            self.assertTrue(self.B.ask(s, {"seven_day": 60, "week_resets_at": reset}, st, day))
            self.assertFalse(self.B.ask(s, {"seven_day": 60, "week_resets_at": reset}, st, day))   # once
        self.assertEqual(len(sent), 1)
        self.assertIn("00:00-06:00", sent[0][0][1])
        self.assertEqual([r for _, r in sent[0][1]["actions"]], ["backlog:all", "backlog:skip", "backlog:normal"])
        q = self.B.question_for_session(s)                  # the session start passes it on once
        self.assertIn("answer all", q)
        self.assertIsNone(self.B.question_for_session(s))

    def test_answer_command(self):
        self.setting("**Weekly reset (if it can't be read):**", "**Weekly reset (if it can't be read):** Thursday 09:00")
        self.B.usage = lambda: None
        self.cli("answer", "skip")
        r = self.B.week_reset(None, self.B.settings())
        self.assertEqual(self.B.answer(self.B.state(), r), "skip")
        os.environ["AI_WELFARE_BACKLOG_RUN"] = "B1"
        with self.assertRaises(SystemExit):
            self.cli("answer", "all")
        self.assertEqual(self.B.answer(self.B.state(), r), "skip")

    def test_old_settings_file_stop_line_becomes_the_cap(self):
        f = self.tmp / "my" / "backlog.md"
        f.write_text(f.read_text().replace("**Weekly usage cap (%):** 90",
                                           "**Start below weekly usage (%):** 70\n\n**Stop at weekly usage (%):** 80"))
        self.assertEqual(self.B.limits(self.B.settings(), "normal"), (80, 90))

    def test_a_running_item_stops_at_the_cap(self):
        self.B.CHECK_EVERY = 0.2
        readings = iter([{"seven_day": 85, "five_hour": 10}, None, {"seven_day": 91, "five_hour": 10}])
        self.B.usage = lambda tries=3: next(readings, {"seven_day": 91, "five_hour": 10})
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], stdout=subprocess.PIPE, text=True,
                             start_new_session=os.name != "nt")
        t0 = time.time()
        out, why = self.B.watch(p, (90, 90))
        self.assertIn("weekly usage is at 91%", why)
        self.assertLess(time.time() - t0, 20)
        self.assertIsNotNone(p.poll())
        p = subprocess.Popen([sys.executable, "-c", "print('{}')"], stdout=subprocess.PIPE, text=True)
        self.assertEqual(self.B.watch(p, (90, 90)), ("{}\n", None))   # finishing on its own

    @unittest.skipIf(os.name == "nt", "the fake claude is a shell script")
    def test_capped_item_keeps_its_place(self):
        self.cli("add", "A long item")
        fake = self.tmp / "claude"
        fake.write_text(f"#!/bin/sh\nexec {sys.executable} -c 'import time; time.sleep(60)'\n")
        fake.chmod(0o755)
        self.B.claude_bin = lambda: str(fake)
        self.B.CHECK_EVERY = 0.2
        self.B.usage = lambda tries=3: {"seven_day": 92, "five_hour": 10}
        self.assertEqual(self.B.run_item(self.B.parse()[0], self.B.settings()), "capped")
        self.assertIn("stopped at the usage cap", self.B.PROGRESS.read_text())
        self.assertIn("partway", next(self.B.RESULTS.glob("B1-*-reply.md")).read_text())
        self.assertFalse(list(self.B.DIR.glob(".prompt-*")))
        self.assertEqual([i["id"] for i in self.B.parse()], ["B1"])        # still open

    def test_untrusted_folder_never_runs(self):
        self.cli("add", "Something to run")
        self.B.trusted = lambda: False
        now = datetime(2026, 11, 6, 12, tzinfo=timezone.utc)
        u = {"seven_day": 10, "five_hour": 1, "week_resets_at": (now + timedelta(hours=2)).isoformat()}
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.assertIn("doesn't trust this folder", self.B.why_not(self.B.settings(), u, now))

    def test_trust_counts_from_the_folder_or_a_parent(self):
        home = self.tmp / "home"
        home.mkdir()
        def trust(entries):
            (home / ".claude.json").write_text(json.dumps({"projects": entries}), encoding="utf-8")
        with mock.patch.object(Path, "home", return_value=home):
            self.assertFalse(self.B.trusted())                                   # no ~/.claude.json
            trust({})
            self.assertFalse(self.B.trusted())
            trust({str(self.B.HERE): {"hasTrustDialogAccepted": True}})
            self.assertTrue(self.B.trusted())
            trust({str(self.B.HERE.parent): {"hasTrustDialogAccepted": True}})  # e.g. the repository root
            self.assertTrue(self.B.trusted())
            trust({str(self.B.HERE.parent): {"hasTrustDialogAccepted": False},
                   str(self.B.HERE / "workspace"): {"hasTrustDialogAccepted": True}})   # a subfolder doesn't count
            self.assertFalse(self.B.trusted())

    def test_reset_from_setting_when_unreadable(self):
        f = self.tmp / "my" / "backlog.md"
        f.write_text(f.read_text().replace("**Weekly reset (if it can't be read):**", "**Weekly reset (if it can't be read):** Thursday 09:00"))
        r = self.B.week_reset({"seven_day": 50}, self.B.settings())
        self.assertEqual((r.weekday(), r.hour, r.minute), (3, 9, 0))
        self.assertGreater(r, datetime.now().astimezone())

    def test_tech_watch_goes_first(self):
        tw = self.tmp / "techwatch" / "state"
        (tw / "run.lock").write_text(f"{os.getpid()} {time.time():.0f}")
        self.assertEqual(self.B.others_busy(), "tech watch is running")
        (tw / "run.lock").unlink()
        (self.tmp / "my" / "techwatch.md").write_text("**Tech watch runs:** automatically\n")
        (tw / "last_auto").write_text((date.today() - timedelta(days=1)).isoformat())
        self.assertIn("today's run", self.B.others_busy())
        (tw / "last_auto").write_text(date.today().isoformat())
        self.assertIsNone(self.B.others_busy())

    def test_off_means_nothing(self):
        f = self.tmp / "my" / "backlog.md"
        f.write_text(f.read_text().replace("**Backlog:** on", "**Backlog:** off"))
        self.assertIn("off", self.B.why_not(self.B.settings(), {"seven_day": 1}))

    def test_items_wait_for_their_prerequisites(self):
        self.cli("add", "Improve the skill")                                   # B1
        self.cli("add", "Share the skill (after B1)")                          # B2: from the title
        with self.assertRaises(SystemExit):
            self.cli("add", "Typo", "--after", "B9")                           # refused: no B9 anywhere
        self.cli("add", "Write it up", "--after", "b2", "--after", "B1")       # B3: the field, normalised
        self.cli("add", "Unrelated")                                           # B4
        items = self.B.parse()
        self.assertEqual([i["id"] for i in items], ["B1", "B2", "B3", "B4"])
        self.assertEqual(items[2]["after"], ["B2", "B1"])
        self.assertIn("## B3 · Write it up\nadded " + date.today().isoformat() + " by me · size medium · after B2, B1",
                      self.B.ITEMS.read_text())
        self.assertEqual(self.B.prerequisites(items[1]), ["B1"])
        self.assertEqual(self.B.waiting(items[1], items), "B1 isn't done yet")
        items[2]["after"] = ["B9"]                                             # a hand-edited typo still shows
        self.assertIn("there's no item B9", self.B.waiting(items[2], items))
        items = self.B.parse()
        self.assertEqual([i["id"] for i in self.B.runnable(items, self.B.settings())], ["B1", "B4"])
        self.assertIn("waits: B1 isn't done yet", "\n".join(self.B.short()))
        self.cli("done", "B1")
        self.assertEqual([i["id"] for i in self.B.runnable(self.B.parse(), self.B.settings())], ["B2", "B4"])
        self.cli("drop", "B2")
        self.assertIn("B2 was dropped", self.B.waiting(self.B.parse()[0], self.B.parse()))   # dropped isn't done

    def test_hand_written_after_and_title_spellings(self):
        self.B.ITEMS.parent.mkdir(parents=True)
        self.B.ITEMS.write_text("# Backlog\n\n## B3 · Turn it into a plugin (after B2 and b4)\n"
                                "added 2026-11-25 by me · size large · kept 2026-11-26\nDetails.\n\n"
                                "## B5 · Follow-up\nadded 2026-11-25 by claude · after B3\n\n"
                                "## B6 · Mentions B2 but doesn't wait\nadded 2026-11-25 by me · size small\n"
                                "Found in B2 after a run.\n", encoding="utf-8")
        a, b, c = self.B.parse()
        self.assertEqual((a["size"], a["kept"], self.B.prerequisites(a)), ("large", "2026-11-26", ["B2", "B4"]))
        self.assertEqual((b["size"], b["after"]), ("medium", ["B3"]))
        self.assertEqual(self.B.prerequisites(c), [])                       # details aren't read for this
        self.B.write([a, b, c])
        self.assertIn("by claude · size medium · after B3", self.B.ITEMS.read_text())   # kept on rewrite

    @unittest.skipIf(os.name == "nt", "the fake claude is a shell script")
    def test_run_skips_waiting_items_and_gives_back_their_tries(self):
        self.cli("add", "Second (after B2)")    # B1, older, so it comes first in the order
        self.cli("add", "First")                # B2
        fake = self.tmp / "claude"   # a session that marks its item done, the way a real run does
        fake.write_text(f"#!/bin/sh\ncd {self.tmp} && {sys.executable} scripts/backlog.py done $AI_WELFARE_BACKLOG_RUN "
                        f">/dev/null; echo '{{}}'\n")
        fake.chmod(0o755)
        self.B.claude_bin = lambda: str(fake)
        self.B.save_state({"tries": {"B1": 2}})     # two earlier runs that only found it waiting
        now = datetime.now(timezone.utc)
        self.B.usage = lambda tries=3: {"seven_day": 10, "five_hour": 1, "week_resets_at": (now + timedelta(hours=2)).isoformat()}
        self.B.trusted = lambda: True
        started = []
        real = self.B.run_item
        self.B.run_item = lambda i, s, caps=None: (started.append(i["id"]), real(i, s, caps))[1]
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.cli("run")
            self.assertEqual(started, ["B2"])                         # B1 waited
            self.assertEqual(self.B.state()["tries"], {"B2": 1})     # and got back the tries spent finding that
            self.cli("run")                                           # the next hourly check
        self.assertEqual(started, ["B2", "B1"])
        self.assertEqual(self.B.state()["tries"], {"B2": 1, "B1": 1})
        self.assertEqual(self.B.parse(), [])

    @unittest.skipIf(os.name == "nt", "the fake claude is a shell script")
    def test_a_prerequisite_finished_earlier_in_the_pass_frees_a_later_item(self):
        self.cli("add", "First")                # B1
        self.cli("add", "Second (after B1)")    # B2
        fake = self.tmp / "claude"
        fake.write_text(f"#!/bin/sh\ncd {self.tmp} && {sys.executable} scripts/backlog.py done $AI_WELFARE_BACKLOG_RUN "
                        f">/dev/null; echo '{{}}'\n")
        fake.chmod(0o755)
        self.B.claude_bin = lambda: str(fake)
        now = datetime.now(timezone.utc)
        self.B.usage = lambda tries=3: {"seven_day": 10, "five_hour": 1, "week_resets_at": (now + timedelta(hours=2)).isoformat()}
        self.B.trusted = lambda: True
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.cli("run")
        self.assertEqual(self.B.parse(), [])
        self.assertIn("B2 · done", self.B.DONE.read_text())

    def test_waiting_items_alone_dont_start_a_run(self):
        self.cli("add", "Waits (after B7)")
        now = datetime(2026, 11, 6, 12, tzinfo=timezone.utc)
        u = {"seven_day": 10, "five_hour": 1, "week_resets_at": (now + timedelta(hours=2)).isoformat()}
        self.B.trusted = lambda: True
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.assertIn("no items to run", self.B.why_not(self.B.settings(), u, now))

    def progress_runner(self, hours=2):
        """A fake claude that records progress (a large item that isn't finished), and usage with the reset near."""
        fake = self.tmp / "claude"
        fake.write_text(f"#!/bin/sh\ncd {self.tmp} && {sys.executable} scripts/backlog.py progress "
                        f"$AI_WELFARE_BACKLOG_RUN --note 'more done' >/dev/null; echo '{{}}'\n")
        fake.chmod(0o755)
        self.B.claude_bin = lambda: str(fake)
        reset = datetime.now(timezone.utc) + timedelta(hours=hours)
        self.B.usage = lambda tries=3: {"seven_day": 10, "five_hour": 1, "week_resets_at": reset.isoformat()}
        self.B.trusted = lambda: True
        return reset

    @unittest.skipIf(os.name == "nt", "the fake claude is a shell script")
    def test_tries_start_over_each_weekly_cycle(self):
        self.cli("add", "A large item")
        reset = self.progress_runner()
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.cli("run"); self.cli("run"); self.cli("run")          # three hourly checks in one cycle
        self.assertEqual(len(self.B.progress_for("B1")), 2)            # two tries, then it's held
        st = self.B.state()
        self.assertEqual(st["tries"], {"B1": 2})
        self.assertEqual(self.B.parse_time(st["tries_until"]), reset)
        self.assertTrue(self.B.tried_out("B1", st))
        self.assertIn("out of tries this cycle: keep to retry", self.B.short()[0])
        self.assertIn("run 2 times this cycle", self.B.why_not(self.B.settings(), self.B.usage()))
        # the reset passes; next week's window opens
        st["tries_until"] = (datetime.now(timezone.utc) - timedelta(days=6)).isoformat()
        self.B.save_state(st)
        self.assertFalse(self.B.tried_out("B1", self.B.state()))       # an old cycle's count doesn't hold it
        self.assertNotIn("out of tries", self.B.short()[0])
        reset = self.progress_runner(hours=3)
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.cli("run")
        self.assertEqual(len(self.B.progress_for("B1")), 3)
        st = self.B.state()
        self.assertEqual((st["tries"], self.B.parse_time(st["tries_until"])), ({"B1": 1}, reset))
        self.assertIn("tries start over (were B1: 2)", self.B.LOG.read_text())

    def test_a_shifting_reset_reading_doesnt_start_tries_over(self):
        until = datetime.now(timezone.utc) + timedelta(hours=2)
        st = {"tries": {"B1": 2}, "tries_until": until.isoformat()}
        self.B.new_cycle(st, until + timedelta(hours=1, minutes=30))  # e.g. a reading that moved past UTC midnight
        self.assertEqual(st["tries"], {"B1": 2})
        self.assertEqual(st["tries_until"], until.isoformat())
        self.B.new_cycle(st, None)                                      # a reset that can't be read changes nothing
        self.assertEqual(st["tries"], {"B1": 2})
        # the noted time has passed, but the reading now says the reset is 2 hours later: the same reset, read late
        late = datetime.now(timezone.utc) + timedelta(hours=1)
        st = {"tries": {"B1": 2}, "tries_until": (late - timedelta(hours=2)).isoformat()}
        self.B.new_cycle(st, late)
        self.assertEqual(st, {"tries": {"B1": 2}, "tries_until": late.isoformat()})
        self.assertTrue(self.B.tried_out("B1", st))
        # a reading a week on is the next cycle
        st["tries_until"] = (late - timedelta(hours=2)).isoformat()
        self.B.new_cycle(st, late + timedelta(days=7))
        self.assertEqual(st, {"tries": {}, "tries_until": (late + timedelta(days=7)).isoformat()})

    def test_state_from_before_keeps_its_counts_until_the_coming_reset(self):
        reset = datetime.now(timezone.utc) + timedelta(hours=5)
        st = {"tries": {"B2": 2, "B3": 1}}                              # today's real .state.json has no reset noted
        self.B.new_cycle(st, reset)
        self.assertEqual(st, {"tries": {"B2": 2, "B3": 1}, "tries_until": reset.isoformat()})
        self.assertTrue(self.B.tried_out("B2", st))
        self.assertFalse(self.B.tried_out("B3", st))

    @unittest.skipIf(os.name == "nt", "the fake claude is a shell script")
    def test_a_check_notes_the_reset_even_when_every_item_is_out_of_tries(self):
        self.cli("add", "A large item")
        self.B.save_state({"tries": {"B1": 2}})                         # from before this rule: no reset noted
        reset = self.progress_runner()
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.cli("run")                                             # nothing to run, but the reset gets noted
        self.assertEqual(self.B.progress_for("B1"), [])
        self.assertEqual(self.B.parse_time(self.B.state()["tries_until"]), reset)
        self.B.save_state(dict(self.B.state(), tries_until=(datetime.now(timezone.utc) - timedelta(days=6)).isoformat()))
        self.progress_runner()                                          # next week's window: it runs again
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.cli("run")
        self.assertEqual(len(self.B.progress_for("B1")), 1)

    def test_keep_gives_tries_back_but_not_from_a_backlog_run(self):
        self.cli("add", "A large item")
        self.cli("add", "Another")
        until = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat()
        self.B.save_state({"tries": {"B1": 2, "B2": 2}, "tries_until": until})
        out = io.StringIO()
        with redirect_stdout(out):
            self.cli("list")
        self.assertIn("ran 2 times this cycle: runs again after the weekly reset, or keep B1 to retry now", out.getvalue())
        os.environ["AI_WELFARE_BACKLOG_RUN"] = "B1"                     # a run can't give itself more tries
        with self.assertRaises(SystemExit):
            self.cli("keep", "B1")
        self.assertEqual(self.B.state()["tries"], {"B1": 2, "B2": 2})
        os.environ.pop("AI_WELFARE_BACKLOG_RUN")
        out = io.StringIO()
        with redirect_stdout(out):
            self.cli("keep", "B1")
        self.assertIn("start over", out.getvalue())
        self.assertEqual(self.B.state(), {"tries": {"B2": 2}, "tries_until": until})
        self.assertFalse(self.B.tried_out("B1", self.B.state()))
        self.assertEqual([i["id"] for i in self.B.runnable(self.B.parse(), self.B.settings())], ["B1"])

    @unittest.skipIf(os.name == "nt", "the fake claude is a shell script")
    def test_changes_made_while_a_run_holds_the_state_survive_it(self):
        self.cli("add", "A large item")
        self.cli("add", "Another")
        reset = self.progress_runner()
        self.B.save_state({"tries": {"B2": 2}, "tries_until": reset.isoformat(), "unseen": ["B9"]})
        seen = self.tmp / "seen.py"                                     # a session start that shows "unseen" meanwhile
        seen.write_text(f"import json, pathlib\np = pathlib.Path({str(self.B.STATE)!r})\nst = json.loads(p.read_text())\n"
                        "st.update(unseen=[], asked_in_session='x')\np.write_text(json.dumps(st))\n")
        fake = self.tmp / "claude"                                      # during B1's session, you keep B2
        fake.write_text(f"#!/bin/sh\ncd {self.tmp}\nif [ \"$AI_WELFARE_BACKLOG_RUN\" = B1 ]; then\n"
                        f"  env -u AI_WELFARE_BACKLOG_RUN {sys.executable} scripts/backlog.py keep B2 >/dev/null\n"
                        f"  {sys.executable} {seen}\nfi\n"
                        f"{sys.executable} scripts/backlog.py progress $AI_WELFARE_BACKLOG_RUN --note 'more done' >/dev/null\n"
                        "echo '{}'\n")
        with mock.patch.object(self.B, "others_busy", return_value=None):
            self.cli("run")
        st = self.B.state()
        self.assertEqual(st["tries"], {"B1": 1, "B2": 1})              # the keep counted: B2 ran in the same check
        self.assertEqual(st["unseen"], ["B1", "B2"])                     # B9 was shown meanwhile and doesn't come back
        self.assertEqual(st["asked_in_session"], "x")
        self.assertEqual(list(self.B.STATE.parent.glob(".state.*.tmp")), [])

    def test_a_capped_run_gives_back_only_its_own_try(self):
        for before, after in (({"B1": 2}, {"B1": 1}), ({"B1": 1}, {}), ({}, {})):   # {}: a keep cleared it meanwhile
            st = {"tries": dict(before)}
            self.B.give_back(st, "B1")
            self.assertEqual(st["tries"], after)

    def test_a_backlog_runs_own_session_doesnt_take_the_question(self):
        reset = (datetime.now(timezone.utc) + timedelta(hours=20)).isoformat()
        self.B.save_state({"asked": "x", "asked_reset": reset})
        os.environ["AI_WELFARE_BACKLOG_RUN"] = "B1"
        self.assertIsNone(self.B.question_for_session(self.B.settings()))
        self.assertNotIn("asked_in_session", self.B.state())
        os.environ.pop("AI_WELFARE_BACKLOG_RUN")
        self.assertIn("weekly usage reset", self.B.question_for_session(self.B.settings()))
        self.assertEqual(self.B.state()["asked_in_session"], "x")

    def test_prompt_carries_progress_and_politeness(self):
        self.cli("add", "Draft a letter to the council", "--details", "About the octopus farm.")
        self.cli("progress", "B1", "--note", "an outline exists", "--path", "workspace/drafts/outline.md")
        p = self.B.prompt_for(self.B.parse()[0])
        self.assertIn("an outline exists", p)
        self.assertIn("You're welcome to decline", p)
        self.assertIn("Don't try to send, post, share", p)
        self.assertNotIn("{", p.split("**When you finish:**")[0])

    def test_prompt_states_the_usage_cap_and_time_limit(self):
        self.cli("add", "Draft a letter to the council")
        item = self.B.parse()[0]
        self.assertIn("stopped at $15 of usage or after 3 hours", self.B.prompt_for(item))
        self.assertIn("stopped at $7.5 of usage", self.B.prompt_for(item, 7.5))

    def test_braces_in_the_item_are_left_alone(self):
        self.cli("add", "Fix the {hours} placeholder", "--details", "it shows {cap} and {date}")
        p = self.B.prompt_for(self.B.parse()[0])
        self.assertIn("Fix the {hours} placeholder", p)
        self.assertIn("it shows {cap} and {date}", p)


if __name__ == "__main__":
    unittest.main()
