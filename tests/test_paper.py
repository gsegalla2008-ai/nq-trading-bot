import asyncio
import sqlite3
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot.account import run, fixtures
from bot.compatibility import profit_flags, PER_SIDE_CENTS
from bot.config import Settings
from bot.criteria import holdout_failures
from bot.database import Store
from bot.paper import Rehearsal, report
from bot.quality import Blocked
from bot.research_config import ResearchConfig
from bot.telegram_ui import Controller

CFG = ResearchConfig()


class PaperTests(unittest.TestCase):
    def test_virtual_clock_and_account_parity(self):
        for stress in (False, True):
            sim = Rehearsal(CFG, stress=stress)
            while sim.due is not None:
                sim.advance(sim.due)
            windows = fixtures()
            expected = run(windows, CFG, windows[-1].end, stress=stress).days[0].replay
            self.assertEqual(sim.result, expected)
            self.assertEqual(len(sim.journal), 60)
            self.assertTrue(any(x.open_quantity for x in sim.journal))
            self.assertEqual(sim.journal[-1].open_quantity, 0)
            self.assertEqual(sim.journal[-1].realized, expected.net)
            with self.assertRaises(Blocked):
                sim.advance(sim.journal[-1].minute)

    def test_duplicate_gap_invalidates(self):
        for delta in (-60, 60, 1):
            sim = Rehearsal(CFG)
            sim.advance(sim.due)
            due = sim.due
            with self.assertRaises(Blocked):
                sim.advance(due+delta)
            with self.assertRaises(Blocked):
                sim.advance(due)
            self.assertIsNone(sim.result)
            self.assertEqual(len(sim.journal), 1)

    def test_shutdown_preserves_unresolved(self):
        sim = Rehearsal(CFG)
        while not sim.advance(sim.due).open_quantity:
            pass
        sim.shutdown()
        self.assertTrue(sim.halted)
        self.assertTrue(sim.journal[-1].open_quantity)
        self.assertIsNone(sim.result)
        self.assertIsNone(sim.due)

    def test_no_external_source_or_switch(self):
        for args in ((), ("live",), ("delayed",), ("parquet",), ("synthetic", "resume")):
            self.assertIn("disabled", report(args, CFG))
        self.assertIn("0 closed", report(("synthetic",), replace(CFG, risk_cents=1)))
        self.assertIn("invalid", report(("synthetic",), replace(CFG, slow=100)))

    def test_monetary_separation(self):
        with TemporaryDirectory() as td:
            store = Store(Path(td)/"test.db")
            settings = Settings.read({"TELEGRAM_USER_IDS": "42", "TELEGRAM_BOT_TOKEN": "fixture",
                                      "RESEARCH_RISK_CENTS": "2100"})
            c = Controller(settings, store)
            def send(command, args=()):
                m = SimpleNamespace(reply_text=AsyncMock())
                u = SimpleNamespace(effective_user=SimpleNamespace(id=42),
                                    effective_chat=SimpleNamespace(type="private"), message=m)
                asyncio.run(c.callback(command)(u, SimpleNamespace(args=args)))
                return m.reply_text.call_args.args[0]
            text = send("risk")
            self.assertIn("Operational simulator (paused)", text)
            self.assertIn("21.00", text)
            self.assertIn("75.00", text)
            self.assertIn("150.00", text)
            self.assertIn("unavailable on this ledger", text)
            self.assertIn("SYNTHETIC PAPER", send("paper", ("synthetic",)))
            self.assertIn("BLOCKED", send("criteria"))
            self.assertEqual(text, send("risk"))
            with sqlite3.connect(store.path) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM trades").fetchone()[0], 0)
                self.assertEqual(store.state(db), "paused")

    def test_criteria_exclude_synthetic(self):
        samples = fixtures()
        r = run(samples, CFG, samples[-1].end)
        self.assertTrue(holdout_failures(r, CFG.ceiling))
        self.assertEqual(len(holdout_failures(replace(r, kind="historical"), CFG.ceiling)), 3)

    def test_lucid_reference(self):
        self.assertEqual(PER_SIDE_CENTS, {"NQ": 175, "MNQ": 50})
        self.assertFalse(profit_flags((50000, 50000, 25000), 40))
        self.assertTrue(profit_flags((50001, 49999, 25000), 40))
        self.assertFalse(profit_flags((62500, 62500), 50))
        self.assertTrue(profit_flags((-1, 0), 40))
        with self.assertRaises(Blocked):
            profit_flags((125000,), 60)

    def test_tail_screen(self):
        from bot.validation import Bootstrap
        from bot.criteria import bootstrap_failures
        batch = tuple(Bootstrap("historical", stress, 42, 10000, block, 60, 0, 0,
                                100, 50, 75, 1)
                      for stress in (False, True) for block in (2, 5, 10))
        self.assertFalse(bootstrap_failures(batch, 100))
        self.assertTrue(bootstrap_failures(batch[:-1], 100))
        for change in (dict(kind="synthetic"), dict(net05=0), dict(dd99=76),
                       dict(paths=9999), dict(account_halts=1), dict(daily_halt_paths=1)):
            self.assertTrue(bootstrap_failures((replace(batch[0], **change), *batch[1:]), 100))
