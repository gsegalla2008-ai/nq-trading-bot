"""Private, read-only MarketParquet April 2026 sample. No cache or extraction."""
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from math import isfinite
from pathlib import Path
from stat import S_ISLNK
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
from zoneinfo import ZoneInfo

from .quality import Blocked
from .sessions import session

ET = ZoneInfo("America/New_York")
DAYS = tuple(date(2026, 4, d) for d in range(6, 11))
ROOTS = ("NQ", "MNQ")
COLUMNS = ("timestamp", "symbol", "asset_type", "open", "high", "low", "close", "volume")
MINUTES = 1380
LABEL = "ADJUSTED HISTORICAL RESEARCH ONLY"
# Local sample fingerprints in date order. Review any new revision before parsing.
PINS = (
    "083ac789d324f1ea390cdac408861f1ba7a76bf0b2ec75237bee1bc35b659a04",
    "0730d045cc5e07a1cd71891ee69eada17047e1440fba01f165950d81361d7926",
    "475212690e7973cd44680b2f4c2e65d0b6a853fffa04c95d754b898c5733c24b",
    "4514952742ce7bbae027d2a680798bf7a715b1d5594d18501c40eacad9f4e9ce",
    "b21862b85fcef3b7e711a8898f42a1cc7f76c544f52cc6b37de6d858a26b8599",
)
MAX_FILE = 2 * 1024 * 1024


@dataclass(frozen=True)
class AdjustedBar:
    # Separate type. The outright replay rejects this even if prices are on-grid.
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass(frozen=True)
class SampleDay:
    root: str
    day: date
    bars: tuple[AdjustedBar, ...]
    missing: int
    duplicates: int
    issues: tuple[str, ...]


def member(day):
    return f"by_date/futures_1min/{day.isoformat()}.parquet"


def payloads(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 * MAX_FILE:
        raise Blocked("Expected a regular local sample ZIP up to 32 MiB.")
    with ZipFile(path) as archive:
        entries = archive.infolist()
        names = {i.filename for i in entries}
        if len(names) != len(entries) or len(entries) > 64:
            raise Blocked("Duplicate or excessive ZIP members.")
        for item in entries:
            parts = item.filename.split("/")
            if (".." in parts or parts[0] == "" or "\\" in item.filename or ":" in item.filename
                    or S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1
                    or item.compress_type not in (ZIP_DEFLATED, ZIP_STORED)
                    or item.file_size > MAX_FILE):
                raise Blocked("Unsafe or oversized ZIP member.")
        expected = {member(day) for day in DAYS}
        if {n for n in names if n.startswith("by_date/futures_1min/") and not n.endswith("/")} != expected:
            raise Blocked("Expected exactly five April 6–10 one-minute files.")
        for day in DAYS:
            with archive.open(member(day)) as stream:
                data = stream.read(MAX_FILE+1)
            if not data or len(data) > MAX_FILE:
                raise Blocked("Empty or oversized Parquet file.")
            yield day, data


def decode(data):
    import pyarrow as pa
    import pyarrow.parquet as pq

    with pq.ParquetFile(BytesIO(data), thrift_string_size_limit=100000,
                        thrift_container_size_limit=10000, page_checksum_verification=True) as file:
        meta = file.metadata
        if not (1 <= meta.num_rows <= 20000 and 1 <= meta.num_row_groups <= 16):
            raise Blocked("Unexpected Parquet dimensions.")
        if sum(meta.row_group(i).total_byte_size for i in range(meta.num_row_groups)) > 16*MAX_FILE:
            raise Blocked("Oversized Parquet row groups.")
        for i in range(meta.num_row_groups):
            group = meta.row_group(i)
            if any(group.column(j).file_path for j in range(group.num_columns)):
                raise Blocked("External column references refused.")
        schema = file.schema_arrow
        types = [pa.timestamp("us"), pa.string(), pa.string()] + [pa.float64()]*5
        if (schema.names != list(COLUMNS) or schema.types[0] != types[0]
                or any(t not in (pa.string(), pa.large_string()) for t in schema.types[1:3])
                or schema.types[3:] != types[3:]):
            raise Blocked("Unrecognized MarketParquet schema.")
        return file.read(use_threads=False).to_pydict()


def collect(day, table, buckets):
    if tuple(table) != COLUMNS:
        raise Blocked("Invalid columns.")
    previous = {}
    seen = set()
    for ts, root, asset, o, h, low, c, volume in zip(*(table[n] for n in COLUMNS), strict=True):
        if not isinstance(root, str) or not root:
            raise Blocked("Missing symbol.")
        if root not in ROOTS:
            continue
        if (asset != "Futures" or type(ts) is not datetime or ts.tzinfo is not None
                or ts.date() != day or ts.second or ts.microsecond):
            raise Blocked("Unexpected asset, date or timestamp. Expected naive Eastern minute opens.")
        # Files are civil dates. Group by exchange session only after Eastern -> UTC.
        utc = ts.replace(tzinfo=ET).astimezone(timezone.utc)
        sec = int(utc.timestamp())
        start = session(sec)[1]
        if start is None:
            raise Blocked("Off-session bar, including the maintenance break.")
        slot = (root, start)
        bars, issues, duplicates = buckets.setdefault(slot, ({}, set(), []))
        if sec in bars:
            duplicates.append(sec)
            issues.add("duplicates")
        if sec < previous.get(root, 0):
            issues.add("unordered")
        previous[root] = sec
        seen.add(root)
        if (any(type(x) is not float or not isfinite(x) or not 0 < x < 10000000
                for x in (o, h, low, c)) or not low <= min(o, c) <= max(o, c) <= h
                or type(volume) is not float or not isfinite(volume)
                or not volume.is_integer() or not 0 < volume <= 10**12):
            issues.add("invalid OHLCV")
            continue
        bars[sec] = AdjustedBar(sec, o, h, low, c, int(volume))
    if seen != set(ROOTS):
        raise Blocked("One-minute file missing NQ or MNQ.")


def start_of(day):
    return int(datetime.combine(day-timedelta(days=1), time(18), ET).timestamp())


def inspect_day(root, day, bucket, cfg):
    entries, flags, duplicates = bucket
    issues = set(flags)
    start = start_of(day)
    bars = tuple(entries[t] for t in sorted(entries))
    expected = range(start, start+60*MINUTES, 60)
    missing = sum(t not in entries for t in expected)
    if missing:
        boundary = day == DAYS[0] and all(t not in entries for t in expected[:360])
        if boundary:
            issues.add("incomplete sample boundary (Sunday outside ZIP)")
        if not boundary or missing > 360:
            issues.add("missing minutes within coverage")
    if len(entries) + missing != MINUTES:
        issues.add("session boundary")
    if len(bars) < cfg.warmup + cfg.latency_bars + 3:
        issues.add("short history")
    if bars and all(b.close == bars[0].close for b in bars):
        issues.add("flat prices")
    previous = None
    for b in bars:
        if b.volume > cfg.max_volume:
            issues.add("volume outlier")
        ref = previous.close if previous and b.ts-previous.ts == 60 else b.open
        if (max(b.high, ref)-min(b.low, ref))*10000 > ref*cfg.max_move_bps:
            issues.add("unverified move limit " + datetime.fromtimestamp(b.ts, ET).strftime("%m-%d %H:%M ET"))
        previous = b
    return SampleDay(root, day, bars, missing, len(duplicates), tuple(sorted(issues)))


def load(path, cfg):
    buckets = {}
    digest = sha256()
    try:
        for pin, (day, data) in zip(PINS, payloads(Path(path)), strict=True):
            if sha256(data).hexdigest() != pin:
                raise Blocked("Sample changed. Review minute files before use.")
            digest.update(sha256(data).digest())
            collect(day, decode(data), buckets)
    except Blocked:
        raise
    except ImportError:
        raise Blocked("Install the project's PyArrow dependency.") from None
    except Exception:
        raise Blocked("Unreadable ZIP or invalid Parquet. No cache fallback.") from None
    days = [inspect_day(root, day, buckets.get((root, start_of(day)), ({}, set(), [])), cfg)
            for root in ROOTS for day in DAYS]
    return corroborate(days, cfg), digest.hexdigest()[:12]


def corroborate(days, cfg):
    """Review-only annotation for the documented announcement in the pinned sample."""
    event = int(datetime(2026, 4, 7, 18, 32, tzinfo=ET).timestamp())
    issue = "unverified move limit 04-07 18:32 ET"
    pair = [d for d in days if d.day == date(2026, 4, 8)]
    if len(pair) != 2 or {d.root for d in pair} != set(ROOTS):
        return days
    moves = []
    for day in pair:
        if (issue not in day.issues or day.missing or day.duplicates
                or any(not i.startswith("unverified move limit ") for i in day.issues)):
            return days
        if len(day.bars) != MINUTES:
            return days
        prior, bar = day.bars[31:33]
        if (prior.ts != event-60 or bar.ts != event or
                bar.volume <= sum(b.volume for b in day.bars[2:32])/30):
            return days
        moves.append(bar.close/prior.close-1)
    if moves[0]*moves[1] <= 0 or abs(moves[0]-moves[1]) > cfg.max_move_bps/10000:
        return days
    label = "corroborated extreme volatility 04-07 18:32 ET (still excluded)"
    return [replace(d, issues=tuple(label if i == issue else i for i in d.issues))
            if d.day == pair[0].day else d for d in days]
