"""Transactional simulation risk only. No broker, price source or entry scheduler."""
from dataclasses import dataclass
from hashlib import sha256
import json
import time

from .account import Limits
from .research_config import ResearchConfig
from .sessions import session

CFG = ResearchConfig()
DAILY = Limits().daily_loss - Limits().daily_buffer
TRAIL = CFG.ceiling
BUDGET = CFG.risk_cents
# Integer USD cents. Stress round trip: two $2.50 fees and six ticks.
TICKS = {"MNQ": 50, "NQ": 500}


@dataclass
class Risk:
    seq: int = 0
    stamp: int = 0
    start: int = 0
    opening: int = 0
    realized: int = 0
    equity: int = 0
    peak: int = 0
    losses: int = 0
    entries: int = 0
    daily: bool = False
    lock: str = ""
    position: int = 0
    reserve: int = 0
    stop: int = 0
    ledger: str = ""


def fingerprint(db):
    h = sha256()
    for row in db.execute("SELECT id,symbol,side,qty,entry,exit,opened,closed FROM trades ORDER BY id"):
        h.update(json.dumps(tuple(row)).encode())
    return h.hexdigest()


def save(db, r):
    if r.lock or r.daily:
        db.execute("UPDATE control SET state='paused' WHERE state='running'")
    r.ledger = fingerprint(db)
    data = json.dumps(vars(r), sort_keys=True)
    db.execute("INSERT OR REPLACE INTO monetary_v1 VALUES(1,?,?)",
               (data, sha256(data.encode()).hexdigest()))


def initialize(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='monetary_v1'").fetchone():
        if db.execute("PRAGMA user_version").fetchone()[0]:
            raise PermissionError("Unknown or missing risk journal")
        db.execute("CREATE TABLE monetary_v1(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT, digest TEXT)")
        db.execute("PRAGMA user_version=801")
        legacy = db.execute("SELECT 1 FROM trades LIMIT 1").fetchone()
        save(db, Risk(lock="legacy reconciliation required" if legacy else ""))
    r = read(db)
    if r.position:
        r.lock = "restart with exposure"
        save(db, r)


def read(db):
    if db.execute("PRAGMA user_version").fetchone()[0] != 801:
        raise PermissionError("Missing monetary guard")
    row = db.execute("SELECT data,digest FROM monetary_v1 WHERE id=1").fetchone()
    if not row or type(row[0]) is not str or sha256(row[0].encode()).hexdigest() != row[1]:
        raise PermissionError("Corrupt risk journal")
    data = json.loads(row[0])
    if data.keys() != vars(Risk()).keys() or any(type(data[k]) is not type(v) for k,v in vars(Risk()).items()):
        raise PermissionError("Malformed risk journal")
    r = Risk(**data)
    if r.ledger != fingerprint(db):
        raise PermissionError("Unreconciled ledger")
    return r


def describe(db):
    try:
        r = read(db)
    except (ValueError, PermissionError):
        return "BLOCKED: risk journal requires reconciliation."
    label = r.lock or ("daily lock" if r.daily else "no recorded breach")
    return (f"Simulation only, USD cents accounted. {label}. "
            f"Last session P&L ${(r.equity-r.opening)/100:.2f}, "
            f"trailing DD ${(r.peak-r.equity)/100:.2f}, losses {r.losses}/2, "
            f"entry reserve ${r.reserve/100:.2f}. Caps USD "
            f"{BUDGET/100:.2f}/{DAILY/100:.2f}/{TRAIL/100:.2f} per entry/day/trailing. "
            "Marks require explicit input. Forward paper disabled.")


def apply(store, limits, action, seq, stamp, tick, *, symbol=None, side=None,
          distance=None, trade_id=None, connected=True):
    """One explicit synthetic event. Serialize admission, simulated fills and risk state."""
    with store.transaction() as db:
        r = read(db)
        now = int(time.time())
        if action not in ("enter", "mark", "close"):
            raise ValueError("Unknown event")
        if action == "enter" and store.state(db) != "running":
            raise PermissionError("Simulation stopped")
        if store.state(db) == "shutdown":
            raise PermissionError("Emergency shutdown")
        valid = (type(seq) is int and seq == r.seq+1 and type(stamp) is int
                 and 0 <= now-stamp < 60 and stamp > r.stamp and connected is True
                 and type(tick) is int and 0 < tick < 2**31)
        start = session(stamp)[1] if valid else None
        if action in ("mark", "close") and (type(trade_id) is not int or not r.position or trade_id != r.position):
            r.lock = "unmatched position"
            save(db, r)
        elif start is None:
            r.lock = "invalid clock, sequence, price or connection"
            save(db, r)
        else:
            if r.position and (start != r.start or stamp-r.stamp > 60):
                r.lock = "exposure across gap"
            if action == "enter":
                if r.lock or r.position or r.losses >= 2:
                    raise PermissionError("Account locked or exposed")
                if (symbol not in TICKS or side not in ("long", "short")
                        or type(distance) is not int or distance < CFG.min_stop_ticks):
                    raise ValueError("Explicit instrument, direction and protective distance required")
                if start != r.start:
                    r.start, r.opening, r.daily, r.entries = start, r.realized, False, 0
                limits.check(*store.usage(db), 1)
                reserve = (2*distance+6)*TICKS[symbol]+500
                stop = tick-distance if side == "long" else tick+distance
                if (r.daily or not 0 < stop < 2**31 or r.entries >= min(limits.entries, CFG.max_entries)
                        or reserve > BUDGET or r.peak-r.realized+reserve >= TRAIL
                        or r.opening-r.realized+reserve >= DAILY):
                    raise PermissionError("Monetary or session cap")
                r.stop, r.reserve = stop, reserve
                r.position = db.execute("INSERT INTO trades(symbol,side,qty,entry) VALUES(?,?,1,?)",
                                        (symbol, side, tick)).lastrowid
                r.entries += 1
                r.equity = r.realized-500-6*TICKS[symbol]
            else:
                symbol, side, entry = db.execute(
                    "SELECT symbol,side,entry FROM trades WHERE id=? AND exit IS NULL", (trade_id,)).fetchone()
                sign = 1 if side == "long" else -1
                pnl = ((tick-entry)*sign-6)*TICKS[symbol]-500
                r.equity = r.realized+pnl
                if action == "mark" and (tick-r.stop)*sign <= 0:
                    r.lock = "stop touched, exit unconfirmed"
                if action == "close":
                    db.execute("UPDATE trades SET exit=?,closed=CURRENT_TIMESTAMP WHERE id=?", (tick,trade_id))
                    r.realized = r.equity
                    r.losses = r.losses+1 if pnl < 0 else 0
                    r.position = r.reserve = r.stop = 0
            r.peak = max(r.peak, r.equity)
            r.daily |= r.opening-r.equity >= DAILY
            if r.peak-r.equity >= TRAIL:
                r.lock = "trailing drawdown"
            elif r.losses >= 2:
                r.lock = "loss streak"
            r.stamp, r.seq = stamp, seq
            save(db, r)
            return r
    raise PermissionError("Unreliable event. Persistent lock.")
