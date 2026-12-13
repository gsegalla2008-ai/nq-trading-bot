"""Synthetic fixtures only. No account or real HTTP required."""
import asyncio
import io
import secrets
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import parse_qs, urlsplit

from bot.daily import DailyHistory, FinzData, active_segment, parse_daily
from bot.indicators import trend
from bot.sessions import CT
from bot.setup import save_key
from bot.telegram_ui import Controller

TODAY = date(2026, 12, 16)
NOW = int(datetime(2026, 12, 16, 10, tzinfo=CT).timestamp())
HEADER = "date,root,contract,open,high,low,close,volume\n"


def line(day="2026-12-15", root="NQ", contract="Z26", close="10"):
    return f"{day},{root},{root}{contract},10,12,9,{close},5\n"


def parse(rows):
    return parse_daily((HEADER + rows).encode(), "NQ", TODAY)


class DailyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = secrets.token_hex()
        self.path = self.root / "market.sqlite3"
        self.provider = Mock()
        self.provider.history.side_effect = lambda root, day: parse_daily(
            (HEADER + line(root=root)).encode(), root, day)
        self.history = DailyHistory(self.path, self.provider)

    @patch("bot.daily.build_opener")
    def test_api(self, opener):
        opener.return_value.open.return_value = io.BytesIO((HEADER+line()).encode())
        feed = FinzData(self.key)
        self.assertEqual(feed.history("NQ", TODAY)[0].contract, "NQZ26")
        req = opener.return_value.open.call_args.args[0]
        self.assertEqual(req.get_header("X-api-key"), self.key)
        self.assertNotIn(self.key, req.full_url)
        url = urlsplit(req.full_url)
        self.assertEqual((url.scheme, url.hostname, url.path),
                         ("https", "api.finzdata.com", "/v1/futures/daily"))
        self.assertEqual(parse_qs(url.query), dict(root=["NQ"], continuous=["true"],
                         adjust=["none"], format=["csv"], start=["2026-11-17"], end=["2026-12-16"]))
        with self.assertRaises(ValueError):
            feed.history("QQQ", TODAY)

    def test_bad_rows(self):
        for row in (line(root="MNQ"), line(contract="H26"), line(contract="A26"),
                    line(contract="H28"), line(close="99"), line(close="NaN"),
                    line(close="10.1"), line("2026-12-17"), line("2026-12-13"),
                    line("2026-10-12"), line()+line(close="11"),
                    line("2026-12-14", contract="H27")+line(), line().replace(",5", ",-1")):
            with self.subTest(row=row), self.assertRaises(ValueError):
                parse(row)

    def test_roll_and_last_incomplete(self):
        bars = parse(line(contract="H27")+line("2026-12-14")*2+line("2026-12-16", contract="H27"))
        self.assertEqual([b.contract for b in bars], ["NQZ26", "NQH27"])
        self.assertEqual(active_segment(bars), bars[1:])
        self.assertTrue(all(v is None for v in trend(active_segment(bars)).values()))

    def test_daily_indicators(self):
        days = [TODAY-timedelta(days=i) for i in range(1, 30)]
        bars = parse("".join(line(d.isoformat(), close="11" if d == days[0] else "10")
                             for d in days if d.weekday() < 5))
        tail = active_segment(bars)
        self.assertEqual(len(tail), 21)
        stats = trend(tail)
        self.assertAlmostEqual(stats["EMA 21"], 10+1/21)
        self.assertAlmostEqual(stats["EMA 9"], 10.2)
        self.assertEqual(stats["RSI 14"], 100)
        self.assertEqual(stats["ATR 14"], 3)
        self.assertEqual(active_segment(bars[:-2]+bars[-1:]), bars[-1:])

    def test_persistence_failures_and_recovery(self):
        self.assertEqual(self.history.refresh(NOW), 21600)
        self.history.refresh(NOW)
        again = DailyHistory(self.path, self.provider)
        self.assertEqual(len(again.history("NQ", TODAY)[0]), 1)
        self.assertIn("MNQZ26", again.report(now=NOW))
        self.assertIn("STALE", again.report(now=NOW+90000))
        self.assertIn("UTC", again.report(now=NOW))
        self.assertIn("requires intraday", again.report(True, NOW))
        self.provider.history.side_effect = TimeoutError(self.key)
        with self.assertLogs() as captured:
            self.assertEqual(again.refresh(NOW), 3600)
        self.assertNotIn(self.key, str(captured.output)+again.report(now=NOW))
        self.assertIn("STALE", again.report(now=NOW))
        self.provider.history.side_effect = lambda root, day: parse_daily(
            (HEADER+line(root=root, close="11")).encode(), root, day)
        again.refresh(NOW)
        self.assertNotIn("STALE", again.report(now=NOW))
        self.assertEqual(again.history("MNQ", TODAY)[0][0].close, 11)
        self.assertFalse(again.history("MNQ", TODAY+timedelta(days=31))[0])

    def test_no_regression(self):
        self.history.refresh(NOW)
        self.provider.history.side_effect = lambda root, day: parse_daily(
            (HEADER+line("2026-12-14", root=root)).encode(), root, day)
        with self.assertLogs():
            self.history.refresh(NOW)
        self.assertIn("2026-12-15", self.history.report(now=NOW))
        self.assertIn("refresh failed", self.history.report(now=NOW))

    def test_private_setup(self):
        env = dict(FINZDATA_API_KEY=self.key)
        self.assertIsNone(DailyHistory.configure(self.root, {}, {1}))
        self.assertIsNone(DailyHistory.configure(self.root, env, {1, 2}))
        self.assertIsNotNone(DailyHistory.configure(self.root, env, {1}))
        cfg = self.root / ".env"
        cfg.write_bytes(secrets.token_bytes(30))
        before = cfg.read_bytes()
        save_key(self.root, self.key)
        self.assertEqual(before, cfg.read_bytes())
        self.assertEqual((self.root / ".env.finz").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            save_key(self.root, "bad\nvalue")

    def test_command(self):
        self.history.refresh(NOW)
        msg = SimpleNamespace(reply_text=AsyncMock())
        update = SimpleNamespace(effective_user=SimpleNamespace(id=1),
                                 effective_chat=SimpleNamespace(type="private"), message=msg)
        ui = Controller(SimpleNamespace(users={1}), None, daily=self.history)
        with patch("bot.daily.time.time", return_value=NOW):
            asyncio.run(ui.callback("data")(update, None))
        reply = msg.reply_text.call_args.args[0]
        self.assertIn("FinzData", reply)
        self.assertIn("historical daily", reply)
        self.assertNotIn(self.key, reply)
        self.assertNotIn("10.00", reply)
