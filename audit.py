"""Independent checks of the supplied math and local file integrity."""
import hashlib
import os
from decimal import Context, Decimal, localcontext
from fractions import Fraction as F
from pathlib import Path
import cpt
from replay import BARS, verify_bars

ROOT = Path(__file__).resolve().parent
FILES = ('audit.py', 'cpt.py', 'replay.py', 'sensitivity.py', 'test_cpt.py', 'test_replay.py')


def verify_snapshot():
    """Check all source files and any explicitly pinned local snapshot."""
    manifest = (ROOT / 'hashes.txt').read_text(encoding='ascii').splitlines()
    digests = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
    for name, digest in digests.items():
        if manifest.count(f'{digest}  {name}') != 1:
            raise RuntimeError(f'{name} missing, duplicated or changed against hashes.txt')
    if len(manifest) != len(FILES):
        raise RuntimeError('unexpected entry in hashes.txt')
    if 'SOXL_BARS_SHA256' in os.environ:
        digests[BARS.name] = verify_bars(BARS.read_bytes())
    return digests

# Card 4. Each row gives the execution followed by the card's post-fill state
# and next buy and sell orders. The five-row illustration freezes target size.
LEDGER = [
    (9, "42.00", 209, "9622.00", "96.22", "0", "47.85", 10, "39.85", 8, "49.85"),
    (-8, "49.85", 201, "9828.94", "98.29", "191.86", "49.75", 9, "41.75", 7, "51.75"),
    (9, "41.75", 210, "9453.19", "94.53", "0", "47.62", 10, "39.62", 8, "49.62"),
    (-8, "49.62", 202, "9662.52", "96.63", "187.63", "49.50", 9, "41.50", 7, "51.50"),
    (-7, "51.50", 195, "9848.85", "98.49", "174.17", "51.28", 9, "43.28", 7, "53.28"),
]

def check(label, actual, expected, precision=None):
    x, y = F(str(actual)), F(str(expected))
    if precision is None:
        ok = abs(x-y) < F(1, 10**8)
    else:
        ok = round(x, precision) == y
    if not ok:
        raise AssertionError(f'{label}: got {actual}, expected {expected}')

def stress_reference():
    """Exact rational oracle, using ATR equal to 8% of previous execution."""
    price, reserve, n, withdrawn = F(50), F(10000), 200, F(0)
    for step in range(1, 43):
        before, prev = reserve, withdrawn
        if step <= 30:
            price = F(10000, n) - price * F(4, 25)
            qty = min(F(400), before * F(4, 35)) // price
        else:
            price = F(10000, n) + price / 25
            qty = -(400 // price)
            if before >= 5000:
                withdrawn += -qty * price * min(before, 10000) / 20000
        n += qty
        reserve = before - qty*price - (withdrawn-prev)
        yield step, price, qty, n, reserve, withdrawn

def ledger_test():
    account = cpt.Account(baseline=10000, shares=200, cash=10000)
    orders = account.start_day(50, 4, tick='0.01')
    check('initial sell', orders['sell'].limit, 52)
    check('initial sell qty', orders['sell'].qty, 7)
    for i, row in enumerate(LEDGER, 1):
        q, px, shares, cash, health, income, equilibrium, bq, bp, sq, sp = row
        side = 'buy' if q > 0 else 'sell'
        check(f'{i} limit', orders[side].limit, px)
        check(f'{i} qty', orders[side].qty, abs(q))
        check(f'{i} income', account.fill(side, px), income, 2)
        account.close_day()
        check(f'{i} shares', account.shares, shares)
        check(f'{i} reserve', account.cash, cash, 2)
        check(f'{i} health', F(account.health)*100, health, 2)
        check(f'{i} E', account.equilibrium, equilibrium, 2)
        orders = account.start_day(50, 4, tick='0.01')
        for side, qty, price in [('buy', bq, bp), ('sell', sq, sp)]:
            check(f'{i} next {side} qty', orders[side].qty, qty)
            check(f'{i} next {side} limit', orders[side].limit, price)
    check('withdrawals', account.income, '553.66', 2)
    account.close_day()

def stress_test():
    account = cpt.Account(baseline=10000, shares=200, cash=10000)
    price = Decimal(50)
    for step, expected_price, qty, n, reserve, income in stress_reference():
        side = 'buy' if qty > 0 else 'sell'
        # Preserve the full 8% input independently of the engine's context.
        with localcontext(Context(prec=40)):
            atr = price * Decimal('0.08')
        order = account.start_day(price, atr)[side]
        price = order.limit
        check(f'{step} price', price, expected_price)
        check(f'{step} size', order.qty, abs(qty))
        account.fill(side, price)
        account.close_day()
        check(f'{step} shares', account.shares, n)
        check(f'{step} balance', account.cash, reserve)
        check(f'{step} distribution', account.income, income)
        if step in (13, 14, 16, 17):
            threshold = 5000 if step < 15 else 3500
            check(f'{step} below {threshold}', int(account.cash < threshold), int(step in (14, 17)))
        if step == 30:
            check('slide price', price, '15.12', 2)
            check('slide value', F(account.cash) + F(price)*F(account.shares), 9469, 0)
            check('slide reserve', account.cash, 773, 0)
            check('slide E', account.equilibrium, '17.39', 2)
            check('slide average cost', (20000-F(account.cash))/F(account.shares), '33.44', 2)
            check('last buy', F(order.qty)*F(price), 91, 0)
        if step == 41:
            check('no early income', account.income, 0)
        if step == 42:
            check('restart price', price, '27.51', 2)
            check('restart income', account.income, '97.28', 2)

if __name__ == '__main__':
    before = verify_snapshot()
    ledger_test()
    stress_test()
    if before != verify_snapshot():
        raise RuntimeError('Snapshot changed mid-audit')
    print('PASS: source checksums, five ledger rows, 30 buys, 12 recovery sells.')
    if BARS.name in before:
        print('PASS: local bars.csv checksum.')
    print('cpt.py SHA-256', before['cpt.py'])
