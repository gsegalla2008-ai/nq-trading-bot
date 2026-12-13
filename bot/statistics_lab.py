"""Exploratory session statistics. No annualization or automatic acceptance."""
from dataclasses import dataclass
from math import sqrt, isfinite
from random import Random
from statistics import fmean, stdev

from .account import Ledger, metrics
from .quality import Blocked


@dataclass(frozen=True)
class Distribution:
    mean: float
    downside: float
    sharpe: float | None
    sortino: float | None
    interval: tuple[float, float]


def block_interval(values, *, block=5, paths=10000, seed=42):
    """95% percentile interval for mean daily return. Whole moving blocks."""
    if (type(values) is not tuple or type(block) is not int or type(paths) is not int
            or type(seed) is not int or not 2 <= block <= 10 or not 60 <= len(values) <= 1500
            or not 10000 <= paths <= 100000
            or any(type(x) not in (int,float) or not isfinite(x) or x <= -1 for x in values)):
        raise Blocked("Invalid resampling evidence")
    n = len(values)
    rng = Random(seed)
    sums = [fmean(values[i:i+block])*block for i in range(n-block+1)]
    count, rest = divmod(n,block)
    out = []
    for _ in range(paths):
        total = sum(rng.choice(sums) for _ in range(count))
        if rest:
            i = rng.randrange(n-rest+1)
            total += sum(values[i:i+rest])
        out.append(total/n)
    out.sort()
    return out[(paths*25-1)//1000], out[(paths*975-1)//1000]


def distribution(values):
    ci = block_interval(values)
    mu = fmean(values)
    sigma = stdev(values)
    down = sqrt(fmean(min(0,x)**2 for x in values))
    return Distribution(mu, down, mu/sigma if sigma else None, mu/down if down else None, ci)


def describe(ledger):
    """Only for reviewed, complete single-contract ledgers. Always retain source label."""
    if (type(ledger) is not Ledger or ledger.kind != "historical"
            or len(ledger.days) != ledger.scheduled or not 60 <= ledger.scheduled <= 1500
            or ledger.stats.count < 100 or ledger.stats != metrics(ledger.days)):
        raise Blocked("Insufficient reviewed account evidence")
    previous = None
    values, wins, losses = [], [], []
    for d in ledger.days:
        r = d.replay
        if (r.kind != ledger.kind or r.halted or d.opening <= 0 or d.closing <= 0
                or r.contract != ledger.days[0].replay.contract or d.closing-d.opening != r.net
                or sum(t.net_cents for t in r.trades) != r.net
                or any(t.kind != r.kind or t.contract != r.contract for t in r.trades)
                or (previous and (d.trade_date <= previous.trade_date or d.opening != previous.closing))):
            raise Blocked("Inconsistent account history")
        previous = d
        values.append(r.net/d.opening)
        wins.extend(t.net_cents for t in r.trades if t.net_cents > 0)
        losses.extend(t.net_cents for t in r.trades if t.net_cents < 0)
    return dict(kind=ledger.kind, daily=distribution(tuple(values)),
                avg_win_cents=fmean(wins) if wins else None, avg_loss_cents=fmean(losses) if losses else None,
                recovery=ledger.stats.net_to_drawdown)
