"""Software checks only. Reuse existing synthetic patterns, never vendor files."""
from dataclasses import replace
from types import SimpleNamespace
import unittest

from bot.account import fixtures, run, Limits
from bot.compatibility import floor, review, INITIAL
from bot.quality import Blocked
from bot.research import report
from bot.research_config import ResearchConfig
from bot.sample_audit import reconcile, START
from bot.validation import Plan, evaluate, bootstrap


def samples():
    fixture = fixtures()[0]
    result = []
    for i in (0, 1, 2, 3, 4, 7, 8, 9, 10, 11):
        shift = i*86400
        # Stress the same artificial fixture with a deterministic adverse gap.
        bars = [replace(b, ts=b.ts+shift) for b in fixture.bars]
        if i in (2, 7):
            bars[34] = replace(bars[34], open=994, low=994, high=999)
        result.append(replace(fixture, bars=tuple(bars), end=fixture.end+shift))
    return tuple(result)


W = samples()
NOW = W[-1].end
CFG = ResearchConfig()
PLAN = Plan(2, 2, 2)


class Validation(unittest.TestCase):
    def test_splits(self):
        tag, results = evaluate(W, CFG, NOW, PLAN)
        self.assertEqual(len(results), 20)
        normal = [(r.first, r.end) for r in results if r.scenario == "normal"]
        self.assertEqual(normal, [(0, 2), (3, 5), (2, 4), (5, 7)])
        _, final = evaluate(W, CFG, NOW, PLAN, frozen=tag)
        self.assertEqual(len(final), 5)
        self.assertTrue(all(r.first == 8 and r.end == 10 for r in final))
        with self.assertRaises(Blocked):
            evaluate(W, replace(CFG, fast=8), NOW, PLAN, frozen=tag)

    def test_no_holdout_influence(self):
        tag, results = evaluate(W, CFG, NOW, PLAN)
        changed = (*W[:-1], replace(W[-1], bars=W[-1].bars[:-1]))
        new_tag, new_results = evaluate(changed, CFG, NOW, PLAN)
        self.assertNotEqual(tag, new_tag)
        self.assertEqual(results, new_results)
        for digest in (tag, new_tag):
            with self.assertRaises(Blocked):
                evaluate(changed, CFG, NOW, PLAN, frozen=digest)

    def test_limits(self):
        for plan in (Plan(2, 2, 2, 0), Plan(3, 2, 2), Plan(1, 1, 1)):
            with self.assertRaises(Blocked):
                evaluate(W, CFG, NOW, plan)
        with self.assertRaises(Blocked):
            bootstrap(fixtures(), CFG, NOW)

    def test_failures_visible(self):
        b = list(W[3].bars)
        b[26] = replace(b[26], volume=1)
        windows = W[:3]+(replace(W[3], bars=tuple(b)),)+W[4:]
        _, trials = evaluate(windows, CFG, NOW, PLAN)
        self.assertTrue(any(t.ledger is None and t.blocked for t in trials))
        self.assertEqual(len(trials), 20)

    def test_bootstrap(self):
        outcome = bootstrap(W, CFG, NOW, block=2, seed=5, paths=100)
        self.assertEqual(outcome, bootstrap(W, CFG, NOW, block=2, seed=5, paths=100))
        self.assertEqual(outcome.kind, "synthetic")
        self.assertLess(outcome.median_net, 0)
        self.assertGreaterEqual(outcome.dd99, outcome.dd95)
        self.assertGreater(bootstrap(W, CFG, NOW, Limits(daily_loss=2000, daily_buffer=500),
                                     paths=100, block=2).daily_halt_paths, 0)
        for bad in (0, 1, 6):
            with self.assertRaises(Blocked):
                bootstrap(W, CFG, NOW, block=bad)

    def test_account_halt_not_erased(self):
        # Apply the existing gap on day one, before risk sizing can block later entries.
        bars = list(W[0].bars)
        bars[34] = replace(bars[34], open=994, low=994, high=999)
        first_gap = (replace(W[0], bars=tuple(bars)), *W[1:])
        with self.assertRaisesRegex(Blocked, "Original path breached"):
            bootstrap(first_gap, replace(CFG, risk_cents=1450, drawdown_cents=2000,
                                 buffer_cents=500), NOW, block=2, paths=10, stress=False)

    def test_commands(self):
        settings = SimpleNamespace(research=CFG)
        self.assertIn("blocked", report("readiness", (), settings, None))
        self.assertIn("Blocked", report("stress", ("parquet",), settings, None))
        text = report("stress", ("synthetic",), settings, None)
        self.assertIn("SYNTHETIC thin", text)
        self.assertIn("SYNTHETIC fees", text)

    def test_history_gate_and_mixed_provenance(self):
        from unittest.mock import patch
        ledger = run(W, CFG, NOW)
        with patch("bot.validation.run", return_value=replace(ledger, kind="historical")):
            with self.assertRaisesRegex(Blocked, "Insufficient"):
                bootstrap(W, CFG, NOW, block=2)
        with self.assertRaises(Blocked):
            evaluate((replace(W[0], kind="adjusted"), *W[1:]), CFG, NOW, PLAN)

    def test_read_only_handlers(self):
        import asyncio
        from unittest.mock import AsyncMock, Mock
        from bot.telegram_ui import Controller
        store = Mock()
        controller = Controller(SimpleNamespace(users={42}, research=CFG), store)
        for command, args, expected in (("readiness", [], "blocked"),
                                        ("stress", ["synthetic"], "SYNTHETIC"),
                                        ("account", ["synthetic"], "SYNTHETIC")):
            msg = SimpleNamespace(reply_text=AsyncMock())
            update = SimpleNamespace(effective_user=SimpleNamespace(id=42),
                                     effective_chat=SimpleNamespace(type="private"), message=msg)
            asyncio.run(controller.callback(command)(update, SimpleNamespace(args=args)))
            self.assertIn(expected, msg.reply_text.call_args.args[0])
        self.assertEqual(store.mock_calls, [])

    def test_reference_floor(self):
        self.assertEqual([floor(x) for x in (INITIAL, 2550000, 2610000, 2800000)],
                         [2400000, 2450000, 2510000, 2510000])
        ledger = run(W, CFG, NOW, Limits(starting=INITIAL))
        with self.assertRaises(Blocked):
            review(ledger, buffer_cents=5000)
        # Exercise only the rule arithmetic on a stub, no data ingestion.
        stub = SimpleNamespace(kind="historical", days=ledger.days)
        with self.assertRaises(Blocked):
            review(stub, buffer_cents=0)
        outcome = review(stub, buffer_cents=99999)
        self.assertTrue(outcome.blocked)
        self.assertIn("safety buffer", str(outcome.flags))

    def test_reconciliation(self):
        tick = (START*10**9, 1000., 1, 1, "NQZ6", "CME")
        bar = (tick[0], 1000., 1000., 1000., 1000., 2, 2)
        totals = [(START, 2, 2, 2)]
        self.assertEqual(reconcile([tick, tick], [bar], totals), (1,))
        with self.assertRaises(Blocked):
            reconcile([tick], [bar], totals)
        with self.assertRaises(Blocked):
            reconcile([(*tick[:-1], "unknown")], [bar], totals)


if __name__ == "__main__":
    print("SYNTHETIC TEST ONLY | no market evidence")
    tag, folds = evaluate(W, CFG, NOW, PLAN)
    _, final = evaluate(W, CFG, NOW, PLAN, frozen=tag)
    print(tag, len(folds), len(final), sum(bool(r.blocked) for r in folds+final))
    for stressed in (False, True):
        print(bootstrap(W, CFG, NOW, block=2, stress=stressed))
