from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bot.compatibility import flex_cycle_flags
from bot.criteria import forward_failures, bootstrap_failures
from bot.journal import Recorder, reconcile
from bot.quality import Blocked
from bot.tensecond import Adjusted, schedule, minute, order, report
from bot.validation import Plan, Bootstrap


class Audit(unittest.TestCase):
    def setUp(self):
        self.rows = [Adjusted(i*10, 10.02, 10.5, 9.5, 10.1, 3, 2) for i in range(6)]

    def test_grid(self):
        self.assertEqual(sum(n for _, _, n in schedule()), 27135)
        self.assertEqual(minute(self.rows, 0), Adjusted(0, 10.02, 10.5, 9.5, 10.1, 18, 12))

    def test_bad_rows(self):
        for kwargs in (dict(ts=10), dict(low=20), dict(high=float("nan")), dict(volume=1)):
            with self.assertRaises(Blocked):
                minute([self.rows[0]._replace(**kwargs)]+self.rows[1:], 0)
        with self.assertRaises(Blocked):
            minute(self.rows[:-1], 0)

    def test_ambiguity(self):
        self.rows[0] = self.rows[0]._replace(low=8, high=12)
        self.assertEqual(order(self.rows, 1, 1), "unresolved")
        self.rows[0] = self.rows[0]._replace(high=10.5)
        self.rows[1] = self.rows[1]._replace(high=12)
        self.assertEqual(order(self.rows, 1, 1), "adverse")
        self.assertEqual(order(self.rows, -1, 1), "favorable")

    def test_changed_sample(self):
        from bot.tensecond import NAME
        with TemporaryDirectory() as d, patch.object(Path, "home", return_value=Path(d)):
            p = Path(d)/"Downloads"/NAME
            p.parent.mkdir()
            p.write_bytes(b"fixture")
            self.assertIn("blocked", report())


class Durable(unittest.TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.file = Path(td.name)/"test.sqlite3"

    def test_restart(self):
        for stress in (True, False):
            p = self.file.with_name(str(stress)+".sqlite3")
            with closing(Recorder(p, stress=stress)) as rec:
                while rec.sim.due:
                    rec.record(rec.sim.due)
            self.assertEqual(rec.sim.result, reconcile(p))
            with self.assertRaises(FileExistsError):
                Recorder(p)
            with closing(sqlite3.connect(p)) as db:
                db.execute("delete from events where seq=3")
                db.commit()
            with self.assertRaises(Blocked):
                reconcile(p)

    def test_interrupted(self):
        with closing(Recorder(self.file)) as rec:
            while not rec.sim.journal or not rec.sim.journal[-1].open_quantity:
                rec.record(rec.sim.due)
        with self.assertRaisesRegex(Blocked, "quantity 1"):
            reconcile(self.file)

    def test_duplicate(self):
        with closing(Recorder(self.file)) as rec:
            ts = rec.sim.due
            rec.record(ts)
            with self.assertRaises(Blocked):
                rec.record(ts)
            self.assertTrue(rec.sim.halted)
        with self.assertRaises(Blocked):
            reconcile(self.file)

    def test_shutdown(self):
        with closing(Recorder(self.file)) as rec:
            rec.stop()
            self.assertIsNone(rec.sim.due)
        with self.assertRaises(Blocked):
            reconcile(self.file)


class Gates(unittest.TestCase):
    def test_flex(self):
        self.assertEqual(len(flex_cycle_flags((20000,)*5, 50000)), 1)
        self.assertGreater(len(flex_cycle_flags((20000,)*4, 50000)), 1)
        self.assertGreater(len(flex_cycle_flags((50000,)*5, 100001)), 1)
        self.assertGreater(len(flex_cycle_flags((20000,)*5+(-100000,), 50000)), 1)

    def test_screen(self):
        plan = Plan(60, 10, 60)
        self.assertTrue(forward_failures((), plan, 252, 100))
        self.assertTrue(forward_failures((), plan, 250, 100))
        runs = tuple(Bootstrap("historical", stress, 42, 10000, block, 60, 0, 0, 100, 50, 75, 1)
                     for stress in (False, True) for block in (2, 5, 10))
        for kwargs in (dict(seed=3), dict(paths=11000)):
            self.assertTrue(bootstrap_failures((replace(runs[0], **kwargs), *runs[1:]), 100))

    def test_matched_cells(self):
        from bot.account import fixtures, run, metrics
        from bot.research_config import ResearchConfig
        from bot.validation import Trial
        from datetime import date, timedelta
        w = fixtures()
        ledger = run(w, ResearchConfig(), w[-1].end)
        # Software-only negative test of date alignment, never market evidence.
        d = ledger.days[0]
        d = replace(d, replay=replace(d.replay, kind="historical"))
        plan = Plan(60, 10, 60)
        trials = []
        for i, (_, part) in enumerate(plan.splits(252), 1):
            days = tuple(replace(d, trade_date=str(date(2000, 1, 1)+timedelta(days=k)))
                         for k in range(part.start, part.stop))
            for name in ("normal", "stress", "thin", "fees", "slippage"):
                cell = replace(ledger, kind="historical", stress=name != "normal", days=days,
                               stats=metrics(days), scheduled=10)
                trials.append(Trial(f"{i} forward", name, part.start, part.stop, "historical", cell, ""))
        self.assertEqual(len(forward_failures(tuple(trials), plan, 252, 15000)), 5)
        trials[-1] = trials[0]
        self.assertEqual(forward_failures(tuple(trials), plan, 252, 15000), ("invalid forward cell",))
