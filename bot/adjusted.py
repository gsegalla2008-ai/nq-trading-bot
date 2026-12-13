"""Private ratio-series experiment. No contract multipliers, tick rounding or order objects."""
from dataclasses import dataclass, fields, replace
from datetime import datetime, timezone
from pathlib import Path
from math import isfinite

from .marketparquet import ET, LABEL, ROOTS, DAYS, AdjustedBar, MINUTES, load, start_of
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


@dataclass(frozen=True)
class Event:
    ts: int
    reason: str
    window: str
    required: int
    observed: int

    def summary(self, local=False):
        stamp = datetime.fromtimestamp(self.ts, ET)
        detail = f"observed {self.observed}" if local else (
            "below" if self.observed < self.required else "met")
        return (f"{stamp:%m-%d %H:%M} ET {self.reason} | "
                f"{self.window} min need {self.required} ({detail})")


def simulate(day, cfg, assumptions, *, stress=False, audit=None):
    """Return research basis points per requested notional, never dollars or fills."""
    check(day, cfg)
    bars = day.bars
    scale = 20000 if stress else 10000

    def record(index, reason, quantity, previous=True):
        observed = bars[index-int(previous)].volume
        required = (quantity*scale+cfg.participation_bps-1)//cfg.participation_bps
        event = Event(bars[index].ts, reason, "prior" if previous else "current", required, observed)
        if audit is not None:
            audit.append(event)
        return event

    def emergency(index, reason, used, position, previous):
        # No retry can rehabilitate the run. Track unresolved exposure through
        # subsequent closed bars without claiming a fill or a realized result.
        event = record(index, reason + " exit unresolved", used+position.quantity, previous)
        worst = position.reference
        for b in bars[index:]:
            worst = min(worst, b.low) if position.side == 1 else max(worst, b.high)
        loss = (abs(worst/position.reference-1)*10000 + assumptions.cost(True))
        loss *= position.quantity/cfg.contracts
        raise Blocked(f"{event.summary()} | halt, unfilled through close scenario "
                      f"adverse excursion {loss:.2f} bp incl. stress costs")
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
        capacity = (bars[i-1].volume*cfg.participation_bps//scale
                    if i else 0)
        used = 0
        closing = False
        if pending and pending[0] == i:
            _, side, distance = pending
            pending = None
            qty = min(cfg.contracts, capacity)
            reserve = (2*distance+assumptions.cost(True))*qty/cfg.contracts
            if not qty or reserve > assumptions.risk/100 or peak-net+reserve >= ceiling:
                rejected += 1
                reason = ("entry capacity" if not qty else
                          f"risk reserve {reserve:.2f} > {assumptions.risk/100:g} bp"
                          if reserve > assumptions.risk/100 else
                          f"buffer {peak-net+reserve:.2f} >= {ceiling:g} bp")
                record(i, reason, cfg.contracts)
            else:
                used = qty
                if qty < cfg.contracts:
                    partial += 1
                    record(i, f"partial {qty}/{cfg.contracts}", cfg.contracts)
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
                closing = True
                trigger = ("gap" if gap else "session end" if final else
                           "drawdown" if halted else "stop")
                if capacity-used < p.quantity:
                    emergency(i, trigger, used, p, True)
                if (used+p.quantity)*scale > bar.volume*cfg.participation_bps:
                    emergency(i, trigger, used, p, False)
                used += p.quantity
                trades += 1
                costs += fee*weight
                streak = streak+1 if equity < net else 0
                longest = max(longest, streak)
                net = equity
                peak = max(peak, net)
                pos = None
        if not closing and used*scale > bar.volume*cfg.participation_bps:
            event = record(i, "entry participation invalid", used, False)
            raise Blocked(event.summary())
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


def describe(result):
    ratio = f"{result.net/result.drawdown:.2f}" if result.drawdown else "undefined"
    return (f"{result.trades} closed, {result.partial} partial, {result.rejected} rejected, "
            f"net {result.net:.2f} bp, costs {result.costs:.2f} bp, DD {result.drawdown:.2f} bp, "
            f"net/DD {ratio}, loss streak {result.streak}" + (" HALT" if result.halted else ""))


def caps(cfg):
    """Fixed diagnostic grid, never selected according to results."""
    baseline = cfg.participation_bps
    return tuple(dict.fromkeys((baseline, max(1, baseline//2), min(100, baseline*2))))


def pair(day, cfg, assumptions):
    for stress in (False, True):
        events = []
        try:
            result = simulate(day, cfg, assumptions, stress=stress, audit=events)
            summary = describe(result)
        except Blocked as exc:
            result = None
            summary = f"INVALID {exc} | {len(events)} events"
        yield "Stress" if stress else "Normal", result, summary, events


def render(days, digest, cfg, assumptions, command, selected, mode="summary", page=1,
           local=False):
    lines = [f"{LABEL} | MarketParquet {digest} | April 2026",
             "Continuous ratios. No executable prices, dollar P&L or trading signals."]
    details = []
    for day in days:
        if day.root not in selected:
            continue
        tag = f"Adjusted research | {day.root} {day.day:%b %d}"
        if day.issues:
            extra = f" (+{len(day.issues)-3} more)" if len(day.issues) > 3 else ""
            lines.append(f"{tag} EXCLUDED: {day.missing} missing, {day.duplicates} duplicate. "
                         + ", ".join(day.issues[:3]) + extra)
            continue
        if command == "quality":
            lines.append(f"{tag} PASS: {len(day.bars)} minutes, no gaps or duplicates.")
            continue
        for cap in caps(cfg) if mode in ("sensitivity", "all") else (cfg.participation_bps,):
            current = replace(cfg, participation_bps=cap)
            complete = True
            for name, result, summary, events in pair(day, current, assumptions):
                complete &= result is not None
                variant = "baseline" if cap == cfg.participation_bps else "sensitivity"
                effective = cap/2 if name == "Stress" else cap
                label = f"{tag} {name} {variant} {effective:g} bp cap"
                if mode == "sensitivity" or cap != cfg.participation_bps:
                    summary = (f"{result.trades} closed, {result.rejected} rejected"
                               if result else "INVALID " + (events[-1].reason if events else "blocked"))
                lines.append(f"{label} | {summary}")
                if local:
                    lines.extend("  " + e.summary(local=True) for e in events)
                if mode == "events":
                    details.extend(f"{day.root} {day.day:%d} {name} | {e.summary()}" for e in events)
            if not complete:
                lines.append(f"{tag} | {cap:g} bp normal cap pair INVALID")
    if mode == "events":
        pages = max(1, (len(details)+17)//18)
        if not 1 <= page <= pages:
            raise Blocked(f"Choose an event page from 1 to {pages}.")
        lines = lines[:2] + [f"Baseline events {page}/{pages} | {len(details)} total. "
                             "Trade day, then ET execution minute. Volume thresholds in contracts."]
        lines.extend(details[(page-1)*18:page*18])
    if mode in ("sensitivity", "all"):
        lines.insert(2, "Diagnostic only. First cap per scenario is baseline. No parameter selection.")
    lines.append("Independent sessions. Exclusions can bias results. No profitability inference.")
    return "\n".join(lines)


def report(command, args, settings):
    if len(settings.users) != 1:
        raise Blocked("Local personal research requires exactly one authorized ID.")
    if len(args) > 4 or (len(args) >= 2 and args[1].upper() not in ROOTS):
        raise Blocked("Use parquet, parquet NQ or parquet MNQ.")
    selected = ROOTS if len(args) == 1 else (args[1].upper(),)
    mode = args[2].lower() if len(args) >= 3 else "summary"
    page = args[3] if len(args) == 4 else "1"
    if (mode not in ("summary", "events", "sensitivity")
            or (len(args) > 2 and command != "backtest")
            or (len(args) == 4 and mode != "events")
            or not (page.isascii() and page.isdecimal() and 1 <= len(page) <= 4)):
        raise Blocked("Use /backtest parquet NQ events 1 or /backtest parquet MNQ sensitivity.")
    days, digest = load(Path.home() / "Downloads/futures_intraday_sample.zip", settings.research)
    return render(days, digest, settings.research, settings.adjusted, command, selected,
                  mode, int(page))


if __name__ == "__main__":
    # Explicit offline verification. Do not initialize Telegram or read secrets.
    from .research_config import ResearchConfig
    config = ResearchConfig()
    try:
        sample, version = load(Path.home() / "Downloads/futures_intraday_sample.zip", config)
        print(render(sample, version, config, Assumptions(), "backtest", ROOTS, "all", local=True))
    except Blocked as exc:
        raise SystemExit(f"{LABEL} | {exc}") from None
