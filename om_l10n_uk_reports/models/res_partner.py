import re

from odoo import models
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)


def validate_crn(value):
    """Companies House registration number: 8 characters, 8 digits or 2 letters (SC, NI, OC...) and 6 digits."""
    number = re.sub(r'\s', '', value or '').upper()
    if number.isdigit() and len(number) < 8:
        number = number.zfill(8)
    if not re.fullmatch(r'(\d{8}|[A-Z]{2}\d{6})', number):
        raise ValueError(value)
    return number


def validate_utr(value):
    """Unique Taxpayer Reference: 10 digits (a trailing K is dropped)."""
    number = re.sub(r'\s', '', value or '').upper().removesuffix('K')
    if not re.fullmatch(r'\d{10}', number):
        raise ValueError(value)
    return number


def validate_nino(value):
    """National Insurance number: 2 letters, 6 digits and a letter A to D (QQ 12 34 56 C)."""
    number = re.sub(r'\s', '', value or '').upper()
    if not re.fullmatch(r'(?!BG|GB|KN|NK|NT|TN|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\d{6}[A-D]', number):
        raise ValueError(value)
    return number


UK_IDENTIFIERS = {
    'GB_CRN': {
        'sequence': 10,
        'label': _lt('Company Number'),
        'help': _lt('Companies House registration number.'),
        'placeholder': '01234567',
        'category': 'EN',
        'validation_function': validate_crn,
        'countries': ['GB'],
    },
    'GB_UTR': {
        'sequence': 20,
        'label': _lt('UTR'),
        'help': _lt('Unique Taxpayer Reference given by HMRC (corporation tax or self assessment).'),
        'placeholder': '1234567890',
        'category': 'TIN',
        'validation_function': validate_utr,
        'countries': ['GB'],
    },
    'GB_NINO': {
        'sequence': 30,
        'label': _lt('National Insurance Number'),
        'help': _lt('National Insurance number of a person (sole traders, CIS subcontractors).'),
        'placeholder': 'QQ123456C',
        'category': 'CN',
        'validation_function': validate_nino,
        'countries': ['GB'],
    },
}


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _get_all_additional_identifiers_metadata(self):
        return {**super()._get_all_additional_identifiers_metadata(), **UK_IDENTIFIERS}
