from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import random
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from bot.account import Limits, Carry, fixtures, run
from bot.backtest import replay
from bot.guard import capacity, Snapshot, Clock
from bot.quality import Blocked, validate
from bot.research_config import ResearchConfig
from bot.risk import Limits as Caps
from bot.series import events, record, verify
from tests.cases import cases

S = Snapshot(1000000,1000000,1000000)
C = ResearchConfig(contracts=5)
L = Limits()
W = fixtures()[0]


def size(state=None, config=None, **kw):
    args = dict(distance=5, tick=50, stressed_cost=800, volume=1000, stress=False)
    args.update(kw)
    return capacity(replace(S, **(state or {})), replace(C, **(config or {})), L, **args)


class Guard(unittest.TestCase):
    def test_distance_monotonicity(self):
        for risk in (2000,5000,10000):
            sizes = [size(config=dict(risk_cents=risk),distance=i) for i in range(1,80)]
            self.assertEqual(sizes,sorted(sizes,reverse=True))

    def test_joint_random_bound(self):
        rng = random.Random(700)
        for _ in range(500):
            v, d, loss, reserve = (rng.randrange(1,k) for k in (3000,70,9000,1500))
            qty = size(dict(balance=S.balance-loss,reserved=reserve),distance=d,volume=v)
            self.assertLessEqual(qty, min(5,v//200))
            if qty:
                cost = qty*(max(d,4)*100+800)+reserve
                self.assertLessEqual(cost,5000)
                self.assertLess(cost+loss,7500)

    def test_bad_operational_open_count(self):
        with self.assertRaises(ValueError):
            Caps().check(-1,0,2)

    def test_bad_operational_entry_count(self):
        with self.assertRaises(ValueError):
            Caps().check(0,False,1)

    def test_cutoff_cannot_be_recovered_by_next_stamp(self):
        clock = Clock(60)
        with self.assertRaises(Blocked):
            clock.accept(120,120,True)
        with self.assertRaises(Blocked):
            clock.accept(60,60,True)

    def test_unaligned_initial_clock(self):
        with self.assertRaises(Blocked):
            Clock(61)

    def test_clock_last_second(self):
        clock = Clock(60)
        clock.accept(60,119,True)
        self.assertEqual(clock.due,120)

    def test_repeated_clock(self):
        clock = Clock(60)
        clock.accept(60,60,True)
        with self.assertRaises(Blocked):
            clock.accept(60,61,True)


def sizing(t, want, state, opts=None):
    if want is None:
        with t.assertRaises(Blocked):
            size(state, **(opts or {}))
    else:
        t.assertEqual(size(state, **(opts or {})),want)


cases(Guard,sizing,[
    ("reserve_round_trip",3,{}),
    ("daily_touch",0,dict(balance=993800)),
    ("daily_one_cent_left",1,dict(balance=993801)),
    ("peak_touch",0,dict(peak=1013700)),
    ("peak_one_cent_left",1,dict(peak=1013699)),
    ("reserve_other_risk",2,dict(reserved=1200)),
    ("negative_reserve",None,dict(reserved=-1)),
    ("unknown_stop",None,{},dict(distance=0)),
    ("minimum_stop_distance",0,{},dict(distance=1,config=dict(risk_cents=1199))),
    ("risk_exact",1,{},dict(config=dict(risk_cents=1300))),
    ("risk_cent_short",0,{},dict(config=dict(risk_cents=1299))),
    ("low_capital_veto",0,dict(balance=1300,opening=1300,peak=1300)),
    ("daily_reset_no_peak_reset",1,dict(peak=1013000)),
    ("no_pyramiding",0,dict(open_qty=1,reserved=500)),
    ("working_order",0,dict(working_qty=1,reserved=1)),
    ("unpriced_exposure",None,dict(open_qty=1)),
    ("unknown_peak",None,dict(peak=999999)),
    ("peak_below_open",None,dict(opening=1001000)),
    ("disconnected",0,dict(connected=False)),
    ("no_reconciliation",0,dict(reconciled=None)),
    ("latched",0,dict(stopped=True)),
    ("last_loss_allowed",3,dict(losses=1)),
    ("two_losses",0,dict(losses=2)),
    ("daily_count",0,dict(entries=3)),
    ("position_cap",1,{},dict(config=dict(contracts=1))),
    ("liquidity_edge",1,{},dict(volume=200)),
    ("thin_liquidity",0,{},dict(volume=199)),
    ("stress_halves_participation",2,{},dict(stress=True)),
    ("implausible_volume",None,{},dict(volume=1000001)),
    ("unknown_multiplier",None,{},dict(tick=100)),
    ("nq_cost_minimum",None,{},dict(tick=500,stressed_cost=3499)),
    ("nq_budget",0,{},dict(tick=500,stressed_cost=3500)),
    ("no_float_contract",None,dict(working_qty=1.5)),
    ("invalid_stress_flag",None,{},dict(stress=1)),
    ("excessive_atr",0,{},dict(distance=50)),
    ("fee_sensitivity",2,{},dict(stressed_cost=1600)),
])


def stale(t, stamp, now, connected):
    clock = Clock(120)
    with t.assertRaises(Blocked):
        clock.accept(stamp,now,connected)
    t.assertTrue(clock.stopped)


cases(Guard,stale,[
    ("future_observation",120,119,True),
    ("late_by_minute",120,180,True),
    ("fractional_clock",120,120.5,True),
    ("disconnect",120,120,False),
    ("missing_heartbeat",120,120,None),
    ("out_of_order",60,120,True),
])


class Series(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)/"paper.sqlite3"

    def test_two_loss_halt(self):
        rows = list(events(False))
        self.assertEqual(sum(k=="close" for k,_ in rows),2)
        self.assertEqual(rows[-1][0],"halt")

    def test_stress_net(self):
        state = json.loads(list(events(True))[-1][1])[-1]
        self.assertEqual(state["balance"],997300)

    def test_peak_survives(self):
        closes = [json.loads(data) for k,data in events(False) if k=="close"]
        self.assertEqual(closes[-1][2]["high_water"],1000000)

    def test_daily_restart(self):
        rows = list(events(False))
        first = next(i for i,row in enumerate(rows) if row[0]=="close")
        day, stamp, carry, point = json.loads(rows[first+1][1])
        self.assertEqual((carry["balance"],point["daily_loss"],point["realized"]),(999000,0,0))

    def test_file_roundtrip(self):
        record(self.p)
        self.assertEqual(verify(self.p),list(events(False))[-1])
        self.assertEqual(self.p.stat().st_mode & 0o077,0)

    def test_scenario_mismatch(self):
        record(self.p,True)
        with self.assertRaises(Blocked):
            verify(self.p)

    def test_reject_existing_ledger(self):
        self.p.write_bytes(b"untouched")
        with self.assertRaises(FileExistsError):
            record(self.p)
        self.assertEqual(self.p.read_bytes(),b"untouched")

    def test_symlink_read_blocked(self):
        record(self.p)
        link = self.p.with_name("link")
        link.symlink_to(self.p)
        with self.assertRaises(Blocked):
            verify(link)

    def test_operational_schema_refused(self):
        from bot.database import Store
        Store(self.p)
        with self.assertRaises(Blocked):
            verify(self.p)

    def test_emergency_during_position(self):
        it = iter([False]*30+[True])
        with self.assertRaises(Blocked):
            record(self.p,cancelled=lambda:next(it))
        with closing(sqlite3.connect(self.p)) as db:
            self.assertEqual(db.execute("select kind from synthetic order by seq desc").fetchone()[0],"STOP")
        with self.assertRaises(Blocked):
            verify(self.p)

    def test_exception_persists_unresolved(self):
        with self.assertRaises(OSError):
            record(self.p,cancelled=lambda: (_ for _ in ()).throw(OSError()))
        with self.assertRaises(Blocked):
            verify(self.p)

    def test_non_boolean_cancel(self):
        with self.assertRaises(Blocked):
            record(self.p,cancelled=lambda:None)

    def test_illegal_filename(self):
        with self.assertRaises(Blocked):
            record(self.p.with_suffix(".env"))

    def test_guard_does_not_change_base_account(self):
        windows = fixtures()
        self.assertEqual(run(windows,ResearchConfig(),windows[-1].end).stats.net,-3000)


def damage(t, sql):
    record(t.p)
    with closing(sqlite3.connect(t.p)) as db, db:
        t.assertEqual(db.execute(sql).rowcount,1)
    with t.assertRaises(Blocked):
        verify(t.p)


cases(Series,damage,[
    ("checkpoint_hole","DELETE FROM synthetic WHERE seq=19"),
    ("false_final","UPDATE synthetic SET kind='complete' WHERE kind='halt'"),
    ("corrupt_header","UPDATE synthetic SET payload='[]' WHERE seq=0"),
    ("forged_trade","UPDATE synthetic SET payload='{}' WHERE seq=60"),
    ("post_stop_append","INSERT INTO synthetic(kind) VALUES('minute')"),
    ("missing_terminal","DELETE FROM synthetic WHERE kind='halt'"),
])


class MarketIntegrity(unittest.TestCase):
    pass


def bad_window(t, edits, bar=None):
    w = replace(W, **edits)
    if bar:
        w = replace(w,bars=w.bars[:3]+(replace(w.bars[3],**bar),)+w.bars[4:])
    with t.assertRaises(Blocked):
        validate(w,C,W.end+120)


cases(MarketIntegrity,bad_window,[
    ("reject_adjusted",dict(kind="adjusted",reviewed=True)),
    ("reject_delayed",dict(kind="delayed",reviewed=True)),
    ("reject_real_time",dict(kind="live",reviewed=True)),
    ("explicit_approval_only",dict(kind="historical",reviewed=1)),
    ("continuous_root",dict(contract="MNQ1!")),
    ("invalid_quarter",dict(contract="MNQF25")),
    ("wrong_asset",dict(contract="QQQ")),
    ("expired",dict(contract="MNQZ24")),
    ("too_far",dict(contract="MNQM25")),
    ("wrong_timestamp_type",{},dict(ts=float(W.bars[3].ts))),
    ("interior_duplicate",{},dict(ts=W.bars[2].ts)),
    ("interior_unordered",{},dict(ts=W.bars[0].ts)),
    ("fractional_volume",{},dict(volume=5.1)),
    ("volume_over_limit",{},dict(volume=1000001)),
    ("off_grid_subtick",{},dict(close=1000.0000001)),
    ("infinite_high",{},dict(high=float("inf"))),
    ("missing_low",{},dict(low=None)),
    ("ohlc_inverted",{},dict(high=999)),
    ("gap_previous_close",{},dict(open=1020,close=1020,low=1020,high=1020)),
    ("end_not_close",dict(end=W.end+1)),
    ("missing_final",dict(end=W.end+60)),
    ("mutable_series",dict(bars=list(W.bars))),
    ("insufficient_delay_room",dict(bars=W.bars[:24],end=W.bars[24].ts)),
])
