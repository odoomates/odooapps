"""Rules of the MSMED Act 2006 (sections 15 and 16) and of section 43B(h) of the Income-tax Act, without the ORM.

Dates are ``datetime.date``; amounts are in the company currency. A settlement is ``(date, amount)``: a payment,
a credit note or any other entry matched with the bill on that date.
"""
import re
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

# Udyam registration number: UDYAM-<state code>-<district code>-<serial>, e.g. UDYAM-KL-07-0012345.
UDYAM_RE = re.compile(r'^UDYAM-[A-Z]{2}-\d{2}-\d{7}$')

# Section 15: payment on the agreed date, never more than 45 days after acceptance; without a written agreement
# before the appointed day, the day following 15 days from acceptance (section 2(b)).
MAX_AGREED_DAYS = 45
DAYS_WITHOUT_AGREEMENT = 15
# MSME Form 1 (Companies Act section 405 order of 22 January 2019): dues outstanding beyond 45 days from acceptance.
FORM1_DAYS = 45
# Section 43B(h) applies from the financial year 2023-24 (assessment year 2024-25).
SECTION_43BH_START = date(2023, 4, 1)


def normalize_udyam(number):
    return re.sub(r'\s+', '', number or '').upper()


def is_valid_udyam(number):
    return bool(UDYAM_RE.match(normalize_udyam(number)))


def due_date(start, agreed_days=0):
    """Last day of payment under section 15, counted from the day of acceptance ``start``."""
    if not start:
        return False
    days = min(agreed_days, MAX_AGREED_DAYS) if agreed_days and agreed_days > 0 else DAYS_WITHOUT_AGREEMENT
    return start + timedelta(days=days)


def settled_until(settlements, day, strict=False):
    """Amount settled on or before ``day`` (before it with ``strict``)."""
    return sum(amount for when, amount in settlements if (when < day if strict else when <= day))


def outstanding_at(amount, settlements, day):
    return max(amount - settled_until(settlements, day), 0.0)


def paid_date(amount, settlements, rounding=0.005):
    """Date on which the settlements reached ``amount``, or False."""
    total = 0.0
    for when, value in sorted(settlements):
        total += value
        if total >= amount - rounding:
            return when
    return False


def financial_year(day):
    """(first day, last day) of the Indian financial year (April-March) holding ``day``."""
    start_year = day.year if day.month >= 4 else day.year - 1
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


def half_year(year_end, half):
    """(first day, last day) of MSME Form 1 period: ``half`` 'h1' = April-September, 'h2' = October-March of the
    financial year ending on 31 March ``year_end``."""
    if half == 'h1':
        return date(year_end - 1, 4, 1), date(year_end - 1, 9, 30)
    return date(year_end - 1, 10, 1), date(year_end, 3, 31)


def section_43bh(amount, settlements, due, year_end, today):
    """Split of the amount of a bill outstanding at the end of the financial year ``year_end`` (31 March).

    The part paid after the year end but on or before the due date of section 15 stays deductible in the year;
    the rest is disallowed and deducted in the year it is paid. The first proviso of section 43B (payment
    before the due date of the return) does not apply to clause (h). Returns a dict with ``outstanding``,
    ``paid_in_time``, ``pending`` (unpaid, due date not passed on ``today``) and ``disallowed``.
    """
    outstanding = outstanding_at(amount, settlements, year_end)
    after = sorted((when, value) for when, value in settlements if when > year_end)
    paid_in_time = min(sum(value for when, value in after if when <= due), outstanding)
    rest = outstanding - paid_in_time
    pending = 0.0
    if rest > 0 and due >= today:
        # Not paid yet and the due date is still ahead: the outcome is not known.
        later = sum(value for when, value in after if when > due)
        pending = max(rest - later, 0.0)
    return {
        'outstanding': outstanding,
        'paid_in_time': paid_in_time,
        'pending': pending,
        'disallowed': max(rest - pending, 0.0),
    }


def interest(amount, settlements, due, as_of, rate_at):
    """Interest of section 16 on a bill paid after ``due``: compound interest with monthly rests from the day after
    the due date, on the principal still unpaid each day, up to ``as_of`` (or the day of the last payment).

    ``rate_at(day)`` gives the annual interest rate in percent (three times the bank rate of the Reserve Bank).
    Each monthly rest runs from the start day to the day before the same date of the next month; a day carries
    1/length of the rest of the monthly rate, so a full month gives exactly rate/12 and the interest of a
    completed rest is added to the base of the next ones. A rest still running at ``as_of`` counts its days
    without compounding.
    """
    if not due or not as_of or as_of <= due:
        return 0.0
    start = due + timedelta(days=1)
    settlements = sorted(settlements)
    accumulated = 0.0
    rest_index = 0
    while True:
        rest_start = start + relativedelta(months=rest_index)
        if rest_start > as_of:
            break
        rest_end = start + relativedelta(months=rest_index + 1)  # exclusive
        length = (rest_end - rest_start).days
        current = 0.0
        day = rest_start
        last = min(rest_end - timedelta(days=1), as_of)
        stop = False
        while day <= last:
            principal = amount - settled_until(settlements, day, strict=True)
            if principal <= 0.005:
                stop = True
                break
            current += (principal + accumulated) * rate_at(day) / 100.0 / 12.0 / length
            day += timedelta(days=1)
        accumulated += current
        if stop or last < rest_end - timedelta(days=1):
            break
        rest_index += 1
    return accumulated
