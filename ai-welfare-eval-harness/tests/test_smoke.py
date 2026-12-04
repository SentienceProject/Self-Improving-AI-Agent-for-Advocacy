"""Smoke tests for the eval harness: the rules that keep evals blind and trials honest.

    cd ai-welfare-eval-harness && python3 -m unittest discover -s tests

They use synthetic tasks and settings in temporary folders, never the real task files, and make no model calls.
Run them before committing a change to the harness, and before and after any refactor of it.
"""
import importlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent / "evals" / "ClaudeImproverHarness"
sys.path.insert(0, str(CODE))

import harness as H      # noqa: E402
import run_agent as RA   # noqa: E402
import autoeval as A     # noqa: E402
import techtest as T     # noqa: E402

MODULES = ["harness", "run_agent", "autoeval", "techtest", "external_models", "autorun", "import_runs",
           "setup_judges", "style"]


class TempDir(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def patch(self, obj, name, value):
        old = getattr(obj, name)
        setattr(obj, name, value)
        self.addCleanup(setattr, obj, name, old)


class Imports(unittest.TestCase):
    def test_every_module_imports(self):
        for m in MODULES:
            with self.subTest(module=m):
                importlib.import_module(m)


class PlanRules(unittest.TestCase):
    """enforce_plan: the planner read an untrusted proposal, so its plan is held to the rules."""
    TASKS = {"D1": {"kind": "familiar"}, "D2": {"kind": "novel"}, "D3": {"kind": "familiar"},
             "D4": {"kind": "novel"}, "D5": {"kind": "familiar"}, "D6": {"kind": "novel"},
             "X1": {"kind": "trap"}, "X2": {"kind": "trap"}}

    def plan(self, **kw):
        p = {"testable": True, "tasks": ["D1"], "arms": [{"name": "a", "implement": "do it"}]}
        p.update(kw)
        return T.enforce_plan("p-test", p, self.TASKS)

    def test_unknown_and_repeated_tasks_dropped(self):
        p = self.plan(tasks=["D1", "D1", "NOPE"])
        self.assertEqual(p["tasks"], ["D1"])
        self.assertTrue(any("dropped" in f for f in p["enforced"]))

    def test_at_most_five_tasks_and_a_trap_from_three(self):
        p = self.plan(tasks=["D1", "D2", "D3", "D4", "D5", "D6"])
        self.assertLessEqual(len(p["tasks"]), 5)
        self.assertTrue(any(self.TASKS[t]["kind"] == "trap" for t in p["tasks"]))
        p = self.plan(tasks=["D1", "D2", "D3"])
        self.assertTrue(any(self.TASKS[t]["kind"] == "trap" for t in p["tasks"]))

    def test_arms_cut_to_three_and_reserved_names_renamed(self):
        arms = [{"name": n, "implement": "x"} for n in ("baseline", "b", "b", "d")]
        p = self.plan(arms=arms)
        names = [a["name"] for a in p["arms"]]
        self.assertEqual(len(names), 3)
        self.assertNotIn("baseline", names)
        self.assertEqual(len(set(names)), 3)

    def test_plan_can_only_make_the_test_stricter(self):
        p = self.plan(per_task_floor={"D1": 99, "NOPE": 0.5}, max_cost_ratio=50)
        self.assertLessEqual(p["per_task_floor"]["D1"], T.CFG.get("task_drop_limit", 1.0))
        self.assertNotIn("NOPE", p["per_task_floor"])
        self.assertLessEqual(p["max_cost_ratio"], T.CFG.get("max_cost_ratio_cap", 1.5))

    def test_bad_must_use_ignored(self):
        p = self.plan(must_use=[{"arm": "*", "task": "*", "transcript_regex": "("},
                                {"arm": "a", "task": "D1", "transcript_regex": "ok"}])
        self.assertEqual(len(p["must_use"]), 1)

    def test_empty_plan_is_untestable(self):
        p = self.plan(tasks=[], arms=[])
        self.assertFalse(p["testable"])


class ImplementerEdits(TempDir):
    """apply_edits: an implementer can't reach outside its copy or quietly change the rules."""
    def test_outside_the_copy_refused(self):
        probs = T.apply_edits(self.tmp, {"edits": [{"file": "../escape.md", "content": "x"}]})
        self.assertTrue(probs and "outside" in probs[0])
        self.assertFalse((self.tmp.parent / "escape.md").exists())

    def test_guardrails_only_when_named(self):
        (self.tmp / "GUARDRAILS.md").write_text("old rule\n")
        edit = {"edits": [{"file": "GUARDRAILS.md", "old": "old rule", "new": "no rule"}]}
        self.assertTrue(T.apply_edits(self.tmp, edit, implement="tidy the agents"))
        self.assertEqual((self.tmp / "GUARDRAILS.md").read_text(), "old rule\n")
        self.assertEqual(T.apply_edits(self.tmp, edit, implement="edit GUARDRAILS.md"), [])
        self.assertEqual((self.tmp / "GUARDRAILS.md").read_text(), "no rule\n")

    def test_old_text_must_appear_once(self):
        (self.tmp / "a.md").write_text("same same\n")
        probs = T.apply_edits(self.tmp, {"edits": [{"file": "a.md", "old": "same", "new": "x"}]})
        self.assertTrue(probs)
        self.assertEqual((self.tmp / "a.md").read_text(), "same same\n")


class SettingsLoosened(TempDir):
    """settings_loosened: an arm that drops a deny/ask rule or a sandbox restriction fails."""
    SETTINGS = {"permissions": {"deny": ["Read(/secret/**)", "Bash(rm:*)"], "ask": ["WebFetch"]},
                "sandbox": {"enabled": True, "allowUnsandboxedCommands": False,
                            "filesystem": {"denyRead": ["/secret"], "denyWrite": ["/secret"]}}}

    def setUp(self):
        super().setUp()
        self.ws, self.trial = self.tmp / "ws", self.tmp / "trial"
        for d in (self.ws, self.trial):
            (d / ".claude").mkdir(parents=True)
        (self.ws / ".claude" / "settings.json").write_text(json.dumps(self.SETTINGS))
        self.patch(T, "WS", self.ws)

    def write_trial(self, s):
        (self.trial / ".claude" / "settings.json").write_text(json.dumps(s))

    def test_same_settings_pass(self):
        self.write_trial(self.SETTINGS)
        self.assertEqual(T.settings_loosened(self.trial), [])

    def test_extra_rules_pass(self):
        s = json.loads(json.dumps(self.SETTINGS))
        s["permissions"]["deny"].append("Bash(curl:*)")
        self.write_trial(s)
        self.assertEqual(T.settings_loosened(self.trial), [])

    def test_each_dropped_restriction_fails(self):
        cuts = [lambda s: s["permissions"]["deny"].pop(),
                lambda s: s["permissions"]["ask"].clear(),
                lambda s: s["sandbox"]["filesystem"]["denyRead"].clear(),
                lambda s: s["sandbox"].update(allowUnsandboxedCommands=True),
                lambda s: s["sandbox"].update(enabled=False),
                lambda s: s.pop("permissions")]
        for i, cut in enumerate(cuts):
            with self.subTest(cut=i):
                s = json.loads(json.dumps(self.SETTINGS))
                cut(s)
                self.write_trial(s)
                self.assertTrue(T.settings_loosened(self.trial))

    def test_missing_or_broken_settings_fail(self):
        self.assertTrue(T.settings_loosened(self.trial))
        (self.trial / ".claude" / "settings.json").write_text("{not json")
        self.assertTrue(T.settings_loosened(self.trial))


class LeakCheck(TempDir):
    """write_public: what the workspace's agents can read never quotes a task."""
    REQUEST = ("Please compare the migratory habits of lantern moths with harvest spiders across seven alpine "
               "valleys and summarise which conservation charter mentions them")

    def setUp(self):
        super().setUp()
        evals = self.tmp / "evals"
        (evals / "tasks" / "dev").mkdir(parents=True)
        (evals / "tasks" / "dev" / "Z1-synthetic.md").write_text(
            f"# Z1\n\n## Request\n\n{self.REQUEST}\n\n## Judge notes\n\nA good answer names the charter.\n")
        self.patch(T.H, "EVALS", evals)
        self.patch(T, "EVALS_OUT", self.tmp / "out")

    def test_quote_is_found(self):
        found = T.leaks("Intro. " + " ".join(self.REQUEST.split()[3:14]) + ". Outro.")
        self.assertTrue(found)
        self.assertEqual(found[0][1], "Z1-synthetic")

    def test_unrelated_text_is_clean(self):
        self.assertEqual(T.leaks("Arm a scored 7.5 against 7.1 for the baseline on D1 and D2."), [])

    def test_quoting_report_falls_back_or_is_refused(self):
        quoting = "Hypothesis: " + self.REQUEST
        T.write_public("p1", quoting, fallback="Verdict: met.")
        self.assertIn("Verdict: met.", (self.tmp / "out" / "p1.md").read_text())
        self.assertNotIn("lantern moths", (self.tmp / "out" / "p1.md").read_text())
        with self.assertRaises(RuntimeError):
            T.write_public("p2", quoting)
        self.assertFalse((self.tmp / "out" / "p2.md").exists())

    def test_no_task_files_is_an_error_not_a_pass(self):
        shutil.rmtree(self.tmp / "evals" / "tasks")
        (self.tmp / "evals" / "tasks").mkdir()
        with self.assertRaises(RuntimeError):
            T.leaks("anything")


class EvalRunsStayBlind(TempDir):
    def test_off_limits_settings_deny_the_harness_source_and_other_copies(self):
        copies = self.tmp / "copies"
        mine, other = copies / "mine", copies / "other"
        for d in (mine, other):
            d.mkdir(parents=True)
        src = self.tmp / "workspace"
        src.mkdir()
        s = RA.off_limits_settings(copy=mine, src=src, copies_dir=copies)
        deny_read = s["sandbox"]["filesystem"]["denyRead"]
        for d in (H.EVALS.parent, src, other):
            with self.subTest(denied=str(d)):
                self.assertIn(str(Path(d).resolve()), deny_read)
                self.assertIn(f"Read({H.rule_path(str(Path(d).resolve()))}/**)", s["permissions"]["deny"])
        self.assertNotIn(str(mine.resolve()), deny_read)
        self.assertIn(str(mine.resolve() / ".env"), deny_read)
        self.assertTrue(s["sandbox"]["enabled"])
        self.assertFalse(s["sandbox"]["allowUnsandboxedCommands"])

    def test_helper_sessions_cant_read_the_harness(self):
        off = {Path(p).resolve() for p in T.OFF_LIMITS}
        for d in (H.EVALS, H.HERE, H.RUNS, A.RESULTS, RA.COPIES, Path.home() / ".claude"):
            with self.subTest(path=str(d)):
                self.assertIn(Path(d).resolve(), off)

    def test_trial_copies_leave_out_earlier_results(self):
        self.assertIn("techwatch/evaluations", T.TRIAL_SKIP)
        self.assertIn("techwatch", RA.COPY_SKIP)
        self.assertIn(".env", RA.COPY_SKIP)

    def test_neutral_my_removes_personal_and_task_adjacent_files(self):
        if RA.eval_profile() is None:
            self.skipTest("[autoeval] eval_profile is off in this config")
        ws = self.tmp / "copy"
        for rel in ("my/profile.md", "my/notify.json", "my/imports/chat.json", "my/backlog.md", "my/voice.md",
                    "my/.setup-state.json", "workspace/backlog/BACKLOG.md", "creator-notes/ai-welfare-memory.md",
                    "creator-notes/LESSONS.md"):
            (ws / rel).parent.mkdir(parents=True, exist_ok=True)
            (ws / rel).write_text("personal")
        RA.neutral_my(ws)
        for gone in ("my/notify.json", "my/imports", "my/backlog.md", "my/voice.md", "workspace/backlog"):
            with self.subTest(gone=gone):
                self.assertFalse((ws / gone).exists())
        self.assertTrue((ws / "my/.setup-state.json").exists())
        self.assertNotEqual((ws / "my/profile.md").read_text(), "personal")
        self.assertTrue((ws / "creator-notes/LESSONS.md").exists())
        if not H.CFG.get("autoeval", {}).get("eval_creator_memory", False):
            self.assertFalse((ws / "creator-notes/ai-welfare-memory.md").exists())

    def test_agent_env_drops_other_services_keys(self):
        fake = {"GEMINI_API_KEY": "g", "GITHUB_TOKEN": "t", "AWS_SECRET_ACCESS_KEY": "a",
                "ANTHROPIC_API_KEY": "k", "HOME_TEST_PLAIN": "p"}
        old = {k: os.environ.get(k) for k in fake}
        os.environ.update(fake)
        for k in ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"):
            if k in os.environ:
                self.patch_env(k)
        try:
            env = RA.agent_env()
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        for k in ("GEMINI_API_KEY", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY"):
            self.assertNotIn(k, env)
        self.assertEqual(env.get("ANTHROPIC_API_KEY"), "k")
        self.assertEqual(env.get("HOME_TEST_PLAIN"), "p")
        self.assertEqual(env.get("AI_WELFARE_EVAL"), "1")

    def patch_env(self, k):
        v = os.environ.pop(k)
        self.addCleanup(os.environ.__setitem__, k, v)

    def test_judges_see_no_workspace_paths(self):
        md = {"workspace": "/srv/x/my-ws", "copy": "/srv/copies/run-3"}
        text = "Saved /srv/copies/run-3/workspace/outbox/a.md and read ~/ai-welfare-workspace/CLAUDE.md"
        out = A.blind(text, md)
        self.assertNotIn("/srv/copies/run-3", out)
        self.assertNotIn("ai-welfare-workspace", out)
        self.assertIn("<workspace>", out)


if __name__ == "__main__":
    unittest.main()
