"""One-MNQ algebra only. Integer cents. No order, data, broker or account dependencies."""
from fractions import Fraction

BUDGETS = (25, 50, 75, 100, 150)
STOPS = (111, 188, 250)  # user-reported December diagnostics, ticks
RATIOS = (Fraction(1), Fraction(3, 2), Fraction(2))


def thresholds(ticks, reward, cost):
    if type(ticks) is not int or ticks < 4 or reward not in RATIOS or type(cost) is not int or cost < 0:
        raise ValueError("Invalid scenario")
    win = int(ticks * reward) * 50 - cost
    loss = ticks * 50 + cost
    if win <= 0:
        return None
    return Fraction(loss, win + loss), Fraction(13 * loss, 10 * win + 13 * loss)


def snapshot(budget):
    if type(budget) is not int or budget not in BUDGETS:
        raise ValueError("Unknown budget")
    pine = (budget * 100 - 350) // 50
    # Fresh Python ledger: 75 daily and 150 cumulative, strictly inside both.
    # ResearchConfig rejects risk >= 150 before any replay.
    cap = min(budget * 100, 7499, 14999)
    python = (cap - 800) // 100 if budget < 150 else None
    return pine, sum(t <= pine for t in STOPS), python


if __name__ == "__main__":
    print("THEORETICAL ONLY | budget, Pine ticks, December affordable, Python fresh ticks")
    for budget in BUDGETS:
        ticks, count, limit = snapshot(budget)
        print(budget, ticks, count, limit)
        for cost in (350, 700, 800):
            print("  Fixed distance at Pine ceiling, cost cents", cost,
                  "BE / PF1.30 boundaries (%)",
                  *["/".join(f"{100*float(p):.2f}" for p in thresholds(ticks, r, cost))
                    for r in RATIOS])
