"""Seeded execution stresses. No account connection. Run without -O."""
from decimal import Decimal as D
from random import Random
from cpt import Account
from execution_check import verified_inputs, simulate


def stress(count=200000, seed=1942):
    if not __debug__:
        raise RuntimeError('Enable assertions')
    rng = Random(seed)
    tested = {'buy':0,'sell':0,'partial':0,'rejected':0,'skipped':0}
    for i in range(count):
        shares = rng.choice([1,2,29,30,31,200,500,1000])
        cash = D(rng.choice([0,1,349999,350000,350001,499999,500000,500001,
                             999999,1000000,rng.randrange(1500000)]))/100
        a = Account(shares=shares,cash=cash)
        price = a.equilibrium
        orders = a.start_day(price, price*rng.randrange(1,6100)/10000,tick='.01')
        side = rng.choice(['buy','sell'])
        order = orders.get(side)
        sign = 1 if side=='buy' else -1
        if order is None:
            tested['skipped'] += 1
            a.close_day()
            assert (a.cash,a.shares,a.income)==(cash,shares,0)
            continue
        before = (a.cash,a.shares,a.income)
        for p,q in [(order.limit+sign*D('.01'),order.qty),(order.limit,order.qty+1)]:
            try:
                a.fill(side,p,q)
            except ValueError:
                tested['rejected'] += 1
            else:
                raise AssertionError('Invalid execution accepted')
            assert (a.cash,a.shares,a.income)==before
        px = order.limit*(1-sign*D(rng.randrange(51))/100)
        step = D('.000001') if shares<30 else D(1)
        first = order.qty//(2*step)*step
        parts = [first,order.qty-first] if first and rng.randrange(2) else [order.qty]
        tested['partial'] += len(parts)==2
        for q in parts:
            old = a.cash
            payout = a.fill(side,px,q)
            expected = px*q*min(old,D(10000))/20000 if sign<0 and old>=5000 else D(0)
            assert abs(expected-payout)<D('1e-12')
            assert a.cash>=0 and a.shares>=1
        a.close_day()
        assert a.shares==shares+sign*order.qty
        assert abs(a.cash+a.income+sign*px*order.qty-cash)<D('1e-12')
        tested[side]+=1
    return tested


def missed_orders():
    _, raw, split = verified_inputs()
    for pct in (0,50,100):
        for miss in (5,15,30):
            runs = [simulate(raw,pct,{split:15},miss,i,1) for i in range(100)]
            wealth = sorted(r['total'] for r in runs)
            print('capture',pct,'miss',miss,'wins',sum(r['total']>r['hold'] for r in runs),
                  'median',round((wealth[49]+wealth[50])/2,2),'range',round(wealth[0],2),
                  round(wealth[-1],2),'ambiguous',sum(r['ambiguous'] for r in runs))


if __name__ == '__main__':
    print(stress(),flush=True)
    missed_orders()
