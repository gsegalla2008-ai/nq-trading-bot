"""Private, read-only HFD November pack audit. Never return prices or orders."""
from collections import Counter
import csv
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZipFile

from .quality import Blocked
from .sessions import session

PACK = "es-nq-tick-sample-2026-11-09"
PIN = "0393ec579d453d016b5a838392349a0e6f21f3ddd211f3e7c24bb5c8cb63fc72"
START = 1794182400


def require(condition):
    if not condition:
        raise Blocked("Dated sample failed integrity or reconciliation checks.")


def reconcile(ticks, bars, totals):
    groups = {}
    previous = -1
    for ns, price, volume, count, symbol, exchange in ticks:
        minute = ns//60_000_000_000*60
        require(previous <= ns and START <= minute < START+86400 and
                symbol == "NQZ6" and exchange == "CME" and volume > 0 and count > 0
                and 0 < price < 10**7 and (price*4) % 1 == 0)
        previous = ns
        row = groups.setdefault(minute, [price, price, price, price, 0, 0, 0])
        row[1] = max(row[1], price)
        row[2] = min(row[2], price)
        row[3] = price
        row[4] += volume
        row[5] += count
        row[6] += 1
    coverage = Counter()
    for (minute, row), bar, total in zip(groups.items(), bars, totals, strict=True):
        require(bar[0] == minute*10**9 and list(bar[1:]) == row[:6])
        require(total == (minute, row[6], row[4], row[5]))
        start = session(minute)[1]
        require(start is not None)
        coverage[start] += 1
    return tuple(coverage.values())


def audit(path):
    from datetime import datetime
    import pyarrow.parquet as pq

    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 16*1024**2)
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == PIN)
    with ZipFile(BytesIO(raw)) as z:
        def rows(name, columns):
            with pq.ParquetFile(BytesIO(z.read(PACK+"/"+name))) as f:
                require(str(f.schema_arrow.field("ts").type) == "timestamp[ns, tz=UTC]")
                for batch in f.iter_batches(columns=columns, use_threads=False):
                    yield from zip(batch.column(0).cast("int64").to_pylist(),
                                   *(col.to_pylist() for col in batch.columns[1:]), strict=True)

        ticks = rows("NQZ6_2026-11-09_ticks.parquet",
                     ["ts", "price", "volume", "trade_count", "symbol", "exchange"])
        bars = rows("NQ_2026-11-09_1m.parquet",
                    ["ts", "open", "high", "low", "close", "volume", "trade_count"])
        reader = csv.DictReader(StringIO(z.read(PACK+"/NQZ6_2026-11-09_minute_volume.csv").decode()))
        def totals():
            for r in reader:
                ts = datetime.fromisoformat(r["minute_utc"])
                require(ts.tzinfo is not None and ts.utcoffset().total_seconds() == 0)
                yield (int(ts.timestamp()), int(r["records"]), int(r["volume"]), int(r["trade_count"]))
        coverage = reconcile(ticks, bars, totals())
        require(coverage == (1320, 60))
        return f"NQZ6 historical | {sum(coverage)} minutes reconciled | {coverage} across two incomplete sessions. Account blocked."


if __name__ == "__main__":
    try:
        print(audit(Path.home()/"Downloads"/(PACK+".zip")))
    except Exception:
        raise SystemExit("NQZ6 sample missing or failed verification. No replay.") from None
