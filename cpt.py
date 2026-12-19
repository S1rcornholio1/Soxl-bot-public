"""Offline Core Position Trading. Caller supplies ordered executions, never broker orders."""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_DOWN, ROUND_HALF_UP


def number(x, *, zero=False):
    v = D(str(x))
    if not v.is_finite() or v < 0 or (not zero and not v):
        raise ValueError("expected finite " + ("nonnegative" if zero else "positive") + " number")
    return v


@dataclass(frozen=True)
class Order:
    limit: D
    qty: D


class Account:
    """Opening holdings are already purchased. Call start_day once per session.
    Income leaves cash and is tracked cumulatively. No fees, interest or taxes.
    """

    def __init__(self, baseline=10000, shares=200, cash=10000, multiplier=0.5):
        self.shares = number(shares)
        self.cash = number(cash, zero=True)
        self.income = D(0)
        self._orders = None
        self.configure(baseline, multiplier)

    @property
    def equilibrium(self):
        return self.baseline / self.shares

    @property
    def health(self):
        return min(D(1), self.cash / self.baseline)

    def _require_closed(self):
        if self._orders is not None:
            raise ValueError("close existing day first")

    def configure(self, baseline=None, multiplier=None, deposit=0):
        self._require_closed()
        b = self.baseline if baseline is None else number(baseline)
        m = self.multiplier if multiplier is None else number(multiplier)
        if not D(".25") <= m <= D(".75"):
            raise ValueError("multiplier must be between 0.25 and 0.75")
        self.cash += number(deposit, zero=True)
        self.baseline, self.multiplier = b, m

    def split(self, ratio):
        """New shares per old share. Caller must also adjust ATR and historical prices."""
        self._require_closed()
        self.shares *= number(ratio)

    def start_day(self, price, atr, tick=None):
        """Use completed session data. No tick means exact model limits.
        When tick is supplied, round to nearest tick before sizing.
        """
        self._require_closed()
        price, atr = number(price), number(atr, zero=True)
        if tick is not None:
            tick = number(tick)
        target = self.baseline * (atr / price) * self.multiplier
        budget = min(self.cash, target * min(D(1), self.health / D(".35")))
        orders = {}
        for side, limit, dollars in (
            ("buy", self.equilibrium - 2 * atr, budget),
            ("sell", self.equilibrium + atr / 2, target),
        ):
            if tick is not None:
                limit = (limit / tick).to_integral_value(rounding=ROUND_HALF_UP) * tick
            if limit <= 0 or dollars == 0:
                continue
            step = D(".000001") if self.shares < 30 else D(1)
            qty = (dollars / limit).quantize(step, rounding=ROUND_DOWN)
            if qty * limit > dollars:
                qty -= step
            if side == "sell":
                qty = min(qty, self.shares - 1).quantize(step, rounding=ROUND_DOWN)
            if qty > 0:
                orders[side] = Order(limit, qty)
        self._orders = orders
        return orders.copy()

    def fill(self, side, price, qty=None):
        """Apply actual executions in sequence. Original day orders stay at original limits."""
        if not self._orders or side not in self._orders:
            raise ValueError("no active order for this side")
        order = self._orders[side]
        p = number(price)
        q = order.qty if qty is None else number(qty)
        if q > order.qty:
            raise ValueError("fill exceeds remaining order")
        value = p * q
        payout = D(0)
        if side == "buy":
            if p > order.limit or value > self.cash:
                raise ValueError("buy exceeds limit or cash")
            self.cash -= value
            self.shares += q
        else:
            if p < order.limit or self.shares - q < 1:
                raise ValueError("sell below limit or would exhaust shares")
            if self.health >= D(".5"):
                payout = value * self.health / 2
            self.cash += value - payout
            self.income += payout
            self.shares -= q
        if q == order.qty:
            del self._orders[side]
        else:
            self._orders[side] = Order(order.limit, order.qty - q)
        return payout

    def close_day(self):
        """Expire any unfilled balances."""
        self._orders = None


class ATR14:
    """Wilder ATR on completed sessions, seeded by 14 true ranges.
    First true range is high minus low. Apply splits before new-scale bars.
    """
    def __init__(self):
        self.previous = self.value = None
        self._seed = D(0)
        self._count = 0

    def split(self, ratio):
        r = number(ratio)
        self._seed /= r
        if self.previous is not None:
            self.previous /= r
        if self.value is not None:
            self.value /= r

    def update(self, high, low, close):
        h, l, c = map(number, (high, low, close))
        if not l <= c <= h:
            raise ValueError("invalid bar")
        tr = h - l if self.previous is None else max(h, self.previous) - min(l, self.previous)
        self.previous = c
        if self.value is None:
            self._seed += tr
            self._count += 1
            if self._count == 14:
                self.value = self._seed / 14
        else:
            self.value = (13 * self.value + tr) / 14
        return self.value
