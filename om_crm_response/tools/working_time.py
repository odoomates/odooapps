""" Working hours between real moments. Every date is UTC without a timezone,
as Odoo keeps it, and hours are counted on the clock of the world: a night
shift over the change to summer time lasts the hours it really lasts. """
from datetime import UTC, timedelta
from zoneinfo import ZoneInfo

WINDOW = timedelta(days=14)
# a target further than this is no target: the calendar has no working hours
MAX_WINDOWS = 60


def _spans(calendar, tz, start, stop):
    """ The working time between ``start`` and ``stop``: (start, stop) in
    UTC, with the public holidays of the calendar taken out. """
    tz = ZoneInfo(tz or 'UTC')
    intervals = calendar._work_intervals_batch(
        start.replace(tzinfo=UTC).astimezone(tz), stop.replace(tzinfo=UTC).astimezone(tz))[False]
    for begin, end, _meta in intervals:
        yield begin.astimezone(UTC).replace(tzinfo=None), end.astimezone(UTC).replace(tzinfo=None)


def _always_open(calendar):
    return not calendar or calendar.calendar_type == 'undefined'


def add_hours(calendar, tz, start, hours):
    """ The moment ``hours`` working hours after ``start``; False when the
    calendar never gets there. Without a calendar every hour counts. """
    if _always_open(calendar):
        return start + timedelta(hours=hours)
    left = timedelta(hours=hours)
    begin = start
    for _window in range(MAX_WINDOWS):
        for span_start, span_stop in _spans(calendar, tz, begin, begin + WINDOW):
            if left <= span_stop - span_start:
                return (span_start + left).replace(microsecond=0)
            left -= span_stop - span_start
        begin += WINDOW
    return False


def count_hours(calendar, tz, start, stop):
    """ The working hours between two moments. """
    if not start or not stop or stop <= start:
        return 0.0
    if _always_open(calendar):
        return (stop - start).total_seconds() / 3600
    total, begin = timedelta(), start
    while begin < stop:
        end = min(begin + WINDOW, stop)
        total += sum((span_stop - span_start for span_start, span_stop in _spans(calendar, tz, begin, end)),
                     timedelta())
        begin = end
    return total.total_seconds() / 3600
