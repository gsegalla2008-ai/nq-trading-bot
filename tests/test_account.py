"""Generated test observations only. No network or local credentials."""
from dataclasses import replace
from datetime import datetime, timezone
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bot.account import Blocked, Limits, ReviewedFile, fixtures, load_reviewed, metrics, run
from bot.research import report
from bot.research_config import ResearchConfig

CFG = ResearchConfig()
W = fixtures()
NOW = W[-1].end


def change(w, i, **kwargs):
    bars = list(w.bars)
    bars[i] = replace(bars[i], **kwargs)
    return replace(w, bars=tuple(bars))


def gap(w):
    return change(w, 34, open=994, low=994, high=999)


class AccountTests(unittest.TestCase):
    def test_continuity_costs(self):
        ledger = run(W, CFG, NOW)
        self.assertEqual(ledger.days[1].opening, ledger.days[0].closing)
        self.assertEqual(ledger.days[-1].closing, Limits().starting+ledger.stats.net)
        self.assertEqual(ledger.stats.net, -3000)
        self.assertEqual(ledger.stats.max_drawdown, 3000)
        self.assertEqual(ledger.stats.costs, 2100)
        self.assertEqual(ledger.stats.loss_streak, 3)
        self.assertEqual(ledger.stats.win_rate, 0)
        self.assertIsNone(ledger.stats.risk_to_reward)
        self.assertGreater(run(W, CFG, NOW, stress=True).stats.costs, ledger.stats.costs)
        expensive = replace(CFG, commission_cents=300, slippage_ticks=2)
        self.assertEqual(run(W, expensive, NOW).stats.costs, 2700)

    def test_metrics_and_break_even(self):
        day = run(W, CFG, NOW).days[0]
        def summary(values):
            trades = tuple(replace(day.replay.trades[0], net_cents=v) for v in values)
            return metrics([replace(day, replay=replace(day.replay, trades=trades))])
        stats = summary([400, 200, -100, 0])
        self.assertEqual(stats.win_rate, Fraction(1, 2))
        self.assertEqual(stats.profit_factor, 6)
        self.assertEqual(stats.expectancy_cents, 125)
        self.assertEqual(stats.risk_to_reward, Fraction(1, 3))
        self.assertIsNone(summary([500]).profit_factor)
        self.assertIsNone(summary([]).expectancy_cents)

    def test_daily_reset_vs_permanent_halt(self):
        cases = (gap(W[0]), *W[1:])
        daily = run(cases, CFG, NOW, Limits(daily_loss=2000, daily_buffer=500))
        self.assertTrue(daily.days[0].replay.daily_halt)
        self.assertEqual(daily.days[0].replay.trades[0].reason, "gap stop")
        self.assertTrue(daily.days[1].replay.trades)
        permanent = run(cases, replace(CFG, risk_cents=1450, drawdown_cents=2000,
                                       buffer_cents=500), NOW)
        self.assertEqual(len(permanent.days), 1)
        self.assertTrue(permanent.days[0].replay.account_halt)
        self.assertGreater(permanent.stats.max_drawdown, 1500)

    def test_prior_high_water_and_boundary(self):
        cfg = replace(CFG, risk_cents=1450, drawdown_cents=2900, buffer_cents=500)
        account = run(W, cfg, NOW)
        self.assertEqual(account.stats.count, 1)
        self.assertGreater(account.days[1].replay.rejected, 0)
        self.assertEqual(run(W, CFG, NOW, Limits(daily_loss=1900, daily_buffer=500)).stats.count, 0)
        raised = change(W[0], 28, high=1008)
        ledger = run((raised, *W[1:]), CFG, NOW)
        self.assertGreater(ledger.days[0].high_water, Limits().starting)
        self.assertEqual(ledger.stats.max_drawdown, ledger.days[0].high_water-ledger.days[-1].closing)

    def test_size_and_liquidity(self):
        cfg = replace(CFG, contracts=3, risk_cents=2800)
        self.assertEqual(run(W, cfg, NOW).days[0].replay.trades[0].quantity, 2)
        self.assertEqual(run(W, cfg, NOW).days[0].replay.partial, 1)
        entry = run(W, CFG, NOW).days[0].replay.trades[0].entered
        i = (entry-W[0].bars[0].ts)//60
        with self.assertRaisesRegex(Blocked, "participation"):
            run((change(W[0], i, volume=1), *W[1:]), CFG, NOW)

    def test_bad_windows(self):
        for windows in ((W[0], W[2]), W[::-1], (W[0], W[0]), (W[0], object()),
                        (W[0], replace(W[1], contract="NQH25")),
                        (W[0], replace(W[1], kind="adjusted")),
                        (W[0], replace(W[1], kind="real-time")),
                        (W[0], replace(W[1], kind="historical", reviewed=True))):
            with self.assertRaises(Blocked):
                run(windows, CFG, NOW)
        with self.assertRaises(Blocked):
            run(W, CFG, NOW-1)
        with self.assertRaises(Blocked):
            Limits(daily_buffer=0)

    def test_no_future_session_leakage(self):
        self.assertEqual(run(W, CFG, NOW).days[:2], run((*W[:2], gap(W[2])), CFG, NOW).days[:2])

    def test_telegram(self):
        settings = type("Settings", (), {"research": CFG})
        for arg in [(), ("parquet",), ("live",), ("synthetic", "NQ")]:
            self.assertIn("blocked", report("account", arg, settings, None))
        result = report("account", ("synthetic",), settings, None)
        self.assertIn("SYNTHETIC Normal", result)
        self.assertIn("SYNTHETIC Stress", result)

    def test_reviewed_csv_interface_with_generated_rows(self):
        with TemporaryDirectory() as tmp:
            files = []
            for w in W[:2]:
                path = Path(tmp)/f"{w.end}.csv"
                start = w.bars[0].ts
                rows = ["ts_event,symbol,open,high,low,close,volume"]
                for i in range(1380):
                    stamp = datetime.fromtimestamp(start+60*i, timezone.utc).isoformat()
                    rows.append(f"{stamp},MNQH25,1000,1001,999,{1000+i%2},1000")
                path.write_text("\n".join(rows))
                files.append(ReviewedFile(str(path), sha256(path.read_bytes()).hexdigest(),
                                          w.contract, start+1380*60, "test", True, True, True))
            data = load_reviewed(tuple(files))
            self.assertEqual(len(run(data, CFG, NOW).days), 2)
            for key in ("calendar_reviewed", "license_reviewed", "unadjusted_outright"):
                with self.assertRaises(Blocked):
                    load_reviewed((replace(files[0], **{key: False}), files[1]))
            path.write_text("changed")
            with self.assertRaises(Blocked):
                load_reviewed(tuple(files))
