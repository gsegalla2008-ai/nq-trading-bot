"""Private adjusted MNQ observations, never orders."""
from collections import defaultdict
from datetime import datetime
from statistics import fmean

from bot.context_study import context, agreement
from bot.lab import ET, study, decisions
from bot.quality import Blocked
from bot.tensecond import audit
from studies.phase7b import excursions


def select(a, prev, bar, side, prior_day):
    if (side not in (-1, 1) or a.atr <= 0 or bar.volume <= 0 or a.rsi is None
            or (a.fast-a.slow)*side <= 0 or (a.rsi-50)*side < 5
            or (bar.close-a.vwap)*side <= 0):
        return set()
    picks = set()
    if a.direction == side:
        picks.add("A")
        if abs(bar.close-a.vwap) <= a.atr:
            picks.add("D")
    if (bar.close-bar.open)*side > 0:
        if bar.low <= a.vwap <= bar.high:
            picks.add("B")
        if prior_day and prev and prev.direction == side:
            level = prev.resistance if side > 0 else prev.support
            if bar.low <= level <= bar.high and (bar.close-level)*side > 0:
                picks.add("C")
    return picks


def run():
    data = defaultdict(list)
    events = []

    def visit(day, bars, fine):
        five, fifteen = (context(bars, w) for w in (5, 15))
        rows = list(decisions(bars))
        analysis = {i: a for i, a, *_ in rows}

        def trace(name, i, start, p):
            s = p.side
            if name != "baseline" or not p.daytime or agreement(s, five[i], fifteen[i]) != "both":
                return
            a = analysis[i]
            path = fine[start*6:(start+10)*6]
            fav, adv = excursions(path, s)
            level = a.resistance if s == 1 else a.support
            inside = next((k for k in (1, 2, 3) if (bars[i+k].close-level)*s <= 0), None)
            def offset(best):
                return 10*max(range(60), key=lambda k: path[k].high if best else -path[k].low)
            events.append((adv, day, datetime.fromtimestamp(bars[i].ts, ET).strftime("%H:%M"),
                           s, p.state, inside, abs(bars[i].close-a.vwap)/a.atr,
                           (bars[i].close-bars[i-15].close)*s/a.atr,
                           a.atr/fmean(analysis[j].atr for j in range(i-20, i)),
                           fav, offset(s == 1), offset(s == -1), p.bp, p.fine,
                           (path[0].open-level)*s/a.atr))

        study(day, bars, fine, defaultdict(list), observe=trace)
        available = defaultdict(int)
        for i, a, state, daytime, _ in rows:
            t = datetime.fromtimestamp(bars[i].ts, ET)
            clock = t.hour*60+t.minute
            s = five[i]
            if (not daytime or clock > 948 or state not in ("trend", "range")
                    or not s or fifteen[i] != s):
                continue
            for key in select(a, analysis.get(i-1), bars[i], s, clock > 570):
                if i < available[key]:
                    continue
                available[key] = i+10
                path = fine[(i+2)*6:(i+12)*6]
                fav, adv = excursions(path, s)
                data[key].append((day, s*10000*(path[-1].close/path[0].open-1), fav, adv))

    if audit(inspect_day=visit)["regular"] != 17 or len(events) != 145:
        raise Blocked("Cohort mismatch")
    print("Adjusted MNQ bp only | worst MAE day ET side state inside extension drift ATRratio MFE favSec advSec end touch openEdgeATR")
    print(max(events, key=lambda x: x[0]))
    print("group n mean -1 -3 -6 MFE MAE positiveDays")
    for key in "ABCD":
        if not data[key]:
            print(key, "no observations")
            continue
        days = defaultdict(float)
        for day, bp, *_ in data[key]:
            days[day] += bp-3
        _, moves, fav, adv = zip(*data[key])
        print(key, len(moves), *(round(fmean(moves)-x, 3) for x in (0, 1, 3, 6)),
              round(fmean(fav), 3), round(fmean(adv), 3), sum(x > 0 for x in days.values()))


if __name__ == "__main__":
    run()
