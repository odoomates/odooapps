"""Fiscal depreciation of one asset under the Indonesian income tax rules (UU PPh art. 11 / 11A, PMK 72/2023).

Pure python, no ORM: the register model feeds it the asset figures and stores the result.

Rules applied (see README for the points not confirmed):
- depreciation starts in the month of acquisition, which counts as a full month;
- straight line: cost x rate x months / 12 each year, until the cost is fully depreciated;
- declining balance: value at the start of the year x rate x months / 12; the value left in the year in which the
  useful life ends is depreciated in full;
- in the year of disposal the months before the month of disposal are depreciated, the value left is compared
  with the proceeds (fiscal gain or loss);
- every yearly amount is rounded by ``rounding`` (whole rupiah for IDR).
"""
from datetime import date

STRAIGHT_LINE = 'sl'
DECLINING = 'db'


def month_index(day):
    """ Months since year 0 of the month of ``day`` (a date). """
    return day.year * 12 + day.month - 1


def fiscal_year_bounds(fy_end_month, year):
    """ First and last month index of the fiscal year ending in ``fy_end_month`` of calendar ``year``. """
    last = year * 12 + fy_end_month - 1
    return last - 11, last


def compute_schedule(cost, start, life_years, method, rate, fy_end_month, until_year, disposal=None,
                     opening=None, rounding=round):
    """ Fiscal depreciation of an asset, year by year.

    :param float cost: fiscal acquisition cost
    :param date start: date of acquisition (its month is the first month depreciated)
    :param int life_years: useful life in years
    :param str method: 'sl' (straight line) or 'db' (declining balance)
    :param float rate: yearly rate in percent (straight line rate for 'sl', declining rate for 'db')
    :param int fy_end_month: last month (1-12) of the fiscal year
    :param int until_year: calendar year in which the last fiscal year to compute ends
    :param date disposal: date the asset was sold or discarded, if any
    :param tuple opening: ``(date, accumulated)`` fiscal depreciation already taken up to the end of the fiscal
        year ending on or before ``date`` (assets taken over from another system); None to start from the cost
    :param rounding: function rounding a yearly amount
    :return: list of dicts per fiscal year from the first year of depreciation to ``until_year``:
        ``year`` (calendar year of the end of the fiscal year), ``months``, ``opening``, ``depreciation``,
        ``closing``, ``disposed`` (bool, disposal in that year), ``last_year`` (useful life ends in that year)
    """
    if cost <= 0 or life_years <= 0 or rate <= 0:
        return []
    first_month = month_index(start)
    life_end = first_month + life_years * 12 - 1          # last month of the useful life
    disposal_month = month_index(disposal) if disposal else None
    value = cost
    # fiscal year in which the acquisition month falls
    year = start.year if start.month <= fy_end_month else start.year + 1
    skip_until = None
    if opening:
        opening_date, accumulated = opening
        skip_until = opening_date.year if opening_date.month >= fy_end_month else opening_date.year - 1
        value = max(cost - accumulated, 0.0)
    result = []
    while year <= until_year:
        fy_first, fy_last = fiscal_year_bounds(fy_end_month, year)
        if skip_until is not None and year <= skip_until:
            year += 1
            continue
        if disposal_month is not None and disposal_month < fy_first:
            break
        disposed = disposal_month is not None and fy_first <= disposal_month <= fy_last
        begin = max(fy_first, first_month)
        end = min(fy_last, life_end)
        if disposed:
            end = min(end, disposal_month - 1)
        months = max(end - begin + 1, 0)
        last_year = fy_first <= life_end <= fy_last
        opening_value = value
        if value <= 0 or months <= 0:
            amount = 0.0
        elif method == DECLINING:
            if last_year and not (disposed and disposal_month <= life_end):
                amount = value
            else:
                amount = rounding(value * rate / 100.0 * months / 12.0)
        else:
            if last_year and not (disposed and disposal_month <= life_end):
                amount = value
            else:
                amount = rounding(cost * rate / 100.0 * months / 12.0)
        amount = min(amount, value)
        value = rounding(value - amount)
        result.append({
            'year': year,
            'months': months,
            'opening': opening_value,
            'depreciation': amount,
            'closing': value,
            'disposed': disposed,
            'last_year': last_year,
        })
        if disposed:
            break
        year += 1
    return result


def year_figures(schedule, year):
    """ Figures of ``year`` in a schedule, or None when the asset has no line that year. """
    for row in schedule:
        if row['year'] == year:
            return row
    return None
