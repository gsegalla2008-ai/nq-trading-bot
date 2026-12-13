"""Private, read-only excursion diagnostics. Never routes market data to a simulator."""
from collections import defaultdict
from statistics import fmean
from math import isfinite

from bot.context_study import agreement, context
from bot.lab import study
from bot.quality import Blocked
from bot.tensecond import audit


def excursions(path, side):
    if (len(path) != 60 or type(side) is not int or side not in (-1, 1)
            or path[0].ts % 60):
        raise Blocked("Expected a complete aligned ten-minute window")
    for j, b in enumerate(path):
        if (b.ts != path[0].ts+10*j or not all(isfinite(x) for x in b[1:5])
                or not 0 < b.low <= min(b.open,b.close) <= max(b.open,b.close) <= b.high):
            raise Blocked("Invalid excursion interval")
    ref = path[0].open
    upper = 10000*(max(b.high for b in path)/ref-1)
    lower = 10000*(1-min(b.low for b in path)/ref)
    return (upper, lower) if side == 1 else (lower, upper)


def report():
    groups = defaultdict(list)

    def visit(day, bars, fine):
        five, fifteen = (context(bars,w) for w in (5,15))

        def collect(name, i, start, probe):
            if name != "baseline":
                return
            path = fine[start*6:(start+10)*6]
            fav, adv = excursions(path, probe.side)
            if (path[0].ts != bars[i].ts+120 or path[-1].ts+10 != bars[i+11].ts+60
                    or not -adv-1e-8 <= probe.bp <= fav+1e-8):
                raise Blocked("Window mismatch")
            align = agreement(probe.side,five[i],fifteen[i])
            period = "day" if probe.daytime else "overnight"
            for key in ("all", "long" if probe.side==1 else "short", period,
                        "state/"+probe.state, "context/"+align, align+"/"+period,
                        "returned" if probe.failed else "held"):
                groups[key].append((probe.bp, fav, adv, probe.failed,
                                    (path[0].open/bars[i].close-1)*10000*probe.side))

        study(day,bars,fine,defaultdict(list),observe=collect)

    if audit(inspect_day=visit)["regular"] != 17 or len(groups["all"]) != 764:
        raise Blocked("Frozen cohort changed")
    lines = ["ADJUSTED MNQ | bp only. No trades, equity, spread, or executable fills.",
             "group n returned delay mean -1 -3 -6 meanMFE meanMAE maxMFE maxMAE"]
    for key, records in sorted(groups.items()):
        moves, fav, adv, flags, delay = zip(*records)
        avg = fmean(moves)
        metrics = (fmean(delay),avg,avg-1,avg-3,avg-6,fmean(fav),fmean(adv),max(fav),max(adv))
        lines.append(f"{key} {len(moves)} {sum(flags)} "+" ".join(f"{v:.3f}" for v in metrics))
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
