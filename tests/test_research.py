"""All intraday examples are deterministic synthetic fixtures."""
import asyncio
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import AsyncMock, Mock

from bot.backtest import replay
from bot.config import Settings
from bot.daily import DailyBar
from bot.market import Market
from bot.quality import Blocked, validate
from bot.research import Review, report, synthetic_fixture
from bot.research_config import ResearchConfig
from bot.risk import Limits
from bot.strategy import Observation, analyze
from bot.telegram_ui import Controller


class Research(unittest.TestCase):
    def setUp(self):
        self.w = synthetic_fixture()
        self.c = ResearchConfig()
        self.s = Settings("", frozenset({1}), Limits())
        self.b = self.w.bars

    def run_window(self, window=None, cfg=None, **kw):
        return replay(window or self.w, cfg or self.c, self.w.end, **kw)

    def change(self, idx, **values):
        rows = list(self.b)
        rows[idx] = replace(rows[idx], **values)
        return replace(self.w, bars=tuple(rows))

    def test_quality_failures(self):
        for bad in (self.b[:15], self.b[1:], self.b[:-1], self.b[:20]+self.b[21:],
                    self.b[:20]+self.b[19:], self.b[::-1], (),
                    self.b[:-1]+(DailyBar(None, "MNQH25", 1, 1, 1, 1, 1),)):
            with self.assertRaises(Blocked):
                self.run_window(replace(self.w, bars=bad))
        for changes in (dict(open=float("nan")), dict(high=float("inf")), dict(high=999),
                        dict(low=-1), dict(volume=0), dict(volume=True), dict(volume=10**9),
                        dict(close=1000.01), dict(ts=self.b[1].ts+1), dict(high=1500)):
            with self.subTest(changes=changes), self.assertRaises(Blocked):
                self.run_window(self.change(1, **changes))

    def test_provenance(self):
        for code in ("NQ", "MNQH24", "NQZ25", "NQ=F", "QQQ", "MNQF25"):
            with self.assertRaises(Blocked):
                self.run_window(replace(self.w, contract=code))
        for kind in ("real-time", "live", "delayed", "daily", "historical"):
            with self.assertRaises(Blocked):
                self.run_window(replace(self.w, kind=kind))
        with self.assertRaises(Blocked):
            validate(self.w, self.c, self.w.end-1)

    def test_configuration(self):
        for args in (dict(fast=21), dict(atr=0), dict(slippage_ticks=-1),
                     dict(risk_cents=15000), dict(buffer_cents=0), dict(latency_bars=0),
                     dict(contracts=True), dict(participation_bps=200), dict(vwap_basis="x")):
            with self.assertRaises(ValueError):
                replace(self.c, **args)
        with self.assertRaises(ValueError):
            ResearchConfig.read({"RESEARCH_CONTRACTS": "2"}, Limits())
        cfg = ResearchConfig.read({"RESEARCH_FAST": "3", "RESEARCH_ATR": "5"}, Limits())
        self.assertEqual((cfg.fast, cfg.atr), (3, 5))

    def test_levels_and_vwap(self):
        cfg = replace(self.c, fast=2, slow=3, atr=2, rsi=2, levels=2, vwap_basis="close")
        prefix = self.b[:25]
        a = analyze(prefix, cfg)
        self.assertEqual(a.support, min(x.low for x in prefix[-3:-1]))
        self.assertEqual(a.resistance, max(x.high for x in prefix[-3:-1]))
        self.assertGreater(prefix[-1].close, a.resistance)
        self.assertEqual(a.vwap, sum(x.close for x in prefix)/25)
        self.assertNotEqual(a.vwap, analyze(prefix, self.c).vwap)
        self.assertIsNone(analyze(self.b[:20], self.c))

    def test_prior_only_decision_and_liquidity(self):
        first = self.run_window().trades[0]
        self.assertEqual(first.entered-first.decision_close, 60)
        entry_index = (first.entered-self.b[0].ts)//60
        # Current bar volume is unknown at open. Changing it cannot improve entry.
        changed = self.run_window(self.change(entry_index, volume=10)).trades[0]
        self.assertEqual(first, changed)
        # Later highs cannot change earlier decisions, entry or initial protective stop.
        other = self.run_window(self.change(entry_index+1, high=1005)).trades[0]
        self.assertEqual((first.decision_close, first.entry_ticks, first.stop_ticks),
                         (other.decision_close, other.entry_ticks, other.stop_ticks))
        self.assertLess(first.stop_ticks, first.entry_ticks)
        self.assertEqual(first.exit_ticks, first.stop_ticks)

    def test_costs_and_ticks(self):
        result = self.run_window()
        trade = result.trades[0]
        self.assertEqual(trade.costs_cents, 700)
        self.assertEqual(trade.net_cents, (trade.exit_ticks-trade.entry_ticks)*50-700)
        self.assertGreaterEqual(result.max_drawdown, -result.net)
        self.assertEqual(result.loss_streak, 1)
        high = self.run_window(cfg=replace(self.c, commission_cents=350))
        self.assertEqual(high.net, result.net-200)
        stress = self.run_window(stress=True).trades[0]
        self.assertGreater(stress.entered, trade.entered)
        self.assertGreater(stress.costs_cents, trade.costs_cents)
        self.assertLessEqual(stress.exit_ticks, stress.stop_ticks)
        nq = self.run_window(replace(self.w, contract="NQH25"),
                             replace(self.c, risk_cents=12000)).trades[0]
        self.assertEqual(nq.net_cents, (nq.exit_ticks-nq.entry_ticks)*500-2500)

    def test_shorts(self):
        reflected = tuple(replace(x, open=2000-x.open, close=2000-x.close,
                                  low=2000-x.high, high=2000-x.low) for x in self.b)
        trade = self.run_window(replace(self.w, bars=reflected)).trades[0]
        self.assertEqual(trade.side, -1)
        self.assertGreater(trade.stop_ticks, trade.entry_ticks)
        self.assertLess(trade.net_cents, 0)

    def test_gap_and_halt(self):
        cfg = replace(self.c, risk_cents=1450, drawdown_cents=2000, buffer_cents=500)
        gap = self.change(34, open=994, low=994, high=999)
        result = self.run_window(gap, cfg)
        self.assertTrue(result.halted)
        self.assertGreaterEqual(result.max_drawdown, cfg.ceiling)
        self.assertEqual(len(result.trades), 1)
        self.assertEqual(result.trades[0].reason, "gap stop")
        self.assertEqual(result.trades[0].exit_ticks, 994*4)

    def test_partial_rejection_and_uncertain_exit(self):
        partial = self.run_window(cfg=replace(self.c, contracts=3, participation_bps=20))
        self.assertEqual(partial.partial, 1)
        self.assertEqual(partial.trades[0].quantity, 2)
        for cfg in (replace(self.c, risk_cents=1), replace(self.c, participation_bps=1)):
            rejected = self.run_window(cfg=cfg)
            self.assertFalse(rejected.trades)
            self.assertGreater(rejected.rejected, 0)
        with self.assertRaisesRegex(Blocked, "Exit liquidity"):
            self.run_window(self.change(33, volume=1))

    def test_preplanned_close(self):
        window = replace(self.w, bars=self.b[:32], end=self.b[32].ts)
        trade = self.run_window(window).trades[0]
        self.assertEqual(trade.reason, "scheduled exit")
        self.assertEqual(trade.exit_ticks, self.b[31].open*4)

    def test_external_can_only_confirm(self):
        t = self.run_window().trades[0].decision_close
        good = Observation("v", self.w.contract, 1, t-1, t, t+10, "a")
        verifier = Mock()
        verifier.verify.return_value = True

        def run(obs):
            return self.run_window(observations={t: obs}, verifier=verifier, allowed={"v"})

        self.assertEqual(len(run(good).trades), 1)
        for bad in (replace(good, direction=-1), replace(good, expires=t), replace(good, source="x"),
                    replace(good, contract="NQH25"), replace(good, received=t+1),
                    replace(good, issued=t-61)):
            self.assertFalse(run(bad).trades)
        verifier.verify.return_value = False
        self.assertFalse(run(good).trades)
        verifier.verify.side_effect = RuntimeError()
        self.assertFalse(run(good).trades)
        self.assertFalse(self.run_window(observations={t: good}).trades)

    def test_historical_review_and_raw_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "bars.csv"
            env = {"MARKET_SOURCE": str(path), "MARKET_CONTRACT": self.w.contract}
            market = Market.configure(root, env)
            def iso(ts):
                return datetime.fromtimestamp(ts, timezone.utc).isoformat()
            rows = ["ts_event,symbol,open,high,low,close,volume"] + [
                f"{iso(b.ts)},{self.w.contract},{b.open},{b.high},{b.low},{b.close},{b.volume}"
                for b in self.b]
            def reviewed(lines):
                path.write_text("\n".join(lines))
                market.refresh(self.w.end)
                return replace(self.s, review=Review(hashlib.sha256(path.read_bytes()).hexdigest(),
                                                     iso(self.w.end), True))
            s = reviewed(rows)
            self.assertIn("blocked", report("backtest", (), s, market))
            # Independently exercise CSV ingestion with a distinct test-only sequence.
            rows[1] = rows[1].replace(",1000.25,", ",1000.5,")
            s = reviewed(rows)
            self.assertIn("blocked", report("backtest", (), self.s, market))
            self.assertIn("HISTORICAL |", report("backtest", (), s, market))
            for kind in ("delayed", "real-time"):
                market.kind = kind
                self.assertIn("blocked", report("backtest", (), s, market))
            market.kind = "historical"
            path.write_text("changed")
            self.assertIn("changed", report("backtest", (), s, market))
            for lines in (rows+[rows[-1]], rows[:-1], rows[:3]+rows[4:],
                          rows[:-1]+[rows[-1].replace("MNQH25", "MNQM25")]):
                s = reviewed(lines)
                self.assertIn("blocked", report("backtest", (), s, market))

    def test_private_commands_read_only(self):
        store, daily = Mock(), Mock()
        ui = Controller(self.s, store, daily=daily)
        for command, args, expected in (("strategy", [], "Simulation research"),
                                        ("quality", [], "blocked"), ("backtest", [], "blocked"),
                                        ("quality", ["synthetic"], "support/resistance"),
                                        ("backtest", ["synthetic"], "SYNTHETIC TEST"),
                                        ("backtest", ["live"], "Use /backtest")):
            msg = Obj(reply_text=AsyncMock())
            update = Obj(effective_user=Obj(id=1), effective_chat=Obj(type="private"), message=msg)
            asyncio.run(ui.callback(command)(update, Obj(args=args)))
            self.assertIn(expected, msg.reply_text.call_args.args[0])
        self.assertFalse(store.mock_calls)
        self.assertFalse(daily.mock_calls)

    def test_duplicates_and_replayed_observation(self):
        from bot.strategy import corroborates
        t = self.b[24].ts+60
        obs = Observation("trusted", self.w.contract, 1, t-1, t, t+10, "unique")
        verifier = Mock()
        verifier.verify.return_value = True
        args = (self.w.contract, 1, t, {"trusted"}, verifier, set())
        self.assertTrue(corroborates(obs, *args))
        self.assertFalse(corroborates(obs, *args))
        self.assertFalse(corroborates(replace(obs, source=[]), *args))

    def test_flat_and_wrong_session(self):
        flat = tuple(replace(x, close=1000, high=1001, low=999, open=1000) for x in self.b)
        with self.assertRaisesRegex(Blocked, "Flat"):
            self.run_window(replace(self.w, bars=flat))
        with self.assertRaisesRegex(Blocked, "session"):
            self.run_window(replace(self.w, bars=self.b[1:]))

    def test_replay_determinism_and_monotonic_costs(self):
        result = self.run_window()
        self.assertEqual(self.run_window(), result)
        self.assertEqual(result.net, sum(t.net_cents for t in result.trades))
        self.assertLess(self.run_window(cfg=replace(self.c, spread_ticks=4)).net, result.net)
        self.assertLess(self.run_window(cfg=replace(self.c, slippage_ticks=3)).net, result.net)
        self.assertFalse(self.run_window(replace(self.w, contract="NQH25")).trades)

    def test_synthetic_labels_survive_copying(self):
        for command in ("quality", "backtest"):
            reply = report(command, ("synthetic",), self.s, None)
            self.assertNotIn("$", reply)
            self.assertNotIn("UTC", reply)
            for line in reply.splitlines():
                if any(c.isdigit() for c in line):
                    self.assertTrue(line.startswith("SYNTHETIC TEST"), line)
        result = self.run_window()
        self.assertEqual(result.kind, "synthetic")
        self.assertEqual(result.trades[0].kind, "synthetic")
        self.assertEqual(result.trades[0].contract, self.w.contract)
        with self.assertRaisesRegex(Blocked, "synthetic"):
            self.run_window(replace(self.w, kind="historical", reviewed=True))

    def test_strict_csv_precision_and_provenance(self):
        from bot.providers import parse
        for ts, kind in (("2025-01-05T23:00:00.000000001Z", "historical"),
                         ("2025-01-05T23:00:00Z", "synthetic"),
                         ("2025-01-05T23:00:00Z", "delayed")):
            data = ("ts_event,symbol,open,high,low,close,volume,kind\n"
                    f"{ts},MNQH25,1,1,1,1,20,{kind}\n")
            with self.assertRaises(ValueError):
                parse(data.encode(), "MNQH25", 0, self.w.end, strict=True)

    def test_entry_stop_share_volume(self):
        # One entry and its immediate stop need two units of capacity.
        w = self.change(26, low=999)
        with self.assertRaisesRegex(Blocked, "Exit liquidity"):
            self.run_window(w, replace(self.c, participation_bps=10))
        t = self.run_window(w, replace(self.c, participation_bps=20)).trades[0]
        self.assertEqual(t.entered, t.exited)
        self.assertEqual(t.exit_ticks, t.stop_ticks)
        self.assertEqual(t.net_cents, -1000)
        with self.assertRaisesRegex(Blocked, "actual minute volume"):
            self.run_window(self.change(26, volume=1), replace(self.c, contracts=2))

    def test_peak_to_adverse_money_and_halt(self):
        cfg = replace(self.c, risk_cents=1450, drawdown_cents=2000, buffer_cents=500)
        w = self.change(26, high=1009, low=1001)
        result = self.run_window(w, cfg)
        # 32 MNQ ticks at 50 cents, costs included on both marks.
        self.assertEqual(result.max_drawdown, 1600)
        self.assertEqual(result.net, -750)
        self.assertTrue(result.halted)
        self.assertEqual(result.trades[0].reason, "drawdown halt")

    def test_long_and_short_gaps_and_final_open(self):
        w = self.change(34, open=994, low=994, high=999)
        short = replace(w, bars=tuple(replace(x, open=2000-x.open, close=2000-x.close,
                             low=2000-x.high, high=2000-x.low) for x in w.bars))
        for window in (w, short):
            for stress in (False, True):
                trade = self.run_window(window, stress=stress).trades[0]
                self.assertEqual(trade.reason, "gap stop")
                self.assertLess((trade.exit_ticks-trade.stop_ticks)*trade.side, 0)
                self.assertEqual(trade.exit_ticks, window.bars[34].open*4)
                self.assertEqual(trade.net_cents, -2300 if stress else -2150)
            last = replace(window, bars=window.bars[:35], end=window.bars[35].ts)
            self.assertEqual(self.run_window(last).trades[0].reason, "gap stop")
        changed = self.change(34, open=994, low=994, high=1001)
        self.assertEqual(self.run_window(w, stress=True), self.run_window(changed, stress=True))

    def test_exit_liquidity_at_final_open(self):
        w = self.change(30, volume=1)
        w = replace(w, bars=w.bars[:32], end=w.bars[32].ts)
        with self.assertRaisesRegex(Blocked, "Exit liquidity"):
            self.run_window(w)

    def test_no_future_bar_used_at_scheduled_exit(self):
        w = self.change(31, high=1008, low=999)
        def until(window):
            return self.run_window(replace(window, bars=window.bars[:32], end=window.bars[32].ts))
        self.assertEqual(until(self.w), until(w))
