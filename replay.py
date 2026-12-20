"""Offline daily-bar comparison. No broker access."""
import csv
import os
import sys
from datetime import date
from decimal import Decimal as D
from hashlib import sha256
from io import StringIO
from pathlib import Path

from cpt import Account, ATR14, model_precision, number


BARS = Path(__file__).resolve().with_name('bars.csv')


def verify_bars(data):
    """Verify a user-supplied snapshot without distributing its data or digest."""
    expected = os.environ.get('SOXL_BARS_SHA256')
    if expected is None:
        return None
    digest = sha256(data).hexdigest()
    if digest != expected.lower():
        raise ValueError('bars.csv does not match SOXL_BARS_SHA256')
    return digest


def _day(text):
    if not isinstance(text, str) or date.fromisoformat(text).isoformat() != text:
        raise ValueError('expected YYYY-MM-DD')
    return text


def _bars(path):
    path = Path(path)
    if path.resolve() == BARS.resolve():
        # Parse the very bytes checked. Valid, sorted rows can still omit sessions.
        data = path.read_bytes()
        if verify_bars(data) is None:
            print('Unpinned bars.csv. Only row validation is available.', file=sys.stderr)
        source = StringIO(data.decode('utf-8-sig'), newline='')
    else:
        source = path.open(newline='', encoding='utf-8-sig')
    with source as stream:
        rows = csv.reader(stream, strict=True)
        try:
            if next(rows, None) != ['date', 'open', 'high', 'low', 'close']:
                raise ValueError('expected date,open,high,low,close header')
            prev = ''
            for row in rows:
                if len(row) != 5:
                    raise ValueError('expected five columns')
                day = _day(row[0])
                if day <= prev:
                    raise ValueError('duplicate or out-of-order session')
                o, h, l, c = map(number, row[1:])
                if not (l <= o <= h and l <= c <= h):
                    raise ValueError('open or close outside daily range')
                prev = day
                yield day, o, h, l, c
        except (ValueError, csv.Error) as exc:
            raise ValueError(f'{path} line {rows.line_num}: {exc}') from exc


def _hits(orders, o, h, l, first, gaps):
    """A gap through a limit takes precedence over a later intraday touch."""
    hits = []
    for side, order in orders.items():
        limit = order.limit
        if side == 'buy' and l <= limit:
            # The worst plausible buy cannot exceed either the limit or the high.
            hits.append((side, min(limit, o if gaps else h), o <= limit))
        if side == 'sell' and h >= limit:
            hits.append((side, max(limit, o if gaps else l), o >= limit))
    return sorted(hits, key=lambda x: (not x[2], x[0] != first))


@model_precision
def replay(first, begin='2020', gaps=True, *, path=BARS):
    """Start on or after an ISO year, month or day with a completed ATR seed."""
    if first not in ('buy', 'sell') or type(gaps) is not bool:
        raise ValueError('first must be buy or sell and gaps must be a boolean')
    if not isinstance(begin, str):
        raise ValueError('expected an ISO start date')
    begin = _day(begin + {4: '-01-01', 7: '-01'}.get(len(begin), ''))
    atr = ATR14()
    account = None
    peak = [D(20000)] * 3
    dd = [D(0)] * 3
    fills = dual = constrained = 0
    for day, o, h, l, c in _bars(path):
        if account is not None:
            orders = account.start_day(last, vol, tick='0.01')
            hits = _hits(orders, o, h, l, first, gaps)
            if len(hits) == 2 and not any(hit[2] for hit in hits):
                dual += 1
            for side, price, _ in hits:
                if not l <= price <= h:
                    raise ValueError(f'{day} simulated fill outside daily range')
                if not gaps and price != orders[side].limit:
                    constrained += 1
                account.fill(side, price)
                fills += 1
            account.close_day()
        vol = atr.update(h, l, c)
        last = c
        if account is None:
            if vol is None or day < begin:
                continue
            start = day
            initial = c
            account = Account(shares=D(10000) / c)
        values = [account.cash + account.shares * c + account.income,
                  20000 * c / initial, 10000 + 10000 * c / initial]
        for i, value in enumerate(values):
            peak[i] = max(peak[i], value)
            dd[i] = min(dd[i], value / peak[i] - 1)

    if account is None:
        raise ValueError(f'no eligible session from {begin} with 14 completed bars')
    print(start, day, first, 'first', fills, 'fills', dual, 'ambiguous sessions')
    if not gaps:
        print(constrained, 'range-constrained fills in the adverse price stress test')
    print(f'Withdrawn {account.income:.2f}, ending account {values[0] - account.income:.2f}')
    for label, v, d in zip(['CPT incl withdrawals', 'SOXL', 'Half SOXL + half cash'], values, dd):
        print(f'{label}  {v:.2f}  return {100 * (v / 20000 - 1):.2f}%  drawdown {100 * d:.2f}%')


if __name__ == '__main__':
    for side in ('buy', 'sell'):
        replay(side)
