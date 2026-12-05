"""GSTIN checks, from the public GSTIN structure: 2 digits of the state code, the 10 characters of the PAN, the
entity number, 'Z' by default and a check character computed modulo 36 over the first 14 characters."""
import re

CHARACTERS = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
# regular taxpayer: state code, PAN (5 letters, 4 digits, 1 letter), entity number, Z, check character
REGULAR = re.compile(r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$')
# any identifier of the GST system (UIN, non-resident, TDS/TCS...): state code then 13 characters
ANY = re.compile(r'^[0-9]{2}[0-9A-Z]{13}$')
# invoice numbers (rule 46(b) of the CGST Rules): at most 16 characters, letters, digits, '-' and '/'
DOCUMENT_NUMBER = re.compile(r'^[a-zA-Z0-9/-]{1,16}$')
# HSN/SAC: 4, 6 or 8 digits
HSN = re.compile(r'^(\d{4}|\d{6}|\d{8})$')


def clean(value):
    return (value or '').replace(' ', '').upper()


def check_character(first14):
    """The 15th character of a GSTIN for its first 14 characters."""
    total = 0
    for index, char in enumerate(first14):
        product = CHARACTERS.index(char) * (2 if index % 2 else 1)
        total += product // 36 + product % 36
    return CHARACTERS[(36 - total % 36) % 36]


def problem(value):
    """None when the GSTIN is valid, else 'missing', 'format' or 'checksum'. 'other' for a valid identifier that is
    not the GSTIN of a regular taxpayer (UIN, non-resident...)."""
    gstin = clean(value)
    if not gstin:
        return 'missing'
    if not ANY.match(gstin):
        return 'format'
    if check_character(gstin[:14]) != gstin[14]:
        return 'checksum'
    if not REGULAR.match(gstin):
        return 'other'
    return None


def state_code(value):
    gstin = clean(value)
    return gstin[:2] if len(gstin) >= 2 and gstin[:2].isdigit() else ''
