"""Private adjusted MNQ observations. Run python -B -m studies.context.describe."""
from collections import defaultdict
from statistics import fmean, median

from bot.lab import decisions, study
from bot.quality import Blocked
from bot.tensecond import audit


def run():
    groups = defaultdict(list)

    def visit(day, bars, fine):
        analyses = {i: a for i, a, *_ in decisions(bars)}

        def record(name, i, start, p):
            if name != "baseline":
                return
            time = "day" if p.daytime else "night"
            side = "long" if p.side == 1 else "short"
            stop = 10000 * max(1, 1.5 * analyses[i].atr) / bars[i].close
            for key in ("all", time, side, p.state, time+"/"+side, time+"/"+p.state,
                        time+"/"+side+"/"+p.state):
                groups[key].append((day, p.bp, stop))
        study(day, bars, fine, defaultdict(list), observe=record)

    if audit(inspect_day=visit)["regular"] != 17 or len(groups["all"]) != 764:
        raise Blocked("Frozen observations changed")
    print("Adjusted MNQ: group n days gross -1 -3 -6 medianStopBP meanNormalized")
    for key, rows in sorted(groups.items()):
        days, moves, stops = zip(*rows)
        print(key, len(rows), len(set(days)),
              *(round(fmean(moves)-x, 3) for x in (0, 1, 3, 6)),
              round(median(stops), 3), round(fmean(m/s for _, m, s in rows), 3))
    for a, b in (("day", "night"), ("short", "long"), ("trend", "range")):
        def means(k):
            by_day = defaultdict(list)
            for day, move, _ in groups[k]:
                by_day[day].append(move)
            return {day: fmean(ms) for day, ms in by_day.items()}
        x, y = means(a), means(b)
        pairs = [x[d]-y[d] for d in sorted(x.keys() & y.keys())]
        if len(pairs) < 2:
            raise Blocked("Too few paired days")
        loo = [fmean(pairs[:i]+pairs[i+1:]) for i in range(len(pairs))]
        print(a, "-", b, len(pairs), sum(v > 0 for v in pairs),
              *(round(v, 3) for v in (fmean(pairs), median(pairs), min(loo), max(loo))))


if __name__ == "__main__":
    run()
