"""The rate of the second category withholding on fees (boletas de honorarios, article 42 N° 2 and article 74 N° 2 of
the income tax law), by calendar year, as set by the fifth transitory article of Ley 21.133: 10 % until 2019, then
0.75 point more every January until 17 % in 2028, which stays from then on. The SII instructions of the sworn
statement DJ 1879 (tax year 2026) give 14.5 % for 2025, 15.25 % for 2026, 16 % for 2027 and 17 % for 2028.

Each year has its tax in the Chilean chart of accounts of Odoo Community (l10n_cl, xml ids I_IU2C, I_IR2C_2021 ...
I_IR2C_2026); this module adds 2027 and 2028 (om_cl_I_IR2C_2027, om_cl_I_IR2C_2028) unless the localization already
has them.
"""

RATES = {
    2020: 10.75,
    2021: 11.5,
    2022: 12.25,
    2023: 13.0,
    2024: 13.75,
    2025: 14.5,
    2026: 15.25,
    2027: 16.0,
    2028: 17.0,
}
FIRST_YEAR = min(RATES)
LAST_YEAR = max(RATES)
# the years whose taxes this module adds to the chart (when the localization has none)
OWN_YEARS = (2027, 2028)
TAX_GROUP = 'tax_group_2da_categ'


def rate_of_year(year):
    """The withholding rate (%) of a calendar year, None before 2020."""
    if year < FIRST_YEAR:
        return None
    return RATES[min(year, LAST_YEAR)]


def template_ids(year):
    """The template ids of the tax of ``year``, the localization's first."""
    year = min(year, LAST_YEAR)
    if year == 2020:
        return ['I_IU2C']
    ids = ['I_IR2C_%s' % year]
    if year in OWN_YEARS:
        ids.append('om_cl_I_IR2C_%s' % year)
    return ids
