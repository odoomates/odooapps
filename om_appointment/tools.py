from datetime import datetime

import pytz


def localize(day, clock, tz):
    """The moment a clock of this time zone shows an hour, the first one when it shows it twice."""
    value = datetime.combine(day, clock)
    try:
        return tz.localize(value, is_dst=None)
    except pytz.AmbiguousTimeError:
        return tz.localize(value, is_dst=True)
    except pytz.NonExistentTimeError:
        return tz.localize(value, is_dst=False)


def get_links(records, fnames):
    """What these relational fields point to, also what the user cannot see."""
    records = records.sudo().with_context(active_test=False)
    return {fname: records[fname] for fname in fnames}


def check_links(records, fnames, before=None):
    """The user only links records that they can read: the pages, meetings and emails show them to others."""
    if records.env.su:
        return
    for fname, linked in get_links(records, fnames).items():
        if before:
            linked -= before[fname]
        if linked:
            linked.with_env(records.env).check_access('read')
