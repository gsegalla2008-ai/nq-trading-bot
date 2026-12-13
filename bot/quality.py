"""One session, one outright and one closed bar per minute. Never impute."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
import re

from .providers import Bar
from .sessions import CT, session


class Blocked(ValueError):
    """Fixed, safe reason to show the operator."""


@dataclass(frozen=True)
class Window:
    kind: str
    contract: str
    bars: tuple[Bar, ...]
    end: int  # predeclared UTC time immediately after the final minute
    reviewed: bool = False


def synthetic_fixture():
    """Deterministic software exercise, never supplied to any market feed."""
    start = int(datetime.fromisoformat("2025-01-05T23:00:00+00:00").timestamp())
    prices = [1000 + (i % 3)*0.25 for i in range(24)]
    prices += [1001 + i*0.25 for i in range(10)]
    prices += [999 - i*0.25 for i in range(10)]
    prices += [1000 + (i % 2)*0.25 for i in range(16)]
    bars = []
    previous = prices[0]
    for i, close in enumerate(prices):
        bars.append(Bar(start+60*i, previous, max(previous, close)+0.25,
                        min(previous, close)-0.25, close, 1000))
        previous = close
    return Window("synthetic", "MNQH25", tuple(bars), start+60*len(bars))


def validate(window, cfg, now):
    if window.kind not in ("historical", "synthetic"):
        raise Blocked("Delayed, live or unknown inputs cannot drive research.")
    if window.kind == "historical" and window.reviewed is not True:
        raise Blocked("Historical provenance and calendar review required.")
    if type(window.contract) is not str or not re.fullmatch(r"M?NQ[HMUZ][0-9]{2}", window.contract):
        raise Blocked("Expected a single dated NQ or MNQ outright.")
    if (type(now) is not int or type(window.end) is not int or window.end % 60
            or not 0 < window.end <= now < 4_102_444_800):
        raise Blocked("Invalid or future replay cutoff.")
    bars = window.bars
    if type(bars) is not tuple or not cfg.warmup + cfg.latency_bars + 3 <= len(bars) <= 1380:
        raise Blocked("Insufficient warmup or oversized session.")
    if any(type(b) is not Bar for b in bars):
        raise Blocked("Only one-minute intraday bars accepted.")
    if any(type(b.ts) is not int or not 0 < b.ts < window.end or b.ts % 60 for b in bars):
        raise Blocked("Invalid timestamp or incomplete bar.")
    if bars[-1].ts + 60 != window.end:
        raise Blocked("Stale or missing final candle at replay cutoff.")
    start = bars[0].ts
    if session(start)[1] != start or session(window.end-60)[1] != start:
        raise Blocked("Missing session open or crossed session boundary.")
    trade_date = datetime.fromtimestamp(start, CT).date() + timedelta(days=1)
    expiry_month = 3 * ("HMUZ".index(window.contract[-3]) + 1)
    distance = 12 * (2000 + int(window.contract[-2:]) - trade_date.year) + expiry_month - trade_date.month
    if not 1 <= distance <= 3:
        raise Blocked("Expiry month, expired or unverified contract quarter.")
    previous = bars[0].open
    for i, b in enumerate(bars):
        if b.ts != start + i * 60:
            raise Blocked("Duplicate, missing or unordered candle.")
        prices = (b.open, b.high, b.low, b.close)
        if any(type(v) not in (int, float) or not 0 < v < 10000000 or not isfinite(v)
               or (v*4) % 1 for v in prices):
            raise Blocked("Nonpositive, nonfinite or off-tick price.")
        if not b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high:
            raise Blocked("Inconsistent OHLC.")
        if type(b.volume) is not int or not 1 <= b.volume <= cfg.max_volume:
            raise Blocked("Missing or abnormal volume.")
        if (max(b.high, previous)-min(b.low, previous))*10000 > previous*cfg.max_move_bps:
            raise Blocked("Abnormal range or gap.")
        previous = b.close
    if all(b.close == bars[0].close for b in bars):
        raise Blocked("Flat series, RSI undefined.")

    if window.kind == "historical":
        synthetic = synthetic_fixture().bars
        if len(bars) == len(synthetic) and all(
                (b.open, b.high, b.low, b.close) == (s.open, s.high, s.low, s.close)
                for b, s in zip(bars, synthetic)):
            raise Blocked("Built-in synthetic test pattern cannot be historical data.")
