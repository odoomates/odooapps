"""Tiered retention: which good backups to keep.

Tiers, counted back from ``today`` (a date in the configuration's time zone):

* daily:   the last ``keep_daily`` days, today included: every backup;
* weekly:  from the first day of the previous month up to the day before the daily
           window: the last backup of each week (Monday to Sunday);
* monthly: the ``keep_monthly`` months before that (0 = all of them): the last
           backup of each month.

Without the weekly tier the monthly tier starts the day before the daily window.

Example, today 8 Dec 2026, 7 days, weekly on, 12 months: daily 2-8 Dec; weekly
1, 8, 15, 22, 29 Nov and 1 Dec; monthly 31 Oct, 30 Sep, ... 30 Nov 2025.
"""
import datetime


def _month_start(day):
    return day.replace(day=1)


def _add_months(day, months):
    index = day.year * 12 + day.month - 1 + months
    return datetime.date(index // 12, index % 12 + 1, 1)


def windows(today, keep_daily, keep_weekly, keep_monthly):
    """Return ((daily_start, daily_end), (weekly_start, weekly_end) or None,
    (monthly_start or None, monthly_end) or None). Bounds are inclusive dates;
    monthly_start None means no lower bound."""
    keep_daily = max(int(keep_daily or 0), 1)
    daily_start = today - datetime.timedelta(days=keep_daily - 1)
    before_daily = daily_start - datetime.timedelta(days=1)
    weekly = None
    monthly_end = before_daily
    if keep_weekly:
        weekly_start = _add_months(_month_start(today), -1)
        if weekly_start <= before_daily:
            weekly = (weekly_start, before_daily)
        monthly_end = min(weekly_start - datetime.timedelta(days=1), before_daily)
    if keep_monthly:
        monthly_start = _add_months(_month_start(monthly_end), -(int(keep_monthly) - 1))
    else:
        monthly_start = None
    return (daily_start, today), weekly, (monthly_start, monthly_end)


def select_kept(backups, today, keep_daily, keep_weekly, keep_monthly):
    """``backups``: iterable of (key, local datetime) of good, verified backups.

    Returns the set of keys the tiers keep. Pinning and "never the newest" are
    applied by the caller on top of this.
    """
    backups = sorted(backups, key=lambda b: b[1])
    (daily_start, daily_end), weekly, (monthly_start, monthly_end) = windows(
        today, keep_daily, keep_weekly, keep_monthly)
    kept = set()
    last_of_week = {}
    last_of_month = {}
    for key, moment in backups:
        day = moment.date()
        if daily_start <= day <= daily_end:
            kept.add(key)
        elif weekly and weekly[0] <= day <= weekly[1]:
            last_of_week[day.isocalendar()[:2]] = key
        elif day <= monthly_end and (monthly_start is None or day >= monthly_start):
            last_of_month[(day.year, day.month)] = key
    kept.update(last_of_week.values())
    kept.update(last_of_month.values())
    return kept
