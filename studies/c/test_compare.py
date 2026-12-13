import unittest
from dataclasses import replace
from bot.strategy import Analysis
from bot.tensecond import Adjusted
from studies.c.compare import select


class Selection(unittest.TestCase):
    a = Analysis(102, 101, 55, 2, 100, 95, 101, 1)
    b = Adjusted(60, 101, 103, 100, 102, 10, 2)

    def test_inclusive_edges(self):
        self.assertEqual(select(self.a,self.a,self.b,1,True),set("ABCD"))

    def test_prior_session_cannot_trigger_retest(self):
        self.assertEqual(select(self.a,self.a,self.b,1,False),set("ABD"))

    def test_extension(self):
        self.assertEqual(select(replace(self.a,atr=1.99),self.a,self.b,1,True),set("ABC"))

    def test_no_current_break_required(self):
        self.assertEqual(select(replace(self.a,direction=0),self.a,self.b,1,True),set("BC"))

    def test_mirror(self):
        a = Analysis(98,99,45,2,100,99,105,-1)
        b = Adjusted(60,99,100,97,98,10,2)
        self.assertEqual(select(a,a,b,-1,True),set("ABCD"))

    def test_no_confirmation(self):
        for s in (None,0,-1):
            self.assertFalse(select(self.a,self.a,self.b,s,True))
