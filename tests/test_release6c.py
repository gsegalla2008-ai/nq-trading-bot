import asyncio
from dataclasses import replace
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from bot.account import Carry, fixtures
from bot.backtest import replay
from bot.config import Settings
from bot.database import Store
from bot.quality import Blocked
from bot.research_config import ResearchConfig
from bot.telegram_ui import Controller


class Execution(unittest.TestCase):
    def trade(self, **kw):
        w = fixtures()[0]
        return replay(w,ResearchConfig(contracts=5,**kw),w.end,carry=Carry(1000000,1000000,7500))

    def test_partial_risk_bound(self):
        r = self.trade()
        self.assertEqual((r.partial,r.trades[0].quantity),(1,3))

    def test_full_roundtrip_for_all_units(self):
        t = self.trade(commission_cents=500).trades[0]
        self.assertEqual((t.quantity,t.costs_cents),(2,2400))

    def test_spread_rounded_outward(self):
        t = self.trade(spread_ticks=3).trades[0]
        self.assertEqual(t.costs_cents//t.quantity,800)

    def test_slippage_resizes(self):
        t = self.trade(slippage_ticks=4).trades[0]
        self.assertEqual((t.quantity,t.net_cents//t.quantity),(2,-1300))

    def test_latency_changes_price_not_decision(self):
        a,b = self.trade().trades[0],self.trade(latency_bars=3).trades[0]
        self.assertEqual(a.decision_close,b.decision_close)
        self.assertEqual(b.entered-a.entered,120)
        self.assertNotEqual(a.entry_ticks,b.entry_ticks)

    def test_tiny_participation_no_size(self):
        r = self.trade(participation_bps=1)
        self.assertFalse(r.trades)
        self.assertGreater(r.rejected,0)

    def test_risk_reserve_accounts_for_gap(self):
        r = self.trade(risk_cents=1399)
        self.assertFalse(r.trades)

    def test_no_forced_profit_from_large_costs(self):
        r = self.trade(commission_cents=5000)
        self.assertEqual((r.net,r.trades),(0,()))

    def test_wider_stop_floor_reduces_quantity(self):
        t = self.trade(min_stop_ticks=20).trades[0]
        self.assertEqual((t.quantity,t.entry_ticks-t.stop_ticks),(1,20))


class Access(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.store = Store(Path(td.name)/"state.db")
        self.cfg = Settings.read(dict(TELEGRAM_USER_IDS="4",TELEGRAM_BOT_TOKEN="fixture-only"))
        self.msg = SimpleNamespace(reply_text=AsyncMock())

    def send(self,name,*args,user=4,chat="private"):
        update = SimpleNamespace(message=self.msg,effective_chat=SimpleNamespace(type=chat),
                                 effective_user=SimpleNamespace(id=user))
        asyncio.run(Controller(self.cfg,self.store).callback(name)(update,SimpleNamespace(args=args)))
        if self.msg.reply_text.await_count:
            return self.msg.reply_text.await_args.args[0]

    def test_unauthorized_lab(self):
        with patch("bot.lab.report") as analyze:
            self.assertIsNone(self.send("lab",user=5))
            analyze.assert_not_called()

    def test_lab_group(self):
        self.assertIsNone(self.send("lab",chat="supergroup"))

    def test_multitenant_privacy(self):
        self.cfg = replace(self.cfg,users=frozenset({4,6}))
        self.assertIn("one user",self.send("lab"))

    def test_no_arbitrary_paths(self):
        self.assertIn("no arguments",self.send("lab","../.env"))

    def test_prop_api_exclusion(self):
        message = self.send("lucid")
        self.assertIn("Direct Tradovate API excludes prop and evaluation", message)
        self.assertIn("BLOCKED", message)

    def test_no_implied_data_entitlement(self):
        self.assertIn("excludes real-time data", self.send("lucid"))

    def test_synthetic_label(self):
        answer = self.send("defense")
        self.assertIn("SYNTHETIC",answer)
        self.assertIn("-27.00",answer)

    def test_no_switch(self):
        self.assertIn("No account activation",self.send("defense","resume"))

    def test_shutdown_not_reset(self):
        self.store.change("shutdown")
        self.send("defense")
        with self.store.transaction() as db:
            self.assertEqual(self.store.state(db),"shutdown")
            self.assertEqual(self.store.usage(db),(0,0))

    def test_token_not_in_config_repr(self):
        self.assertNotIn("fixture-only",repr(self.cfg))

    def test_research_command_dispatch(self):
        with patch("bot.lab.report",return_value="ADJUSTED sample"):
            self.assertEqual(self.send("lab"),"ADJUSTED sample")


class Installer(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.old = Path(td.name).resolve()/"old"
        self.data = self.old/"market-data"/"nested"
        self.data.mkdir(parents=True)
        self.file = self.data/"archive.parquet"
        self.file.write_bytes(b"fixture")
        (self.old/".env").write_bytes(b"placeholder")
        (self.old/"simulation.sqlite3").touch()
        self.install = runpy.run_path("migrate.command")["install"]
        mock = patch.dict(self.install.__globals__, stopped=lambda p:None)
        mock.start()
        self.addCleanup(mock.stop)

    def test_nested_preservation(self):
        backup = self.install(Path.cwd(),self.old)
        self.assertEqual((backup/self.file.relative_to(self.old)).read_bytes(),self.file.read_bytes())

    def test_data_symlink(self):
        (self.data/"alias").symlink_to(self.old/".env")
        with self.assertRaises(RuntimeError):
            self.install(Path.cwd(),self.old)

    def test_subdirectory_link(self):
        (self.data/"escape").symlink_to(self.old,target_is_directory=True)
        with self.assertRaises(RuntimeError):
            self.install(Path.cwd(),self.old)

    def test_corrupted_copy(self):
        import shutil
        copy = shutil.copytree
        def damaged(src,dst,*args,**kw):
            result = copy(src,dst,*args,**kw)
            if Path(dst).name=="market-data":
                (dst/"nested/archive.parquet").write_bytes(b"corrupted")
            return result
        with patch("shutil.copytree",damaged), self.assertRaises(RuntimeError):
            self.install(Path.cwd(),self.old)
        self.assertEqual(self.file.read_bytes(),b"fixture")

    def test_credentials_changed_while_staging(self):
        calls = []
        def check(p):
            if calls:
                (p/".env").write_bytes(b"new")
            calls.append(p)
        with patch.dict(self.install.__globals__,stopped=check),self.assertRaises(RuntimeError):
            self.install(Path.cwd(),self.old)
        self.assertEqual((self.old/".env").read_bytes(),b"new")

    def test_missing_database_no_replace(self):
        # Only the empty, newly created test file.
        (self.old/"simulation.sqlite3").rename(self.old/"unrecognized")
        with self.assertRaises(RuntimeError):
            self.install(Path.cwd(),self.old)
        self.assertTrue((self.old/"unrecognized").exists())

    def test_failure_copying_preserves_original(self):
        with patch("shutil.copytree",side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.install(Path.cwd(),self.old)
        self.assertEqual(self.file.read_bytes(),b"fixture")
