"""Private diagnostics. Only counts and aggregate adjusted movements leave memory."""
from collections import Counter, defaultdict
from statistics import fmean, median

from .lab import RULES, study
from .quality import Blocked
from .research_config import ResearchConfig
from .sessions import session
from .strategy import walk
from .tensecond import audit, Adjusted


def context(bars, width):
    """Align a completed higher frame with each 1m decision close."""
    if type(width) is not int or width not in (5, 15) or not bars or len(bars) > 1380:
        raise Blocked("Unsupported context")
    start = bars[0].ts
    if start != session(start)[1] or any(b.ts != start+60*i for i,b in enumerate(bars)):
        raise Blocked("Noncontiguous session")
    def groups():
        for j in range(width, len(bars)+1, width):
            batch = bars[j-width:j]
            yield Adjusted(batch[0].ts, batch[0].open, max(b.high for b in batch),
                           min(b.low for b in batch), batch[-1].close,
                           sum(b.volume for b in batch), sum(b.trades for b in batch))
    analyses = walk(groups(), ResearchConfig())
    state = None
    output = []
    for k in range(1, len(bars)+1):
        if k % width == 0:
            row = next(analyses)
            if row:
                state = (row.fast > row.slow)-(row.fast < row.slow)
        output.append(state)
    return output


def agreement(side, five, fifteen):
    if None in (five, fifteen):
        return "warmup"
    if 0 in (five, fifteen):
        return "neutral"
    if five == fifteen:
        return "both" if side == five else "neither"
    return "5only" if side == five else "15only"


def report():
    results, delays, groups = defaultdict(list), defaultdict(list), defaultdict(list)

    def visit(day, bars, fine):
        five, fifteen = (context(bars, w) for w in (5, 15))
        def collect(name, i, start, probe):
            delays[name].append((bars[start].open/bars[i].close-1)*10000*probe.side)
            if name == "baseline":
                key = agreement(probe.side, five[i], fifteen[i])
                groups[key].append(probe)
                groups[key+("/day" if probe.daytime else "/overnight")].append(probe)
                groups["regime/"+probe.state].append(probe)
        study(day, bars, fine, results, observe=collect)

    if audit(inspect_day=visit)["regular"] != 17:
        raise Blocked("Cohort changed")
    lines = ["ADJUSTED MNQ development only | bp movements, no fills or account outcomes",
             "rule n days delay mean median worst stop target tie timeout"]
    for name in RULES:
        rows = results[name]
        if not rows:
            lines.append(name+" empty")
            continue
        hits = Counter(p.fine for p in rows)
        values = [p.bp for p in rows]
        lines.append(f"{name} {len(rows)} {len({p.day for p in rows})} {fmean(delays[name]):.3f} "
                     f"{fmean(values):.3f} {median(values):.3f} {min(values):.3f} "
                     f"{hits['stop']} {hits['target']} {hits['tie']} {hits['timeout']}")
    lines.append("baseline context n days mean less3 median positiveDaysAfter3 worstLeaveDayOutAfter3")
    for key, rows in sorted(groups.items()):
        avg = fmean(p.bp for p in rows)
        daily = defaultdict(list)
        for p in rows:
            daily[p.day].append(p.bp)
        positive = sum(fmean(x)>3 for x in daily.values())
        worst = min((fmean(p.bp for p in rows if p.day != d)-3 for d in daily
                     if len(daily)>1), default=None)
        lines.append(f"{key} {len(rows)} {len(daily)} {avg:.3f} {avg-3:.3f} "
                     f"{median(p.bp for p in rows):.3f} {positive} "
                     + ("NA" if worst is None else f"{worst:.3f}"))
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
