"""Run privately with python -B -m studies.auction.compare."""
from collections import Counter, defaultdict
from statistics import fmean

from bot.lab import decisions
from bot.quality import Blocked
from bot.tensecond import audit
from .model import budget_stop_ticks, close_bucket, profile, signals

RULES = ("baseline", "acceptance", "failure", "rotation", "regime")


def compare(bars):
    next_entry = defaultdict(int)
    buckets = [close_bucket(bar.close) for bar in bars]
    results = defaultdict(list)
    for i, _, _, _, original in decisions(bars):
        start, end = i+2, i+12
        if end > len(bars):
            break
        sides = {"baseline": original["baseline"]}
        if i >= 62:
            value = profile(Counter(buckets[i-62:i-2]), "minute close count")
            sides.update(signals(*buckets[i-2:i+1], value))
        for rule, side in sides.items():
            if side and start >= next_entry[rule]:
                next_entry[rule] = end
                results[rule].append(10000*side*(bars[end-1].close/bars[start].open-1))
    return results


def main():
    days = {}

    def visit(day, bars, fine):
        days[day] = compare(bars)

    if audit(inspect_day=visit)["regular"] != 17 or len(days) != 17:
        raise Blocked("Frozen session cohort changed")
    dates = sorted(days)
    for name, subset in (("earlier development", dates[:9]), ("later development", dates[10:])):
        print(name)
        for rule in RULES:
            rows = [days[d][rule] for d in subset]
            n = sum(map(len, rows))
            values = [x for row in rows for x in row]
            paired = [
                sum(row)-3*len(row)-sum(days[d]["baseline"])+3*len(days[d]["baseline"])
                for d, row in zip(subset, rows)
            ]
            influence = [(sum(paired)-x)/(len(paired)-1) for x in paired]
            means = [round(fmean(values)-cost, 3) for cost in (0, 1, 3, 6)] if n else []
            print(rule, n, sum(bool(row) for row in rows), means,
                  *(round(v, 3) for v in (fmean(paired), min(influence), max(influence))))
    for dollars in (25, 50, 75, 100):
        print(dollars, budget_stop_ticks(100*dollars), budget_stop_ticks(100*dollars, 500, 3500))


if __name__ == "__main__":
    main()
