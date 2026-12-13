"""Research v1. Necessary exclusions only, never automatic approval."""
from .account import Ledger

MIN_SESSIONS = 252
MIN_FORWARD = 6
MIN_OOS = 100
MIN_HOLDOUT = 60
MIN_HOLDOUT_TRADES = 50
MIN_PATHS = 10_000


def summary():
    return (f"Research v1 | BLOCKED. Per root: {MIN_SESSIONS} licensed outright sessions, "
            f"{MIN_FORWARD} forward folds, {MIN_OOS} forward trades, "
            f"{MIN_HOLDOUT} untouched holdout sessions / {MIN_HOLDOUT_TRADES} trades. "
            "Normal PF >=1.20, stress PF >=1.00, positive net and 5th percentile resampled net. "
            "No invalid runs, halts or unresolved fills. "
            f"{MIN_PATHS} paths per scenario and block length. See research protocol. "
            "No purchase or live authorization.")


def holdout_failures(ledger, ceiling):
    """Check one fixed holdout. Empty reasons cannot clear other evidence gates."""
    if (type(ledger) is not Ledger or ledger.kind != "historical" or not ledger.days
            or type(ceiling) is not int or ceiling <= 0):
        return ("reviewed historical ledger and drawdown ceiling required",)
    s = ledger.stats
    failures = []
    if len(ledger.days) != ledger.scheduled or len(ledger.days) < MIN_HOLDOUT:
        failures.append("incomplete or short holdout")
    if s.count < MIN_HOLDOUT_TRADES or s.net <= 0 or s.expectancy_cents is None or s.expectancy_cents <= 0:
        failures.append("insufficient trades or nonpositive expectancy")
    if s.profit_factor is None or s.profit_factor*100 < (100 if ledger.stress else 120):
        failures.append("profit factor")
    if any(d.replay.halted for d in ledger.days) or s.max_drawdown*4 > ceiling*3:
        failures.append("halt or drawdown above 75% of buffered ceiling")
    return tuple(failures)


def bootstrap_failures(results, ceiling):
    """Assess one root's fixed, same-horizon scenario set without enabling anything."""
    from .validation import Bootstrap
    if type(ceiling) is not int or ceiling <= 0 or type(results) is not tuple:
        return ("invalid screening inputs",)
    required = {(stress, block) for stress in (False, True) for block in (2, 5, 10)}
    if (len(results) != len(required)
            or any(type(r) is not Bootstrap or r.kind != "historical" or type(r.stress) is not bool
                   or any(type(x) is not int for x in (r.seed, r.paths, r.block, r.horizon,
                       r.account_halts, r.daily_halt_paths, r.median_net, r.dd95, r.dd99, r.net05))
                   or not 0 <= r.dd95 <= r.dd99 or r.net05 > r.median_net
                   or r.seed != 42 or r.paths < MIN_PATHS or r.horizon < MIN_HOLDOUT for r in results)
            or len({(r.horizon, r.paths) for r in results}) != 1
            or {(r.stress, r.block) for r in results} != required):
        return ("missing historical scenario coverage",)
    failures = []
    for r in results:
        if (r.net05 <= 0 or r.dd99*4 > ceiling*3 or r.account_halts or r.daily_halt_paths):
            failures.append(f"stress={r.stress} block={r.block} downside threshold")
    return tuple(failures)


def forward_failures(trials, plan, count, ceiling):
    """Check all expected forward cells. Do not mix holdout or pool across roots."""
    from .account import metrics
    from .validation import Plan, Trial
    if (type(plan) is not Plan or type(trials) is not tuple or type(count) is not int
            or type(ceiling) is not int or ceiling <= 0 or count < MIN_SESSIONS
            or plan.train < 60 or plan.forward < 10 or plan.holdout < MIN_HOLDOUT):
        return ("insufficient plan",)
    folds = plan.splits(count)
    names = ("normal", "stress", "thin", "fees", "slippage")
    expected = {(f"{i} forward", name): part for i, (_, part) in enumerate(folds, 1)
                for name in names}
    if len(folds) < MIN_FORWARD:
        return ("insufficient folds",)
    groups = {name: [] for name in names}
    dates, contracts = {}, set()
    for trial in trials:
        if type(trial) is not Trial:
            return ("unexpected trial",)
        if trial.label.endswith(" train"):
            continue
        part = expected.pop((trial.label, trial.scenario), None)
        ledger = trial.ledger
        if (not part or trial.blocked or trial.kind != "historical" or type(ledger) is not Ledger
                or ledger.kind != "historical" or ledger.stress is not (trial.scenario != "normal")
                or (trial.first, trial.end) != (part.start, part.stop)
                or len(ledger.days) != ledger.scheduled or ledger.scheduled != plan.forward
                or any(d.replay.halted or d.replay.kind != "historical" for d in ledger.days)
                or ledger.stats != metrics(ledger.days) or ledger.stats.max_drawdown*4 > ceiling*3):
            return ("invalid forward cell",)
        for i, d in enumerate(ledger.days, part.start):
            contracts.add(d.replay.contract)
            if dates.setdefault(i, d.trade_date) != d.trade_date:
                return ("unmatched scenarios",)
        groups[trial.scenario].append(ledger)
    sequence = [dates[i] for i in sorted(dates)]
    if expected or sequence != sorted(set(sequence)) or len(contracts) != 1:
        return ("missing, overlapping or mixed forward data",)
    failures = []
    for name, group in groups.items():
        s = metrics([d for ledger in group for d in ledger.days])
        if (sum(l.stats.net > 0 for l in group)*3 < 2*len(group)
                or s.count < MIN_OOS or s.net <= 0 or s.profit_factor is None
                or s.profit_factor*100 < (120 if name == "normal" else 100)):
            failures.append(name+" forward performance")
    return tuple(failures)
