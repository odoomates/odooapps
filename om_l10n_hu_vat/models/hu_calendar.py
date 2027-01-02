"""The working days of Hungary, for the due dates of the tax authority."""
from datetime import date

from dateutil.easter import easter
from dateutil.relativedelta import relativedelta

# the public holidays of § 102 (1) of the Labour Code (Act I of 2012): (month, day); Good Friday, Easter Monday and
# Whit Monday follow Easter
FIXED_HOLIDAYS = ((1, 1), (3, 15), (5, 1), (8, 20), (10, 23), (11, 1), (12, 24), (12, 25), (12, 26))


def holidays(year):
    """The public holidays of a year."""
    sunday = easter(year)
    return {date(year, month, day) for month, day in FIXED_HOLIDAYS} | {
        sunday - relativedelta(days=2), sunday + relativedelta(days=1), sunday + relativedelta(days=50)}


def next_working_day(day):
    """``day``, or the next working day when it is a Saturday, a Sunday or a public holiday. The working days
    exchanged by the yearly ministerial decree are not known here."""
    while day.weekday() >= 5 or day in holidays(day.year):
        day += relativedelta(days=1)
    return day
