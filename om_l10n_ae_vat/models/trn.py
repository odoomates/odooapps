"""Tax Registration Number (TRN) of the UAE: format check only.

NOT CONFIRMED by an official source: the TRN is taken as 15 digits (often printed in groups, e.g.
100-1234-5678-9003). No check digit is known publicly, and the "100" prefix seen on certificates is not checked.
The check only warns: it never blocks an import or an existing partner.
"""
import re


def clean(vat):
    """The digits of a TRN typed with spaces, dashes or dots; any other character is kept so the format check
    still sees it."""
    return re.sub(r'[\s.\-]', '', vat or '')


def problem(vat):
    """None when the TRN looks right, 'missing' when empty, 'format' when it is not 15 digits."""
    value = clean(vat)
    if not value:
        return 'missing'
    if not re.fullmatch(r'\d{15}', value):
        return 'format'
    return None
