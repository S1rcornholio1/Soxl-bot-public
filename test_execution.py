import unittest
from decimal import Decimal as D
from execution_check import simulate
from stress_execution import stress


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.data = [(str(i), D(50), D(52), D(48), D(50)) for i in range(14)]

    def test_sell_gap(self):
        bars = self.data + [('14',D(54),D(55),D(53),D(54))]
        for pct in (0,25,50,75,100):
            r = simulate(bars,pct)
            self.assertEqual(r['direct'],D(14)*pct/100)
            self.assertEqual(r['total'],20786+r['direct'])
            self.assertEqual(r['hold'],21600)

    def test_buy_gap(self):
        bars = self.data + [('14',D(40),D(41),D(39),D(40))]
        self.assertEqual(simulate(bars,100)['total'],18000)
        self.assertEqual(simulate(bars,0)['total'],17982)
        self.assertEqual(simulate(bars,100,miss=100)['fills'],0)

    def test_split_before_open(self):
        bars = self.data + [('14',D(25),D(25),D(25),D(25))]
        r = simulate(bars,100,{'14':2})
        self.assertEqual((r['total'],r['hold'],r['fills']),(20000,20000,0))

    def test_stress_smoke(self):
        counts = stress(500)
        self.assertEqual(counts['buy']+counts['sell']+counts['skipped'],500)
        self.assertGreater(counts['partial'],0)
