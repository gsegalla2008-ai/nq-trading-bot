from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from bot.database import Store
from bot.execution import Simulator
from bot.risk import Limits


class Monetary(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"simulation.sqlite3"
        self.store = Store(self.path, protected=True)
        self.sim = Simulator(self.store, Limits())
        self.store.change("resume")
        self.start = int(datetime(2026, 11, 9, 15, tzinfo=timezone.utc).timestamp())

    def send(self, action, seq, tick, *, delta=None, **kw):
        stamp = self.start + (seq if delta is None else delta)
        with patch("bot.monetary.time.time", return_value=stamp):
            return self.sim.event(action, seq, stamp, tick, **kw)

    def enter(self, seq=1, distance=42, **kw):
        return self.send("enter", seq, 100000, symbol="MNQ", side="long", distance=distance, **kw)

    def test_exact_budget_and_legacy_bypass(self):
        with self.assertRaises(PermissionError):
            self.enter(distance=43)
        self.assertEqual(self.enter().reserve, 5000)
        with self.assertRaises(PermissionError):
            self.sim.enter("MNQ","long",1,100000)
        with self.assertRaises(PermissionError):
            self.sim.close(1,100001)

    def test_nq_minimum_stop_exceeds_reserve(self):
        with self.assertRaises(PermissionError):
            self.send("enter",1,100000,symbol="NQ",side="short",distance=4)

    def test_short_net_and_close_while_paused(self):
        self.send("enter",1,100000,symbol="MNQ",side="short",distance=4)
        self.store.change("pause")
        r = self.send("close",2,99980,trade_id=1)
        self.assertEqual((r.realized,r.losses,r.reserve),(200,0,0))

    def test_daily_boundary_and_next_session(self):
        self.enter()
        self.assertTrue(self.send("close",2,99866,trade_id=1).daily)
        with self.assertRaises(PermissionError):
            self.enter(3)
        with patch("time.time",return_value=self.start+3):
            self.assertEqual(self.store.change("resume"), "paused")
        with patch("time.time",return_value=self.start+86400):
            self.assertEqual(self.store.change("resume"), "running")
        r = self.enter(3,delta=86400)
        self.assertEqual((r.opening,r.peak,r.losses),(-7500,0,1))
        self.assertFalse(r.daily)

    def test_remaining_daily_headroom(self):
        self.enter()
        self.send("close",2,99966,trade_id=1)
        with self.assertRaises(PermissionError):
            self.enter(3)
        self.assertEqual(self.enter(3,41).reserve,4900)

    def test_loss_streak_persists(self):
        for i in [1,3]:
            self.enter(i,4)
            self.send("close",i+1,100000,trade_id=(i+1)//2)
        self.store = Store(self.path)
        self.sim = Simulator(self.store,Limits())
        self.store.change("resume")
        self.assertIn("loss streak",self.store.report("risk", Limits()))
        with self.assertRaises(PermissionError):
            self.enter(5,delta=86400)

    def test_peak_to_trough_includes_open_mark(self):
        self.enter()
        self.send("mark",2,100340,trade_id=1)
        r = self.send("close",3,100040,trade_id=1)
        self.assertEqual((r.lock,r.realized),("trailing drawdown",1200))
        with self.assertRaises(PermissionError):
            self.enter(4)

    def test_duplicate_latches(self):
        self.enter()
        with self.assertRaises(PermissionError):
            self.send("mark",1,100001,trade_id=1)
        self.assertIn("invalid clock",self.store.report("risk", Limits()))

    def test_gap_cannot_silently_resume(self):
        self.enter()
        r = self.send("close",2,100020,trade_id=1,delta=62)
        self.assertEqual(r.lock,"exposure across gap")

    def test_stale_lock_survives_pause(self):
        with self.assertRaises(PermissionError):
            with patch("bot.monetary.time.time",return_value=self.start+60):
                self.sim.event("enter",1,self.start,100000,symbol="MNQ",side="short",distance=4)
        self.store.change("pause")
        self.store.change("resume")
        with self.assertRaises(PermissionError):
            self.enter()

    def test_unconfirmed_stop_is_not_a_fill(self):
        self.enter()
        r = self.send("mark",2,99958,trade_id=1)
        self.assertEqual(r.realized,0)
        self.assertIn("unconfirmed",r.lock)
        self.assertEqual(self.send("close",3,99950,trade_id=1).realized,-3300)

    def test_restart_open_exposure(self):
        self.enter()
        new = Store(self.path)
        self.assertIn("restart with exposure",new.report("risk",Limits()))
        self.assertIn("paused",new.report("status",Limits()))

    def test_corrupt_state(self):
        with self.store.transaction() as db:
            db.execute("UPDATE monetary_v1 SET data='{}'")
        with self.assertRaises(PermissionError):
            self.enter()

    def test_tampered_fills(self):
        self.enter()
        with self.store.transaction() as db:
            db.execute("UPDATE trades SET entry=1")
        with self.assertRaises(PermissionError):
            self.send("close",2,100020,trade_id=1)

    def test_shutdown_latch(self):
        self.store.change("shutdown")
        with self.assertRaises(PermissionError):
            self.enter()
        self.assertIn("shutdown",Store(self.path).report("status", Limits()))

    def test_missing_control_cannot_clear_shutdown(self):
        self.store.change("shutdown")
        with self.store.transaction() as db:
            db.execute("DELETE FROM control")
        with self.assertRaises(PermissionError):
            Store(self.path)

    def test_legacy_reconciliation(self):
        path = self.path.parent/"demo.db"
        old = Store(path)
        old.change("resume")
        Simulator(old, Limits()).enter("MNQ","long",1,100000)
        new = Store(path, protected=True)
        self.assertIn("legacy reconciliation",new.report("risk", Limits()))
        self.assertEqual(new.change("resume"), "paused")
        with self.assertRaises(PermissionError):
            Simulator(old, Limits()).close(1,100000)

    def test_missing_journal_blocks_restart(self):
        with self.store.transaction() as db:
            db.execute("DROP TABLE monetary_v1")
        with self.assertRaises(PermissionError):
            Store(self.path)

    def test_wrong_position_latches(self):
        self.enter()
        with self.assertRaises(PermissionError):
            self.send("close",2,100020,trade_id=99)
        self.assertEqual(self.store.change("resume"), "paused")
        self.assertIn("unmatched", self.store.report("risk", Limits()))

    def test_second_loss_blocks_resume(self):
        for seq in (1,3):
            self.enter(seq,4)
            self.send("close",seq+1,100000,trade_id=(seq+1)//2)
        self.assertEqual(self.store.change("resume"), "paused")
