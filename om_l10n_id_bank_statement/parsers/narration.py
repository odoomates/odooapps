"""The narration of the transfers, cheques, giros and card payments written by the Indonesian banks.

The banks write the details of a transaction in its narration, for example::

    TRSF E-BANKING CR 0111/FTSCY/WS95051 1500000.00 PT MAJU JAYA ABADI   (BCA transfer received)
    TRSF E-BANKING DB 0311/FTFVA/WS95221 72000.00 CV SUMBER REJEKI      (BCA transfer sent)
    BI-FAST CR DARI BUDI SANTOSO REF 20261105BCA0001234                  (BI-FAST, the instant payments)
    SKN KE PT SINAR TERANG / LLG                                         (SKN clearing, "LLG" at BCA)
    RTGS DARI PT NUSANTARA RAYA                                          (RTGS)
    SETORAN KLIRING CEK NO CA123456 / GIRO NO BG 654321                  (cheques and bilyet giro)
    QRIS 9360001430012345 WARUNG KOPI                                    (QRIS card / wallet payment)

The other party is taken only after the words that announce it (DARI / FROM, KE / TO, PENERIMA, PENGIRIM), or at
the end of a BCA e-banking transfer after its amount, and only when it is a name of two words at least: a wrong
partner is worse than none. These wordings are those commonly seen in the statements of the Indonesian banks, not
taken from a specification of a bank: they are UNCONFIRMED.
"""
import re

CHANNELS = (
    ('BI-FAST', re.compile(r'\bBI[\s-]?FAST\b')),
    ('RTGS', re.compile(r'\bRTGS\b')),
    ('SKN', re.compile(r'\b(?:SKN|LLG)\b')),
    ('Cheque / giro', re.compile(r'\b(?:KLIRING|CEK|CHEQUE|BILYET|GIRO|BG|CLG)\b')),
    ('QRIS', re.compile(r'\bQRIS\b')),
    ('Virtual account', re.compile(r'\b(?:VA|VIRTUAL\s+ACCOUNT)\b')),
    ('Card', re.compile(r'\b(?:KARTU\s+DEBIT|DEBIT\s+CARD|EDC|POS|KARTU)\b')),
    ('ATM', re.compile(r'\b(?:ATM|TARIKAN\s+TUNAI|TARIK\s+TUNAI)\b')),
    ('Cash', re.compile(r'\b(?:SETORAN|SETOR)\s+TUNAI\b')),
    ('Transfer', re.compile(r'\b(?:TRSF|TRANSFER|TRF|PEMINDAHBUKUAN|PB|ONLINE)\b')),
)
TRANSFERS = ('BI-FAST', 'RTGS', 'SKN', 'Transfer')
STOP = (r'(?=\s*(?:$|[/|,;:]|\bREF\b|\bREFERENSI\b|\bNO\b|\bREK\b|\bREKENING\b|\bVIA\b|\bBERITA\b|\bA/?C\b'
        r'|\bBANK\b|\d))')
PARTY = re.compile(
    r'\b(?:DARI|FROM|KE|TO|PENERIMA|PENGIRIM|BENEFICIARY|REMITTER)\s*[:\-]?\s+'
    r"(?P<name>[A-Z][A-Z .&'()-]*?)" + STOP
)
# BCA: TRSF E-BANKING CR 0111/FTSCY/WS95051 1500000.00 PT MAJU JAYA ABADI
BCA_TRANSFER = re.compile(
    r'\bTRSF\s+E-?BANKING\s+(?:CR|DB)\s+\S+\s+(?:\S+\s+)?\d[\d.,]*\s+(?P<name>[A-Z][A-Z .&\'()-]*?)\s*$')
REF = re.compile(
    r'\b(?:REF(?:ERENSI)?|NO\.?\s*REF)\s*(?:NO\.?)?\s*[:#\-]?\s*(?P<ref>[A-Z0-9][A-Z0-9\-]{5,34})\b')
CHEQUE = re.compile(
    r'\b(?:CEK|CHEQUE|GIRO|BG)(?:\s*(?:NO\.?|NOMOR|#))*\s*[:#\-]?\s*(?P<number>[A-Z]{0,2}\s?\d{4,10})\b')
# the words that are never the name of the other party
NOT_NAMES = {
    'REKENING', 'REK', 'ACCOUNT', 'KARTU', 'TUNAI', 'CABANG', 'ATM', 'CEK', 'GIRO', 'SENDIRI', 'TRANSFER',
    'PEMBAYARAN', 'PAYMENT', 'TRSF', 'BIFAST', 'BI', 'FAST', 'SKN', 'RTGS', 'LLG', 'GAJI', 'MOBILE', 'ONLINE',
    'BANKING', 'INTERNET', 'BANK', 'NASABAH', 'PENERIMA', 'PENGIRIM', 'VIRTUAL', 'VA', 'QRIS', 'BIAYA', 'ADM',
}


def parse(text):
    """ :return: ``{'channel', 'partner_name', 'ref', 'cheque'}`` read from a narration, the values not found
    being None, or an empty dict when no channel is recognised """
    upper = ' '.join((text or '').upper().split())
    channel = next((name for name, pattern in CHANNELS if pattern.search(upper)), None)
    if not channel:
        return {}
    cheque = CHEQUE.search(upper) if channel == 'Cheque / giro' else None
    ref = REF.search(upper)
    values = {
        'channel': channel,
        'partner_name': None,
        'ref': ref['ref'] if ref else None,
        'cheque': cheque['number'].replace(' ', '') if cheque else None,
    }
    if channel in TRANSFERS:
        names = {_clean_name(match['name']) for match in PARTY.finditer(upper)}
        bca = BCA_TRANSFER.search(upper)
        if bca:
            names.add(_clean_name(bca['name']))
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
