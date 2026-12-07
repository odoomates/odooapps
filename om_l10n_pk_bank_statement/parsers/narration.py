"""The narration of the transfers, cheques and card payments written by the Pakistani banks.

The banks write the details of a transaction in its narration, for example::

    IBFT FROM AHMED ALI KHAN REF 123456789012                        (interbank funds transfer, 1LINK)
    RAAST P2P TRANSFER TO BILAL TEXTILE MILLS REF RAAST2611051234    (Raast instant payment of the SBP)
    RTGS INWARD FROM KARACHI COTTON TRADERS REF RTGS26110500012      (PRISM real time gross settlement)
    FUNDS TRANSFER TO SIALKOT SURGICAL CO / PK36SCBL0000001123456702  (transfer inside the bank)
    CHQ DEP 00012345 / CLEARING CHEQUE NO 00045678                   (cheques)
    POS PURCHASE CARD 4XXXXXXXXXXX1234 IMTIAZ LAHORE                 (card)

The other party is taken only after the words that announce it (FROM, TO, BENEFICIARY, REMITTER, BY ORDER OF) in
the narration of a transfer, and only when it is a name of two words at least: a wrong partner is worse than none.
These wordings are those commonly seen in the statements of the Pakistani banks, not taken from a specification of
a bank: they are not confirmed (UNCONFIRMED).
"""
import re

CHANNELS = (
    ('Raast', re.compile(r'\bRAAST\b')),
    ('IBFT', re.compile(r'\b(?:IBFT|1\s?LINK|INTER\s?BANK\s+(?:FUNDS?\s+)?TRANSFER)\b')),
    ('RTGS', re.compile(r'\b(?:RTGS|PRISM)\b')),
    ('Remittance', re.compile(r'\b(?:TT|SWIFT|TELEGRAPHIC\s+TRANSFER|REMITTANCE|HOME\s+REMITTANCE)\b')),
    ('Cheque', re.compile(r'\b(?:CHQ|CHEQUE|CLEARING|CLG|PDC)\b')),
    ('Card', re.compile(r'\b(?:POS|CARD|PURCHASE|E-?COM)\b')),
    ('ATM', re.compile(r'\bATM\b')),
    ('Salary', re.compile(r'\b(?:SALARY|PAYROLL)\b')),
    ('Transfer', re.compile(r'\b(?:TRANSFER|TRF|FT|IFT)\b')),
)
TRANSFERS = ('Raast', 'IBFT', 'RTGS', 'Remittance', 'Transfer', 'Salary')
PARTY = re.compile(
    r'\b(?:FROM|TO|BENEFICIARY|BENE|REMITTER|BY\s+ORDER\s+OF|ORDERING\s+CUSTOMER)\s*[:\-]?\s+'
    r"(?P<name>[A-Z][A-Z .&'()-]*?)"
    r'(?=\s*(?:$|[/|,;:]|\bREF\b|\bREFERENCE\b|\bVIA\b|\bA/?C\b|\bACCOUNT\b|\bIBAN\b|\bPK\d{2}|\d))'
)
REF = re.compile(
    r'\b(?:REF(?:ERENCE)?|TT\s*REF|TXN\s*REF)\s*(?:NO\.?)?\s*[:#\-]?\s*(?P<ref>[A-Z0-9][A-Z0-9\-]{5,34})\b')
CHEQUE = re.compile(r'\b(?:CHQ|CHEQUE)(?:\s*(?:NO\.?|NUMBER|DEP(?:OSIT)?|#))*\s*[:#\-]?\s*(?P<number>\d{4,10})\b')
IBAN = re.compile(r'\bPK\d{2}\s?[A-Z]{4}\s?(?:\d{4}\s?){3}\d{4}\b')
# the words that are never the name of the other party
NOT_NAMES = {
    'ACCOUNT', 'ACC', 'AC', 'CARD', 'CASH', 'BRANCH', 'ATM', 'CHEQUE', 'CHQ', 'SELF', 'OWN', 'TRANSFER', 'PAYMENT',
    'INWARD', 'OUTWARD', 'REMITTANCE', 'IBFT', 'RAAST', 'RTGS', '1LINK', 'SALARY', 'MOBILE', 'ONLINE', 'BANKING',
    'INTERNET', 'BANK', 'CUSTOMER', 'BENEFICIARY', 'REMITTER', 'P2P', 'P2M',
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
