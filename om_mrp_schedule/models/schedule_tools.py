from bisect import bisect_right
from datetime import UTC

from odoo.exceptions import UserError


def lock_records(records, expected=None):
    """ Lock work orders or manufacturing orders and check that they are still where the planner sees them:
    what somebody else changed in the meantime is never overwritten.

    :param dict expected: ``{id: schedule_stamp}`` of the records on the screen of the planner, or nothing
        when the change does not come from a screen
    """
    if len(records.try_lock_for_update(allow_referencing=True)) != len(records):
        raise UserError(records.env._(
            "Somebody else is changing the schedule of %s right now. Please try again.",
            ', '.join(record._schedule_label() for record in records[:3])))
    if expected is None:
        return
    expected = {int(key): value for key, value in expected.items()}
    changed = records.filtered(lambda record: expected.get(record.id) != record.schedule_stamp)
    if changed:
        raise UserError(records.env._(
            "%s was planned differently in the meantime, by somebody else or in another window. "
            "The schedule is now up to date: please check it and try again.",
            ', '.join(record._schedule_label() for record in changed[:3])))


def wall_seconds(start, stop):
    return (stop - start).total_seconds()


class WorkClock:
    """ Seconds of work between two times, for many questions on the same working intervals. """

    def __init__(self, intervals):
        self.starts, self.stops, self.before = [], [], []
        total = 0.0
        for start, stop, _records in intervals:
            start = start.astimezone(UTC).replace(tzinfo=None)
            stop = stop.astimezone(UTC).replace(tzinfo=None)
            self.starts.append(start)
            self.stops.append(stop)
            self.before.append(total)
            total += (stop - start).total_seconds()

    def _until(self, moment):
        index = bisect_right(self.starts, moment) - 1
        if index < 0:
            return 0.0
        return self.before[index] + (min(moment, self.stops[index]) - self.starts[index]).total_seconds()

    def seconds(self, start, stop):
        return self._until(stop) - self._until(start)
