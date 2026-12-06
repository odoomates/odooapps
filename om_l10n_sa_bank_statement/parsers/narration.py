"""The narration of the transfers, SADAD payments, cheques and card payments written by the Saudi banks.

The banks write the details of a transaction in its narration, in English or in Arabic, for example::

    SARIE TRANSFER FROM NAJD SUPPLIES CO REF SAR26110512345           (SARIE, the transfer system of the banks)
    SARIE IPS TRANSFER TO KHALID SAAD REF IPS2611051234                (sarie instant payments)
    حوالة واردة من شركة النخيل للتجارة رقم المرجع 2611050001          (an incoming transfer, in Arabic)
    SADAD BILL PAYMENT BILLER 002 BILL NO 1002345678                   (SADAD, the bill payment system)
    CHEQUE NO 000123 CLEARING / شيك رقم 000456                         (cheques)
    POS SETTLEMENT MADA TID 12345678                                   (card terminals of the shop)
    VIRTUAL IBAN SA4420000001234567891234                              (a payment received on a virtual IBAN)

The other party is taken only after the words that announce it (FROM, TO, BENEFICIARY, REMITTER, BY ORDER OF;
من, إلى, لصالح, المستفيد) in the narration of a transfer, and only when it is a name of two words at least: a
wrong partner is worse than none. The reference of a virtual IBAN (its last 15 digits, which tell the payer to
the company that gave it) is kept as the reference of the line. These wordings are those commonly seen in the
statements of the Saudi banks, not taken from a specification of a bank: they are not confirmed.
"""
import re

from .banks import normalise

CHANNELS = (
    ('Instant payment', re.compile(r'\b(?:SARIE\s+IPS|IPS|INSTANT(?:\s+PAYMENT|\s+TRANSFER)?|فوري|الفوري)\b')),
    ('SARIE', re.compile(r'\b(?:SARIE|سريع)\b')),
    ('SADAD', re.compile(r'\b(?:SADAD|سداد)\b')),
    ('Remittance', re.compile(
        r'\b(?:TT|SWIFT|TELEGRAPHIC\s+TRANSFER|REMITTANCE|INWARD|OUTWARD|حواله\s+دوليه|حواله\s+خارجيه)\b')),
    ('Cheque', re.compile(r'\b(?:CHQ|CHEQUE|CLEARING|CLG|شيك|الشيك)\b')),
    ('POS', re.compile(r'\b(?:POS|MADA|CARD|PURCHASE|E-?COM|نقاط\s+البيع|نقاط\s+بيع|مدي|شراء)\b')),
    ('ATM', re.compile(r'\b(?:ATM|صراف|الصراف)\b')),
    ('Salary', re.compile(r'\b(?:WPS|SALARY|PAYROLL|رواتب|راتب)\b')),
    ('Transfer', re.compile(r'\b(?:TRANSFER|TRF|FT|حواله|تحويل)\b')),
)
TRANSFERS = ('Instant payment', 'SARIE', 'Remittance', 'Transfer', 'Salary')
PARTY = re.compile(
    r'\b(?:FROM|TO|BENEFICIARY|BENE|REMITTER|BY\s+ORDER\s+OF|ORDERING\s+CUSTOMER)\s*[:\-]?\s+'
    r"(?P<name>[A-Z][A-Z .&'()-]*?)"
    r'(?=\s*(?:$|[/|,;:]|\bREF\b|\bREFERENCE\b|\bVIA\b|\bA/?C\b|\bACCOUNT\b|\bIBAN\b|\bSA\d{2}|\d))'
)
ARABIC_PARTY = re.compile(r'(?:^|\s)(?:من|الي|لصالح|المستفيد|المحول)\s*[:\-]?\s+(?P<name>[ء-ي ]+)')
# the Arabic words that end the name of the other party
ARABIC_STOPS = ('رقم', 'مرجع', 'المرجع', 'حساب', 'الحساب', 'ايبان', 'عبر', 'بتاريخ', 'تاريخ')
REF = re.compile(
    r'\b(?:REF(?:ERENCE)?|TT\s*REF|TXN\s*REF)\s*(?:NO\.?)?\s*[:#\-]?\s*(?P<ref>[A-Z0-9][A-Z0-9\-]{5,34})\b'
    r'|(?:رقم\s+المرجع|الرقم\s+المرجعي|مرجع)\s*[:#\-]?\s*(?P<ref_ar>[A-Z0-9][A-Z0-9\-]{5,34})\b')
CHEQUE = re.compile(
    r'\b(?:CHQ|CHEQUE)(?:\s*(?:NO\.?|NUMBER|DEP(?:OSIT)?|#))*\s*[:#\-]?\s*(?P<number>\d{4,10})\b'
    r'|(?:شيك|الشيك|رقم\s+الشيك)(?:\s+رقم)?\s*[:#\-]?\s*(?P<number_ar>\d{4,10})\b')
BILL = re.compile(
    r'\bBILL(?:\s*(?:NO\.?|NUMBER|ACCOUNT|ACC))?\s*[:#\-]?\s*(?P<bill>\d{4,20})\b'
    r'|(?:رقم\s+الفاتوره|فاتوره(?:\s+رقم)?)\s*[:#\-]?\s*(?P<bill_ar>\d{4,20})\b')
TERMINAL = re.compile(r'\b(?:TID|TERMINAL(?:\s+ID)?|MID|MERCHANT\s+ID)\s*[:#\-]?\s*(?P<terminal>[A-Z0-9]{4,16})\b')
IBAN = re.compile(r'\bSA\d{2}(?:\s?\d){20}\b')
VIRTUAL = re.compile(
    r'(?:\bVIRTUAL\s*(?:IBAN|ACCOUNT|A/?C)?|\bV-?IBAN|حساب\s+افتراضي|ايبان\s+افتراضي)\s*(?:NO\.?)?\s*[:#\-]?\s*'
    r'(?P<number>SA\d{2}(?:\s?\d){20}|\d{15,20})')
# the words that are never the name of the other party
NOT_NAMES = {
    'ACCOUNT', 'ACC', 'AC', 'CARD', 'CASH', 'BRANCH', 'ATM', 'CHEQUE', 'CHQ', 'SELF', 'OWN', 'TRANSFER', 'PAYMENT',
    'INWARD', 'OUTWARD', 'REMITTANCE', 'SARIE', 'IPS', 'SADAD', 'SALARY', 'MOBILE', 'ONLINE', 'BANKING',
    'INTERNET', 'BANK', 'CUSTOMER', 'BENEFICIARY', 'REMITTER',
    'حساب', 'الحساب', 'نفس', 'العميل', 'عميل', 'البنك', 'بنك', 'مصرف', 'نقدا', 'حواله', 'تحويل',
}


def parse(text):
    """ :return: ``{'channel', 'partner_name', 'ref', 'cheque', 'bill', 'virtual', 'iban'}`` read from a
    narration, the values not found being None, or an empty dict when no channel is recognised """
    upper = ' '.join(normalise(text).upper().split())
    channel = next((name for name, pattern in CHANNELS if pattern.search(upper)), None)
    virtual = VIRTUAL.search(upper)
    if not channel and not virtual:
        return {}
    cheque = CHEQUE.search(upper)
    ref = REF.search(upper)
    bill = BILL.search(upper) if channel == 'SADAD' else None
    terminal = TERMINAL.search(upper) if channel == 'POS' else None
    iban = IBAN.search(upper)
    virtual_number = re.sub(r'\D', '', virtual['number'])[-15:] if virtual else None
    values = {
        'channel': channel or 'Transfer',
        'partner_name': None,
        'ref': (ref['ref'] or ref['ref_ar']) if ref else (terminal['terminal'] if terminal else None),
        'cheque': (cheque['number'] or cheque['number_ar']) if cheque else None,
        'bill': (bill['bill'] or bill['bill_ar']) if bill else None,
        'virtual': virtual_number,
        # a virtual IBAN is the company's own account seen by a payer, not the account of the other party
        'iban': iban[0].replace(' ', '') if iban and not virtual else None,
    }
    if values['channel'] in TRANSFERS:
        names = {_clean_name(match['name']) for match in PARTY.finditer(upper)}
        names |= {_arabic_name(match['name']) for match in ARABIC_PARTY.finditer(upper)}
        names = {name for name in names if _is_name(name)}
        if len(names) == 1:
            values['partner_name'] = _as_written(names.pop(), text)
    return values


def _as_written(name, text):
    """ the name as the narration writes it (ة, أ...), not in the normalised form it was found in """
    written = (text or '').split()
    size = len(name.split())
    for start in range(len(written) - size + 1):
        part = ' '.join(written[start:start + size])
        if ' '.join(normalise(part).upper().split()) == name:
            return part
    return name


def _clean_name(name):
    return ' '.join(name.strip(' .-&').split())


def _arabic_name(name):
    """ the words of an Arabic name, up to the first word that ends it (رقم, مرجع, حساب...) """
    result = []
    for word in name.split():
        if word in ARABIC_STOPS:
            break
        result.append(word)
    return ' '.join(result)


def _is_name(name):
    words = name.split()
    if len(words) < 2 or sum(char.isalpha() for char in name) < 4:
        return False
    return not any(word in NOT_NAMES for word in words[:1]) and not all(word in NOT_NAMES for word in words)
