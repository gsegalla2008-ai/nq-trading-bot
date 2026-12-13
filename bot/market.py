"""Read-only data plane. No dependency on strategies or execution."""
import asyncio
import csv
import hashlib
import logging
import sqlite3
import time
from contextlib import closing
from dataclasses import astuple
from pathlib import Path

from .indicators import calculate
from .providers import Bar, Provider, Snapshot
from .sessions import describe, session, stamp


class Cache:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS bars(
                feed TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v INTEGER,
                PRIMARY KEY(feed,ts)) WITHOUT ROWID""")

    def save(self, feed, bars):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany("""INSERT INTO bars VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(feed,ts) DO UPDATE SET o=excluded.o,h=excluded.h,
                l=excluded.l,c=excluded.c,v=excluded.v
                WHERE (o,h,l,c,v) != (excluded.o,excluded.h,excluded.l,excluded.c,excluded.v)""",
                           ((feed, *astuple(b)) for b in bars))

    def recent(self, feed, end, summary=False):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            bars = [Bar(*row) for row in db.execute(
                "SELECT ts,o,h,l,c,v FROM bars WHERE feed=? AND ts<=? ORDER BY ts DESC LIMIT 1440",
                (feed, end - 60))]
            stats = None
            if summary:
                stats = db.execute("SELECT COUNT(*),MIN(ts) FROM bars WHERE feed=? AND ts<=?",
                                   (feed, end - 60)).fetchone()
            return bars[::-1], stats

    def history(self, feed, start, end):
        with closing(sqlite3.connect(self.path)) as db:
            return [Bar(*row) for row in db.execute(
                "SELECT ts,o,h,l,c,v FROM bars WHERE feed=? AND ts>=? AND ts+60<=? ORDER BY ts",
                (feed, start, end))]


class Market:
    def __init__(self, cache, provider: Provider, feed, contract, kind, delay, interval, tolerance):
        self.cache, self.provider, self.feed = cache, provider, feed
        self.contract, self.kind, self.delay = contract, kind, delay
        self.interval, self.tolerance = interval, tolerance
        self.health = "awaiting refresh"
        self.failures = 0

    @classmethod
    def configure(cls, root, env):
        source = env.get("MARKET_SOURCE", "").strip()
        if not source:
            return None
        contract = env.get("MARKET_CONTRACT", "")
        kind = env.get("MARKET_KIND", "historical")
        delay = int(env.get("MARKET_DELAY_SECONDS", "0"))
        interval = int(env.get("MARKET_REFRESH_SECONDS", "60"))
        tolerance = int(env.get("MARKET_MAX_AGE_SECONDS", "150"))
        if kind not in ("historical", "delayed", "real-time"):
            raise ValueError("Invalid market kind")
        if not 0 <= delay <= 86400 or (kind == "delayed") != (delay > 0):
            raise ValueError("Specify a positive delay only for delayed data")
        if not 10 <= interval <= 86400 or not 1 <= tolerance <= 3600:
            raise ValueError("Invalid refresh or freshness interval")
        if not source.startswith("https://") and ":" not in source:
            source = str(root / Path(source).expanduser())
        provider = Snapshot(source, contract)
        identity = repr((source, contract, kind, delay)).encode()
        feed = hashlib.sha256(identity).hexdigest()
        return cls(Cache(root / "market.sqlite3"), provider, feed, contract, kind,
                   delay, interval, tolerance)

    def refresh(self, now):
        try:
            cutoff = now - self.delay
            bars = self.provider.history(0, cutoff)
            if not bars:
                raise ValueError("No complete bars")
            self.cache.save(self.feed, bars)
        except (ValueError, OverflowError, csv.Error, OSError, sqlite3.Error) as exc:
            self.failures = min(self.failures + 1, 6)
            wait = min(self.interval * 2**(self.failures - 1), max(300, self.interval))
            self.health = f"refresh failed ({type(exc).__name__}), retry in {wait}s"
            logging.warning("Market %s", self.health)
            return wait
        self.health = "snapshot loaded"
        self.failures = 0
        return self.interval

    async def poll(self):
        while True:
            wait = await asyncio.to_thread(self.refresh, int(time.time()))
            await asyncio.sleep(wait)

    def report(self, command, now):
        cutoff = now - self.delay
        bars, stats = self.cache.recent(self.feed, cutoff, command == "market")
        label = f"{self.contract} CME 1m | configured {self.kind}"
        if self.delay:
            label += f" ({self.delay}s delay)"
        if not bars:
            return f"{label} | unavailable | {self.health}"
        last = bars[-1]
        end = last.ts + 60
        age = now - end
        if self.kind == "historical":
            state = "historical only"
        elif self.health != "snapshot loaded" or age - self.delay > self.tolerance:
            state = "STALE / cached only"
        elif session(now)[1] is None or session(now)[1] != session(last.ts)[1]:
            state = "previous session / cached only"
        else:
            state = "within configured age limit"
        title = f"{label} | {state}\nBar ended {stamp(end)} ({age}s ago) | {self.health}"
        if command == "market":
            return f"{title}\n{stats[0]} cached bars from {stamp(stats[1])}. Refresh {self.interval}s."
        if command == "price":
            return f"{title}\nLast completed close: {last.close:.2f} points."
        values = calculate(bars)
        return title + "\n" + "\n".join(
            f"{name}: {value:.2f}" if value is not None else f"{name}: unavailable"
            for name, value in values.items())


def describe_market(market, command):
    now = int(time.time())
    if command == "session":
        return describe(now)
    if market is None:
        return "NQ/MNQ data unavailable. No licensed source configured."
    try:
        return market.report(command, now)
    except sqlite3.Error:
        return "Market cache unavailable."
