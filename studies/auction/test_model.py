from unittest import TestCase

from .model import budget_stop_ticks, classify, close_bucket, profile, signals, traded_profile


class AuctionTests(TestCase):
    def setUp(self):
        self.value = profile({99: 2, 100: 6, 101: 2}, "minute close count")

    def test_expansion_and_lower_tie(self):
        self.assertEqual((self.value.val, self.value.poc, self.value.vah), (99, 100, 100))

    def test_prints_use_filled_size(self):
        p = traded_profile([(100, 1), (100, 1), (101, 9)])
        self.assertEqual((p.poc, p.val, p.vah, p.basis), (101, 101, 101, "traded volume"))

    def test_invalid_profiles(self):
        for prints in ([], [(1, 0)], [(1.5, 2)], [(1, True)]):
            with self.subTest(prints=prints), self.assertRaises(ValueError):
                traded_profile(prints)

    def test_adjusted_close_bucket(self):
        self.assertEqual(close_bucket(123.99), 123)
        with self.assertRaises(ValueError):
            close_bucket(float("nan"))

    def test_imbalance_requires_two_closes(self):
        self.assertEqual(classify(100, 101, self.value), "transition")
        self.assertEqual(signals(100, 101, 102, self.value)["acceptance"], 1)
        self.assertEqual(signals(101, 102, 103, self.value)["acceptance"], 0)
        self.assertEqual(signals(99, 98, 97, self.value)["regime"], -1)

    def test_failed_auction_requires_return_to_value(self):
        self.assertEqual(signals(100, 101, 100, self.value)["failure"], -1)
        self.assertEqual(signals(99, 98, 99, self.value)["failure"], 1)
        self.assertEqual(signals(100, 101, 98, self.value)["failure"], 0)

    def test_rotations_toward_poc(self):
        value = profile({95: 4, 100: 5, 105: 4}, "minute close count")
        self.assertEqual(signals(96, 95, 98, value)["regime"], 1)
        self.assertEqual(signals(104, 105, 102, value)["regime"], -1)
        self.assertEqual(signals(96, 95, 101, value)["rotation"], 0)

    def test_budget_and_granularity(self):
        self.assertEqual([budget_stop_ticks(x) for x in (2500, 5000, 7500, 10000)], [17, 42, 66, 66])
        self.assertIsNone(budget_stop_ticks(10000, 500, 3500))
        with self.assertRaises(ValueError):
            budget_stop_ticks(True)
