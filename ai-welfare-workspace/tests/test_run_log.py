"""Tests for .claude/hooks/run_log.py: run IDs, run logs, and naming a run's log files like its draft."""

import importlib.util
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

if os.name == "nt":   # they use Linux and macOS file features (fcntl); so does hardened mode
    raise unittest.SkipTest("hardened mode's scripts need Linux, macOS or WSL2, not native Windows")

HERE = Path(__file__).resolve().parent
HOOKS = HERE.parent / ".claude" / "hooks"


def load(name):
    spec = importlib.util.spec_from_file_location(name, next(p for p in (HOOKS / f"{name}.py", HERE / f"{name}.py")
                                                               if p.exists()))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


run_log = load("run_log")
save_returns = load("save_returns")


def operator(text):
    return {"type": "user", "message": {"role": "user", "content": text}, "timestamp": "2026-11-24T10:00:00Z"}


def writes(path, text="x"):
    return {"type": "assistant", "message": {"id": f"m{abs(hash(path))}", "role": "assistant", "model": "opus",
                                             "content": [{"type": "tool_use", "id": "t", "name": "Write",
                                                          "input": {"file_path": path, "content": text}}]}}


class RunLogNamingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.logs = self.tmp / "workspace" / "logs"
        self.outbox = self.tmp / "workspace" / "outbox"
        self.outbox.mkdir(parents=True)
        self.transcript = self.tmp / "sess.jsonl"
        self.records = []
        self.rid = run_log.run_id_for("sess", create=True, logs=self.logs)
        self.haiku = mock.patch.object(run_log, "haiku_slug", return_value="compare-model-prices").start()
        self.addCleanup(mock.patch.stopall)

    def add(self, *recs):
        self.records += recs
        self.transcript.write_text("".join(json.dumps(r) + "\n" for r in self.records))

    def stop(self):
        run_log.main("stop", {"session_id": "sess", "transcript_path": str(self.transcript)}, logs=self.logs)

    def draft(self, slug, ext="md"):
        p = self.outbox / f"{self.rid}-{slug}.{ext}"
        p.write_text("draft")
        self.add(writes(str(p)))

    def names(self):
        return sorted(p.name for p in self.logs.iterdir() if not p.name.startswith("."))

    def subagent(self, agent_type, agent_id, ret):
        sub = self.tmp / "sess" / "subagents"
        sub.mkdir(parents=True, exist_ok=True)
        (sub / f"agent-{agent_id}.jsonl").write_text(json.dumps(
            {"type": "user", "message": {"role": "user", "content": "Please research X. Thank you!"}}) + "\n")
        save_returns.main({"session_id": "sess", "transcript_path": str(self.transcript), "agent_type": agent_type,
                           "agent_id": agent_id, "last_assistant_message": ret}, self.logs)

    def test_run_with_a_draft_takes_its_slug(self):
        self.add(operator("Please write an op-ed on heat stress in factory farms."))
        self.draft("animal-heat-injects")
        self.stop()
        self.assertEqual(self.names(), [f"{self.rid}-animal-heat-injects.log.md"])
        self.haiku.assert_not_called()

    def test_run_without_a_draft_is_named_by_haiku_once(self):
        self.add(operator("What do Bedrock models cost now?"))
        self.stop()
        self.stop()
        self.assertEqual(self.names(), [f"{self.rid}-compare-model-prices.log.md"])
        self.assertEqual(self.haiku.call_count, 1)

    def test_words_when_haiku_fails(self):
        self.haiku.return_value = None
        self.add(operator("Hi! Can you please compare Bedrock model prices for me?"))
        self.stop()
        self.assertEqual(self.names(), [f"{self.rid}-compare-bedrock-model-prices.log.md"])

    def test_later_draft_replaces_haikus_name_and_renames_everything(self):
        self.add(operator("Let's talk about heat stress first."))
        self.stop()
        self.subagent("researcher", "a1", "Finding 1")
        log = self.logs / f"{self.rid}-compare-model-prices.log.md"
        log.write_text(log.read_text() + "\nmy note")
        self.draft("animal-heat-injects")
        self.subagent("critic", "a2", "too long")
        self.stop()
        base = f"{self.rid}-animal-heat-injects"
        self.assertEqual(self.names(), [f"{base}.critique.md", f"{base}.findings.md", f"{base}.log.md",
                                        f"{base}.prompts.md"])
        self.assertIn("my note", (self.logs / f"{base}.log.md").read_text())
        self.assertIn("Finding 1", (self.logs / f"{base}.findings.md").read_text())
        self.assertEqual((self.logs / f"{base}.prompts.md").read_text().count("Prompt to"), 2)

    def test_first_draft_wins(self):
        self.add(operator("Two drafts please."))
        self.draft("short-version", "html")
        self.stop()
        self.draft("long-version")
        self.stop()
        self.assertEqual(self.names(), [f"{self.rid}-short-version.log.md"])

    def test_returns_before_any_name_use_the_bare_run_id(self):
        self.subagent("researcher", "a1", "Finding 1")
        self.assertEqual(self.names(), [f"{self.rid}.findings.md", f"{self.rid}.prompts.md"])

    def test_slug_ending_in_a_kind_stays_a_run_log(self):
        self.add(operator("Peer review this."))
        self.draft("peer-review")
        self.stop()
        self.subagent("verifier", "a1", "checked")
        self.assertEqual(self.names(), [f"{self.rid}-peer-review.log.md", f"{self.rid}-peer-review.prompts.md",
                                        f"{self.rid}-peer-review.review.md"])

    def test_files_from_before_the_change_move_to_the_new_names(self):
        rid = self.rid
        (self.logs / f"{rid}.md").write_text(f"# Run {rid}\n\n{run_log.NOTES}\nold note\n")
        (self.logs / f"{rid}-findings.md").write_text("old finding\n")
        (self.logs / f"{rid}.findings.md").write_text("new finding\n")
        (self.logs / f"{rid}-wild-1.md").write_text("not a hook's file\n")
        (self.logs / f"{rid}-exec-1.json").write_text("{}")
        self.add(operator("Carry on."))
        self.draft("carry-on")
        self.stop()
        base = f"{rid}-carry-on"
        self.assertEqual(self.names(), sorted([f"{rid}-exec-1.json", f"{rid}-wild-1.md", f"{base}.findings.md",
                                               f"{base}.log.md"]))
        findings = (self.logs / f"{base}.findings.md").read_text()
        self.assertIn("old finding", findings)
        self.assertIn("new finding", findings)
        self.assertIn("old note", (self.logs / f"{base}.log.md").read_text())

    def test_other_runs_are_left_alone(self):
        other = self.logs / f"{self.rid}0.md"          # run ...-100 when this is ...-10, say
        other.write_text("x")
        older = self.logs / "2026-10-01-01-review.md"
        older.write_text("x")
        self.add(operator("Hello"))
        self.draft("hello")
        self.stop()
        self.assertTrue(other.exists() and older.exists())


class HaikuSlugTest(unittest.TestCase):
    def reply(self, text, code=0):
        return subprocess.CompletedProcess([], code, stdout=json.dumps({"result": text}), stderr="")

    def call(self, reply):
        with mock.patch.object(run_log, "claude_bin", return_value="/bin/claude"), \
             mock.patch.object(run_log.subprocess, "run", return_value=reply) as run:
            return run_log.haiku_slug("Compare Bedrock prices"), run

    def test_reply_becomes_a_slug(self):
        slug, run = self.call(self.reply("`Compare-Bedrock-Model-Prices`"))
        self.assertEqual(slug, "compare-bedrock-model-prices")
        cmd, kw = run.call_args.args[0], run.call_args.kwargs
        self.assertIn("haiku", cmd)
        self.assertIn("--setting-sources", cmd)
        self.assertEqual(kw["env"][run_log.NAMER_ENV], "1")
        self.assertIn("please", kw["input"].lower())
        self.assertIn("decline", kw["input"])

    def test_decline_failure_and_one_word_give_none(self):
        self.assertIsNone(self.call(self.reply("decline"))[0])
        self.assertIsNone(self.call(self.reply("x", code=1))[0])
        self.assertIsNone(self.call(self.reply("prices"))[0])

    def test_not_called_inside_the_namer(self):
        with mock.patch.dict(os.environ, {run_log.NAMER_ENV: "1"}), \
             mock.patch.object(run_log.subprocess, "run") as run:
            self.assertIsNone(run_log.haiku_slug("x"))
            run.assert_not_called()


# The model table as Anthropic's pricing page had it on 2026-12-03 (shortened), then the next table.
PRICING_MD = """## Model pricing

| Model | Base input tokens | 5m cache writes | 1h cache writes | Cache hits and refreshes | Output tokens |
| :---- | :---- | :---- | :---- | :---- | :---- |
| Claude Opus 5.5 | $4 / MTok | $5 / MTok | $8 / MTok | $0.20 / MTok<sup>2</sup> | $20 / MTok |
| Claude Opus 5 | $5 / MTok | $6.25 / MTok | $10 / MTok | $0.50 / MTok | $25 / MTok |
| Claude Opus 4 ([retired](https://x)) | $15 / MTok | $18.75 / MTok | $30 / MTok | $1.50 / MTok | $75 / MTok |
| Claude Sonnet 5.5 | $2 / MTok | $2.50 / MTok | $4 / MTok | $0.10 / MTok<sup>2</sup> | $10 / MTok |
| Claude Haiku 5.5 (for prompts up to 100,000 tokens) | $0.10 / MTok | $0.125 / MTok | $0.20 / MTok | $0.01 / MTok | $0.50 / MTok |
| Claude Haiku 5.5 (for prompts over 100,000 tokens) | $0.50 / MTok | $0.625 / MTok | $1 / MTok | $0.05 / MTok | $2.50 / MTok |

## Batch processing

| Model | Batch input | Batch output |
| :---- | :---- | :---- |
| Claude Opus 5.5 | $2 / MTok | $10 / MTok |
"""


class Prices(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.logs = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_parses_the_model_table_only(self):
        p = run_log.parse_prices(PRICING_MD)
        self.assertEqual(p["opus-5-5"], (4, 20, 5, 8, 0.2))
        self.assertEqual(p["opus-4"], (15, 75, 18.75, 30, 1.5))
        self.assertEqual(p["haiku-5-5"], (0.1, 0.5, 0.125, 0.2, 0.01))
        self.assertEqual(p["haiku-5-5-long"], (0.5, 2.5, 0.625, 1, 0.05))
        self.assertEqual(len(p), 6)   # the batch table's rows aren't read

    def test_a_changed_page_gives_nothing_rather_than_wrong_prices(self):
        self.assertEqual(run_log.parse_prices(PRICING_MD.replace("1h cache writes", "1 hour writes")), {})
        self.assertEqual(run_log.parse_prices("<html>moved</html>"), {})

    def test_longest_match_and_family_guess(self):
        t = run_log.FALLBACK_PRICES
        self.assertEqual(run_log.price_for("claude-opus-5-5", 0, t), (t["opus-5-5"], "opus-5-5"))
        self.assertEqual(run_log.price_for("claude-opus-5-20260101", 0, t)[1], "opus-5")
        self.assertEqual(run_log.price_for("claude-haiku-4-5-20251001", 0, t)[1], "haiku-4-5")
        self.assertEqual(run_log.price_for("claude-sonnet-9", 0, t), (t["sonnet-5-5"], None))
        self.assertEqual(run_log.price_for("claude-fable-5-20260601", 0, t)[1], "fable-5")   # not fable-5-2
        self.assertEqual(run_log.price_for("claude-mythos-5-1-20260301", 0, t)[1], "mythos-5-1")
        self.assertEqual(run_log.price_for("claude-opus-5-5[1m]", 0, t)[1], "opus-5-5")

    def test_two_rows_for_one_model_give_nothing(self):
        odd = PRICING_MD.replace("| Claude Opus 5 |",
                                 "| Claude Sonnet 5.5 (prompts over 200K tokens) | $4 / MTok | $5 / MTok | $8 / MTok "
                                 "| $0.40 / MTok | $20 / MTok |\n| Claude Opus 5 |")
        self.assertEqual(run_log.parse_prices(odd), {})

    def test_a_failed_refresh_waits_a_day(self):
        fetch = mock.Mock(side_effect=OSError("offline"))
        run_log.refresh_prices(self.logs, fetch=fetch)
        run_log.refresh_prices(self.logs, fetch=fetch)
        self.assertEqual(fetch.call_count, 1)
        old = time.time() - run_log.RETRY_AFTER - 60
        os.utime(self.logs / ".prices-tried", (old, old))
        run_log.refresh_prices(self.logs, fetch=lambda: PRICING_MD)
        self.assertTrue((self.logs / ".prices.json").exists())
        self.assertFalse((self.logs / ".prices-tried").exists())

    def test_haiku_long_prompts_and_one_hour_cache(self):
        u = {"input_tokens": 1000, "output_tokens": 100, "cache_read_input_tokens": 100_000,
             "cache_creation_input_tokens": 0}
        cost, _ = run_log.call_cost(u, "claude-haiku-5-5")
        self.assertAlmostEqual(cost, (1000 * 0.5 + 100 * 2.5 + 100_000 * 0.05) / 1e6)
        u = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0,
             "cache_creation_input_tokens": 1_000_000,
             "cache_creation": {"ephemeral_1h_input_tokens": 1_000_000, "ephemeral_5m_input_tokens": 0}}
        self.assertAlmostEqual(run_log.call_cost(u, "claude-opus-5-5")[0], 8.0)
        del u["cache_creation"]
        self.assertAlmostEqual(run_log.call_cost(u, "claude-opus-5-5")[0], 5.0)

    def test_fast_mode_and_searches(self):
        u = {"input_tokens": 1_000_000, "output_tokens": 0, "speed": "fast",
             "server_tool_use": {"web_search_requests": 3}}
        self.assertAlmostEqual(run_log.call_cost(u, "claude-opus-5-5")[0], 8.03)

    def test_compactions_are_estimated_and_named_in_the_log(self):
        tr = self.logs / "s.jsonl"
        usage = {"input_tokens": 0, "output_tokens": 1000, "cache_read_input_tokens": 0,
                 "cache_creation_input_tokens": 0}
        recs = [{"type": "assistant", "message": {"id": "m1", "model": "claude-opus-5-5", "usage": usage,
                                                  "content": []}},
                {"type": "system", "subtype": "compact_boundary", "compactMetadata": {"preTokens": 100_000}},
                {"type": "user", "isCompactSummary": True, "message": {"content": "x" * 7000}},
                {"type": "system", "subtype": "compact_boundary", "compactMetadata": {"preTokens": 50_000}}]
        tr.write_text("".join(json.dumps(r) + "\n" for r in recs))
        page = run_log.build(str(tr), "r1", "s", logs=self.logs)
        call = 1000 * 20 / 1e6
        first = (100_000 * 0.2 + 2000 * 20) / 1e6     # 7000 characters ≈ 2000 tokens
        second = 50_000 * 0.2 / 1e6                   # its summary wasn't saved: the reread only
        self.assertIn(f"≈ ${call + first + second:.2f} (no subagents; ", page)
        self.assertIn(f"includes ≈${first + second:.2f} estimated for 2 compactions", page)

    def test_subagents_are_counted_and_typed(self):
        tr = self.logs / "s.jsonl"
        main = {"type": "assistant", "message": {"id": "m1", "model": "claude-opus-5-5", "content": [],
                                                  "usage": {"output_tokens": 1_000_000}}}
        tr.write_text(json.dumps(main) + "\n")
        sub = self.logs / "s" / "subagents"
        sub.mkdir(parents=True)
        def agent(aid, kind, mid, model, out):
            (sub / f"agent-{aid}.jsonl").write_text(json.dumps(
                {"type": "assistant", "isSidechain": True,
                 "message": {"id": mid, "model": model, "content": [], "usage": {"output_tokens": out}}}) + "\n")
            if kind:
                (sub / f"agent-{aid}.meta.json").write_text(json.dumps({"agentType": kind}))
        agent("a1", "helper", "h1", "claude-haiku-5-5", 1_000_000)      # $0.50
        agent("a2", "helper", "h2", "claude-haiku-5-5", 2_000_000)      # $1.00
        agent("a3", "verifier", "v1", "claude-opus-5-5", 100_000)       # $2.00
        agent("a4", None, "m1", "claude-opus-5-5", 1_000_000)           # same call as the main one: not twice
        page = run_log.build(str(tr), "r1", "s", logs=self.logs)
        self.assertIn("≈ $23.50 (main session $20.00 + 4 subagents $3.50 (helper ×2, verifier, subagent); ", page)
        agent("a5", "helper", "h3", "claude-haiku-9", 0)
        self.assertIn("no price listed for claude-haiku-9", run_log.build(str(tr), "r1", "s", logs=self.logs))

    def test_no_compaction_no_note(self):
        tr = self.logs / "s.jsonl"
        tr.write_text(json.dumps({"type": "assistant", "message": {"id": "m1", "model": "claude-opus-5-5",
                                                                   "usage": {"output_tokens": 10}, "content": []}}))
        self.assertNotIn("compaction", run_log.build(str(tr), "r1", "s", logs=self.logs))

    def test_refresh_caches_the_page_and_page_prices_win(self):
        run_log.refresh_prices(self.logs, fetch=lambda: PRICING_MD.replace("$4 / MTok", "$3 / MTok", 1))
        table, note = run_log.load_prices(self.logs)
        self.assertEqual(table["opus-5-5"][0], 3)
        self.assertEqual(table["fable-5-2"], run_log.FALLBACK_PRICES["fable-5-2"])   # gap filled
        self.assertIn("pricing page", note)
        self.assertNotIn("stale", note)

    def test_fresh_cache_is_not_refetched(self):
        run_log.refresh_prices(self.logs, fetch=lambda: PRICING_MD)
        fetch = mock.Mock(return_value=PRICING_MD)
        run_log.refresh_prices(self.logs, fetch=fetch)
        fetch.assert_not_called()

    def test_failed_fetch_falls_back_and_says_so(self):
        def boom():
            raise OSError("offline")
        run_log.refresh_prices(self.logs, fetch=boom)
        self.assertFalse((self.logs / ".prices.json").exists())
        table, note = run_log.load_prices(self.logs)
        self.assertEqual(table, run_log.FALLBACK_PRICES)
        self.assertIn("may be stale", note)


if __name__ == "__main__":
    unittest.main()
