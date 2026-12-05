"""The arithmetic of the UAE corporate tax return (Federal Decree-Law No. 47 of 2022), without the database: the
return gathers the figures, these functions turn them into the taxable income and the tax.

Every legal value (rate, band, thresholds, caps) is a parameter: the return passes the settings of the company,
so a value that changes or is not confirmed is changed in the settings, not here.
"""
from datetime import date


def interest_limitation(net_interest, tax_ebitda, brought_forward, threshold, percent):
    """The general interest deduction limitation.

    ``net_interest``: interest expenditure minus interest income of the period (only a positive amount is
    limited); ``tax_ebitda``: the taxable income before this limitation plus the net interest and the
    depreciation and amortisation; ``brought_forward``: the net interest disallowed in earlier periods and still
    carried forward. The deductible amount is the greater of ``threshold`` and ``percent`` % of the tax EBITDA.

    Returns {'capacity', 'disallowed', 'used', 'carried_forward', 'adjustment'}: the interest disallowed this
    period, the interest brought forward that becomes deductible, what is carried forward, and the adjustment to
    the taxable income (disallowed minus used).
    """
    net_interest = max(net_interest, 0.0)
    capacity = max(threshold, percent / 100.0 * max(tax_ebitda, 0.0))
    disallowed = max(net_interest - capacity, 0.0)
    room = max(capacity - net_interest, 0.0)
    used = min(max(brought_forward, 0.0), room)
    return {
        'capacity': capacity,
        'disallowed': disallowed,
        'used': used,
        'carried_forward': max(brought_forward, 0.0) - used + disallowed,
        'adjustment': disallowed - used,
    }


def tax_losses(adjusted_income, brought_forward, cap_percent):
    """The tax losses brought forward set off against the income of the period, up to ``cap_percent`` % of it;
    a loss of the period is carried forward. Returns {'used', 'taxable_income', 'carried_forward'}."""
    brought_forward = max(brought_forward, 0.0)
    if adjusted_income <= 0:
        return {'used': 0.0, 'taxable_income': 0.0, 'carried_forward': brought_forward - adjusted_income}
    used = min(brought_forward, cap_percent / 100.0 * adjusted_income)
    return {'used': used, 'taxable_income': adjusted_income - used, 'carried_forward': brought_forward - used}


def small_business_relief(revenue, period_end, threshold, last_period_end, earlier_periods_below):
    """(eligible, reason) of the Small Business Relief: revenue of the period at or below ``threshold``, every
    earlier tax period too, and a tax period ending on or before ``last_period_end`` (False: no end date)."""
    if revenue > threshold:
        return False, 'revenue'
    if last_period_end and period_end > last_period_end:
        return False, 'period'
    if not earlier_periods_below:
        return False, 'earlier'
    return True, False


def qfzp_de_minimis(non_qualifying_revenue, revenue, percent, cap):
    """Whether a Qualifying Free Zone Person meets the de minimis requirement: its non-qualifying revenue is at
    most the lesser of ``percent`` % of its total revenue and ``cap``. Returns (met, limit)."""
    limit = min(percent / 100.0 * max(revenue, 0.0), cap)
    return non_qualifying_revenue <= limit, limit


def corporate_tax(taxable_income, rate, band, qfzp=False, qfzp_taxed_income=0.0):
    """The corporate tax on ``taxable_income``: 0 % up to ``band``, ``rate`` % above; for a Qualifying Free Zone
    Person (meeting the de minimis requirement) ``rate`` % of the income that is not qualifying income
    (``qfzp_taxed_income``), with no band."""
    taxable_income = max(taxable_income, 0.0)
    if qfzp:
        return rate / 100.0 * min(max(qfzp_taxed_income, 0.0), taxable_income)
    return rate / 100.0 * max(taxable_income - band, 0.0)


def tax_payable(tax, foreign_tax_credit):
    """The tax after the foreign tax credit, which cannot exceed the tax."""
    credit = min(max(foreign_tax_credit, 0.0), max(tax, 0.0))
    return max(tax, 0.0) - credit, credit


def due_date(period_end):
    """The return and the payment are due within nine months from the end of the tax period: the last day of
    the ninth month after it."""
    month = period_end.month + 9
    year = period_end.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    following = date(year + month // 12, month % 12 + 1, 1)
    return date.fromordinal(following.toordinal() - 1)
