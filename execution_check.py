"""SOXL execution sensitivity. Local authorized CSV inputs only, no broker access."""
import csv
from decimal import Decimal as D
from random import Random
from cpt import Account, ATR14


def load(path):
    with open(path) as f:
        rows = csv.reader(f)
        if next(rows) != ['date', 'open', 'high', 'low', 'close']:
            raise ValueError('Expected date,open,high,low,close')
        data = [(day, *map(D, prices)) for day, *prices in rows]
    for i, (day, o, h, l, c) in enumerate(data):
        if not (0 < l <= min(o,c) <= max(o,c) <= h) or (i and data[i-1][0] >= day):
            raise ValueError(day)
    if len(data) < 15:
        raise ValueError('Need 15+ sessions')
    return data


def simulate(data, capture, splits=None, miss=0, seed=0, penetration=0):
    """Capture percent of favorable opening gap. Penetration is in cents."""
    if not (0 <= capture <= 100 and 0 <= miss <= 100 and penetration >= 0):
        raise ValueError('Invalid assumptions')
    rng = Random(seed)
    atr, a = ATR14(), None
    initial = D(20000)
    peak, drawdown = initial, D(0)
    fills = gaps = dual = 0
    savings = turnover = D(0)
    already_crossed = 0
    previous_edge = D(0)
    for day, o, h, l, c in data:
        ratio = (splits or {}).get(day, 1)
        if ratio != 1:
            atr.split(ratio)
            if a is not None:
                a.split(ratio)
                hold *= ratio
        if a is not None:
            orders = a.start_day(atr.previous, atr.value, tick='.01')
            hits = []
            for side, order in orders.items():
                sign = 1 if side == 'buy' else -1
                extreme = l if sign == 1 else h
                if sign*(order.limit-extreme) < D(penetration)/100:
                    continue
                gap = max(D(0), sign*(order.limit-o))
                if miss and rng.randrange(100) < miss:
                    continue
                hits.append((sign*(order.limit-o) >= 0, side, order, sign, gap))
            dual += len(hits) == 2 and not any(hit[0] for hit in hits)
            # Opening orders first. Buy first for unresolved intraday ties.
            for _, side, order, sign, gap in sorted(hits, key=lambda x: not x[0]):
                gain = gap*D(capture)/100
                price = order.limit-sign*gain
                a.fill(side, price)
                savings += gain*order.qty
                turnover += price*order.qty
                gaps += gap > 0
                if gap > 0 and sign*(order.limit-atr.previous) > 0:
                    already_crossed += 1
                    previous_edge += gain*order.qty
                fills += 1
            a.close_day()
        atr.update(h,l,c)
        if a is None and atr.value is not None:
            hold = initial/c
            a = Account(shares=hold/2)
        if a is not None:
            wealth = a.cash + a.shares*c + a.income
            peak = max(peak,wealth)
            drawdown = min(drawdown,wealth/peak-1)
    return dict(total=wealth, hold=hold*c, fills=fills, gaps=gaps, direct=savings,
                previous_cross=already_crossed, previous_edge=previous_edge, turnover=turnover, drawdown=drawdown, ambiguous=dual)


def verified_inputs():
    adj, raw = load('bars.csv'), load('raw.csv')
    if [x[0] for x in adj] != [x[0] for x in raw]:
        raise ValueError('Session mismatch')
    split = '2021-03-02'
    if not ('2020-07-27' <= raw[0][0] < split and raw[-1][0] <= '2026-12-18'
            and any(row[0] == split for row in raw)):
        raise ValueError('Check corporate actions for the requested window')
    for x,y in zip(adj,raw):
        ratio = 15 if x[0] < split else 1
        if any(abs(p-q/ratio) > D('.011') for p,q in zip(x[1:],y[1:])):
            raise ValueError('Unexpected adjustment on '+x[0])
    return adj, raw, split


def compare():
    adj, raw, split = verified_inputs()
    for name, data, splits in [('adjusted',adj,{}),('native',raw,{split:15})]:
        print(name)
        for pct in [0,25,50,75,100]:
            print(pct, {k:round(float(v),4) for k,v in simulate(data,pct,splits).items()})


if __name__ == '__main__':
    compare()
