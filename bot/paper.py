"""One private in-memory software rehearsal. No provider, database or broker."""
from dataclasses import dataclass

from .account import Limits, Carry
from .backtest import _steps
from .quality import Blocked, synthetic_fixture


@dataclass(frozen=True)
class Receipt:
    minute: int
    realized: int
    open_quantity: int
    closed: int


class Rehearsal:
    """Single-consumer virtual-clock exercise. Never accepts external bars."""

    def __init__(self, cfg, *, stress=False):
        if type(stress) is not bool:
            raise Blocked("Invalid scenario.")
        limits = Limits()
        if cfg.ceiling >= limits.starting:
            raise Blocked("Insufficient rehearsal capital.")
        carry = Carry(limits.starting, limits.starting, limits.daily_loss-limits.daily_buffer)
        w = synthetic_fixture()
        self._steps = _steps(w, cfg, w.end, carry=carry, stress=stress)
        self._state = next(self._steps)
        self._journal = []
        self.result = None
        self.halted = False

    @property
    def due(self):
        return None if self.halted or self.result else self._state.next_open+60

    @property
    def journal(self):
        return tuple(self._journal)

    def shutdown(self):
        # No invented liquidation on disconnect. An interrupted run is invalid.
        self.halted = True
        self._steps.close()

    def advance(self, close_ts):
        if self.halted or self.result:
            raise Blocked("Rehearsal already stopped.")
        if type(close_ts) is not int or close_ts != self.due:
            self.shutdown()
            raise Blocked("Duplicate, stale or missing clock event. Run invalid.")
        try:
            state = next(self._steps)
        except StopIteration as done:
            result = done.value
            if (result.kind != "synthetic" or result.net != sum(t.net_cents for t in result.trades)
                    or len({t.entered for t in result.trades}) != len(result.trades)
                    or any(t.side*(t.entry_ticks-t.stop_ticks) <= 0 for t in result.trades)):
                self.shutdown()
                raise Blocked("Paper reconciliation failed.")
            self.result = result
            receipt = Receipt(close_ts, result.net, 0, len(result.trades))
        except Exception:
            self.shutdown()
            raise
        else:
            p = state.position
            if state.next_open != close_ts or (p and (state.pending or p.qty <= 0 or
                                                      p.order.side*(p.entry-p.stop) <= 0)):
                self.shutdown()
                raise Blocked("Invalid paper checkpoint.")
            self._state = state
            receipt = Receipt(close_ts, state.realized, p.qty if p else 0, state.closed)
        self._journal.append(receipt)
        return receipt


def report(args, cfg):
    if args != ("synthetic",):
        return "Forward paper disabled. Only /paper synthetic is available."
    lines = ["SYNTHETIC PAPER TEST | virtual clock, one session, no operational writes"]
    for stress in (False, True):
        name = "Stress" if stress else "Normal"
        try:
            lab = Rehearsal(cfg, stress=stress)
            while lab.due is not None:
                lab.advance(lab.due)
            r = lab.result
            lines.append(f"SYNTHETIC {name} | {len(lab.journal)} minutes, {len(r.trades)} closed, "
                         f"{r.rejected} rejected, {r.partial} partial, USD net {r.net/100:.2f}, "
                         f"DD {r.max_drawdown/100:.2f}, halt {r.halted}, flat")
        except Blocked as exc:
            lines.append(f"SYNTHETIC {name} invalid | {exc}")
    return "\n".join(lines)
