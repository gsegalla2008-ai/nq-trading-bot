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
                   or r.paths < MIN_PATHS or r.horizon < MIN_HOLDOUT for r in results)
            or len({r.horizon for r in results}) != 1
            or {(r.stress, r.block) for r in results} != required):
        return ("missing historical scenario coverage",)
    failures = []
    for r in results:
        if (r.net05 <= 0 or r.dd99*4 > ceiling*3 or r.account_halts or r.daily_halt_paths):
            failures.append(f"stress={r.stress} block={r.block} downside threshold")
    return tuple(failures)
