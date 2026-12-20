"""Offline Core Position Trading. Caller supplies ordered executions, never broker orders."""
from dataclasses import dataclass
from decimal import (Context, Decimal as D, Inexact, InvalidOperation,
                     ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, localcontext)
from fractions import Fraction
from functools import wraps


_MODEL = Context(prec=28, rounding=ROUND_HALF_EVEN)


def model_precision(function):
    """Keep the caller's decimal precision, traps and flags out of the model."""
    @wraps(function)
    def isolated(*args, **kwargs):
        with localcontext(_MODEL):
            return function(*args, **kwargs)
    return isolated


def number(x, *, zero=False):
    text = str(x)
    if '_' in text:  # Decimal silently strips underscores, even in '5__0'.
        raise ValueError("expected a decimal number")
    try:
        v = D(text)
    except InvalidOperation as exc:
        raise ValueError("expected a decimal number") from exc
    if not v.is_finite() or v < 0 or (not zero and not v):
        raise ValueError("expected finite " + ("nonnegative" if zero else "positive") + " number")
    if v and not _MODEL.Emin <= v.adjusted() <= _MODEL.Emax:
        raise ValueError("number outside model exponent range")
    return v if v else D(0)


def _add(x, y):
    """Allow all decimal places and one carry digit when posting a balance."""
    if not x or not y:
        return x or y
    first = max(x.adjusted(), y.adjusted())
    last = min(x.as_tuple().exponent, y.as_tuple().exponent)
    with localcontext(prec=first - last + 2):
        return x + y


def _product(x, y):
    """Two finite decimal amounts need at most their combined digit count."""
    with localcontext(prec=len(x.as_tuple().digits) + len(y.as_tuple().digits)):
        return x * y


@dataclass(frozen=True)
class Order:
    limit: D
    qty: D


class Account:
    """Opening holdings are already purchased. Call start_day once per session.
    Income leaves cash and is tracked cumulatively. No fees, interest or taxes.
    """

    def __init__(self, baseline=10000, shares=200, cash=10000, multiplier=0.5):
        if baseline is None or multiplier is None:
            raise ValueError("baseline and multiplier are required")
        self.shares = number(shares)
        self.cash = number(cash, zero=True)
        self.income = D(0)
        self._orders = None
        self.configure(baseline, multiplier)

    @property
    @model_precision
    def equilibrium(self):
        return self.baseline / self.shares

    @property
    @model_precision
    def health(self):
        return min(D(1), self.cash / self.baseline)

    def _require_closed(self):
        if self._orders is not None:
            raise ValueError("close existing day first")

    @model_precision
    def configure(self, baseline=None, multiplier=None, deposit=0):
        self._require_closed()
        b = self.baseline if baseline is None else number(baseline)
        m = self.multiplier if multiplier is None else number(multiplier)
        if not D(".25") <= m <= D(".75"):
            raise ValueError("multiplier must be between 0.25 and 0.75")
        self.cash = _add(self.cash, number(deposit, zero=True))
        self.baseline, self.multiplier = b, m

    @model_precision
    def split(self, ratio):
        """New shares per old share. Caller must also adjust ATR and historical prices."""
        self._require_closed()
        self.shares = _product(self.shares, number(ratio))

    @model_precision
    def start_day(self, price, atr, tick=None):
        """Use completed session data. No tick means exact model limits.
        When tick is supplied, round to nearest tick before sizing.
        """
        self._require_closed()
        price, atr = Fraction(number(price)), Fraction(number(atr, zero=True))
        if tick is not None:
            tick = Fraction(number(tick))
        # Keep both the target and B/N exact through tick rounding and sizing.
        # A rounded repeating denominator can cost a whole lot at the boundary.
        base, cash, shares = map(Fraction, (self.baseline, self.cash, self.shares))
        equilibrium = base / shares
        target = base * atr * Fraction(self.multiplier) / price
        budget = min(cash, target * min(1, cash / (base * Fraction(35, 100))))
        scale = 1_000_000 if self.shares < 30 else 1
        orders = {}
        for side, limit, dollars in (
            ("buy", equilibrium - 2 * atr, budget),
            ("sell", equilibrium + atr / 2, target),
        ):
            if tick is not None:
                limit = ((limit / tick + Fraction(1, 2)) // 1) * tick
            if limit <= 0 or dollars == 0:
                continue
            lots = (dollars * scale) // limit
            if side == "sell":
                lots = min(lots, int((shares - 1) * scale))
            if lots > 0:
                # Expose a repeating price on the safe side of its exact bound.
                rounding = ROUND_FLOOR if side == "buy" else ROUND_CEILING
                with localcontext(rounding=rounding):
                    price_limit = D(limit.numerator) / limit.denominator
                orders[side] = Order(price_limit, D(lots) / scale)
        if len(orders) == 2 and orders["buy"].limit >= orders["sell"].limit:
            raise ValueError("rounded limits overlap")
        self._orders = orders
        return orders.copy()

    @model_precision
    def fill(self, side, price, qty=None):
        """Apply actual executions in sequence. Original day orders stay at original limits."""
        if side not in ("buy", "sell") or not self._orders or side not in self._orders:
            raise ValueError("no active order for this side")
        order = self._orders[side]
        p = number(price)
        q = order.qty if qty is None else number(qty)
        if q > order.qty:
            raise ValueError("fill exceeds remaining order")
        # Reject any execution that would round the outstanding order size.
        try:
            with localcontext() as ctx:
                ctx.traps[Inexact] = True
                remaining = order.qty - q
        except Inexact as exc:
            raise ValueError("fill exceeds quantity precision") from exc
        value = _product(p, q)
        payout = D(0)
        if side == "buy":
            if p > order.limit or value > self.cash:
                raise ValueError("buy exceeds limit or cash")
            shares = _add(self.shares, q)
            cash = _add(self.cash, value.copy_negate())
        else:
            shares = _add(self.shares, q.copy_negate())
            if p < order.limit or shares < 1:
                raise ValueError("sell below limit or would exhaust shares")
            if 2 * Fraction(self.cash) >= Fraction(self.baseline):
                payout = value * self.health / 2
            cash = _add(self.cash, _add(value, payout.copy_negate()))
        # Validate all balances before changing any. A sub-precision fill can
        # otherwise credit income while leaving the full quantity outstanding.
        income = _add(self.income, payout)
        if (remaining >= order.qty or shares == self.shares or cash == self.cash
                or (payout and income == self.income)):
            raise ValueError("fill is too small for balance precision")
        self.cash, self.shares, self.income = cash, shares, income
        if not remaining:
            del self._orders[side]
        else:
            self._orders[side] = Order(order.limit, remaining)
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

    @model_precision
    def split(self, ratio):
        r = number(ratio)
        self._seed /= r
        if self.previous is not None:
            self.previous /= r
        if self.value is not None:
            self.value /= r

    @model_precision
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
