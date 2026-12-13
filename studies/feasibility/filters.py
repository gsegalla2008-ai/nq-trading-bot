"""Private adjusted development data, count gates only, never inspect trade outcomes."""
from collections import Counter
from datetime import datetime

from bot.context_study import context
from bot.lab import decisions, ET
from bot.tensecond import audit
from studies.c.compare import select


def counts():
    raw, misses = Counter(), Counter()

    def visit(day, bars, fine):
        five, fifteen = (context(bars, w) for w in (5, 15))
        rows = list(decisions(bars))
        analysis = {i: a for i, a, *_ in rows}
        for i, a, state, daytime, rules in rows:
            if i + 12 <= len(bars):
                raw.update(k for k in rules if rules[k])
            b = bars[i]
            t = datetime.fromtimestamp(b.ts, ET)
            clock = t.hour * 60 + t.minute
            if not daytime or clock > 948 or state not in ("trend", "range") or b.volume <= 0:
                continue
            if five[i] and five[i] == fifteen[i]:
                raw.update(select(a, analysis.get(i-1), b, five[i], clock > 570))
            for s in (-1, 1):
                tests = dict(ema=(a.fast-a.slow)*s > 0,
                             rsi=a.rsi is not None and (a.rsi-50)*s >= 5,
                             side=(b.close-a.vwap)*s > 0, five=five[i] == s,
                             fifteen=fifteen[i] == s, touch=b.low <= a.vwap <= b.high,
                             candle=(b.close-b.open)*s > 0)
                failed = [k for k in tests if not tests[k]]
                if len(failed) == 1:
                    misses.update(failed)
    if audit(inspect_day=visit)["regular"] != 17:
        raise ValueError("Frozen cohort changed")
    return raw, misses


if __name__ == "__main__":
    print("Adjusted November MNQ | pre-cooldown counts and sole failures", counts())
