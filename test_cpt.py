import unittest
from decimal import Decimal as D, Inexact, ROUND_DOWN, localcontext
from fractions import Fraction
import audit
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

    def test_exact_size_boundaries(self):
        # Rounding ATR / price before multiplying can lose a full quantity step.
        for b, n, price, atr, side, expected in [
            (60, 40, '7.5', 1, 'sell', '2'),
            (69, 31, 75, 1, 'buy', '2'),
            (6, 2, 15, 2, 'sell', '0.1'),
            (84, 12, 84, 1, 'buy', '0.1'),
        ]:
            with self.subTest(baseline=b, side=side):
                order = Account(b, n, b).start_day(price, atr, '.01')[side]
                self.assertEqual(order.qty, D(expected))
        # Do not bump a genuinely sub-threshold size up to the next lot.
        self.assertEqual(Account(60, 40, 60).start_day('7.50001', 1, '.01')['sell'].qty, 1)

    def test_recurring_limits_do_not_lose_lots(self):
        # B/N repeats. The exact target divides the exact limit evenly.
        for b, n, price, atr, side, expected in [
            (50, 30, '18.75', '.5', 'buy', '1'),
            (50, 30, '18.75', '2', 'sell', '1'),
            (50, 3, '187.5', '5', 'buy', '.1'),
            (20, 3, '75', '8', 'sell', '.1'),
        ]:
            with self.subTest(shares=n, side=side):
                a = Account(b, n, b)
                order = a.start_day(price, atr)[side]
                self.assertEqual(order.qty, D(expected))
                a.fill(side, order.limit)
        self.assertNotIn('buy', Account(50, 30, 50).start_day('18.750001', '.5'))

    def test_tick_rounding_uses_exact_equilibrium(self):
        # One share count places the limit at 25.505, the other just below.
        for n, expected in [('2', '25.51'), ('2.0000000000000000000000000001', '25.50')]:
            orders = Account(50, n, 50).start_day(25, '1.01', '.01')
            self.assertEqual(orders['sell'].limit, D(expected))

    def test_partial_fill_is_independent_of_callers_precision(self):
        with localcontext() as ctx:
            ctx.clear_flags()
            ctx.prec, ctx.rounding = 6, ROUND_DOWN
            ctx.traps[Inexact] = True
            a = Account(50, 2, 50)
            orders = a.start_day(25, 2, '.01')
            self.assertEqual(orders['sell'].qty, D('.076923'))
            self.assertEqual(a.fill('sell', 26, '.000001'), D('.000013'))
            self.assertEqual((a.shares, a.cash), (D('1.999999'), D('50.000013')))
            a.fill('sell', 26)
            self.assertEqual(a.shares, D('1.923077'))
            self.assertEqual((ctx.prec, ctx.rounding, ctx.traps[Inexact]), (6, ROUND_DOWN, True))
            self.assertFalse(ctx.flags[Inexact])

    def test_independent_examples_with_foreign_precision(self):
        with localcontext() as ctx:
            ctx.prec, ctx.rounding = 6, ROUND_DOWN
            ctx.traps[Inexact] = True
            audit.ledger_test()
            audit.stress_test()

    def test_just_below_recovery_threshold_does_not_pay(self):
        cash = D('4999.9999999999999999999999998')
        a = Account(cash=cash)
        self.assertEqual(a.cash, cash)
        a.configure(deposit='1e-25')
        self.assertEqual(a.cash, D('4999.9999999999999999999999999'))
        a.start_day(50, 4)
        self.assertEqual(a.fill('sell', 52), 0)

    def test_split_after_growth_keeps_every_share_digit(self):
        initial = D(10000) / D('16.52')
        a = Account(shares=initial)
        order = a.start_day(10, 6, '.01')['buy']
        a.fill('buy', 4)
        a.close_day()
        a.split(2)
        self.assertEqual(Fraction(a.shares), 2 * (Fraction(initial) + Fraction(order.qty)))

    def test_fractional_proceeds_stay_in_cash_or_income(self):
        a = Account(50, 3, '27.91')
        px = a.start_day(20, 5)['sell'].limit
        initial = Fraction(a.cash)
        for i in range(1, 21):
            a.fill('sell', px, '.000001')
            self.assertEqual(Fraction(a.cash) + Fraction(a.income),
                             initial + i * Fraction(px) / 1_000_000)

    def test_no_overlapping_limits_after_tick_rounding(self):
        account = Account(50, 2, 50)
        with self.assertRaisesRegex(ValueError, 'overlap'):
            account.start_day(25, '.001', '.01')
        self.assertRaises(ValueError, account.fill, 'buy', 25)
        orders = account.start_day(25, 2, '.01')
        self.assertLess(orders['buy'].limit, orders['sell'].limit)

    def test_invalid_fill_cannot_create_income_or_change_remaining_size(self):
        account = Account()
        account.start_day(50, 4)
        for side, price in [('sell', 52), ('buy', 42)]:
            for qty in ('1e-35', '0.12345678901234567890123456789'):
                with self.subTest(side=side, qty=qty), self.assertRaises(ValueError):
                    account.fill(side, price, qty)
        self.assertEqual((account.cash, account.shares, account.income), (10000, 200, 0))
        self.assertEqual(account.fill('sell', 52), 182)
        account.fill('buy', 42)
        self.assertEqual((account.cash, account.shares), (9804, 202))

    def test_invalid_numeric_input_is_recoverable(self):
        self.assertRaises(ValueError, Account, baseline=None)
        self.assertRaises(ValueError, Account, multiplier=None)
        a = Account()
        for bad in (None, '', 'oops', True, 'Infinity', 'NaN', '1e1000000', '1e-1000000'):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                a.start_day(50, bad)
        a.start_day(50, 4)
        self.assertRaises(ValueError, a.fill, 'sell', 'bad')
        self.assertEqual(a.fill('sell', 52), 182)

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
