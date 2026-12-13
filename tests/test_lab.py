import hashlib
import random
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from bot.indicators import calculate, smooth, trend
from bot.lab import choices, regime, touch, decisions, study, summarize, report
from bot.quality import synthetic_fixture, Blocked
from bot.research_config import ResearchConfig
from bot.strategy import Analysis, analyze, classify, walk
from tests.cases import cases

B = synthetic_fixture().bars
C = ResearchConfig()
A = Analysis(102, 101, 60, 2, 101, 96, 103, 1)
P = Analysis(101, 100, 55, 2, 100, 95, 102, 1)
BAR = replace(B[0], open=101, high=105, low=100, close=104, volume=101)


class Rules(unittest.TestCase):
    def test_baseline_files_frozen(self):
        for file, pin in {
            "strategy": "816f1dae61d3cda338885c954052e0bc2d167b78651072d44614120eaca35f9f",
            "research_config": "db69a647f6a7ab0b2cef79ebaca791a577a7a027ca2ab5da417b6ab57fcb08bd",
            "indicators": "44db765bad616d757ab56f973496ab6b855a0036b625c5bee09d2e9c08dbb26c",
        }.items():
            self.assertEqual(hashlib.sha256((Path(__file__).resolve().parents[1]/"bot"/(file+".py")).read_bytes()).hexdigest(), pin)

    def test_prefix_independence(self):
        for n in (23, 41, 52):
            self.assertEqual(list(decisions(B[:n])), [r for r in decisions(B) if r[0] < n])

    def test_no_decision_before_warmup(self):
        self.assertEqual(next(decisions(B))[0], 20)

    def test_none_for_empty_group(self):
        self.assertEqual(summarize([]), "no observations")

    def test_changed_cohort_blocks(self):
        with patch("bot.lab.audit", return_value={"regular": 18}):
            self.assertIn("blocked", report())

    def test_missing_source_redacted(self):
        with patch("bot.lab.audit", side_effect=OSError("private")):
            self.assertNotIn("private", report())

    def test_baseline_stream_equivalence(self):
        self.assertEqual([r[-1]["baseline"] for r in decisions(B)],
                         [s.direction for s in walk(B, C) if s])

    def test_nonoverlap_and_latency(self):
        from collections import defaultdict
        rows = [(i, A, "trend", True, {"baseline": 1}) for i in (0, 1, 10, 49)]
        results = defaultdict(list)
        with patch("bot.lab.decisions", return_value=rows):
            study(1, B, [b for b in B for _ in range(6)], results)
        p, q = results["baseline"]
        self.assertAlmostEqual(p.bp, (B[11].close/B[2].open-1)*10000)
        self.assertAlmostEqual(q.bp, (B[21].close/B[12].open-1)*10000)


def decide(t, name, want, a=None, prev=None, bar=None, **kw):
    opts = dict(last=101, avg_volume=100, state="trend", opening=(103, 97))
    opts.update(kw)
    result = choices(replace(A, **(a or {})), replace(P, **(prev or {})),
                     replace(BAR, **(bar or {})), **opts)
    t.assertEqual(result[name], want)


def rule(t, name, want, opts):
    decide(t, name, want, **opts)


bear = dict(fast=98, slow=99, vwap=99, rsi=40, direction=-1)
fall = dict(open=99, high=100, low=93, close=94)
down = dict(a=bear, prev=dict(direction=-1, fast=99, rsi=45), bar=fall)
dip = dict(a=dict(fast=101, slow=101, rsi=30, direction=0), bar=dict(close=97), state="range")
cases(Rules, rule, [
    ("break_holds", "breakout", 1, {}),
    ("break_short", "breakout", -1, down),
    ("return_to_ceiling", "breakout", 0, dict(bar=dict(close=102))),
    ("reclaim_support", "breakout", 0, dict(down, bar=dict(close=95))),
    ("no_prior_break", "breakout", 0, dict(prev=dict(direction=0))),
    ("prior_level_not_new", "breakout", 1, dict(a=dict(resistance=110, direction=0))),
    ("trend_up", "trend", 1, {}),
    ("trend_down", "trend", -1, down),
    ("trend_no_recross", "trend", 0, dict(last=102)),
    ("flat_slow", "trend", 0, dict(prev=dict(slow=101))),
    ("wrong_ema_order", "trend", 0, dict(a=dict(fast=100))),
    ("vwap_blocks_trend", "trend", 0, dict(a=dict(vwap=105))),
    ("touch_fast", "trend", 0, dict(bar=dict(close=102))),
    ("vwap_rejection", "vwap", 1, {}),
    ("short_vwap_rejection", "vwap", -1, down),
    ("no_vwap_touch", "vwap", 0, dict(bar=dict(low=102, open=103))),
    ("vwap_doji", "vwap", 0, dict(bar=dict(open=104))),
    ("vwap_exact_touch", "vwap", 1, dict(bar=dict(low=101))),
    ("vwap_close_on_level", "vwap", 0, dict(bar=dict(close=101))),
    ("opening_break", "opening", 1, {}),
    ("opening_short", "opening", -1, down),
    ("opening_incomplete", "opening", 0, dict(opening=None)),
    ("opening_no_repeat", "opening", 0, dict(last=104)),
    ("opening_edge", "opening", 0, dict(bar=dict(close=103))),
    ("opening_retest_from_edge", "opening", 1, dict(last=103)),
    ("fade_dip", "reversion", 1, dip),
    ("fade_rally", "reversion", -1, dict(state="range", a=dict(rsi=70), bar=dict(close=105))),
    ("no_fade_trend", "reversion", 0, dict(dip, state="trend")),
    ("fade_not_stretched", "reversion", 0, dict(dip, bar=dict(close=97.01))),
    ("fade_not_oversold", "reversion", 0, dict(dip, a=dict(rsi=31))),
    ("momentum_long", "momentum", 1, {}),
    ("momentum_short", "momentum", -1, down),
    ("volume_equality", "momentum", 0, dict(avg_volume=101)),
    ("rsi_plateau", "momentum", 0, dict(prev=dict(rsi=60))),
    ("rsi_fade", "momentum", 0, dict(prev=dict(rsi=62))),
    ("momentum_requires_break", "momentum", 0, dict(a=dict(direction=0))),
    ("adaptive_trend", "adaptive", 1, {}),
    ("adaptive_range", "adaptive", 1, dip),
    ("adaptive_no_trend_in_range", "adaptive", 0, dict(state="range")),
    ("shock_veto", "adaptive", 0, dict(state="shock")),
    ("shock_preserves_control", "baseline", 1, dict(state="shock")),
    ("unknown_regime_veto", "opening", 0, dict(state="unknown")),
    ("undefined_rsi", "trend", 0, dict(a=dict(rsi=None))),
    ("missing_prior_rsi", "breakout", 0, dict(prev=dict(rsi=None))),
    ("zero_atr", "vwap", 0, dict(a=dict(atr=0))),
    ("zero_volume", "opening", 0, dict(bar=dict(volume=0))),
])


def state(t, fast, atr, prior, want):
    t.assertEqual(regime(replace(A, fast=fast, atr=atr), prior), want)


cases(Rules, state, [
    ("shock_equality", 102, 4, 2, "shock"),
    ("unknown_volatility", 102, 2, 0, "shock"),
    ("trend_boundary", 102, 2, 2, "trend"),
    ("bear_regime", 99, 2, 2, "trend"),
    ("range_inside", 101.99, 2, 2, "range"),
])


def barriers(t, side, path, want):
    bars = [replace(BAR, low=l, high=h) for l, h in path]
    t.assertEqual(touch(bars, side, 1), want)


cases(Rules, barriers, [
    ("long_stop_first", 1, [(100,102),(101,104)], "stop"),
    ("short_stop_first", -1, [(101,102),(98,101)], "stop"),
    ("long_target", 1, [(101,103)], "target"),
    ("short_target", -1, [(99,101)], "target"),
    ("intrabar_unknown", 1, [(99,104)], "tie"),
    ("short_ambiguous", -1, [(99,102)], "tie"),
    ("no_touch", 1, [(100.1,102.9)], "timeout"),
    ("anchor_fixed", 1, [(101,102),(101,103),(99,101)], "target"),
])


class Indicators(unittest.TestCase):
    def test_weighted_close(self):
        bars = B[:21]
        v = analyze(bars, replace(C, vwap_basis="close")).vwap
        self.assertEqual(v, sum(b.close for b in bars)/21)

    def test_session_basis(self):
        bars = [replace(B[0], high=12, low=9, close=9, volume=1),
                replace(B[1], high=16, low=10, close=13, volume=2)]
        self.assertEqual(calculate(bars)["Session VWAP (HLC3 approx.)"], 12)

    def test_truncated_vwap(self):
        self.assertIsNone(calculate(B[1:])["Session VWAP (HLC3 approx.)"])

    def test_gap_discards_old_extreme(self):
        self.assertEqual(calculate([replace(B[0], close=100000)]+list(B[2:])), calculate(B[2:]))

    def test_random_prefix_oracle(self):
        rng = random.Random(73)
        bars = [replace(b, volume=rng.randint(1,500), close=rng.uniform(b.low,b.high)) for b in B]
        for cfg in (C, replace(C, fast=3, slow=12, rsi=5, atr=7, levels=10, vwap_basis="close")):
            for i, row in enumerate(walk(bars,cfg)):
                oracle = analyze(bars[:i+1],cfg)
                if row is None:
                    self.assertIsNone(oracle)
                    continue
                self.assertEqual(row.direction, oracle.direction)
                for field in ("fast","slow","atr","rsi","support","resistance","vwap"):
                    self.assertAlmostEqual(getattr(row,field), getattr(oracle,field), delta=1e-10)

    def test_scale_invariance(self):
        bars = [replace(b, high=b.high*2, low=b.low*2, open=b.open*2, close=b.close*2) for b in B]
        self.assertEqual([a.direction for a in walk(B,C) if a], [a.direction for a in walk(bars,C) if a])

    def test_current_high_not_resistance(self):
        bars = B[:20]+(replace(B[20], high=2000),)
        self.assertEqual(analyze(bars,C).resistance, max(b.high for b in B[:20]))

    def test_old_support_expires(self):
        bars = (replace(B[0],low=1),)+B[1:22]
        self.assertEqual(analyze(bars,C).support, min(b.low for b in B[1:21]))

    def test_atr_gap_up(self):
        self.assertEqual(trend([replace(B[0],close=1),replace(B[1],high=9,low=8)],atr=1)["ATR 1"],8)

    def test_atr_gap_down(self):
        self.assertEqual(trend([replace(B[0],close=10),replace(B[1],high=4,low=2)],atr=1)["ATR 1"],8)

    def test_wilder_update(self):
        self.assertAlmostEqual(smooth([1,3,5,9],3,1/3),5)

    def test_ema_seed(self):
        self.assertEqual(smooth([5,1,6],3,.5),4)

    def test_ema_update(self):
        self.assertEqual(smooth([5,1,6,12],3,.5),8)


def indicator(t, values, field, want):
    bars = [replace(b,close=x,low=x,high=x) for b,x in zip(B, values)]
    t.assertEqual(trend(bars)[field], want)


cases(Indicators, indicator, [
    ("rsi_flat", [7]*15, "RSI 14", None),
    ("rsi_monotone_up", range(15), "RSI 14", 100),
    ("rsi_monotone_down", range(15,0,-1), "RSI 14", 0),
    ("rsi_balanced", [1,2]*7+[1], "RSI 14", 50),
    ("rsi_needs_prior", range(14), "RSI 14", None),
    ("atr_seed", range(15), "ATR 14", 1),
    ("atr_flat", [2]*15, "ATR 14", 0),
    ("ema9_first", range(9), "EMA 9", 4),
    ("ema21_unavailable", range(20), "EMA 21", None),
    ("ema21_linear", range(25), "EMA 21", 14),
])


def baseline(t, close, fast, slow, rsi, vwap, want):
    t.assertEqual(classify(C, close, fast, slow, rsi, 1, vwap, 95, 105).direction,want)


cases(Rules, baseline, [
    ("baseline_long_threshold",106,2,1,55,100,1),
    ("baseline_short_threshold",94,1,2,45,100,-1),
    ("baseline_no_ema_tie",106,2,2,70,100,0),
    ("baseline_support_touch",95,1,2,30,100,0),
    ("baseline_resistance_touch",105,2,1,60,100,0),
    ("baseline_rsi_low",106,2,1,54.99,100,0),
    ("baseline_short_too_strong",94,1,2,45.01,100,0),
    ("baseline_missing_rsi",94,1,2,None,100,0),
    ("baseline_above_vwap_short",94,1,2,35,93,0),
    ("baseline_below_vwap_long",106,2,1,70,107,0),
])
