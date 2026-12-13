"""Pure, bounded one-minute replay. No account, orders, clock reads or I/O."""
from dataclasses import dataclass
from math import ceil

from .quality import Blocked, validate
from .strategy import analyze, corroborates


@dataclass(frozen=True)
class Trade:
    decision_close: int
    entered: int
    exited: int
    side: int
    quantity: int
    entry_ticks: int
    stop_ticks: int
    exit_ticks: int
    costs_cents: int
    net_cents: int
    reason: str


@dataclass(frozen=True)
class Result:
    trades: tuple[Trade, ...]
    net: int
    max_drawdown: int
    rejected: int
    partial: int
    halted: bool

    @property
    def loss_streak(self):
        current = longest = 0
        for trade in self.trades:
            current = current+1 if trade.net_cents < 0 else 0
            longest = max(longest, current)
        return longest


@dataclass(frozen=True)
class Pending:
    due: int
    decision_close: int
    side: int
    distance: int


@dataclass(frozen=True)
class Position:
    order: Pending
    entered: int
    entry: int
    stop: int
    qty: int


def replay(window, cfg, now, *, stress=False, observations=None, verifier=None,
           allowed=frozenset()):
    validate(window, cfg, now)
    bars = window.bars
    tick = 50 if window.contract.startswith("MNQ") else 500
    latency = cfg.latency_bars + int(stress)
    if len(bars) < cfg.warmup + latency + 2:
        raise Blocked("Insufficient bars for execution delay and liquidation.")
    # Reference prints are on-grid. Spread and slippage are separate dollar costs.
    def round_trip(multiplier):
        per_side = cfg.commission_cents + tick * (ceil(cfg.spread_ticks*multiplier/2)
                                                 + cfg.slippage_ticks*multiplier)
        return 2 * per_side

    cost = round_trip(2 if stress else 1)
    cash = peak = max_dd = rejected = partial = 0
    pending = position = None
    trades = []
    seen = set()
    halted = False
    for i, bar in enumerate(bars):
        opening = int(bar.open*4)
        final = i == len(bars)-1
        # Only the previous fully closed bar can inform opening liquidity.
        capacity = (bars[i-1].volume * cfg.participation_bps // (20000 if stress else 10000)
                    if i else 0)
        if pending and pending.due == i:
            qty = min(cfg.contracts, capacity)
            # Stress entry budget even in the base run. Reserve an extra stop distance for gaps.
            worst = (2 * pending.distance * tick + round_trip(2)) * qty
            if (not qty or worst > cfg.risk_cents or peak-cash+worst >= cfg.ceiling
                    or opening <= pending.distance):
                rejected += 1
            else:
                partial += int(qty < cfg.contracts)
                stop = opening - pending.side * pending.distance
                position = Position(pending, bar.ts, opening, stop, qty)
            pending = None

        if position:
            p = position
            side = p.order.side
            adverse = int((bar.low if side == 1 else bar.high)*4)
            stopped = side * (adverse-p.stop) <= 0
            # Final liquidation is scheduled at the last open, before that bar's range.
            if final:
                mark = opening
                reason = "scheduled exit"
            elif stopped:
                gap = side * (opening-p.stop) <= 0
                mark = adverse if stress else (opening if gap else p.stop)
                reason = "gap stop" if gap else "stop"
            else:
                mark = adverse
                reason = ""

            def liquidation(price):
                return cash + (side*(price-p.entry)*tick - cost)*p.qty

            worst_equity = liquidation(mark)
            max_dd = max(max_dd, peak-worst_equity)
            if peak-worst_equity >= cfg.ceiling:
                halted = True
                reason = reason or "drawdown halt"
            if reason:
                if capacity < p.qty:
                    raise Blocked("Exit liquidity insufficient. Result invalid, no assumed fill.")
                trades.append(Trade(p.order.decision_close, p.entered, bar.ts, side, p.qty,
                                    p.entry, p.stop, mark, cost*p.qty, worst_equity-cash, reason))
                cash = worst_equity
                peak = max(peak, cash)
                position = None
            else:
                peak = max(peak, liquidation(int(bar.close*4)))
        if halted or (not position and len(trades) >= cfg.max_entries):
            break
        due = i + 1 + latency
        if position or pending or due >= len(bars)-1:
            continue
        decision = analyze(bars[:i+1], cfg)
        if not decision or not decision.direction:
            continue
        at = bar.ts + 60
        if observations is not None and not corroborates(
                observations.get(at), window.contract, decision.direction, at, allowed, verifier, seen):
            continue
        distance = max(cfg.min_stop_ticks, ceil(decision.atr*4*cfg.stop_atr_pct/100))
        pending = Pending(due, at, decision.direction, distance)
    if position or pending:
        raise Blocked("Unresolved simulated exposure.")
    return Result(tuple(trades), cash, max_dd, rejected, partial, halted)
