import math
from bisect import bisect_right
from collections import defaultdict
from datetime import timedelta
from itertools import accumulate

from dateutil.relativedelta import relativedelta

from odoo.tools import float_round

# everything dated before today is planned in one column
LATE = -1


def period_start(day, period, week_start=1):
    """ First day of the day, week or month of a date; ``week_start`` is 1 for Monday, 7 for Sunday. """
    if period == 'month':
        return day.replace(day=1)
    if period == 'week':
        return day - timedelta(days=(day.isoweekday() - week_start) % 7)
    return day


def period_stop(start, period):
    if period == 'month':
        return start + relativedelta(months=1, days=-1)
    return start + timedelta(days=6 if period == 'week' else 0)


def spread(quantity, date_from, date_to, start, stop, digits):
    """ Share of a quantity typed for ``date_from`` to ``date_to`` that falls in ``start`` to ``stop``.

    The shares are rounded on the running total, so that the shares of all periods give the quantity itself.
    """
    start, stop = max(start, date_from), min(stop, date_to)
    if start > stop:
        return 0.0
    days = (date_to - date_from).days + 1

    def until(passed):
        return quantity if passed == days else float_round(quantity * passed / days, precision_digits=digits)

    return float_round(until((stop - date_from).days + 1) - until((start - date_from).days), precision_digits=digits)


def round_up(quantity, multiple):
    """ Next multiple of a quantity, not disturbed by the noise of floats. """
    return math.ceil(float_round(quantity / multiple, precision_digits=6)) * multiple


class Timeline:
    """ Balance of a stock over the days, from the quantities that move on each day. """

    def __init__(self, opening):
        self.opening = opening
        self.moves = defaultdict(float)
        self.days = []
        self.balances = None

    def add(self, day, quantity):
        self.moves[day] += quantity
        self.balances = None

    def _refresh(self):
        if self.balances is None:
            self.days = sorted(self.moves)
            self.balances = list(accumulate((self.moves[day] for day in self.days), initial=self.opening))

    def at(self, day):
        """ Balance at the end of a day. """
        self._refresh()
        return self.balances[bisect_right(self.days, day)]

    def days_between(self, start, stop):
        """ The days with a movement, both limits included. """
        self._refresh()
        return self.days[bisect_right(self.days, start - 1):bisect_right(self.days, stop)]

    def highest(self, start, stop):
        """ Highest end of day balance from ``start`` to ``stop``. """
        return max([self.at(start), *(self.at(day) for day in self.days_between(start + 1, stop))])

    def short_since(self, start, stop, level):
        """ First day from which the balance stays below ``level`` until the end of ``stop``. """
        first = None
        for day in reversed(self.days_between(start, stop)):
            if self.at(day) >= level:
                return first if first is not None else stop
            first = day
        return start if first is None or self.at(start - 1) < level else first
