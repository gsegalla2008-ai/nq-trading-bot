from unittest import TestCase

from bot.quality import Blocked
from bot.tensecond import Adjusted
from studies.phase7b import excursions


class Excursions(TestCase):
    def setUp(self):
        self.rows = [Adjusted(60+10*i,100,100,100,100,5,2) for i in range(60)]
        self.rows[0] = self.rows[0]._replace(low=99)
        self.rows[-1] = self.rows[-1]._replace(high=103)

    def test_extremes_include_first_and_last(self):
        fav, adv = excursions(self.rows,1)
        self.assertAlmostEqual(fav,300)
        self.assertAlmostEqual(adv,100)

    def test_short_swaps_exposure(self):
        self.assertEqual(excursions(self.rows,-1), excursions(self.rows,1)[::-1])

    def test_missing_final(self):
        with self.assertRaises(Blocked):
            excursions(self.rows[:-1],1)

    def test_duplicate(self):
        self.rows[20] = self.rows[19]
        with self.assertRaises(Blocked):
            excursions(self.rows,1)

    def test_no_direction(self):
        with self.assertRaises(Blocked):
            excursions(self.rows,0)

    def test_corrupt_range(self):
        self.rows[5] = self.rows[5]._replace(high=float("nan"))
        with self.assertRaises(Blocked):
            excursions(self.rows,1)
