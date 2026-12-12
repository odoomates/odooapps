""" French régime codes and departments of the EMEBI and the VAT summary statement (formerly the DEB), as described
in the customs notice of the monthly statistical survey on intra-EU trade in goods (EMEBI). """
import re

REGIMES = [
    ('11', '11 Intra-EU acquisition'),
    ('19', '19 Other arrival'),
    ('21', '21 Exempt intra-EU supply or transfer'),
    ('25', '25 Commercial adjustment, lower value'),
    ('26', '26 Commercial adjustment, higher value'),
    ('29', '29 Other dispatch'),
    ('31', '31 Re-invoicing in a triangular operation'),
]

ARRIVAL_REGIMES = ('11', '19')
DISPATCH_REGIMES = ('21', '25', '26', '29', '31')
# lines of the statistical survey (EMEBI) and of the VAT summary statement (état récapitulatif TVA)
SURVEY_REGIMES = {'arrival': ('11', '19'), 'dispatch': ('21', '29')}
VAT_SUMMARY_REGIMES = ('21', '25', '26', '31')

# natures of transaction of a taxable movement: intra-EU acquisition (11) at arrival, exempt intra-EU supply or
# transfer of own goods (21) at dispatch; the others are "other arrivals" (19) or "other dispatches" (29)
TAXABLE_NATURES = ('11', '12', '31', '32', '33', '71')

NATURE_A_CODES = '123456789'
NATURE_B_CODES = '012349'
TRANSPORT_CODES = '12345789'

DEPARTMENT_RE = re.compile(r'^(0[1-9]|[1-8][0-9]|9[0-5]|2A|2B)$')
VAT_FR_RE = re.compile(r'^FR[0-9A-Z]{2}[0-9]{9}$')
CN8_RE = re.compile(r'^[0-9]{8}$')


def fr_regime(flow, nature, partner_vat=False, refund=False, triangular=False):
    """ Régime code of one invoice line.

    :param flow: 'arrival' or 'dispatch'
    :param nature: code of the nature of transaction (two digits)
    :param partner_vat: VAT number of the customer (dispatches)
    :param refund: a credit note deducted in the flow of its invoice (a commercial adjustment)
    :param triangular: the invoice re-invoices goods sent directly between two other member states
    """
    taxable = nature in TAXABLE_NATURES
    if flow == 'arrival':
        return '11' if taxable else '19'
    if triangular:
        return '31'
    if refund:
        return '25'
    if nature == '12' or not taxable or not partner_vat:
        # distance sales and supplies to customers without a VAT number are not exempt intra-EU supplies
        return '29'
    return '21'


def department_from_zip(zip_code):
    """ French department of a postal code: the first two digits, 20 for Corsica (customs record 2A and 2B as
    20), the first three digits overseas (out of the scope of the survey). """
    digits = re.sub(r'\s', '', zip_code or '')
    if not re.match(r'^[0-9]{5}$', digits):
        return ''
    if digits.startswith(('97', '98')):
        return digits[:3]
    return digits[:2]


def normalize_vat(vat):
    """ VAT number as the customs read it: no spaces or punctuation, upper case, EL for Greece. """
    value = re.sub(r'[^0-9A-Za-z]', '', vat or '').upper()
    if value.startswith('GR'):
        value = 'EL' + value[2:]
    return value
