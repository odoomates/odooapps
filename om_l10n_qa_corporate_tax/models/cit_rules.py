"""The rules of the corporate income tax of Qatar used by the working paper, without the database.

Income Tax Law No. 24 of 2018 and its Executive Regulations, as published by the General Tax Authority and the
guides of the tax advisers: a tax of 10 % of the taxable income; the share of the profit of the Qatari owners
(and of the GCC nationals resident in Qatar) is exempt; losses are carried forward for up to five years after the
year of the loss, never carried back; donations to licensed charities are deductible up to 3 % of the net income;
the return is filed within four months of the end of the tax year. Every amount below is a field of the return,
so the accountant can change it.
"""
from dateutil.relativedelta import relativedelta

RATE = 10.0
LOSS_YEARS = 5
DONATION_PERCENT = 3.0
FILING_MONTHS = 4


def due_date(year_end):
    """The last day to file the return and pay the tax: four months after the end of the tax year."""
    return year_end + relativedelta(months=FILING_MONTHS) + relativedelta(day=31)


def donations_disallowed(donations, income_before_donations, percent):
    """The part of the donations above ``percent`` of the net income (the income before the donations)."""
    limit = max(income_before_donations, 0.0) * percent / 100.0
    return max(donations - limit, 0.0)


def use_losses(adjusted_income, losses, year, years=LOSS_YEARS):
    """Losses of the earlier years used against the income of ``year``, oldest first.

    :param losses: [(year of the loss, amount still available)]
    :return: {'used': total used, 'taxable_income', 'lines': [(year, available, used, expired, carried
        forward)]} where a loss older than ``years`` years expires and the loss of ``year`` (negative income) is
        added as a new line
    """
    remaining = max(adjusted_income, 0.0)
    lines = []
    used_total = 0.0
    for loss_year, available in sorted(losses):
        if year - loss_year > years:
            lines.append((loss_year, available, 0.0, available, 0.0))
            continue
        used = min(available, remaining)
        remaining -= used
        used_total += used
        carried = available - used
        # the last year it can be used is ``loss_year + years``
        expired = carried if year - loss_year == years else 0.0
        lines.append((loss_year, available, used, expired, carried - expired))
    if adjusted_income < 0:
        lines.append((year, 0.0, 0.0, 0.0, -adjusted_income))
    return {'used': used_total, 'taxable_income': remaining, 'lines': lines}


def tax(taxable_income, exempt_percent, rate):
    """(taxable share, tax): the part of the taxable income of the non-exempt owners and its tax."""
    share = max(taxable_income, 0.0) * (100.0 - exempt_percent) / 100.0
    return share, share * rate / 100.0
