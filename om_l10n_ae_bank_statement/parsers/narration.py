"""The narration of the transfers, cheques and card payments written by the UAE banks.

The banks write the details of a transaction in its narration, for example::

    IPI TRANSFER FROM AHMED ALI HASSAN REF IPI26110512345            (instant payment, IPI / Aani)
    UAEFTS INWARD REMITTANCE FROM GULF TRADERS LLC REF FT2631012345  (UAE Funds Transfer System)
    OUTWARD TT TO SHENZHEN PARTS CO LTD REF TT2631098765             (cross-border transfer)
    CHQ DEP 000123 / CLEARING CHEQUE NO 000456                       (cheques)
    POS PURCHASE CARD 4XXXXXXXXXXX1234 CARREFOUR DUBAI               (card)

The other party is taken only after the words that announce it (FROM, TO, BENEFICIARY, REMITTER, BY ORDER OF) in
the narration of a transfer, and only when it is a name of two words at least: a wrong partner is worse than none.
These wordings are those commonly seen in the statements of the UAE banks, not taken from a specification of a
bank: they are not confirmed.
"""
import re

CHANNELS = (
    ('Instant payment', re.compile(r'\b(?:IPI|AANI|INSTANT\s+PAYMENT)\b')),
    ('UAEFTS', re.compile(r'\b(?:UAEFTS|FTS)\b')),
    ('Remittance', re.compile(r'\b(?:TT|SWIFT|TELEGRAPHIC\s+TRANSFER|REMITTANCE|INWARD|OUTWARD)\b')),
    ('Cheque', re.compile(r'\b(?:CHQ|CHEQUE|CLEARING|CLG|PDC)\b')),
    ('Card', re.compile(r'\b(?:POS|CARD|PURCHASE|E-?COM)\b')),
    ('ATM', re.compile(r'\bATM\b')),
    ('Salary', re.compile(r'\b(?:WPS|SALARY|PAYROLL)\b')),
    ('Transfer', re.compile(r'\b(?:TRANSFER|TRF|FT)\b')),
)
TRANSFERS = ('Instant payment', 'UAEFTS', 'Remittance', 'Transfer', 'Salary')
PARTY = re.compile(
    r'\b(?:FROM|TO|BENEFICIARY|BENE|REMITTER|BY\s+ORDER\s+OF|ORDERING\s+CUSTOMER)\s*[:\-]?\s+'
    r"(?P<name>[A-Z][A-Z .&'()-]*?)"
    r'(?=\s*(?:$|[/|,;:]|\bREF\b|\bREFERENCE\b|\bVIA\b|\bA/?C\b|\bACCOUNT\b|\bIBAN\b|\bAE\d{2}|\d))'
)
REF = re.compile(
    r'\b(?:REF(?:ERENCE)?|TT\s*REF|TXN\s*REF)\s*(?:NO\.?)?\s*[:#\-]?\s*(?P<ref>[A-Z0-9][A-Z0-9\-]{5,34})\b')
CHEQUE = re.compile(r'\b(?:CHQ|CHEQUE)(?:\s*(?:NO\.?|NUMBER|DEP(?:OSIT)?|#))*\s*[:#\-]?\s*(?P<number>\d{4,10})\b')
IBAN = re.compile(r'\bAE\d{2}\s?(?:\d{4}\s?){4}\d{3}\b')
# the words that are never the name of the other party
NOT_NAMES = {
    'ACCOUNT', 'ACC', 'AC', 'CARD', 'CASH', 'BRANCH', 'ATM', 'CHEQUE', 'CHQ', 'SELF', 'OWN', 'TRANSFER', 'PAYMENT',
    'INWARD', 'OUTWARD', 'REMITTANCE', 'IPI', 'AANI', 'UAEFTS', 'FTS', 'SALARY', 'MOBILE', 'ONLINE', 'BANKING',
    'INTERNET', 'BANK', 'CUSTOMER', 'BENEFICIARY', 'REMITTER',
}


def parse(text):
    """ :return: ``{'channel', 'partner_name', 'ref', 'cheque', 'iban'}`` read from a narration, the values not
    found being None, or an empty dict when no channel is recognised """
    upper = ' '.join((text or '').upper().split())
    channel = next((name for name, pattern in CHANNELS if pattern.search(upper)), None)
    if not channel:
        return {}
    cheque = CHEQUE.search(upper)
    ref = REF.search(upper)
    iban = IBAN.search(upper)
    values = {
        'channel': channel,
        'partner_name': None,
        'ref': ref['ref'] if ref else None,
        'cheque': cheque['number'] if cheque else None,
        'iban': iban[0].replace(' ', '') if iban else None,
    }
    if channel in TRANSFERS:
        names = {_clean_name(match['name']) for match in PARTY.finditer(upper)}
        names = {name for name in names if _is_name(name)}
        if len(names) == 1:
            values['partner_name'] = names.pop()
    return values


def _clean_name(name):
    return ' '.join(name.strip(' .-&').split())


def _is_name(name):
    words = name.split()
    if len(words) < 2 or sum(char.isalpha() for char in name) < 4:
        return False
    return not any(word in NOT_NAMES for word in words[:1]) and not all(word in NOT_NAMES for word in words)
