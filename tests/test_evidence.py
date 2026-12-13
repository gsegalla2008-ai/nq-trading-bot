import random
import unittest
from datetime import date, datetime
from dataclasses import replace
from math import nan, inf

from bot.account import run, fixtures
from bot.compatibility import ET, flex_size, flatten_by, floor, flex_cycle_flags, profit_flags
from bot.criteria import bootstrap_failures
from bot.quality import Blocked
from bot.statistics_lab import distribution, block_interval, describe
from bot.validation import Plan, Bootstrap, bootstrap, evaluate
from tests.cases import cases
from tests.test_validation import W, CFG, NOW, PLAN

VALUES = (.01,-.02,.03,-.01,.01)*12
BATCH = tuple(Bootstrap("historical", stress, 42, 10000, block, 60, 0, 0, 30, 50, 75, 1)
              for stress in (False,True) for block in (2,5,10))


class Statistics(unittest.TestCase):
    def test_constant_returns(self):
        d = distribution((.01,)*60)
        self.assertIsNone(d.sharpe)
        self.assertIsNone(d.sortino)

    def test_downside_denominator(self):
        d = distribution((.03,-.01)*30)
        self.assertAlmostEqual(d.downside,.01/2**.5)
        self.assertAlmostEqual(d.sortino,2**.5)

    def test_sharpe_sample(self):
        d = distribution((.03,-.01)*30)
        self.assertAlmostEqual(d.sharpe,.5*(59/60)**.5)

    def test_block_dependence(self):
        lo,hi = block_interval(VALUES)
        self.assertAlmostEqual(lo,.004)
        self.assertAlmostEqual(hi,.004)

    def test_non_divisible_blocks(self):
        lo,hi = block_interval((.02,)*63,block=10)
        self.assertAlmostEqual(lo,.02)
        self.assertAlmostEqual(hi,.02)

    def test_reproducible_interval(self):
        series = tuple(i/10000 for i in range(60))
        lo,hi = block_interval(series)
        self.assertLess(lo,.00295)
        self.assertGreater(hi,.00295)
        self.assertEqual((lo,hi),block_interval(series))

    def test_global_rng_unaffected(self):
        state = random.getstate()
        block_interval(VALUES)
        self.assertEqual(state,random.getstate())

    def test_synthetic_no_ratios(self):
        with self.assertRaises(Blocked):
            describe(run(W,CFG,NOW))

    def test_chronological_embargo(self):
        splits = Plan(60,10,60).splits(252)
        self.assertEqual(len(splits),13)
        self.assertEqual(splits[-1][1].stop,191)
        for train,test in splits:
            self.assertEqual(test.start-train.stop,1)

    def test_holdout_only_on_matching_freeze(self):
        tag, dev = evaluate(W, CFG,NOW,PLAN)
        self.assertFalse(any(t.label=="holdout" for t in dev))
        _, unseen = evaluate(W,CFG,NOW,PLAN,frozen=tag)
        self.assertEqual({t.first for t in unseen},{8})

    def test_changed_fees_break_freeze(self):
        tag,_ = evaluate(W,CFG,NOW,PLAN)
        with self.assertRaises(Blocked):
            evaluate(W,replace(CFG,commission_cents=251),NOW,PLAN,frozen=tag)

    def test_seed_controls_reordering(self):
        a,b = [bootstrap(W,CFG,NOW,seed=n,block=2,paths=100) for n in (1,8)]
        self.assertNotEqual(a.account_halts,b.account_halts)

    def test_maximum_block(self):
        self.assertEqual(bootstrap(W,CFG,NOW,block=5,paths=5).horizon,10)

    def test_order_invariant_screens(self):
        self.assertFalse(bootstrap_failures(BATCH[::-1],100))

    def test_duplicate_block(self):
        self.assertTrue(bootstrap_failures(BATCH[:-1]+(BATCH[0],),100))


def invalid_samples(t, vals, kw):
    with t.assertRaises(Blocked):
        block_interval(vals,**kw)


cases(Statistics,invalid_samples,[
    ("short_history",VALUES[:-1],{}),
    ("undefined_return",VALUES+(nan,),{}),
    ("insolvent_return",VALUES+(-1,),{}),
    ("nonfinite_return",VALUES+(inf,),{}),
    ("too_few_paths",VALUES,dict(paths=9999)),
    ("path_budget",VALUES,dict(paths=100001)),
    ("no_singleton_blocks",VALUES,dict(block=1)),
    ("seed_not_boolean",VALUES,dict(seed=True)),
    ("mutable_history",list(VALUES),{}),
])


def invalid_screen(t, kwargs):
    t.assertTrue(bootstrap_failures((replace(BATCH[0],**kwargs),)+BATCH[1:],100))


cases(Statistics,invalid_screen,[
    ("wrong_kind",dict(kind="adjusted")),
    ("negative_tail",dict(net05=-1)),
    ("zero_tail",dict(net05=0)),
    ("noninteger_tail",dict(net05=nan)),
    ("above_dd_fraction",dict(dd99=76)),
    ("inverted_quantiles",dict(dd95=76)),
    ("negative_drawdown",dict(dd95=-2)),
    ("tail_above_median",dict(net05=31)),
    ("daily_lock_veto",dict(daily_halt_paths=1)),
    ("capital_lock_veto",dict(account_halts=1)),
    ("different_horizon",dict(horizon=61)),
    ("invalid_stress_marker",dict(stress=0)),
])


def bad_plan(t, plan, n):
    with t.assertRaises(Blocked):
        plan.splits(n)


cases(Statistics,bad_plan,[
    ("plan_overflow",PLAN,1501),
    ("nonintegral_sessions",PLAN,10.0),
    ("incomplete_fold",PLAN,11),
    ("zero_embargo",replace(PLAN,embargo=0),10),
    ("holdout_one_day",replace(PLAN,holdout=1),10),
    ("training_leakage",replace(PLAN,train=8),10),
])


class Flex(unittest.TestCase):
    def test_target_below(self):
        self.assertIn("profit target unmet",profit_flags((45000,45000,34999),40))

    def test_giveback_consistency(self):
        self.assertIn("consistency unmet or undefined",profit_flags((60000,50000,50000,-20000),40))

    def test_zero_cycle(self):
        self.assertIn("nonpositive cycle",flex_cycle_flags((10000,)*5+(-50000,),50000))

    def test_minimum_day_inclusive(self):
        self.assertEqual(len(flex_cycle_flags((10000,)*4+(60000,),50000)),1)

    def test_missing_qualifying_day(self):
        self.assertIn("fewer than five $100 days",flex_cycle_flags((30000,)*4+(9999,),50000))

    def test_request_above_half(self):
        self.assertEqual(len(flex_cycle_flags((20000,)*5,50001)),2)

    def test_request_cap_inclusive(self):
        self.assertEqual(len(flex_cycle_flags((40000,)*5,100000)),1)

    def test_request_minimum(self):
        self.assertEqual(len(flex_cycle_flags((40000,)*5,49999)),2)

    def test_lock_never_falls_with_gains(self):
        floors = [floor(x) for x in range(2500000,2800000,1234)]
        self.assertEqual(floors,sorted(floors))
        self.assertEqual(max(floors),2510000)

    def test_initial_floor(self):
        self.assertEqual(floor(2500000),2400000)

    def test_below_initial(self):
        with self.assertRaises(Blocked):
            floor(2499999)


def tier(t, root, phase, profit, want):
    if want is None:
        with t.assertRaises(Blocked):
            flex_size(root,phase,profit)
    else:
        t.assertEqual(flex_size(root,phase,profit),want)


cases(Flex,tier,[
    ("eval_mini","NQ","evaluation",0,2),
    ("eval_micro","MNQ","evaluation",0,20),
    ("funded_mini_start","NQ","funded",0,1),
    ("funded_micro_below","MNQ","funded",99999,10),
    ("funded_micro_promote","MNQ","funded",100000,20),
    ("funded_mini_ceiling","NQ","funded",500000,2),
    ("negative_tier_uncertain","MNQ","funded",-1,None),
    ("unknown_plan","NQ","live",0,None),
    ("symbol_substitution","NDX","evaluation",0,None),
    ("fractional_cent","NQ","funded",99999.9,None),
])


def deadline(t, day, hour, minute, buffer, want):
    when = datetime.fromisoformat(day).replace(hour=hour,minute=minute,tzinfo=ET)
    if want is None:
        with t.assertRaises(Blocked):
            flatten_by(when.date(),int(when.timestamp()),buffer)
    else:
        stamp = flatten_by(when.date(),int(when.timestamp()),buffer)
        t.assertEqual(datetime.fromtimestamp(stamp,ET).strftime("%H:%M"),want)


cases(Flex,deadline,[
    ("winter_close","2026-11-03",17,0,15,"16:30"),
    ("summer_buffer","2026-06-02",17,0,30,"16:15"),
    ("early_holiday","2026-11-27",13,15,15,"13:00"),
    ("weekend_rejected","2026-11-28",17,0,15,None),
    ("midnight_close","2026-11-03",0,0,15,None),
    ("no_buffer","2026-11-03",17,0,0,None),
    ("excessive_buffer","2026-11-03",17,0,121,None),
    ("after_reopen","2026-11-03",18,0,15,None),
])
