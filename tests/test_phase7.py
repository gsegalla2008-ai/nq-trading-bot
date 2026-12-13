from dataclasses import replace
from unittest import TestCase

from bot.account import Carry, Limits, fixtures
from bot.backtest import _steps
from bot.context_study import agreement, context
from bot.quality import Blocked
from bot.research_config import ResearchConfig
from bot.tensecond import Adjusted


def same_minute(volume, guard):
    w = fixtures()[0]
    bars = list(w.bars)
    bars[25] = replace(bars[25], volume=volume)
    bars[26] = replace(bars[26], low=999)
    it = _steps(replace(w,bars=tuple(bars)), ResearchConfig(), w.end,
                carry=Carry(1000000,1000000,7500), guard=guard)
    while True:
        try:
            next(it)
        except StopIteration as done:
            return done.value


class GuardedExit(TestCase):
    def test_shared_capacity(self):
        r = same_minute(400, (Limits(),0))
        self.assertEqual(r, same_minute(400,None))
        self.assertEqual(r.trades[0].reason,"stop")
        self.assertEqual(r.trades[0].entered,r.trades[0].exited)

    def test_missing_exit_capacity(self):
        with self.assertRaisesRegex(Blocked, "Exit liquidity"):
            same_minute(399,(Limits(),0))

    def test_streak_blocks_pending_entry(self):
        self.assertFalse(same_minute(400,(Limits(),2)).trades)


class Frames(TestCase):
    def setUp(self):
        start = fixtures()[0].bars[0].ts
        self.bars = [Adjusted(start+60*i,100+i,100+i,100+i,100+i,1,1) for i in range(359)]

    def test_first_complete_frame(self):
        for width in (5,15):
            seq = context(self.bars,width)
            self.assertEqual(seq.index(1),21*width-1)
            self.assertTrue(all(x is None for x in seq[:21*width-1]))

    def test_forming_bar_cannot_change_context(self):
        for width in (5,15):
            seq = context(self.bars,width)
            changed = self.bars[:315]+[b._replace(close=1,low=1) for b in self.bars[315:]]
            self.assertEqual(context(changed,width)[:314+width],seq[:314+width])

    def test_missing_grid_rejected(self):
        with self.assertRaises(Blocked):
            context(self.bars[:23]+self.bars[24:],5)

    def test_missing_open_rejected(self):
        with self.assertRaises(Blocked):
            context(self.bars[1:],15)

    def test_direction_relative(self):
        self.assertEqual(agreement(-1,-1,-1),"both")
        self.assertEqual(agreement(-1,1,-1),"15only")
        self.assertEqual(agreement(1,1,-1),"5only")
        self.assertEqual(agreement(1,0,1),"neutral")
        self.assertEqual(agreement(-1,-1,None),"warmup")
