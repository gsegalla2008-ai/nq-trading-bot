"""Partial, read-only LucidFlex 25K evaluation reference. Never issue a pass."""
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from .quality import Blocked

ET = ZoneInfo("America/New_York")
INITIAL = 2_500_000
TRAIL = 100_000
LOCK = 2_510_000
TARGET = 125_000
PER_SIDE_CENTS = {"NQ": 175, "MNQ": 50}


def profit_flags(daily_net, consistency_pct):
    """Evaluation only. No inference of selected add-ons or payout eligibility."""
    if (type(consistency_pct) is not int or consistency_pct not in (40, 50)
            or not daily_net or any(type(v) is not int for v in daily_net)):
        raise Blocked("Explicit evaluation consistency option and net cents required.")
    total = sum(daily_net)
    flags = []
    if total < TARGET:
        flags.append("profit target unmet")
    if total <= 0 or max(daily_net)*100 > consistency_pct*total:
        flags.append("consistency unmet or undefined")
    return tuple(flags)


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


def review(ledger, *, buffer_cents, consistency_pct=None):
    """Post-hoc warnings only. No account alterations or authority to trade."""
    if (ledger.kind != "historical" or not ledger.days or ledger.days[0].opening != INITIAL
            or type(buffer_cents) is not int or not 0 < buffer_cents < TRAIL):
        raise Blocked("Requires reviewed 25K historical ledger and explicit positive buffer.")
    high = INITIAL
    flags = ["Unverified API, execution costs, add-ons, holiday schedule and current terms"]
    if consistency_pct is None:
        flags.append("Consistency option unknown")
    else:
        flags.extend(profit_flags(tuple(d.closing-d.opening for d in ledger.days), consistency_pct))
    for d in ledger.days:
        threshold = floor(high)
        low = d.opening-d.replay.worst_daily_loss
        if low <= threshold:
            flags.append(f"{d.trade_date} loss floor reached")
        elif low <= threshold+buffer_cents:
            flags.append(f"{d.trade_date} inside safety buffer")
        maximum = 20 if d.replay.contract.startswith("MNQ") else 2
        for t in d.replay.trades:
            if t.entered == t.exited:
                flags.append(f"{d.trade_date} intraminute duration unknown")
            if t.quantity > maximum:
                flags.append(f"{d.trade_date} size exceeds reference")
            # A trade closed after the cutoff might have started the night before.
            deadline = datetime.fromisoformat(d.trade_date).replace(
                hour=16, minute=45, tzinfo=ET)
            if t.exited >= deadline.timestamp():
                flags.append(f"{d.trade_date} late or boundary exit")
        high = max(high, d.closing)
    return Review(tuple(flags), floor(high))


def flex_cycle_flags(net_days, request_cents):
    """25K funded reference. Only test the necessary cycle minimums."""
    if (type(net_days) is not tuple or not net_days or any(type(n) is not int for n in net_days)
            or type(request_cents) is not int):
        raise Blocked("Completed daily net cents and requested cents required")
    flags = ["Scaling, cycle history and eligibility require separate verification"]
    if sum(n >= 10000 for n in net_days) < 5:
        flags.append("fewer than five $100 days")
    if sum(net_days) <= 0:
        flags.append("nonpositive cycle")
    if not 50000 <= request_cents <= 100000 or request_cents*2 > sum(net_days):
        flags.append("outside request limits or above half of profit")
    return tuple(flags)


def flex_size(root, phase, prior_profit):
    """25K reference only. Never infer intraday promotion or offsetting positions."""
    if root not in ("NQ", "MNQ") or phase not in ("evaluation", "funded"):
        raise Blocked("Unknown Flex instrument or phase")
    if type(prior_profit) is not int or (phase == "funded" and prior_profit < 0):
        raise Blocked("Unverified prior session tier")
    minis = 2 if phase == "evaluation" or prior_profit >= 100000 else 1
    return minis*(10 if root == "MNQ" else 1)


def flatten_by(day, close_utc, buffer_minutes=15):
    """Internal simulated cutoff. Requires independently reviewed exchange close."""
    from datetime import date
    if (type(day) is not date or day.weekday() > 4 or type(close_utc) is not int
            or not 0 < close_utc < 4102444800 or close_utc % 60
            or type(buffer_minutes) is not int or not 1 <= buffer_minutes <= 120):
        raise Blocked("Invalid session or buffer")
    close = datetime.fromtimestamp(close_utc, ET)
    if close.date() != day or close.hour < 9 or close.hour > 17:
        raise Blocked("Review exchange calendar")
    cutoff = close.replace(hour=16, minute=45)
    return min(close_utc, int(cutoff.timestamp()))-60*buffer_minutes
