"""Offline daily-bar comparison. No broker access."""
import csv
from decimal import Decimal as D
from cpt import Account, ATR14

def replay(first, begin='2020', gaps=True):
    atr = ATR14()
    a = None
    peak = [D(20000)]*3
    dd = [D(0)]*3
    fills = dual = 0
    with open('bars.csv') as f:
        rows = csv.reader(f)
        next(rows)
        prev = None
        for date,*prices in rows:
            o,h,l,c = map(D,prices)
            assert l <= min(o,c) <= max(o,c) <= h and l>0
            assert prev is None or date>prev
            prev=date
            if a is not None:
                orders=a.start_day(last,vol,tick='0.01')
                hits=[]
                for side,order in orders.items():
                    if not order or not order.qty: continue
                    p=order.limit
                    if side=='buy' and l<=p: hits.append((side,min(o,p),o<=p))
                    if side=='sell' and h>=p: hits.append((side,max(o,p),o>=p))
                if len(hits)==2 and not any(x[2] for x in hits): dual+=1
                for side,p,_ in sorted(hits,key=lambda x:(not x[2],x[0]!=first)):
                    a.fill(side,p if gaps else orders[side].limit)
                    fills+=1
                a.close_day()
            vol=atr.update(h,l,c)
            last=c
            if a is None and vol is not None and date>=begin:
                start=date
                initial=c
                a=Account(shares=D(10000)/c)
            if a is not None:
                values=[a.cash+a.shares*c+a.income,20000*c/initial,10000+10000*c/initial]
                for i,v in enumerate(values):
                    peak[i]=max(peak[i],v)
                    dd[i]=min(dd[i],v/peak[i]-1)
    print(start,date,first,'first',fills,'fills',dual,'ambiguous sessions')
    print('Withdrawn %.2f, ending account %.2f'%(a.income,values[0]-a.income))
    for label,v,d in zip(['CPT incl withdrawals','SOXL','Half SOXL + half cash'],values,dd):
        print('%s  %.2f  return %.2f%%  drawdown %.2f%%'%(label,v,100*(v/20000-1),100*d))
if __name__=='__main__':
    for side in ['buy','sell']: replay(side)
