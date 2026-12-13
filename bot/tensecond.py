"""Private offline diagnostics for one adjusted MNQ sample. No export or fills."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import NamedTuple

from .quality import Blocked
from .research_config import ResearchConfig
from .strategy import walk

NAME = "cme.mnq.bars.10s.2026-11.parquet"
PIN = "3c85895ac3ece6e264490f3d7302b72df6a33722ae0d25c8c78192e01e76427b"


class Adjusted(NamedTuple):
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: int
    trades: int


def schedule():
    # Fixed November CST sample, excluding the unobserved Nov 30 session.
    for day in range(2, 28):
        at = datetime(2026, 11, day, 0, tzinfo=timezone.utc)
        if at.weekday() < 5:
            yield day, int(at.timestamp())-3600, {26: 1140, 27: 1155}.get(day, 1380)


def minute(rows, start):
    if len(rows) != 6 or start % 60:
        raise Blocked("Incomplete minute")
    for i, b in enumerate(rows):
        if (b.ts != start+i*10 or not all(map(isfinite, b[1:5]))
                or not 0 < b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high
                or not 0 < b.trades <= b.volume):
            raise Blocked("Invalid adjusted interval")
    return Adjusted(start, rows[0].open, max(b.high for b in rows), min(b.low for b in rows),
                    rows[-1].close, sum(b.volume for b in rows), sum(b.trades for b in rows))


def order(rows, side, distance):
    entry = rows[0].open
    for b in rows:
        up, down = b.high >= entry+distance, b.low <= entry-distance
        if up and down:
            return "unresolved"
        if up or down:
            return "adverse" if up != (side == 1) else "favorable"
    raise Blocked("Inconsistent touches")


def audit(*, inspect_day=None):
    import pyarrow as pa
    import pyarrow.parquet as pq
    path = Path.home() / "Downloads" / NAME
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 32_000_000:
        raise Blocked("Local November sample missing or unsafe")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise Blocked("Unreviewed sample")
    t = pq.read_table(pa.BufferReader(raw))
    if (t.column_names != "ts open high low close volume trade_count".split()
            or t.schema.types != [pa.timestamp("ns", tz="UTC")]+[pa.float64()]*4+[pa.uint32()]*2
            or any(c.null_count for c in t.columns)):
        raise Blocked("Schema or null error")
    times = t[0].cast(pa.int64()).to_pylist()
    if any(v % 10_000_000_000 for v in times):
        raise Blocked("Off-grid timestamp")
    rows = [Adjusted(v//10**9, *rest) for v, *rest in zip(times, *(c.to_pylist() for c in t.columns[1:]))]
    cfg, stats, cursor = ResearchConfig(), Counter(), 0
    for day, start, count in schedule():
        bars = [minute(rows[cursor+i*6:cursor+i*6+6], start+60*i) for i in range(count)]
        stats["minutes"] += count
        bad = sum(b.volume > cfg.max_volume or
                  (max(a.close, b.high)-min(a.close, b.low))*10000 > a.close*cfg.max_move_bps
                  for a, b in zip([bars[0]]+bars[:-1], bars))
        stats["flags"] += bad
        if day < 26 and not bad:
            stats["regular"] += 1
            if inspect_day is not None:
                inspect_day(day, bars, rows[cursor:cursor+count*6])
            for i, s in enumerate(walk(bars, cfg)):
                j = i+1+cfg.latency_bars
                if not s or not s.direction or j >= count-1:
                    continue
                stats["long" if s.direction == 1 else "short"] += 1
                d = max(cfg.min_stop_ticks/4, s.atr*cfg.stop_atr_pct/100)
                b = bars[j]
                if b.high >= b.open+d and b.low <= b.open-d:
                    k = cursor+6*j
                    stats["both"] += 1
                    stats[order(rows[k:k+6], s.direction, d)] += 1
        cursor += count*6
    if cursor != len(rows):
        raise Blocked("Unexpected coverage")
    return stats


def report():
    try:
        s = audit()
    except (OSError, Blocked, ImportError, ValueError):
        return "ADJUSTED HISTORICAL MNQ | blocked. Verify local November file and PyArrow."
    return (f"ADJUSTED HISTORICAL MNQ | Nov 2–27 trade dates, 2026. {s['minutes']} minutes, "
            f"{s['regular']} regular sessions screened, two short days excluded, {s['flags']} flags. "
            f"Overlapping default probes long {s['long']}, short {s['short']}. "
            f"Both levels in 1m {s['both']}, 10s adverse first {s['adverse']}, "
            f"favorable first {s['favorable']}, unresolved {s['unresolved']}. "
            "No contract identity, fills or P&L. November 30 absent.")


if __name__ == "__main__":
    print(report())
