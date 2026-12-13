"""Additional vetoes for disconnected rehearsal only. All money in cents."""
from dataclasses import dataclass

from .quality import Blocked


@dataclass(frozen=True)
class Snapshot:
    balance: int
    peak: int
    opening: int
    reserved: int = 0
    open_qty: int = 0
    working_qty: int = 0
    losses: int = 0
    entries: int = 0
    connected: bool = True
    reconciled: bool = True
    stopped: bool = False


def capacity(s, cfg, limits, *, distance, tick, stressed_cost, volume, stress):
    """Bound a fresh entry by both exposure and available stressed risk."""
    if (type(s) is not Snapshot or type(stress) is not bool
            or any(type(v) is not int or v < 0 for v in
                   (s.balance, s.peak, s.opening, s.reserved, s.open_qty, s.working_qty,
                    s.losses, s.entries, distance, tick, stressed_cost, volume))
            or s.peak < max(s.opening, s.balance) or not s.opening
            or not distance or tick not in (50, 500) or volume > cfg.max_volume
            or stressed_cost < 2*(cfg.commission_cents+tick*(cfg.spread_ticks+2*cfg.slippage_ticks))
            or (s.open_qty+s.working_qty and not s.reserved)):
        raise Blocked("Unknown exposure, cost, volatility or liquidity")
    if (s.connected is not True or s.reconciled is not True or s.stopped is not False
            or s.losses >= 2 or s.entries >= cfg.max_entries or s.working_qty or s.open_qty):
        return 0
    risk = min(cfg.risk_cents, s.balance-1, cfg.ceiling-(s.peak-s.balance)-1,
               limits.daily_loss-limits.daily_buffer+s.balance-s.opening-1)-s.reserved
    unit = 2*max(distance, cfg.min_stop_ticks)*tick+stressed_cost
    available = volume*cfg.participation_bps//(20000 if stress else 10000)
    return max(0, min(cfg.contracts, available, risk//unit))


class Clock:
    """Synthetic UTC close clock. A discontinuity requires a new run."""
    def __init__(self, first):
        if type(first) is not int or first <= 0 or first % 60:
            raise Blocked("Invalid first close")
        self.due = first
        self.stopped = False

    def accept(self, stamp, observed, connected):
        if (self.stopped or connected is not True or type(stamp) is not int
                or type(observed) is not int or stamp != self.due or not 0 <= observed-stamp < 60):
            self.stopped = True
            raise Blocked("Disconnected or unreliable event. Reconcile before recovery.")
        self.due += 60
