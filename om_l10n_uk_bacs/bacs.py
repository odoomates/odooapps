"""Bacs Standard 18 payment files (direct credits and Faster Payments), as described in the public HSBC
"Message Implementation Guide - Bacs Standard 18" of February 2022.

A file is made of 80-character labels (VOL1, HDR1, HDR2, UHL1, then EOF1, EOF2, UTL1 at the end) around the
100-character data records of a single processing day: one standard record per payment (transaction code 99,
Bank Giro Credit) and one contra record (transaction code 17) that debits the account of the company with the
total. Amounts are in pence, dates in the form ``bYYDDD`` (a space, the year in two digits and the day of the
year).

Nothing here reads the database: the batch payment gives the values, this module writes the bytes.
"""
import re
import unicodedata

# the characters Bacs accepts in names and references (UNCONFIRMED: the HSBC guide lists the wider set of
# Faster Payments only; this is the common Bacs set of capital letters, digits, full stop, ampersand, slash,
# hyphen and space)
BACS_CHARACTERS = re.compile(r'[^A-Z0-9.&/\- ]')
NAME_LENGTH = 18
# the most a single record may carry, in pence
MAX_PENCE = {'daily': 20_000_000_00, 'fps': 1_000_000_00}
# the total of a file is written on 11 characters in the contra record
MAX_FILE_PENCE = 99_999_999_999
WORK_CODES = {'daily': '1 DAILY  ', 'fps': '2 FPS    '}
CREDIT_CODE = '99'
CONTRA_CODE = '17'
LABEL_LENGTH = 80
RECORD_LENGTH = 100
# UNCONFIRMED: the identifying number of the receiving party (UHL1 positions 11-20) is written as in the
# examples of the guide, 999999 then four spaces
RECEIVING_PARTY = '999999'


def clean(text, length=NAME_LENGTH):
    """ ``text`` in the Bacs character set: accents dropped, capitals, other characters as spaces, cut to
    ``length`` and padded with spaces. """
    text = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode('ascii').upper()
    text = BACS_CHARACTERS.sub(' ', text)
    text = re.sub(r' +', ' ', text).strip()
    return text[:length].ljust(length)


def bacs_date(day):
    """ ``bYYDDD``: a space, the last two digits of the year and the day of the year. """
    return ' %s%03d' % (day.strftime('%y'), day.timetuple().tm_yday)


def _check(record, length):
    if len(record) != length:
        raise ValueError('Bacs record of %d characters instead of %d: %r' % (len(record), length, record))
    return record


class Standard18:
    """A single processing day Standard 18 file.

    ``values``::

        {
            'serial': str (6 characters, unique for three months),
            'sun': str (the 6-digit Service User Number),
            'work': 'daily' | 'fps',
            'created': date, 'processing': date, 'expires': date,
            'sort_code': str, 'account': str,   # the account of the company, debited
            'user_name': str,                   # the name of the account of the company
            'narrative': str,                   # the reference of the contra record
            'file_number': int,
            'payments': [{'sort_code', 'account', 'pence', 'reference', 'name'}],
        }
    """

    def __init__(self, values):
        self.values = values

    def _labels(self):
        values = self.values
        sun = values['sun']
        serial = values['serial'].rjust(6)[:6]
        vol1 = 'VOL1' + serial + ' ' + ' ' * 20 + ' ' * 6 + ' ' * 4 + sun + ' ' * 4 + ' ' * 28 + '1'
        hdr1 = ('HDR1' + 'A' + sun + 'S' + '  ' + '1' + sun + serial + '0001' + '0001' + ' ' * 4 + ' ' * 2
                + bacs_date(values['created']) + bacs_date(values['expires']) + ' ' + '000000' + ' ' * 13
                + ' ' * 7)
        hdr2 = 'HDR2' + 'F' + '02000' + '00100' + ' ' * 35 + '00' + ' ' * 28
        uhl1 = ('UHL1' + bacs_date(values['processing']) + RECEIVING_PARTY.ljust(10) + '00' + '000000'
                + WORK_CODES[values['work']] + '%03d' % (values.get('file_number') or 1) + ' ' * 7 + ' ' * 7
                + ' ' * 26)
        eof1 = 'EOF1' + hdr1[4:54] + ' ' * 6 + hdr1[60:80]
        eof2 = 'EOF2' + hdr2[4:]
        return [_check(label, LABEL_LENGTH) for label in (vol1, hdr1, hdr2, uhl1)], \
            [_check(label, LABEL_LENGTH) for label in (eof1, eof2)]

    def _standard(self, payment):
        values = self.values
        return _check(
            payment['sort_code'] + payment['account'] + '0' + CREDIT_CODE + values['sort_code'] + values['account']
            + ' ' * 4 + '%011d' % payment['pence'] + clean(values['user_name']) + clean(payment['reference'])
            + clean(payment['name']), RECORD_LENGTH)

    def _contra(self, total):
        values = self.values
        return _check(
            values['sort_code'] + values['account'] + '0' + CONTRA_CODE + values['sort_code'] + values['account']
            + ' ' * 4 + '%011d' % total + clean(values['narrative']) + 'CONTRA'.ljust(NAME_LENGTH)
            + clean(values['user_name']), RECORD_LENGTH)

    def render(self):
        """ :return: the file as bytes, records ended by CR LF """
        payments = self.values['payments']
        total = sum(payment['pence'] for payment in payments)
        head, tail = self._labels()
        utl1 = _check('UTL1' + '%013d' % total + '%013d' % total + '%07d' % 1 + '%07d' % len(payments)
                      + ' ' * 10 + ' ' * 26, LABEL_LENGTH)
        records = head + [self._standard(payment) for payment in payments] + [self._contra(total)] + tail + [utl1]
        return ''.join(record + '\r\n' for record in records).encode('ascii')
