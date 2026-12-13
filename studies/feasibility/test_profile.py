from fractions import Fraction
from unittest import TestCase

from bot.account import Limits
from bot.guard import Snapshot, capacity
from bot.research_config import ResearchConfig
from studies.feasibility.profile import BUDGETS, RATIOS, snapshot, thresholds


class Feasibility(TestCase):
    def test_pine_budget_boundaries_and_original_diagnostics(self):
        for budget, expected in zip(BUDGETS, (0, 0, 1, 2, 3), strict=True):
            ticks, count, _ = snapshot(budget)
            self.assertEqual(count, expected)
            self.assertEqual(ticks * 50 + 350, budget * 100)

    def test_default_guard_agrees_including_daily_limit_and_invalid_config(self):
        for budget in BUDGETS:
            limit = snapshot(budget)[2]
            if limit is None:
                with self.assertRaises(ValueError):
                    ResearchConfig(risk_cents=budget*100)
                continue
            for d in (limit, limit+1):
                allowed = capacity(Snapshot(1000000, 1000000, 1000000),
                                   ResearchConfig(risk_cents=budget*100), Limits(),
                                   distance=d, tick=50, stressed_cost=800, volume=400, stress=True)
                self.assertEqual(allowed, int(d == limit))

    def test_break_even_and_profit_factor_identity(self):
        for r in RATIOS:
            for cost in (350, 700, 800):
                be, pf = thresholds(42, r, cost)
                win, loss = 2100*r-cost, 2100+cost
                self.assertEqual(be*win, (1-be)*loss)
                self.assertEqual(pf*win/((1-pf)*loss), Fraction(13, 10))

    def test_odd_tick_target_floored(self):
        self.assertEqual(thresholds(93, RATIOS[1], 350)[0], Fraction(5000, 5000+6600))

    def test_no_positive_payoff(self):
        self.assertIsNone(thresholds(4, RATIOS[0], 350))
