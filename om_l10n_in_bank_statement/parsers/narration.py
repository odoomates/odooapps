"""The narration of the UPI, IMPS, NEFT and RTGS transfers written by the Indian banks.

The banks write the details of a transfer in its narration, split by ``/``, ``-`` or ``*``, each bank in its
own order, for example::

    UPI/DR/412345678901/RAVI KUMAR/SBIN/ravi@oksbi/Rent        (SBI, after "TO TRANSFER-")
    UPI-RAVI KUMAR-ravi@okhdfcbank-HDFC0000123-412345678901-RENT  (HDFC Bank)
    UPI/P2A/412345678901/RAVI KUMAR/HDFC BANK/Rent             (Axis Bank)
    NEFT CR-SBIN0001234-MALABAR TRADERS-ACME-SBINN52026111012345  (HDFC Bank)

The other party and the reference are taken only when the narration has the layout of its bank, or when it
holds a single name: a wrong partner is worse than none. The layouts are those commonly seen in the statements
of each bank, not taken from a specification of the bank.
"""
import re

CHANNEL = re.compile(
    r'^(?:(?:TO|BY)\s+TRANSFER\s*-\s*|MMT/|INF/|INB/)?'
    r'(?P<channel>UPI|IMPS|NEFT|RTGS)(?:\s*(?P<direction>IN|OUT|CR|DR)\b)?\s*(?P<rest>.*)$',
    re.IGNORECASE | re.DOTALL,
)
RRN = re.compile(r'^\d{12}$')
UTR = re.compile(r'^(?:[A-Z]{4}[A-Z0-9]{0,3}\d{6,}|[A-Z]?\d{10,22})$')
IFSC = re.compile(r'^[A-Z]{4}0[A-Z0-9]{6}$')
MASKED_ACCOUNT = re.compile(r'^(?:[X*]{2,}\d{2,}|\d{2,}[X*]{2,}\d*)$', re.IGNORECASE)
NAME = re.compile(r"^[A-Za-z][A-Za-z .&'()]*$")
# the words of a narration that are never the name of the other party
NOT_NAMES = {
    'DR', 'CR', 'IN', 'OUT', 'P2A', 'P2M', 'P2P', 'PAY', 'COLLECT', 'REV', 'NA', 'UPI', 'IMPS', 'NEFT', 'RTGS',
    'PAYMENT', 'TRANSFER', 'SENT', 'RECEIVED', 'FROM', 'TO', 'NONE', 'NULL', 'MMT', 'INB', 'ONL', 'OK', 'REF',
    'PAYTM', 'GPAY', 'PHONEPE', 'BHIM',
}
# the short names of banks written in the narrations
BANK_CODES = {
    'SBIN', 'HDFC', 'ICIC', 'UTIB', 'KKBK', 'FDRL', 'SIBL', 'YESB', 'PUNB', 'BARB', 'CNRB', 'IDIB', 'UBIN',
    'IOBA', 'BKID', 'MAHB', 'INDB', 'IDFB', 'PYTM', 'AIRP', 'CBIN', 'UCBA', 'PSIB', 'CIUB', 'KVBL', 'TMBL',
    'CSBK', 'DLXB', 'KARB', 'JAKA', 'RATN', 'AUBL', 'ESFB', 'FINO', 'SBI', 'ICICI', 'AXIS', 'KOTAK', 'FEDERAL',
}

# the order of the parts of a narration, per bank and channel: ``name`` is the other party, the other roles are
# checked against the part they name before the layout is trusted
LAYOUTS = {
    ('sbi', 'UPI'): ('direction', 'rrn', 'name', 'bank', 'vpa'),
    ('sbi', 'IMPS'): ('direction', 'rrn', 'name', 'bank'),
    ('hdfc', 'UPI'): ('name', 'vpa', 'ifsc', 'rrn'),
    ('hdfc', 'IMPS'): ('rrn', 'name', 'bank'),
    ('hdfc', 'NEFT'): ('ifsc', 'name'),
    ('hdfc', 'RTGS'): ('ifsc', 'name'),
    ('icici', 'UPI'): ('rrn', 'remark', 'vpa'),
    ('axis', 'UPI'): ('direction', 'rrn', 'name'),
    ('axis', 'IMPS'): ('direction', 'rrn', 'name'),
    ('axis', 'NEFT'): ('utr', 'name'),
    ('kotak', 'UPI'): ('name', 'rrn'),
}


def parse(text, bank=None):
    """ :return: ``{'channel', 'partner_name', 'ref', 'vpa', 'ifsc'}`` read from a narration, the values not
    found being None, or an empty dict when the narration is not of a transfer """
    match = CHANNEL.match((text or '').strip())
    if not match:
        return {}
    channel = match['channel'].upper()
    parts = _split(match['rest'])
    values = {
        'channel': channel,
        'partner_name': None,
        'ref': _first(parts, RRN.match) if channel in ('UPI', 'IMPS') else _first(parts, _is_utr),
        'vpa': _first(parts, lambda part: '@' in part),
        'ifsc': _first(parts, lambda part: IFSC.match(part.upper())),
    }
    layout = LAYOUTS.get((bank, channel))
    if layout and _fits(parts, layout):
        if 'name' in layout:
            name = parts[layout.index('name')]
            values['partner_name'] = _clean_name(name) if _is_name(name) else None
    elif not layout or 'name' in layout:
        # without the layout of the bank, a single name of two words at least (a remark is mostly one word)
        names = [part for part in parts if _is_name(part)]
        if len(names) == 1 and len(names[0].split()) > 1:
            values['partner_name'] = _clean_name(names[0])
    return values


def _split(rest):
    rest = rest.strip()
    if rest[:1] in ('-', '/', '*', ':'):
        separator = rest[0]
        return _clean_parts(rest[1:].split(separator))
    for separator in ('/', '*', '-'):
        if separator in rest:
            return _clean_parts(rest.split(separator))
    return [rest] if rest else []


def _clean_parts(parts):
    """ the parts without spaces around them nor the dashes some banks add at the end of the narration """
    parts = [part.strip().rstrip('-').strip() for part in parts]
    return [part for part in parts if part]


def _first(parts, check):
    for part in parts:
        if check(part):
            return part
    return None


def _is_utr(part):
    upper = part.upper()
    return bool(UTR.match(upper)) and any(char.isdigit() for char in upper) and not IFSC.match(upper)


def _fits(parts, layout):
    """ True when every part of the layout that can be checked is what the layout says """
    if len(parts) < len(layout):
        return False
    checks = {
        'rrn': lambda part: RRN.match(part),
        'utr': _is_utr,
        'vpa': lambda part: '@' in part,
        'ifsc': lambda part: IFSC.match(part.upper()),
        'direction': lambda part: part.upper() in ('DR', 'CR', 'P2A', 'P2M', 'P2P', 'IN', 'OUT'),
        'name': lambda part: '@' not in part and not part.isdigit(),
    }
    return all(checks[role](parts[index]) for index, role in enumerate(layout) if role in checks)


def _is_name(part):
    words = part.split()
    if not NAME.match(part) or sum(char.isalpha() for char in part) < 3:
        return False
    upper = part.upper()
    if upper in NOT_NAMES or upper in BANK_CODES or 'BANK' in upper.split() or IFSC.match(upper):
        return False
    return not all(word.upper() in NOT_NAMES for word in words)


def _clean_name(name):
    return ' '.join(name.split())
