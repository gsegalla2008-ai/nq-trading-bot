"""Private, read-only FinzData daily research. Never join across futures rolls."""
import asyncio
import csv
import io
import logging
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import astuple, dataclass
from datetime import date, datetime, timedelta
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from .indicators import trend
from .providers import NoRedirect, price
from .sessions import CT, stamp

ROOTS = ("NQ", "MNQ")
ENDPOINT = "https://api.finzdata.com/v1/futures/daily"
LIMIT = 256 * 1024
WINDOW = timedelta(days=29)


@dataclass(frozen=True)
class DailyBar:
    day: date
    contract: str
    open: float
    high: float
    low: float
    close: float
    volume: int


def quarter(root, code, day):
    match = re.fullmatch(root + r"([HMUZ])([0-9]{2})", code)
    if not match:
        raise ValueError("Missing or mismatched outright")
    year = 2000 + int(match[2])
    month = 3 * ("HMUZ".index(match[1]) + 1)
    distance = 12 * (year - day.year) + month - day.month
    if not 0 <= distance <= 3:
        raise ValueError("Implausible active quarter")
    return year, month


def parse_daily(data, root, today):
    if root not in ROOTS or len(data) > LIMIT:
        raise ValueError("Unexpected response")
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    names = [name.strip().lower() for name in reader.fieldnames or []]
    reader.fieldnames = names
    if len(set(names)) != len(names) or not {"contract", "open", "high", "low", "close",
                                           "volume"}.issubset(names):
        raise ValueError("Missing columns")
    bars = {}
    for row in reader:
        if None in row or None in row.values() or row.get("root", root).lstrip("/") != root:
            raise ValueError("Invalid daily record")
        day = date.fromisoformat(row.get("date") or row.get("trade_date") or "")
        if day > today or day < today - WINDOW:
            raise ValueError("Outside requested daily window")
        # Never assume today's daily bar has settled.
        if day == today:
            continue
        if day.weekday() > 4:
            raise ValueError("Expected CME trade date")
        code = row["contract"].removeprefix("/")
        quarter(root, code, day)
        o, h, low, c = (price(row[key]) for key in ("open", "high", "low", "close"))
        if not low <= min(o, c) <= max(o, c) <= h:
            raise ValueError("Invalid daily range")
        if not re.fullmatch(r"[0-9]{1,12}", row["volume"]):
            raise ValueError("Invalid daily volume")
        bar = DailyBar(day, code, o, h, low, c, int(row["volume"]))
        if bars.setdefault(day, bar) != bar:
            raise ValueError("Conflicting daily records")
    if not bars:
        raise ValueError("No previous sessions")
    result = [bars[d] for d in sorted(bars)]
    for prev, cur in zip(result, result[1:]):
        if quarter(root, prev.contract, prev.day) > quarter(root, cur.contract, cur.day):
            raise ValueError("Reversed contract roll")
    return result


class FinzData:
    def __init__(self, key):
        self._key = key

    def history(self, root, today):
        if root not in ROOTS:
            raise ValueError("Unsupported root")
        args = urlencode(dict(root=root, continuous="true", adjust="none", format="csv",
                              start=today - WINDOW, end=today))
        request = Request(ENDPOINT + "?" + args, headers={"X-API-Key": self._key})
        with build_opener(NoRedirect).open(request, timeout=12) as response:
            return parse_daily(response.read(LIMIT + 1), root, today)


def active_segment(bars):
    """Stop at a contract change or any missing weekday, including holidays."""
    tail = []
    for bar in reversed(bars):
        if tail:
            step = 3 if bar.day.weekday() == 4 else 1
            if tail[-1].contract != bar.contract or (tail[-1].day - bar.day).days != step:
                break
        tail.append(bar)
    return tail[::-1]


class DailyHistory:
    def __init__(self, path, provider):
        self.path = path
        self.provider = provider
        self.errors = {}
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS finz_daily(
                root TEXT, day TEXT, contract TEXT, o REAL, h REAL, l REAL, c REAL,
                volume INTEGER, fetched INTEGER, PRIMARY KEY(root,day)) WITHOUT ROWID""")

    @classmethod
    def configure(cls, root, env, users):
        key = env.get("FINZDATA_API_KEY", "").strip()
        if not key or len(users) != 1:
            return None
        return cls(root / "market.sqlite3", FinzData(key))

    def refresh(self, now):
        today = datetime.fromtimestamp(now, CT).date()
        for root in ROOTS:
            try:
                bars = self.provider.history(root, today)
                with closing(sqlite3.connect(self.path)) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    last = db.execute("SELECT MAX(day) FROM finz_daily WHERE root=?", (root,)).fetchone()[0]
                    if last and bars[-1].day.isoformat() < last:
                        raise ValueError("Older snapshot")
                    # Each response is the full rolling window, including roll corrections.
                    db.execute("DELETE FROM finz_daily WHERE root=?", (root,))
                    db.executemany("INSERT INTO finz_daily VALUES(?,?,?,?,?,?,?,?,?)",
                                   ((root, b.day.isoformat(), *astuple(b)[1:], now) for b in bars))
                self.errors.pop(root, None)
            except (HTTPException, OSError, ValueError, csv.Error, sqlite3.Error) as exc:
                reason = f"HTTP {exc.code}" if isinstance(exc, HTTPError) else type(exc).__name__
                if isinstance(exc, ValueError):
                    reason = "invalid or empty daily response"
                self.errors[root] = reason
                logging.warning("FinzData %s refresh failed (%s)", root, reason)
        return 3600 if self.errors else 21600

    async def poll(self):
        while True:
            delay = await asyncio.to_thread(self.refresh, int(time.time()))
            await asyncio.sleep(delay)

    def history(self, root, today):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""SELECT day,contract,o,h,l,c,volume,fetched FROM finz_daily
                WHERE root=? AND day>=? AND day<? ORDER BY day""",
                (root, (today-WINDOW).isoformat(), today.isoformat())).fetchall()
        return [DailyBar(date.fromisoformat(r[0]), *r[1:-1]) for r in rows], rows[-1][-1] if rows else None

    def report(self, indicators=False, now=None):
        now = int(time.time()) if now is None else now
        today = datetime.fromtimestamp(now, CT).date()
        lines = ["FinzData | historical daily | unadjusted active contracts | never live"]
        for root in ROOTS:
            try:
                bars, fetched = self.history(root, today)
            except sqlite3.Error:
                lines.append(f"{root}: local daily cache unavailable.")
                continue
            error = self.errors.get(root)
            if error:
                lines.append(f"{root} refresh failed ({error}).")
            if not bars:
                lines.append(f"{root}: unavailable, no cached sessions.")
                continue
            age = (today - bars[-1].day).days
            state = "STALE / cache" if error or age > 4 or not 0 <= now-fetched <= 86400 else "recent history"
            lines.append(f"{root}: {len(bars)} sessions {bars[0].day} to {bars[-1].day} CT "
                         f"({age}d old). {state}. Fetched {stamp(fetched)}.")
            lines.append("Active " + bars[0].contract + "".join(
                f" → {b.contract} on {b.day}" for a, b in zip(bars, bars[1:]) if a.contract != b.contract))
            if indicators:
                tail = active_segment(bars)
                lines.append(f"{len(tail)} consecutive sessions on {tail[-1].contract}")
                lines.extend(f"{k}: {v:.2f}" if v is not None else f"{k}: unavailable"
                             for k, v in trend(tail).items())
        if indicators:
            lines.append("Session VWAP requires intraday data.")
        return "\n".join(lines)
