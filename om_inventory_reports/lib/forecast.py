"""The arithmetic of the demand forecast, without the database.

A history is a list of the quantities used per period (a week or a month),
oldest first; the period number ``len(history)`` is the one running now.
"""
import math
from bisect import bisect_right
from statistics import stdev

# in the order a tie is settled: the simplest first
METHODS = ('average', 'weighted', 'trend', 'last_year')
# the last periods forecast again from the periods before them, to measure each method
TEST_PERIODS = 6
# what a test needs before the period it forecasts, and the fewest tests that tell something
TEST_MIN_HISTORY = 3
TEST_MIN_PERIODS = 2
# fewer periods than this have no exceptional one
OUTLIER_MIN_PERIODS = 6
# less than this is no stock
STOCK_PRECISION = 1e-5


def mean(values):
    return sum(values) / len(values)


def quantile(values, share):
    """The value below which ``share`` of the sorted ``values`` are, interpolated."""
    position = (len(values) - 1) * share
    low = math.floor(position)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (position - low)


def left_out(history, first=0, empty_share=None, outliers=False):
    """{period: 'stockout' | 'outlier'} of the periods that say little about the demand.

    :param first: the period the product's history starts in
    :param empty_share: the share of each period spent without stock, to leave out
        those mostly without stock in which less was used than on average in the others
    :param outliers: leave out the periods above Q3 + 1.5 x (Q3 - Q1) that are also above
        twice the median
    """
    result = {}
    periods = range(first, len(history))
    if empty_share:
        stocked = [history[i] for i in periods if empty_share[i] <= 0.5]
        if stocked:
            average = mean(stocked)
            result = {i: 'stockout' for i in periods if empty_share[i] > 0.5 and history[i] < average}
    if outliers:
        kept = sorted(history[i] for i in periods if i not in result)
        if len(kept) >= OUTLIER_MIN_PERIODS:
            q1, median, q3 = (quantile(kept, share) for share in (0.25, 0.5, 0.75))
            limit = max(q3 + 1.5 * (q3 - q1), 2 * median)
            if median > 0:
                result.update({i: 'outlier' for i in periods if i not in result and history[i] > limit})
    return result


def forecast(method, known, now, period, window, season):
    """The demand of ``period`` by ``method``, or False when the history does not allow it.

    :param known: [(period, quantity)] of the past periods to count, oldest first
    :param now: the first period that is not over
    :param window: how many of the last known periods the averages and the trend look at
    :param season: how many periods make a year
    """
    if method == 'last_year':
        wanted = period - season
        while wanted >= now:
            wanted -= season
        return next((qty for index, qty in known if index == wanted), False)
    recent = known[-window:]
    if not recent:
        return False
    if method == 'average':
        return mean([qty for _index, qty in recent])
    if method == 'weighted':
        # 1 for the oldest, 2 for the next one...
        weights = range(1, len(recent) + 1)
        return sum(weight * qty for weight, (_index, qty) in zip(weights, recent, strict=True)) / sum(weights)
    # the least squares line
    if len(recent) < 3:
        return False
    mean_x = mean([index for index, _qty in recent])
    mean_y = mean([qty for _index, qty in recent])
    slope = (sum((index - mean_x) * (qty - mean_y) for index, qty in recent)
             / sum((index - mean_x) ** 2 for index, _qty in recent))
    return max(mean_y + slope * (period - mean_x), 0.0)


def known_periods(history, first=0, empty_share=None, outliers=False):
    """[(period, quantity)] of the periods to count."""
    skipped = left_out(history, first, empty_share, outliers)
    return [(i, history[i]) for i in range(first, len(history)) if i not in skipped]


def compare_methods(history, window, season, first=0, empty_share=None, outliers=False):
    """Forecast each of the last periods from the periods before it only, and compare with what was used.

    :return: {method: {'error': sum of the absolute errors, 'square': sum of their squares,
        'actual': what was used in the periods tested, 'count': periods tested}}; a method that
        cannot forecast one of these periods is not there, so that all are tested on the same ones
    """
    known = known_periods(history, first, empty_share, outliers)
    count = min(TEST_PERIODS, len(known) - TEST_MIN_HISTORY)
    if count < TEST_MIN_PERIODS:
        return {}
    results = {method: {'error': 0.0, 'square': 0.0, 'actual': 0.0, 'count': 0} for method in METHODS}
    for index, actual in known[-count:]:
        # the period tested and those after it are cut off before anything is computed, so that
        # they do not decide either which periods are left out
        before = known_periods(history[:index], first, empty_share, outliers)
        for method in list(results):
            guess = forecast(method, before, index, index, window, season)
            if guess is False:
                del results[method]
                continue
            result = results[method]
            result['error'] += abs(guess - actual)
            result['square'] += (guess - actual) ** 2
            result['actual'] += actual
            result['count'] += 1
    return results


def best_method(tests):
    """The method with the smallest error, the simplest one of those as good."""
    return min(tests, key=lambda method: (round(tests[method]['error'], 6), METHODS.index(method)), default=False)


def deviation(test, known, window):
    """How far the demand of a period strays from its forecast: the root mean square of the errors
    of the test, or the standard deviation of the demand when there was nothing to test."""
    if test:
        return math.sqrt(test['square'] / test['count'])
    recent = [qty for _index, qty in known[-window:]]
    return stdev(recent) if len(recent) > 1 else 0.0


def empty_shares(stock, changes, starts, today):
    """The share of the days of each period spent without stock.

    :param stock: what is on hand at the end of ``today``
    :param changes: [(day, change of the stock)], the last day first; days are numbers (date.toordinal)
    :param starts: the first day of each period, and the day after the last one
    """
    empty = [0] * (len(starts) - 1)

    def add(start, end):
        """The days from ``start`` to the one before ``end`` had no stock."""
        start, end = max(start, starts[0]), min(end, starts[-1])
        while start < end:
            index = bisect_right(starts, start) - 1
            stop = min(end, starts[index + 1])
            empty[index] += stop - start
            start = stop

    # back in time: the stock before a day is the one after it less what moved on it
    until = today + 1
    for day, change in changes:
        before = stock - change
        if stock < STOCK_PRECISION:
            # the day of the move had none when it started without and ended without
            add(day if before < STOCK_PRECISION else day + 1, until)
        stock, until = before, day
    if stock < STOCK_PRECISION:
        add(starts[0], until)
    return [days / (starts[index + 1] - starts[index]) for index, days in enumerate(empty)]
