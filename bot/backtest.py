"""Pure, bounded one-minute replay. No account, orders, clock reads or I/O."""
from dataclasses import dataclass
from math import ceil

from .quality import Blocked, validate
from .strategy import analyze, corroborates, walk


@dataclass(frozen=True)
class Trade:
    kind: str
    contract: str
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
    kind: str
    contract: str
    trades: tuple[Trade, ...]
    net: int
    max_drawdown: int
    rejected: int
    partial: int
    halted: bool
    peak: int = 0
    daily_halt: bool = False
    account_halt: bool = False
    worst_daily_loss: int = 0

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
           allowed=frozenset(), carry=None):
    steps = _steps(window, cfg, now, stress=stress, observations=observations,
                   verifier=verifier, allowed=allowed, carry=carry)
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


@dataclass(frozen=True)
class Checkpoint:
    next_open: int
    realized: int
    position: Position | None
    pending: Pending | None
    closed: int
    peak: int
    drawdown: int
    daily_loss: int


def _steps(window, cfg, now, *, stress=False, observations=None, verifier=None,
           allowed=frozenset(), carry=None, guard=None):
    """Suspend before each bar. No prices from the upcoming minute in checkpoints."""
    if guard is not None and (window.kind != "synthetic" or carry is None):
        raise Blocked("Guard exercise is synthetic only")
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
    # All marks use session-opening cash as zero. Carry the prior high-water
    # mark in those same coordinates, including unrealized excursions.
    daily_halt = account_halt = False
    day_loss = 0
    if carry is not None:
        peak = carry.high_water - carry.balance
    stream = walk(bars, cfg) if carry is not None else None
    pending = position = None
    trades = []
    seen = set()
    halted = False
    for i, bar in enumerate(bars):
        yield Checkpoint(bar.ts, cash, position, pending, len(trades), peak, max_dd, day_loss)
        opening = int(bar.open*4)
        final = i == len(bars)-1
        # Only the previous fully closed bar can inform opening liquidity.
        capacity = (bars[i-1].volume * cfg.participation_bps // (20000 if stress else 10000)
                    if i else 0)
        used = 0
        if pending and pending.due == i:
            qty = min(cfg.contracts, capacity)
            # Stress entry budget even in the base run. Reserve an extra stop distance for gaps.
            unit = 2 * pending.distance * tick + round_trip(2)
            if carry is not None:
                # Reserve stressed exit costs and a second stop distance.
                # Never spend the last cent of a buffered loss allowance.
                budget = min(cfg.risk_cents, cfg.ceiling-(peak-cash)-1,
                             carry.daily_ceiling+cash-1, carry.balance+cash-1)
                qty = min(qty, max(0, budget//unit))
            if guard is not None:
                from .guard import capacity as guarded_capacity, Snapshot
                streak = 0
                for trade in reversed(trades):
                    if trade.net_cents >= 0:
                        break
                    streak += 1
                state = Snapshot(carry.balance+cash, carry.balance+peak, carry.balance,
                                 entries=len(trades), losses=guard[1]+streak if streak == len(trades) else streak)
                qty = min(qty, guarded_capacity(state, cfg, guard[0], distance=pending.distance, tick=tick,
                                        stressed_cost=round_trip(2), volume=bars[i-1].volume, stress=stress))
            worst = unit * qty
            if (not qty or worst > cfg.risk_cents or peak-cash+worst >= cfg.ceiling
                    or opening <= pending.distance):
                rejected += 1
            else:
                used = qty
                partial += int(qty < cfg.contracts)
                stop = opening - pending.side * pending.distance
                position = Position(pending, bar.ts, opening, stop, qty)
            pending = None

        if position:
            p = position
            side = p.order.side
            def liquidation(price):
                return cash + (side*(price-p.entry)*tick - cost)*p.qty

            # Events at the open precede any range information. A gap through
            # protection cannot be filled back at the more favorable trigger.
            gap = side * (opening-p.stop) <= 0
            open_halt = peak-liquidation(opening) >= cfg.ceiling
            daily_open = carry is not None and liquidation(opening) <= -carry.daily_ceiling
            if gap or open_halt or final or daily_open:
                mark = opening
                reason = "gap stop" if gap else ("drawdown halt" if open_halt else "scheduled exit")
                if daily_open and not gap and not open_halt:
                    reason = "daily loss halt"
            else:
                adverse = int((bar.low if side == 1 else bar.high)*4)
                favorable = int((bar.high if side == 1 else bar.low)*4)
                # With unknown high/low ordering, bound risk by assuming the
                # favorable excursion came first. Never use it to enter or size.
                peak = max(peak, liquidation(favorable))
                stopped = side * (adverse-p.stop) <= 0
                mark = p.stop if stopped and not stress else adverse
                reason = "stop" if stopped else ""

            worst_equity = liquidation(mark)
            max_dd = max(max_dd, peak-worst_equity)
            day_loss = max(day_loss, -worst_equity)
            if carry is not None and day_loss >= carry.daily_ceiling:
                halted = daily_halt = True
                reason = reason or "daily loss halt"
            if peak-worst_equity >= cfg.ceiling or (carry is not None and carry.balance+worst_equity <= 0):
                account_halt = True
                halted = True
                reason = reason or "drawdown halt"
            if reason:
                if capacity - used < p.qty:
                    raise Blocked("Exit liquidity insufficient. Result invalid, no assumed fill.")
                used += p.qty
                trades.append(Trade(window.kind, window.contract, p.order.decision_close,
                                    p.entered, bar.ts, side, p.qty, p.entry, p.stop, mark,
                                    cost*p.qty, worst_equity-cash, reason))
                cash = worst_equity
                peak = max(peak, cash)
                position = None
            else:
                peak = max(peak, liquidation(int(bar.close*4)))
        # Completed volume may invalidate impossible fills after the fact.
        # It must never choose a better fill or change an entry quantity.
        if carry is not None and used*(20000 if stress else 10000) > bar.volume*cfg.participation_bps:
            raise Blocked("Account participation exceeded. No assumed execution.")
        if used > bar.volume:
            raise Blocked("Modeled fills exceed actual minute volume. Result invalid.")
        if halted or (not position and len(trades) >= cfg.max_entries):
            break
        signal = next(stream) if stream is not None else None
        due = i + 1 + latency
        if position or pending or due >= len(bars)-1:
            continue
        decision = signal if stream is not None else analyze(bars[:i+1], cfg)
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
    return Result(window.kind, window.contract, tuple(trades), cash, max_dd, rejected, partial, halted,
                  peak, daily_halt, account_halt, day_loss)
