"""Synthetic fixtures only. No prices are downloaded or distributed."""
import asyncio
import io
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bot.indicators import calculate
from bot.market import Market, describe_market
from bot.providers import Bar, Snapshot, parse
from bot.sessions import session


def epoch(s):
    return int(datetime.fromisoformat(s + "+00:00").timestamp())


T = epoch("2026-01-04T23:00")
HEAD = "ts_event,symbol,open,high,low,close,volume,rtype\n"


def line(i=0, close="10"):
    ts = datetime.fromtimestamp(T + 60*i, timezone.utc).isoformat()
    return f"{ts},MNQH26,10,11,9,{close},2,33\n"


def sample(n, volume=1):
    return [Bar(T + i*60, 10+i, 11+i, 9+i, 10+i, volume) for i in range(n)]


class DataTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "bars.csv"
        self.env = dict(MARKET_CONTRACT="MNQH26", MARKET_SOURCE="bars.csv")
        self.market = Market.configure(self.root, self.env)
        self.file.write_text(HEAD + line(1) + line() + line())

    def test_schedule(self):
        self.assertEqual(session(T), ("scheduled open", T))
        self.assertEqual(session(T-1)[0], "weekend")
        self.assertEqual(session(T+23*3600)[0], "maintenance")
        self.assertEqual(session(epoch("2026-01-09T22:00"))[0], "weekend")
        self.assertEqual(session(epoch("2026-01-05T21:20"))[1], T)
        summer = epoch("2026-03-08T22:00")
        self.assertEqual(session(summer)[1], summer)

    def test_history(self):
        provider = self.market.provider
        self.assertEqual([b.ts for b in provider.history(T+60, T+120)], [T+60])
        self.assertEqual([b.ts for b in provider.history(0, T+61)], [T])
        self.market.refresh(T+120)
        self.market.refresh(T+120)
        self.file.write_text(HEAD + line(1, "10.25"))
        self.market.refresh(T+120)
        other = Market.configure(self.root, self.env)
        bars = other.cache.history(other.feed, 0, T+120)
        self.assertEqual([b.close for b in bars], [10, 10.25])
        self.assertIn("historical only", other.report("price", T+120))
        self.assertIn("unavailable", other.report("indicators", T+120))

    def test_invalid(self):
        for bad in [line().replace("MNQH26", "QQQ"), line(9), line(-1), line(0, "10.1"),
                    line(0, "NaN"), line(0, "12"), line() + line(0, "11"),
                    line().replace("+00:00", ""), line().replace(",33", ",34"),
                    line().replace(",2,", ",-1,")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse((HEAD + bad).encode(), "MNQH26", 0, T+120)

    def test_config(self):
        self.assertIsNone(Market.configure(self.root, {}))
        for bad in [dict(MARKET_KIND="live"), dict(MARKET_KIND="delayed"),
                    dict(MARKET_SOURCE="http://example.org"),
                    dict(MARKET_CONTRACT="NQ=F"), dict(MARKET_CONTRACT="QQQ"),
                    dict(MARKET_REFRESH_SECONDS="0")]:
            with self.assertRaises(ValueError):
                Market.configure(self.root, self.env | bad)

    def test_delay_and_stale(self):
        m = Market.configure(self.root, self.env | dict(MARKET_KIND="delayed",
                             MARKET_DELAY_SECONDS="600", MARKET_REFRESH_SECONDS="45"))
        self.assertEqual(m.refresh(T+661), 45)
        self.assertIn("600s delay", m.report("price", T+661))
        self.assertIn("23:01 UTC", m.report("price", T+661))
        self.assertIn("STALE", m.report("price", T+1000))
        self.assertIn("unavailable", self.market.report("price", T+1000))

    def test_failure_recovery(self):
        m = Market.configure(self.root, self.env | dict(MARKET_KIND="real-time"))
        m.refresh(T+120)
        self.assertIn("within configured", m.report("market", T+121))
        self.file.unlink()
        self.assertEqual([m.refresh(T+121) for _ in range(5)], [60, 120, 240, 300, 300])
        self.assertIn("STALE", m.report("price", T+121))
        self.file.write_text(HEAD + line(2))
        self.assertEqual(m.refresh(T+180), 60)
        self.assertEqual(m.failures, 0)
        self.assertIn("23:03 UTC", m.report("market", T+180))

    @patch("bot.providers.build_opener")
    def test_https(self, opener):
        provider = Snapshot("https://example.org/export", "MNQH26")
        opener.return_value.open.side_effect = [TimeoutError(), io.BytesIO((HEAD+line()).encode())]
        with self.assertRaises(ConnectionError):
            provider.history(0, T+60)
        self.assertEqual(len(provider.history(0, T+60)), 1)

    def test_wilder_and_ema(self):
        data = calculate(sample(30))
        self.assertAlmostEqual(data["EMA 9"], 35)
        self.assertAlmostEqual(data["EMA 21"], 29)
        self.assertEqual(data["ATR 14"], 2)
        self.assertEqual(data["RSI 14"], 100)
        self.assertEqual(data["Session VWAP (HLC3 approx.)"], 24.5)
        bars = sample(15) + [Bar(T+900, 20, 21, 19, 20, 2)]
        values = calculate(bars)
        self.assertAlmostEqual(values["RSI 14"], 100*13/17)
        self.assertAlmostEqual(values["ATR 14"], 31/14)
        self.assertAlmostEqual(values["Session VWAP (HLC3 approx.)"], 295/17)

    def test_gaps(self):
        self.assertTrue(all(v is None for v in calculate([]).values()))
        key = "Session VWAP (HLC3 approx.)"
        self.assertIsNone(calculate(sample(20, 0))[key])
        self.assertIsNone(calculate(sample(20)[1:])[key])
        self.assertTrue(all(v is None for v in calculate(sample(20)[:18]+sample(20)[19:]).values()))
        self.assertIn("unavailable", describe_market(None, "market"))

    def test_poll_cancellation(self):
        async def run():
            with patch.object(self.market, "refresh", return_value=15) as refresh:
                with patch("bot.market.asyncio.sleep", side_effect=asyncio.CancelledError) as sleep:
                    with self.assertRaises(asyncio.CancelledError):
                        await self.market.poll()
                    refresh.assert_called_once()
                    sleep.assert_awaited_once_with(15)
        asyncio.run(run())
