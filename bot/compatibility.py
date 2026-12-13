"""Partial, read-only LucidFlex 25K evaluation reference. Never issue a pass."""
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from .quality import Blocked

ET = ZoneInfo("America/New_York")
INITIAL = 2_500_000
TRAIL = 100_000
LOCK = 2_510_000


@dataclass(frozen=True)
class Review:
    flags: tuple[str, ...]
    closing_floor: int
    @property
    def blocked(self):
        return True


def floor(high_close):
    if type(high_close) is not int or high_close < INITIAL:
        raise Blocked("Invalid closing high.")
    return min(LOCK, high_close-TRAIL)


def review(ledger, *, buffer_cents):
    """Post-hoc warnings only. No account alterations or authority to trade."""
    if (ledger.kind != "historical" or not ledger.days or ledger.days[0].opening != INITIAL
            or type(buffer_cents) is not int or not 0 < buffer_cents < TRAIL):
        raise Blocked("Requires reviewed 25K historical ledger and explicit positive buffer.")
    high = INITIAL
    flags = ["Unverified API, execution costs, add-ons, holiday schedule and current terms"]
    for d in ledger.days:
        threshold = floor(high)
        low = d.opening-d.replay.worst_daily_loss
        if low <= threshold:
            flags.append(f"{d.trade_date} loss floor reached")
        elif low <= threshold+buffer_cents:
            flags.append(f"{d.trade_date} inside safety buffer")
        maximum = 20 if d.replay.contract.startswith("MNQ") else 2
        for t in d.replay.trades:
            if t.quantity > maximum:
                flags.append(f"{d.trade_date} size exceeds reference")
            # A trade closed after the cutoff might have started the night before.
            deadline = datetime.fromisoformat(d.trade_date).replace(
                hour=16, minute=45, tzinfo=ET)
            if t.exited >= deadline.timestamp():
                flags.append(f"{d.trade_date} late or boundary exit")
        high = max(high, d.closing)
    return Review(tuple(flags), floor(high))
