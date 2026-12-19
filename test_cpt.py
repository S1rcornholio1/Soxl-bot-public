import unittest
from decimal import Decimal as D
from cpt import Account, ATR14, Order


class Strategy(unittest.TestCase):
    def test_ledger(self):
        a = Account()
        for side, quantity, price, shares, cash, income in [
            ("buy", 9, "42", 209, "9622.00", "0.00"),
            ("sell", 8, "49.85", 201, "9828.94", "191.86"),
            ("buy", 9, "41.75", 210, "9453.19", "0.00"),
            ("sell", 8, "49.62", 202, "9662.52", "187.63"),
            ("sell", 7, "51.50", 195, "9848.85", "174.17"),
        ]:
            orders = a.start_day(50, 4, ".01")
            self.assertEqual(orders[side], Order(D(price), D(quantity)))
            self.assertEqual(round(a.fill(side, price), 2), D(income))
            self.assertEqual(a.shares, shares)
            self.assertEqual(round(a.cash, 2), D(cash))
            a.close_day()
        self.assertEqual(round(a.income, 2), D("553.66"))

    def test_slide(self):
        a = Account()
        p = D(50)
        for i in range(1, 43):
            side = "buy" if i <= 30 else "sell"
            order = a.start_day(p, p * D(".08"))[side]
            p = order.limit
            income = a.fill(side, p)
            a.close_day()
            if i == 30:
                self.assertEqual(a.shares, 575)
                self.assertEqual(round(a.cash), 773)
                self.assertEqual(round(a.cash + a.shares * p), 9469)
            if i < 42:
                self.assertEqual(income, 0)
            else:
                self.assertGreater(income, 0)
                self.assertEqual(round(p, 2), D("27.51"))

    def test_gaps_partial_and_expiry(self):
        a = Account()
        a.start_day(50, 4)
        a.fill("buy", 40, 4)
        self.assertRaises(ValueError, a.fill, "buy", 40, 6)
        self.assertRaises(ValueError, a.fill, "buy", 43)
        self.assertRaises(ValueError, a.fill, "sell", 51)
        self.assertEqual(a.fill("sell", 53), D(371) * D(".984") / 2)
        self.assertRaises(ValueError, a.fill, "sell", 53)
        a.close_day()
        self.assertRaises(ValueError, a.fill, "buy", 42)
        self.assertEqual(a.shares, 197)

    def test_health(self):
        for cash, qty, payout in [(0, 0, 0), (2000, 5, 0), (3500, 9, 0),
                                  (4999, 9, 0), (5000, 9, 91), (13000, 9, 182)]:
            a = Account(cash=cash)
            o = a.start_day(50, 4)
            self.assertEqual(o["buy"].qty if "buy" in o else 0, qty)
            self.assertEqual(a.fill("sell", 52), payout)

    def test_bounds(self):
        a = Account(shares=1)
        self.assertNotIn("sell", a.start_day(50, 4))
        self.assertNotIn("buy", Account().start_day(50, 25))
        self.assertEqual(Account().start_day(50, 0), {})
        self.assertEqual(Account(shares=20).start_day(500, 40)["buy"].qty, D(".952380"))
        self.assertRaises(ValueError, Account, multiplier=.8)
        self.assertRaises(ValueError, Account, shares=0)
        self.assertRaises(ValueError, Account, cash="NaN")

    def test_between_sessions(self):
        a = Account()
        a.start_day(50, 4)
        self.assertRaises(ValueError, a.configure, 12000)
        self.assertRaises(ValueError, a.split, 2)
        self.assertRaises(ValueError, a.start_day, 50, 4)
        a.close_day()
        a.configure(11000, .75, 1000)
        a.split(2)
        self.assertEqual(a.equilibrium, D("27.5"))
        self.assertEqual(a.cash, 11000)

    def test_atr(self):
        x = ATR14()
        for _ in range(13):
            self.assertIsNone(x.update(52, 48, 50))
        self.assertEqual(x.update(52, 48, 50), 4)
        x.split(2)
        self.assertEqual(x.update(30, 29, 30), D(31) / 14)
        self.assertRaises(ValueError, x.update, 20, 21, 22)


if __name__ == "__main__":
    unittest.main()
