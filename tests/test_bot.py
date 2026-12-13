import asyncio
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

from bot.config import Settings
from bot.database import Store
from bot.execution import Simulator
from bot.risk import Limits
from bot.telegram_ui import COMMANDS, Controller, build


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        self.db = Store(self.path)
        self.env = dict(TELEGRAM_USER_IDS="42, 43", TELEGRAM_BOT_TOKEN=token_hex())
        self.settings = Settings.read(self.env)
        self.sim = Simulator(self.db, Limits(1, 1))

    def send(self, command, uid=42, kind="private"):
        msg = Obj(reply_text=AsyncMock())
        update = Obj(effective_user=Obj(id=uid), effective_chat=Obj(type=kind), message=msg)
        self.app = Mock()
        callback = Controller(self.settings, self.db).callback(command)
        asyncio.run(callback(update, Obj(application=self.app)))
        return msg.reply_text.call_args.args[0] if msg.reply_text.called else None

    def test_config(self):
        self.assertNotIn(self.settings.token, repr(self.settings))
        for bad in [dict(TRADING_MODE="live"), dict(TELEGRAM_USER_IDS=""),
                    dict(TELEGRAM_USER_IDS="1,x"), dict(TELEGRAM_BOT_TOKEN=""),
                    dict(MAX_OPEN_CONTRACTS="-1"), dict(MAX_DAILY_ENTRIES="0")]:
            with self.assertRaises(ValueError):
                Settings.read(self.env | bad)

    def test_access(self):
        for command in COMMANDS:
            self.assertIsNone(self.send(command, 44))
            self.assertIsNone(self.send(command, 42, "group"))
        self.assertIn("paused", self.send("status", 43))

    def test_reports(self):
        for cmd in ("data", "market", "price", "indicators", "signals"):
            self.assertIn("unavailable", self.send(cmd))
        self.assertIn("schedule", self.send("session"))
        self.assertEqual(self.send("start"), self.send("help"))
        self.assertIn("unavailable", self.send("signals"))
        self.assertIn("No open", self.send("positions"))
        self.assertIn("No closed", self.send("performance"))
        self.assertIn("0/3", self.send("risk"))

    def test_pause(self):
        with self.assertRaises(PermissionError):
            self.sim.enter("NQ", "long", 1, 100)
        self.send("resume")
        trade = self.sim.enter("NQ", "long", 1, 100)
        self.assertIn("NQ", self.send("positions"))
        self.send("pause")
        self.assertIn("paused", Store(self.path).report("status", Limits()))
        self.sim.close(trade, 105)
        self.assertIn("5 gross", self.send("performance"))
        with self.assertRaises(ValueError):
            self.sim.close(trade, 106)

    def test_emergency(self):
        self.send("resume")
        trade = self.sim.enter("MNQ", "short", 1, 100)
        self.send("shutdown")
        self.app.stop_running.assert_called_once()
        self.db = Store(self.path)
        for command in ("pause", "resume"):
            self.assertIn("shutdown", self.send(command))
        with self.assertRaises(PermissionError):
            self.sim.close(trade, 90)
        self.assertEqual(self.db.change("reset"), "paused")
        self.sim.close(trade, 90)
        self.assertIn("10 gross", self.send("performance"))

    def test_limits(self):
        self.send("resume")
        for qty in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                self.sim.enter("MNQ", "short", qty, 90)
        with self.assertRaises(PermissionError):
            self.sim.enter("NQ", "long", 2, 100)
        self.sim.close(self.sim.enter("NQ", "long", 1, 100), 90)
        with self.assertRaises(PermissionError):
            self.sim.enter("MNQ", "short", 1, 90)
        with self.db.transaction() as db:
            db.execute("UPDATE trades SET opened=datetime('now','-1 day')")
        self.sim.enter("MNQ", "short", 1, 90)

    def test_atomic_limit(self):
        self.send("resume")
        def attempt(symbol):
            try:
                Simulator(self.db, Limits()).enter(symbol, "long", 1, 100)
                return True
            except PermissionError:
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(attempt, ("MNQ", "NQ"))), 1)

    @unittest.skipUnless(find_spec("telegram"), "Install requirements for PTB smoke test")
    def test_handlers(self):
        settings = replace(self.settings, token=f"1:{token_hex()}")
        # No network requests. Ambient proxy settings may require optional transports.
        from unittest.mock import patch
        with patch("httpx._client.get_environment_proxies", return_value={}):
            app = build(settings, self.db)
        self.assertEqual({name for h in app.handlers[0] for name in h.commands}, set(COMMANDS))

    def test_launch_pauses_existing_running_state_and_preserves_shutdown(self):
        from unittest.mock import patch
        from bot import __main__ as app
        self.db.change("resume")
        with patch.object(app, "Store", return_value=self.db), patch.object(app, "build") as build, \
                patch.object(app, "configuration", return_value=(self.env, Obj(issue="", shadowed=False))), \
                patch.object(app.os, "umask"), patch("sys.argv", ["bot"]):
            app.main()
            build.return_value.run_polling.assert_called_once()
            self.assertIn("paused", self.send("status"))
            self.db.change("shutdown")
            with self.assertRaisesRegex(SystemExit, "Emergency stop"):
                app.main()
            self.assertIn("shutdown", self.send("status"))
            build.assert_called_once()
