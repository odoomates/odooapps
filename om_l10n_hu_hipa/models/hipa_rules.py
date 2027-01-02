"""The figures of the Act on Local Taxes (Act C of 1990) for the local business tax."""

# section 40 (1) c): the highest rate a municipality may set
MAX_RATE = 2.0
# section 40/A (1): the share of the distance-based and time-based road tolls deducted from the tax
TOLL_SHARE = 0.075
# section 39 (4): (net sales of the band up to, highest share of the net sales of the band) for the cost of goods sold
# and of the intermediated services
BANDS = ((500e6, 1.0), (20e9, 0.85), (80e9, 0.75), (float('inf'), 0.70))
# section 39/A (2): (net sales up to, tax base in every municipality) of the simplified basis
SIMPLIFIED = ((12e6, 2.5e6), (18e6, 6e6), (25e6, 8.5e6))


def deductible_cost_of_sales(net_sales, cost):
    """The cost of goods sold and of intermediated services that reduces the tax base: spread over the bands of the
    net sales in proportion, in each band up to the highest share of its sales (section 39 (4) and (5)). The ratios
    have six decimals (section 39 (8))."""
    if net_sales <= 0 or cost <= 0:
        return 0.0
    total = lower = 0.0
    for upper, highest in BANDS:
        sales = min(net_sales, upper) - lower
        if sales <= 0:
            break
        part = cost * round(sales / net_sales, 6)
        total += part if highest == 1.0 else min(part, sales * highest)
        lower = upper
    return min(total, cost)


def simplified_base(net_sales):
    """The tax base per municipality of the simplified basis, None above its limit."""
    return next((base for upper, base in SIMPLIFIED if net_sales <= upper), None)


def whole(amount):
    """Whole HUF, halves away from zero."""
    result = int(abs(amount) + 0.5)
    return float(-result if amount < 0 else result)
