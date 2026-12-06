"""The CSV import file of the Zusammenfassende Meldung on the BZSt online portal (ElsterOnline-Portal, user guide
"CSV-Format der Import-Datei im BZSt-Verfahren Zusammenfassende Meldung", 03.11.2015): a version line ``#v<version>``,
a header line, then at most 1,000 report lines ``country code,VAT ID,amount in whole euros,type`` (L, S or D), no two
lines alike but for the amount, ISO-8859-15.

Pure Python: no database access.
"""
import re

# UNCONFIRMED: the current CSV version is published in the online help of the portal only; the major version must
# match, a different minor version is accepted.
CSV_VERSION = '1.0'
HEADER = 'Laenderkennzeichen,USt-IdNr.,Betrag(EUR),Art der Leistung'
MAX_LINES = 1000
KINDS = ('L', 'S', 'D')
# the country codes of the VAT IDs of the EU (Greece: EL) and of Northern Ireland (XI, goods only)
EU_CODES = ('AT', 'BE', 'BG', 'CY', 'CZ', 'DK', 'EE', 'EL', 'ES', 'FI', 'FR', 'HR', 'HU', 'IE', 'IT', 'LT', 'LU',
            'LV', 'MT', 'NL', 'PL', 'PT', 'RO', 'SE', 'SI', 'SK', 'XI')
VAT_NUMBER = re.compile(r'^[A-Z0-9]{2,12}$')


def split_vat(vat, country_code=''):
    """(country code, VAT ID without the country code) of a VAT ID; the country of the partner when the VAT ID has
    no prefix. Greece is EL in VAT IDs."""
    value = re.sub(r'[^A-Z0-9]', '', (vat or '').upper())
    if len(value) > 2 and value[:2].isalpha():
        code, number = value[:2], value[2:]
    else:
        code, number = (country_code or '').upper(), value
    return ('EL' if code == 'GR' else code), number


def line_problem(code, number, kind):
    """Why a report line would be refused by the portal, or None."""
    if code not in EU_CODES:
        return 'country'
    if not VAT_NUMBER.match(number or '') or len(code + number) < 5:
        return 'vat'
    if kind not in KINDS:
        return 'kind'
    if code == 'XI' and kind != 'L':
        return 'xi'
    return None


def build_files(rows):
    """[bytes] of the CSV files for ``rows`` [(country code, VAT ID, amount, kind)]: the rows alike but for the amount
    added up, the rows of zero left out, 1,000 rows per file at most."""
    totals = {}
    for code, number, amount, kind in rows:
        key = (code, number, kind)
        totals[key] = totals.get(key, 0) + int(amount)
    lines = ['%s,%s,%d,%s' % (code, number, amount, kind) for (code, number, kind), amount in totals.items()
             if amount]
    files = []
    for start in range(0, len(lines), MAX_LINES):
        content = ['#v' + CSV_VERSION, HEADER] + lines[start:start + MAX_LINES]
        files.append(('\r\n'.join(content) + '\r\n').encode('iso-8859-15'))
    return files
