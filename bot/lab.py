"""Frozen adjusted event study. No account types, pricing adapter or fills."""
from collections import defaultdict
from datetime import datetime
from statistics import fmean
from typing import NamedTuple
from zoneinfo import ZoneInfo

from .quality import Blocked
from .research_config import ResearchConfig
from .strategy import walk
from .tensecond import audit

ET = ZoneInfo("America/New_York")
RULES = ("baseline", "breakout", "trend", "vwap", "opening", "reversion", "momentum", "adaptive")


def regime(a, prior_atr):
    if a.atr <= 0 or prior_atr <= 0 or a.atr >= 2*prior_atr:
        return "shock"
    return "trend" if abs(a.fast-a.slow) >= a.atr/2 else "range"


def choices(a, prev, bar, last, avg_volume, state, opening=None):
    out = dict.fromkeys(RULES, 0)
    out["baseline"] = a.direction
    if (state not in ("trend", "range") or not prev or prev.rsi is None
            or a.rsi is None or a.atr <= 0 or bar.volume <= 0):
        return out
    c = bar.close
    for side in (1, -1):
        above = lambda x, y: (x-y)*side > 0
        level = prev.resistance if side > 0 else prev.support
        if prev.direction == side and above(c, level):
            out["breakout"] = side
        if above(a.fast, a.slow) and above(c, a.vwap):
            if above(a.slow, prev.slow) and above(c, a.fast) and not above(last, prev.fast):
                out["trend"] = side
            if bar.low <= a.vwap <= bar.high and above(c, bar.open):
                out["vwap"] = side
        if opening:
            edge = opening[0 if side > 0 else 1]
            if above(c, edge) and not above(last, edge):
                out["opening"] = side
        if state == "range" and (a.vwap-c)*side >= 2*a.atr and (50-a.rsi)*side >= 20:
            out["reversion"] = side
        if a.direction == side and above(a.rsi, prev.rsi) and bar.volume > avg_volume:
            out["momentum"] = side
    out["adaptive"] = out["trend" if state == "trend" else "reversion"]
    return out


def decisions(bars):
    history, volumes, opening = [], [], []
    prev = None
    for i, (bar, a) in enumerate(zip(bars, walk(bars, ResearchConfig()))):
        dt = datetime.fromtimestamp(bar.ts, ET)
        clock = dt.hour*60 + dt.minute
        if 570 <= clock < 585:
            opening.append(bar)
        if a:
            state = regime(a, fmean(history)) if len(history) == 20 else "warmup"
            bounds = None
            if 585 <= clock < 720 and len(opening) == 15:
                bounds = max(b.high for b in opening), min(b.low for b in opening)
            yield i, a, state, 570 <= clock < 960, choices(
                a, prev, bar, bars[i-1].close, fmean(volumes), state, bounds)
            history = (history+[a.atr])[-20:]
        volumes = (volumes+[bar.volume])[-20:]
        prev = a


def touch(rows, side, distance):
    if side not in (-1, 1) or not distance > 0 or not rows:
        raise Blocked("Invalid barriers")
    anchor = rows[0].open
    for b in rows:
        low, high = (b.low, b.high) if side > 0 else (b.high, b.low)
        adverse = (anchor-low)*side >= distance
        target = (high-anchor)*side >= 2*distance
        if adverse and target:
            return "tie"
        if adverse or target:
            return "stop" if adverse else "target"
    return "timeout"


class Probe(NamedTuple):
    day: int
    side: int
    state: str
    daytime: bool
    bp: float
    minute: str
    fine: str
    failed: bool


def study(day, bars, fine, results, *, observe=None):
    available = defaultdict(int)
    for i, a, state, daytime, rules in decisions(bars):
        start, end = i+2, i+12
        if end > len(bars):
            break
        for name, side in rules.items():
            if not side or start < available[name]:
                continue
            available[name] = end
            path = bars[start:end]
            distance = max(1, 1.5*a.atr)
            level = a.resistance if side > 0 else a.support
            failed = any((b.close-level)*side <= 0 for b in bars[i+1:i+4])
            results[name].append(Probe(day, side, state, daytime,
                (path[-1].close/path[0].open-1)*10000*side, touch(path, side, distance),
                touch(fine[start*6:end*6], side, distance), failed))
            if observe is not None:
                observe(name, i, start, results[name][-1])


def summarize(probes):
    if not probes:
        return "no observations"
    days = defaultdict(list)
    for p in probes:
        days[p.day].append(p.bp)
    mean = fmean(p.bp for p in probes)
    return (f"n={len(probes)} long={sum(p.side>0 for p in probes)} mean={mean:.3f} "
            f"less 1/3/6bp={mean-1:.3f}/{mean-3:.3f}/{mean-6:.3f} "
            f"positive days at 3bp={sum(fmean(x)>3 for x in days.values())} "
            f"ties 1m/10s={sum(p.minute=='tie' for p in probes)}/{sum(p.fine=='tie' for p in probes)}")


def report():
    results = defaultdict(list)
    try:
        stats = audit(inspect_day=lambda *args: study(*args, results))
        if stats["regular"] != 17:
            raise Blocked("Changed cohort")
    except (OSError, ImportError, ValueError):
        return "ADJUSTED MNQ research blocked. Check November sample."
    lines = ["ADJUSTED MNQ | November 2026 development only, 17 days. Signed 10m markouts "
             "in bp, no fills or account returns. Ties count as adverse. No selection."]
    for name in RULES:
        lines.append(name+" "+summarize(results[name]))
    base = results["baseline"]
    lines.append(f"Baseline returns inside within 3 bars: {sum(p.failed for p in base)}/{len(base)}")
    for group in ("trend", "range", "shock", "warmup", "day", "overnight", "long", "short"):
        lines.append(group+" "+summarize([p for p in base if group in
                     (p.state, "day" if p.daytime else "overnight", "long" if p.side>0 else "short")]))
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
