"""A single, explicitly named outright contract per licensed OHLCV-1m snapshot."""
import csv
import io
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from http.client import HTTPException
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from .sessions import session

MAX_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class Bar:
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: int


class Provider(Protocol):
    def history(self, start: int, end: int) -> list[Bar]:
        """Completed one-minute bars with UTC start seconds in [start, end)."""
        ...


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def price(value):
    if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,9})?", value):
        raise ValueError("Invalid decimal price")
    number = Decimal(value)
    if number <= 0 or number % Decimal("0.25"):
        raise ValueError("Invalid outright tick")
    return float(number)


def parse(data, contract, start, end, *, strict=False):
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    names = rows.fieldnames or []
    required = {"ts_event", "symbol", "open", "high", "low", "close", "volume"}
    if not required.issubset(names) or len(names) != len(set(names)):
        raise ValueError("Invalid CSV headers")
    bars = {}
    for row in rows:
        if None in row or None in row.values() or row["symbol"] != contract:
            raise ValueError("Malformed row or contract mismatch")
        if "rtype" in row and row["rtype"] != "33":
            raise ValueError("Expected OHLCV-1m")
        if strict:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}"
                                r"(?::00(?:[.]0+)?)?(?:Z|[+-][0-9]{2}:[0-9]{2})", row["ts_event"]):
                raise ValueError("Invalid minute precision")
            for key, value in row.items():
                if key.lower() in ("kind", "data_kind", "source_kind", "market_kind"):
                    if value.lower() != "historical":
                        raise ValueError("Incompatible data provenance")
                if key.lower() in ("synthetic", "is_synthetic") and value.lower() not in ("0", "false"):
                    raise ValueError("Synthetic input")
        date = datetime.fromisoformat(row["ts_event"])
        if date.tzinfo is None or date.second or date.microsecond:
            raise ValueError("Expected timezone-aware minute")
        ts = int(date.timestamp())
        if ts < 0 or ts >= end or session(ts)[1] is None:
            raise ValueError("Future or off-session bar")
        if strict and (ts < start or ts + 60 > end or (bars and ts <= next(reversed(bars)))):
            raise ValueError("Duplicate, out of order or incomplete minute")
        if ts < start or ts + 60 > end:
            continue
        o, h, low, c = (price(row[key]) for key in ("open", "high", "low", "close"))
        if not low <= min(o, c) <= max(o, c) <= h:
            raise ValueError("Invalid OHLC")
        if not re.fullmatch(r"[0-9]{1,12}", row["volume"]):
            raise ValueError("Invalid volume")
        bar = Bar(ts, o, h, low, c, int(row["volume"]))
        if bars.setdefault(ts, bar) != bar:
            raise ValueError("Conflicting duplicate")
    return [bars[t] for t in sorted(bars)]


class Snapshot:
    def __init__(self, source, contract):
        if not re.fullmatch(r"M?NQ[HMUZ][0-9]{2}", contract):
            raise ValueError("Expected dated NQ or MNQ contract")
        url = urlsplit(source)
        if url.scheme and (url.scheme != "https" or not url.hostname or url.username
                           or url.password or url.fragment):
            raise ValueError("Expected local CSV or HTTPS")
        self.remote = bool(url.scheme)
        self.source = source
        self.contract = contract

    def history(self, start, end):
        try:
            if self.remote:
                stream = build_opener(NoRedirect).open(self.source, timeout=8)
            else:
                path = Path(self.source).expanduser()
                if not path.is_file():
                    raise OSError("Missing file")
                stream = path.open("rb")
            with stream:
                data = stream.read(MAX_BYTES + 1)
        except (HTTPException, OSError) as exc:
            raise ConnectionError("Snapshot inaccessible") from exc
        if len(data) > MAX_BYTES:
            raise ValueError("Snapshot too large")
        return parse(data, self.contract, start, end)
