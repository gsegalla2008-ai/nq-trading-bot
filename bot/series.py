"""Separate three-session synthetic journal. No input market files or external actions."""
from contextlib import closing
from dataclasses import asdict, replace
import os
import sqlite3

from .account import Carry, Limits, fixtures, check_series
from .backtest import _steps
from .guard import Clock
from .journal import encode
from .quality import Blocked
from .research_config import ResearchConfig


def events(stress):
    if type(stress) is not bool:
        raise Blocked("Specify scenario")
    windows, cfg, limits = fixtures(), ResearchConfig(), Limits()
    dates = check_series(windows, cfg, windows[-1].end)
    state = Carry(limits.starting, limits.starting, limits.daily_loss-limits.daily_buffer)
    losses = 0
    yield ("start", encode(["synthetic-series-v1", stress, asdict(cfg), asdict(limits)]))
    for day, w in zip(dates, windows, strict=True):
        steps = _steps(w, cfg, w.end, stress=stress, carry=state, guard=(limits, losses))
        current = next(steps)
        clock = Clock(w.bars[0].ts+60)
        while True:
            close = current.next_open+60
            clock.accept(close, close, True)
            try:
                current = next(steps)
            except StopIteration as done:
                result = done.value
                break
            yield ("minute", encode([str(day), close, asdict(state), asdict(current)]))
        if (result.kind != "synthetic" or sum(t.net_cents for t in result.trades) != result.net
                or len({t.entered for t in result.trades}) != len(result.trades)
                or any(t.side*(t.entry_ticks-t.stop_ticks) <= 0 for t in result.trades)):
            raise Blocked("Unreconciled result")
        for trade in result.trades:
            losses = losses+1 if trade.net_cents < 0 else 0
        state = replace(state, balance=state.balance+result.net, high_water=state.balance+result.peak)
        yield ("close", encode([str(day), close, asdict(state), asdict(result), losses]))
        if result.account_halt or losses >= 2:
            yield ("halt", encode(["account risk lock", losses, asdict(state)]))
            return
    yield ("complete", encode(asdict(state)))


def record(path, stress=False, *, cancelled=lambda: False):
    if path.suffix != ".sqlite3" or type(stress) is not bool:
        raise Blocked("New synthetic file and explicit scenario required")
    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("CREATE TABLE synthetic(seq INTEGER PRIMARY KEY, kind TEXT, payload TEXT)")
        try:
            for i, (kind, data) in enumerate(events(stress)):
                if cancelled() is not False:
                    raise Blocked("Emergency stop")
                with db:
                    db.execute("INSERT INTO synthetic VALUES(?,?,?)", (i, kind, data))
        except BaseException:
            with db:
                db.execute("INSERT INTO synthetic(kind) VALUES('STOP')")
            raise


def verify(path, stress=False):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise Blocked("Expected private series file")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("SELECT type FROM sqlite_master WHERE name='synthetic'").fetchone() != ("table",):
            raise Blocked("Wrong journal")
        rows = db.execute("SELECT seq,kind,payload FROM synthetic ORDER BY seq LIMIT 200")
        for i, (kind, data) in enumerate(events(stress)):
            if rows.fetchone() != (i, kind, data):
                raise Blocked("Interrupted or divergent series. No recovery or assumed exit.")
        if rows.fetchone() is not None or kind not in ("halt", "complete"):
            raise Blocked("Unexpected event after terminal state")
        return kind, data


def summary():
    import json
    lines = ["SYNTHETIC | isolated default rehearsal, no database writes or orders"]
    for stress in (False, True):
        for kind, data in events(stress):
            if kind in ("halt", "complete"):
                state = json.loads(data)
                balance = (state[-1] if kind == "halt" else state)["balance"]
                lines.append(f"{'Stress' if stress else 'Normal'} {kind}, net USD "
                             f"{(balance-Limits().starting)/100:.2f}")
    return "\n".join(lines+["Two-loss lock. Operational dollar protection unavailable. Forward disabled."])


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    p = argparse.ArgumentParser()
    p.add_argument("file", type=Path)
    p.add_argument("--stress", action="store_true")
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not args.verify:
        record(args.file, args.stress)
    print("SYNTHETIC ONLY | cents", *verify(args.file, args.stress))
