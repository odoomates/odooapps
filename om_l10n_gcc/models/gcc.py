"""The facts shared by the six GCC countries: currencies, IBANs, tax numbers, the due dates of the VAT returns,
and the boxes of the VAT returns of the Community tax reports by their place in the GCC VAT Framework Agreement.

Nothing here reads the database. The values marked UNCONFIRMED are not taken from an official source: they only
give warnings, never block a document.
"""
import re

from dateutil.relativedelta import relativedelta

from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# the fiscal countries (lower case codes) and their currencies
COUNTRIES = ('ae', 'sa', 'om', 'bh', 'qa', 'kw')
CURRENCIES = {'ae': 'AED', 'sa': 'SAR', 'om': 'OMR', 'bh': 'BHD', 'qa': 'QAR', 'kw': 'KWD'}

# IBAN of each country: (length, length of the bank code after the check digits, the bank code is letters)
IBANS = {
    'AE': (23, 3, False),
    'SA': (24, 2, False),
    'OM': (23, 3, False),
    'BH': (22, 4, True),
    'QA': (29, 4, True),
    'KW': (30, 4, True),
}


def clean_iban(value):
    """``value`` without spaces nor dashes, in upper case."""
    return re.sub(r'[\s\-]', '', value or '').upper()


def iban_checksum_ok(iban):
    """Whether the check digits of ``iban`` are right (ISO 13616, modulo 97)."""
    if len(iban) < 5 or not iban.isalnum():
        return False
    moved = iban[4:] + iban[:4]
    digits = ''.join(str(int(char, 36)) for char in moved)
    return int(digits) % 97 == 1


def iban_parts(value):
    """:return: {'country', 'bank_code', 'account'} of a GCC IBAN, or None when ``value`` is not one: wrong
    length, bank code or check digits."""
    iban = clean_iban(value)
    spec = IBANS.get(iban[:2])
    if not spec:
        return None
    length, bank_length, letters = spec
    if len(iban) != length or not iban[2:4].isdigit() or not iban_checksum_ok(iban):
        return None
    bank_code = iban[4:4 + bank_length]
    if (letters and not bank_code.isalpha()) or (not letters and not bank_code.isdigit()):
        return None
    return {'country': iban[:2], 'bank_code': bank_code, 'account': iban[4 + bank_length:]}


# tax registration numbers: (regular expression, confirmed). Countries without VAT have none.
TAX_NUMBERS = {
    # Saudi VAT number: 15 digits, the first and the last are 3
    'sa': (re.compile(r'3\d{13}3'), True),
    # UNCONFIRMED: the UAE TRN is taken as 15 digits
    'ae': (re.compile(r'\d{15}'), False),
    # UNCONFIRMED: the Bahrain VAT account number is taken as 15 digits
    'bh': (re.compile(r'\d{15}'), False),
    # UNCONFIRMED: the Oman VATIN is taken as OM and 10 digits
    'om': (re.compile(r'OM\d{10}'), False),
}


def tax_number_problem(country, vat):
    """None when the tax number looks right for ``country`` (or the country has no known format), 'missing' when
    empty, 'format' when it does not have the format of the country."""
    value = re.sub(r'[\s.\-]', '', vat or '').upper()
    if not value:
        return 'missing'
    spec = TAX_NUMBERS.get(country)
    if spec and not spec[0].fullmatch(value):
        return 'format'
    return None


def due_date(country, date_to):
    """The last day to file the VAT return of the period ending on ``date_to``, or None when the country has no
    rule here: UAE the 28th day after the period, Saudi Arabia and Bahrain the last day of the next month, Oman
    the 30th day after the period (UNCONFIRMED)."""
    if country == 'ae':
        return date_to + relativedelta(days=28)
    if country in ('sa', 'bh'):
        return date_to + relativedelta(days=1) + relativedelta(months=1, days=-1)
    if country == 'om':
        return date_to + relativedelta(days=30)
    return None


# the places of a box in the GCC VAT Framework Agreement
CATEGORIES = {
    'standard_sales': _lt("Standard rated supplies"),
    'special_sales': _lt("Supplies to citizens borne by the state"),
    'zero_rated_sales': _lt("Zero rated supplies"),
    'exports': _lt("Exports"),
    'gcc_sales': _lt("Supplies to VAT registered customers in other GCC states"),
    'exempt_sales': _lt("Exempt supplies"),
    'reverse_charge_sales': _lt("Supplies subject to the reverse charge"),
    'tourist_refunds': _lt("Tax refunds to tourists"),
    'standard_purchases': _lt("Standard rated purchases"),
    'imports_customs': _lt("Imports with VAT paid at customs"),
    'imports_reverse_charge': _lt("Imports and services from abroad under the reverse charge"),
    'domestic_reverse_charge': _lt("Purchases subject to the domestic reverse charge"),
    'zero_exempt_purchases': _lt("Zero rated and exempt purchases"),
    'reverse_charge': _lt("Supplies and purchases subject to the reverse charge"),
    'adjustments': _lt("Adjustments"),
}

# the boxes of the Community VAT returns of the GCC countries: {code of the report line: category}
BOXES = {
    # UAE VAT 201
    **{'uae_1%s' % emirate: 'standard_sales' for emirate in 'abcdefg'},
    'uae_2': 'tourist_refunds', 'uae_3': 'reverse_charge', 'uae_4': 'zero_rated_sales',
    'uae_5': 'exempt_sales', 'uae_6': 'imports_reverse_charge', 'uae_7': 'adjustments',
    'uae_9': 'standard_purchases', 'uae_10': 'reverse_charge',
    # Saudi Arabia
    'sa_1': 'standard_sales', 'sa_2': 'special_sales', 'sa_3': 'zero_rated_sales', 'sa_4': 'exports',
    'sa_5': 'exempt_sales', 'sa_7': 'standard_purchases', 'sa_8': 'imports_customs',
    'sa_9': 'imports_reverse_charge', 'sa_10': 'zero_exempt_purchases', 'sa_11': 'zero_exempt_purchases',
    'sa_14': 'adjustments',
    # Oman
    'om_1a': 'standard_sales', 'om_1b': 'zero_rated_sales', 'om_1c': 'exempt_sales',
    'om_1d': 'reverse_charge_sales', 'om_1e': 'reverse_charge_sales', 'om_1f': 'standard_sales',
    'om_2a': 'imports_reverse_charge', 'om_2b': 'imports_reverse_charge', 'om_3a': 'exports',
    'om_4a': 'imports_reverse_charge', 'om_5b': 'adjustments', 'om_6a': 'standard_purchases',
    'om_6b': 'imports_customs', 'om_6c': 'standard_purchases', 'om_6d': 'adjustments',
    # Bahrain, full and simplified returns
    'bh_1a': 'standard_sales', 'bh_2': 'gcc_sales', 'bh_3': 'reverse_charge_sales', 'bh_4': 'zero_rated_sales',
    'bh_5': 'exports', 'bh_6': 'exempt_sales', 'bh_8a': 'standard_purchases', 'bh_9a': 'imports_customs',
    'bh_10': 'imports_reverse_charge', 'bh_11a': 'imports_reverse_charge', 'bh_12': 'domestic_reverse_charge',
    'bh_13': 'zero_exempt_purchases', 'bh_16': 'adjustments',
    'bh_simp_1a': 'standard_sales', 'bh_simp_2_1': 'zero_rated_sales', 'bh_simp_2_2': 'exports',
    'bh_simp_2_3': 'gcc_sales', 'bh_3_1': 'reverse_charge_sales', 'bh_3_2': 'exempt_sales',
    'bh_simp_8a': 'standard_purchases', 'bh_simp_9a': 'imports_customs', 'bh_simp_10': 'imports_reverse_charge',
    'bh_simp_11a': 'imports_reverse_charge', 'bh_simp_12': 'domestic_reverse_charge',
    'bh_simp_13': 'zero_exempt_purchases', 'bh_simp_16': 'adjustments',
}

# the boxes whose partner is abroad: a partner of the country of the company is reported
FOREIGN_PARTNER = ('exports', 'gcc_sales', 'imports_customs', 'imports_reverse_charge')
# the boxes whose partner is in another GCC state with a tax number
GCC_PARTNER = ('gcc_sales',)
