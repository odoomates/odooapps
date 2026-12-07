""" Tax depreciation of one asset for one tax year under the Income Tax Ordinance, 2001 (sections 22, 23, 23B, 24
and 25 with the Third Schedule), without any Odoo dependency so that every rule can be read in one place.

Rules applied:

* written down value method (section 22): the rate of Part I of the Third Schedule is applied to the written down
  value of the asset at the beginning of the tax year; for an asset acquired in the tax year that value is its cost
  less the initial allowance (section 22(5)(a)), so a full year of depreciation is allowed in the year of
  acquisition;
* initial allowance (section 23) or first year allowance (section 23B) at the rate of Part II of the Third Schedule
  on the cost, in the tax year the asset is put to use;
* the asset used partly for business: the deduction is the business part of the depreciation (section 22(3)) while
  the written down value goes down by the whole depreciation (section 22(6)); the part not allowed is added to the
  written down value on disposal (section 22(9)); intangibles: the business part of the amortisation (section
  24(5)), the written down value goes down by the whole amortisation (section 24(9)(a));
* no depreciation or amortisation in the tax year of disposal: the consideration above the written down value is
  income, below it a deduction (sections 22(8) and 24(8));
* passenger transport vehicles not plying for hire: the cost is capped and the consideration on disposal scaled by
  cap / actual cost (sections 22(13)(a) and 22(10)); immovable property: a consideration above the cost is taken as
  the cost (section 22(13)(d));
* intangibles (section 24): cost divided by the normal useful life in whole years, times the days used in the tax
  year over the days of the tax year;
* pre-commencement expenditure (section 25): straight line at the rate of Part III of the Third Schedule on the
  expenditure;
* the deductions never exceed the cost (sections 22(7), 24(7) and 25(3)).
"""

WDV = 'wdv'
INTANGIBLE = 'intangible'
PRECOMMENCEMENT = 'precommencement'


def tax_consideration(consideration, actual_cost, cost_cap=0.0, immovable=False):
    """ Consideration taken into account on disposal.

    :param consideration: amount received on disposal
    :param actual_cost: actual cost of the asset
    :param cost_cap: cost cap of the class (0 = none), e.g. passenger vehicles
    :param immovable: immovable property or structural improvement
    """
    if cost_cap and actual_cost > cost_cap:
        # section 22(10): A x B / C
        consideration = consideration * cost_cap / actual_cost
    if immovable and consideration > actual_cost:
        # section 22(13)(d)
        consideration = actual_cost
    return consideration


def compute_asset(method, rate, cost, opening_wdv, new_in_year, allowance_rate=0.0, business_use=100.0,
                  days_used=0, days_in_year=0, useful_life=0, disposed=False, consideration=0.0,
                  disallowed_in=0.0, rounding=lambda amount: round(amount, 2)):
    """ Tax depreciation of an asset for a tax year.

    :param method: 'wdv' (section 22), 'intangible' (section 24) or 'precommencement' (section 25)
    :param rate: rate of the class in percent (written down value or, for pre-commencement, cost)
    :param cost: cost of the asset for tax (after any cost cap)
    :param opening_wdv: written down value at the start of the tax year (ignored for an asset of the year)
    :param new_in_year: the asset is put to use in the tax year
    :param allowance_rate: initial or first year allowance in percent of the cost (0 = none)
    :param business_use: percentage of business use
    :param days_used: days the intangible is used in the tax year
    :param days_in_year: days of the tax year
    :param useful_life: normal useful life of the intangible in whole years
    :param disposed: the asset is disposed of in the tax year
    :param consideration: consideration taken into account on disposal (see tax_consideration)
    :param disallowed_in: depreciation not allowed in earlier years because of the business use (section 22(9))
    :param rounding: rounding of the amounts (currency rounding)
    :return: dict of the figures of the year
    """
    allowance = 0.0
    if new_in_year:
        if method == WDV and allowance_rate:
            allowance = min(rounding(cost * allowance_rate / 100.0), cost)
        start = rounding(cost - allowance)
    else:
        start = rounding(opening_wdv)
    result = {
        'initial_allowance': allowance,
        'start_wdv': start,
        'depreciation_full': 0.0,
        'depreciation': 0.0,
        'disallowed': 0.0,
        'disallowed_out': rounding(disallowed_in),
        'disposal_wdv': 0.0,
        'gain': 0.0,
        'loss': 0.0,
        'closing_wdv': start,
    }
    if disposed:
        disposal_wdv = start + (disallowed_in if method == WDV else 0.0)
        difference = rounding(consideration - disposal_wdv)
        result.update(
            disposal_wdv=rounding(disposal_wdv),
            gain=max(difference, 0.0),
            loss=max(-difference, 0.0),
            disallowed_out=0.0,
            closing_wdv=0.0,
        )
        return result

    if method == INTANGIBLE:
        full = cost / useful_life if useful_life else 0.0
        if days_in_year and days_used < days_in_year:
            full = full * max(days_used, 0) / days_in_year
    elif method == PRECOMMENCEMENT:
        full = cost * rate / 100.0
    else:
        full = start * rate / 100.0
    full = min(rounding(full), max(start, 0.0))
    use = min(max(business_use, 0.0), 100.0)
    allowed = full if use >= 100.0 else rounding(full * use / 100.0)
    disallowed = rounding(full - allowed)
    result.update(
        depreciation_full=full,
        depreciation=allowed,
        disallowed=disallowed,
        disallowed_out=rounding(disallowed_in + disallowed) if method == WDV else 0.0,
        closing_wdv=rounding(start - full),
    )
    return result
