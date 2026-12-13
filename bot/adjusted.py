"""Private ratio-series experiment. No contract multipliers, tick rounding or order objects."""
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from math import isfinite

from .marketparquet import LABEL, ROOTS, DAYS, AdjustedBar, MINUTES, load, start_of
from .quality import Blocked
from .strategy import walk


@dataclass(frozen=True)
class Assumptions:
    # Hundredths of a basis point, relative to reference notional.
    fee: int = 25
    spread: int = 100
    slippage: int = 75
    stop_floor: int = 200
    risk: int = 2000
    drawdown: int = 5000
    buffer: int = 1500

    def __post_init__(self):
        if (any(type(v) is not int or not 1 <= v <= 10000 for v in vars(self).values())
                or self.risk >= self.drawdown-self.buffer):
            raise ValueError("Invalid adjusted research cost or risk limits")

    @classmethod
    def read(cls, env):
        return cls(**{f.name: int(env.get("MP_" + f.name.upper(), f.default)) for f in fields(cls)})

    def cost(self, stress):
        return (2*self.fee + (2 if stress else 1)*(self.spread + 2*self.slippage))/100


@dataclass(frozen=True)
class Scenario:
    trades: int
    partial: int
    rejected: int
    costs: float
    net: float
    drawdown: float
    halted: bool
    streak: int
    kind: str = LABEL


@dataclass(frozen=True)
class Position:
    side: int
    reference: float
    stop: float
    quantity: int


def check(day, cfg):
    if (day.root not in ROOTS or day.day not in DAYS or day.issues or day.duplicates
            or day.missing or len(day.bars) != MINUTES):
        raise Blocked("Session failed adjusted data checks.")
    start = start_of(day.day)
    if start+60*MINUTES > datetime.now(timezone.utc).timestamp():
        raise Blocked("Session not yet complete.")
    for i, b in enumerate(day.bars):
        if type(b) is not AdjustedBar or b.ts != start+60*i:
            raise Blocked("Session ordering or identity mismatch.")
        prev = day.bars[i-1].close if i else b.open
        if (not all(isfinite(x) for x in (b.open, b.high, b.low, b.close))
                or not 0 < b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high < 10000000
                or type(b.volume) is not int or not 0 < b.volume <= cfg.max_volume
                or (max(prev, b.high)-min(prev, b.low))*10000 > prev*cfg.max_move_bps):
            raise Blocked("Session failed OHLCV review.")


def simulate(day, cfg, assumptions, *, stress=False):
    """Return research basis points per requested notional, never dollars or fills."""
    check(day, cfg)
    bars = day.bars
    delay = 1 + cfg.latency_bars + int(stress)
    fee = assumptions.cost(stress)
    ceiling = (assumptions.drawdown-assumptions.buffer)/100
    net = peak = dd = costs = 0.0
    rejected = partial = trades = streak = longest = 0
    pending = pos = None
    halted = False
    stream = walk(bars, cfg)
    for i, bar in enumerate(bars):
        final = i == len(bars)-1
        capacity = (bars[i-1].volume*cfg.participation_bps//(20000 if stress else 10000)
                    if i else 0)
        used = 0
        if pending and pending[0] == i:
            _, side, distance = pending
            pending = None
            qty = min(cfg.contracts, capacity)
            reserve = (2*distance+assumptions.cost(True))*qty/cfg.contracts
            if not qty or reserve > assumptions.risk/100 or peak-net+reserve >= ceiling:
                rejected += 1
            else:
                used = qty
                partial += int(qty < cfg.contracts)
                pos = Position(side, bar.open, bar.open*(1-side*distance/10000), qty)

        if pos:
            p = pos
            weight = p.quantity/cfg.contracts

            def mark(reference):
                return net + weight*(p.side*(reference-p.reference)/p.reference*10000-fee)

            gap = p.side*(bar.open-p.stop) <= 0
            exit_now = gap or final or peak-mark(bar.open) >= ceiling
            if exit_now:
                adverse = bar.open
            else:
                best, worst = (bar.high, bar.low) if p.side == 1 else (bar.low, bar.high)
                peak = max(peak, mark(best))
                exit_now = p.side*(worst-p.stop) <= 0
                adverse = p.stop if exit_now and not stress else worst
            equity = mark(adverse)
            dd = max(dd, peak-equity)
            halted = dd >= ceiling
            if exit_now or halted:
                if capacity-used < p.quantity:
                    raise Blocked("Insufficient exit liquidity. Run invalid.")
                used += p.quantity
                trades += 1
                costs += fee*weight
                streak = streak+1 if equity < net else 0
                longest = max(longest, streak)
                net = equity
                peak = max(peak, net)
                pos = None
        if used * (20000 if stress else 10000) > bar.volume*cfg.participation_bps:
            raise Blocked("Modeled participation exceeds observed volume.")
        if halted or trades >= cfg.max_entries or final:
            break
        # The decision is evaluated only after this minute has closed.
        signal = next(stream)
        if not pos and not pending and i+delay < len(bars)-1 and signal and signal.direction:
            distance = max(assumptions.stop_floor/100,
                           signal.atr/bar.close*10000*cfg.stop_atr_pct/100)
            pending = i+delay, signal.direction, distance

    if pos or pending:
        raise Blocked("Unresolved modeled exposure.")
    return Scenario(trades, partial, rejected, costs, net, dd, halted, longest)


def describe(name, result):
    return (f"{name} {result.trades} closed, {result.partial} partial, {result.rejected} rejected, "
            f"net {result.net:.2f} bp, costs {result.costs:.2f} bp, max DD {result.drawdown:.2f} bp, "
            f"loss streak {result.streak}" + (" HALT" if result.halted else ""))


def report(command, args, settings):
    if len(settings.users) != 1:
        raise Blocked("Local personal research requires exactly one authorized ID.")
    if len(args) > 2 or (len(args) == 2 and args[1].upper() not in ROOTS):
        raise Blocked("Use parquet, parquet NQ or parquet MNQ.")
    selected = ROOTS if len(args) == 1 else (args[1].upper(),)
    path = Path.home() / "Downloads/futures_intraday_sample.zip"
    days, digest = load(path, settings.research)
    lines = [f"{LABEL} | MarketParquet {digest} | April 2026",
             "Continuous ratios. No executable prices, dollar P&L or trading signals."]
    for day in days:
        if day.root not in selected:
            continue
        tag = f"Adjusted research | {day.root} {day.day:%b %d}"
        if day.issues:
            lines.append(f"{tag} EXCLUDED: {day.missing} missing, {day.duplicates} duplicate. "
                         + ", ".join(day.issues))
            continue
        if command == "quality":
            lines.append(f"{tag} PASS: {len(day.bars)} minutes, no gaps or duplicates.")
            continue
        try:
            base = simulate(day, settings.research, settings.adjusted)
            stress = simulate(day, settings.research, settings.adjusted, stress=True)
        except Blocked as exc:
            lines.append(f"{tag} EXCLUDED: {exc}")
            continue
        lines.append(f"{tag} | {describe('Base', base)} | {describe('Stress', stress)}")
    lines.append("Independent sessions. Exclusions can bias results. No profitability inference.")
    return "\n".join(lines)
