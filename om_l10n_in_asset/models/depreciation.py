""" Depreciation of one block of assets for one previous year under the Income-tax Act (section 32 with
section 43(6) and section 50), without any Odoo dependency so that every rule can be read in one place.

Rules applied:

* written down value at the start of the year, plus the actual cost of the assets put to use in the year, minus
  the moneys payable on the assets sold, discarded, demolished or destroyed in the year;
* an asset put to use for less than 180 days in the year gets half the rate (second proviso to section 32(1));
  the moneys payable are taken first from the opening value and the additions used 180 days or more, the rest
  from the additions used less than 180 days;
* when the moneys payable exceed the opening value plus the additions, the excess is a short-term capital gain
  (section 50(1)) and the block is nil: no depreciation;
* when the block ceases to exist (no asset left at the end of the year), what is left after the moneys payable is a
  short-term capital loss (section 50(2)) and no depreciation is allowed;
* additional depreciation (section 32(1)(iia)) on the eligible additions: the full rate for the assets used 180
  days or more, half of it for the others, the other half being allowed the next year (third proviso to
  section 32(1)(ii)); it reduces the written down value like any depreciation;
* depreciation never brings the block below zero.
"""


def compute_block(rate, opening, additions, deductions, ceased=False, additional_rate=0.0, carry_in=0.0,
                  rounding=lambda amount: round(amount, 2)):
    """ Depreciation of a block for a previous year.

    :param rate: rate of the block, in percent of the written down value
    :param opening: written down value at the start of the year
    :param additions: iterable of (amount, half_rate, additional) for the assets put to use in the year
    :param deductions: moneys payable for the assets of the block sold or discarded in the year
    :param ceased: the block has no asset left at the end of the year
    :param additional_rate: rate of the additional depreciation in percent, 0 when not claimed
    :param carry_in: additional depreciation carried from the previous year
    :param rounding: rounding of the amounts (currency rounding)
    :return: dict of the figures of the year
    """
    full = sum(amount for amount, half, _additional in additions if not half)
    half = sum(amount for amount, half, _additional in additions if half)
    additional_full = sum(amount for amount, half, additional in additions if additional and not half)
    additional_half = sum(amount for amount, half, additional in additions if additional and half)
    total = opening + full + half
    result = {
        'additions_full': rounding(full),
        'additions_half': rounding(half),
        'available': rounding(total - deductions),
        'full_base': 0.0,
        'half_base': 0.0,
        'normal_depreciation': 0.0,
        'additional_depreciation': 0.0,
        'additional_carry_used': 0.0,
        'additional_carry_out': 0.0,
        'additional_carry_lapsed': 0.0,
        'depreciation': 0.0,
        'capital_gain': 0.0,
        'capital_loss': 0.0,
        'closing': 0.0,
        'status': 'normal',
    }
    if deductions > total:
        # the block is negative: the excess is a short-term capital gain, no depreciation
        result.update(capital_gain=rounding(deductions - total), available=0.0, status='negative',
                      additional_carry_lapsed=rounding(carry_in))
        return result
    if ceased:
        # no asset left: what remains is a short-term capital loss, no depreciation
        result.update(capital_loss=rounding(total - deductions), status='ceased',
                      additional_carry_lapsed=rounding(carry_in))
        return result

    full_base = max(opening + full - deductions, 0.0)
    half_base = half - max(deductions - opening - full, 0.0)
    normal = rounding(full_base * rate / 100.0) + rounding(half_base * rate / 2.0 / 100.0)
    additional = carry_out = 0.0
    if additional_rate:
        additional = rounding(additional_full * additional_rate / 100.0) \
            + rounding(additional_half * additional_rate / 2.0 / 100.0)
        carry_out = rounding(additional_half * additional_rate / 2.0 / 100.0)
    available = rounding(full_base + half_base)
    depreciation = min(rounding(normal + additional + carry_in), available)
    result.update(
        full_base=rounding(full_base),
        half_base=rounding(half_base),
        normal_depreciation=normal,
        additional_depreciation=additional,
        additional_carry_used=rounding(carry_in),
        additional_carry_out=carry_out,
        depreciation=depreciation,
        closing=rounding(available - depreciation),
    )
    return result
