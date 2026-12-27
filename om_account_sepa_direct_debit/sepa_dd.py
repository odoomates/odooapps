""" SEPA Direct Debit collection (ISO 20022 pain.008) built from the public standards: the ISO 20022 message
definitions of pain.008.001.02 and pain.008.001.08, the EPC SEPA Direct Debit Core and B2B rulebooks and their
customer-to-bank implementation guidelines. The character set, lengths, parties, accounts and agents are those of
the credit transfer file of om_account_sepa. """
import re
from datetime import timedelta

from dateutil.easter import easter
from lxml import etree

from odoo.addons.om_account_sepa import sepa

PAIN_008_02 = 'pain.008.001.02'
PAIN_008_08 = 'pain.008.001.08'
NAMESPACES = {
    PAIN_008_02: 'urn:iso:std:iso:20022:tech:xsd:pain.008.001.02',
    PAIN_008_08: 'urn:iso:std:iso:20022:tech:xsd:pain.008.001.08',
}

SEQUENCE_TYPES = ('FRST', 'RCUR', 'OOFF', 'FNAL')
SCHEMES = {'core': 'CORE', 'b2b': 'B2B'}
# a mandate without a collection for 36 months is no longer valid
MANDATE_VALIDITY_MONTHS = 36

_CREDITOR_ID = re.compile(r'^([A-Z]{2})([0-9]{2})([A-Z0-9]{3})([A-Z0-9]{1,28})$')
# the length of the creditor identifier of the countries whose national part has a fixed length
CREDITOR_ID_LENGTHS = {'FR': 13, 'DE': 18}

# returns and rejects of a collection (R-transactions), ISO 20022 reason codes used by the EPC rulebooks
RETURN_REASONS = [
    ('AC01', 'AC01 - Account identifier incorrect (invalid IBAN)'),
    ('AC04', 'AC04 - Account closed'),
    ('AC06', 'AC06 - Account blocked'),
    ('AC13', 'AC13 - Debtor account is a consumer account (B2B)'),
    ('AG01', 'AG01 - Direct debit forbidden on this account'),
    ('AG02', 'AG02 - Wrong operation code or file format'),
    ('AM04', 'AM04 - Insufficient funds'),
    ('AM05', 'AM05 - Duplicate collection'),
    ('BE05', 'BE05 - Creditor identifier incorrect'),
    ('CNOR', 'CNOR - Creditor bank not reachable'),
    ('DNOR', 'DNOR - Debtor bank not reachable'),
    ('FF01', 'FF01 - Invalid file format'),
    ('MD01', 'MD01 - No mandate'),
    ('MD02', 'MD02 - Mandate data missing or incorrect'),
    ('MD06', 'MD06 - Refund requested by the debtor'),
    ('MD07', 'MD07 - Debtor deceased'),
    ('MS02', 'MS02 - Refused by the debtor, reason not given'),
    ('MS03', 'MS03 - Reason not given by the bank'),
    ('RC01', 'RC01 - BIC incorrect'),
    ('RR01', 'RR01 - Debtor account or identification missing'),
    ('RR02', 'RR02 - Debtor name or address missing'),
    ('RR03', 'RR03 - Creditor name or address missing'),
    ('RR04', 'RR04 - Regulatory reason'),
    ('SL01', 'SL01 - Specific service of the debtor bank'),
]
# reasons after which the mandate cannot be used again
REVOKING_REASONS = {'AC04', 'MD01', 'MD07'}


def normalize_creditor_identifier(value):
    return (value or '').replace(' ', '').upper()


def is_valid_creditor_identifier(value):
    """ The SEPA creditor identifier (ICS in France): country code, two check digits, a creditor business code
    of three characters left out of the check, and the national identifier, checked with ISO 7064 mod 97-10. """
    value = normalize_creditor_identifier(value)
    match = _CREDITOR_ID.match(value)
    if not match or len(value) > sepa.ID_LENGTH:
        return False
    country, check, _business_code, national = match.groups()
    if country in CREDITOR_ID_LENGTHS and len(value) != CREDITOR_ID_LENGTHS[country]:
        return False
    digits = ''.join(str(int(char, 36)) for char in national + country + '00')
    return 98 - int(digits) % 97 == int(check)


def is_target_day(day):
    """ A business day of the TARGET2 calendar, on which SEPA collections settle. """
    if day.weekday() >= 5:
        return False
    if (day.month, day.day) in ((1, 1), (5, 1), (12, 25), (12, 26)):
        return False
    easter_sunday = easter(day.year)
    return day not in (easter_sunday - timedelta(days=2), easter_sunday + timedelta(days=1))


def next_target_day(day):
    day += timedelta(days=1)
    while not is_target_day(day):
        day += timedelta(days=1)
    return day


def earliest_collection_date(today):
    """ The first collection date a file sent today can ask for: the rulebooks want the file at the bank at least
    one TARGET business day before the collection date (D-1), for the Core and the B2B schemes. """
    received = today if is_target_day(today) else next_target_day(today)
    return next_target_day(received)


def other_bank(old_iban, old_bic, new_iban, new_bic):
    """ Whether the debtor moved the account to another bank: compares the bank part of the BICs when both are
    known, otherwise the country and the start of the bank code of the IBANs. """
    if old_bic and new_bic:
        return old_bic[:6] != new_bic[:6]
    return (old_iban[:2], old_iban[4:9]) != (new_iban[:2], new_iban[4:9])


class SepaDirectDebit(sepa.SepaCreditTransfer):
    """ The pain.008 document of one collection run.

    values = {
        'version', 'msg_id', 'created' (datetime), 'initiating_name', 'initiating_id', 'initiating_issuer',
        'batch_booking',
        'creditor': {'name', 'iban', 'bic', 'address', 'identifier'},
        'groups': [{'id', 'date', 'scheme' (CORE/B2B), 'sequence' (FRST/RCUR/OOFF/FNAL), 'transactions': [
            {'end_to_end_id', 'cents', 'mandate_id', 'signature_date', 'amendment', 'bic', 'name', 'address',
             'iban', 'reference', 'structured'}]}],
    }
    amendment = None or {'mandate_id', 'creditor_id', 'iban', 'other_bank'}: the original values that changed
    """

    def __init__(self, values):
        self.values = values
        self.dd_version = values['version']
        # parties, addresses, accounts and agents of pain.008.001.02 are those of pain.001.001.03, the ones of
        # pain.008.001.08 those of pain.001.001.09
        self.version = sepa.PAIN_03 if self.dd_version == PAIN_008_02 else sepa.PAIN_09
        self.ns = NAMESPACES[self.dd_version]

    def render(self):
        root = etree.Element('{%s}Document' % self.ns, nsmap={None: self.ns})
        initiation = self._el(root, 'CstmrDrctDbtInitn')
        self._group_header(initiation)
        for group in self.values['groups']:
            self._collection_information(initiation, group)
        return etree.tostring(root, pretty_print=True, xml_declaration=True, encoding='UTF-8')

    def _collection_information(self, parent, group):
        values = self.values
        info = self._el(parent, 'PmtInf')
        self._el(info, 'PmtInfId', group['id'])
        self._el(info, 'PmtMtd', 'DD')
        self._el(info, 'BtchBookg', 'true' if values['batch_booking'] else 'false')
        count, total = self._count_and_sum(group['transactions'])
        self._el(info, 'NbOfTxs', count)
        self._el(info, 'CtrlSum', total)
        payment_type = self._el(info, 'PmtTpInf')
        self._el(self._el(payment_type, 'SvcLvl'), 'Cd', 'SEPA')
        self._el(self._el(payment_type, 'LclInstrm'), 'Cd', group['scheme'])
        self._el(payment_type, 'SeqTp', group['sequence'])
        self._el(info, 'ReqdColltnDt', group['date'].strftime('%Y-%m-%d'))
        creditor = values['creditor']
        self._party(info, 'Cdtr', creditor['name'], creditor.get('address'))
        self._account(info, 'CdtrAcct', creditor['iban'])
        self._agent(info, 'CdtrAgt', creditor.get('bic'), required=True)
        self._el(info, 'ChrgBr', 'SLEV')
        self._scheme_identification(info, 'CdtrSchmeId', creditor['identifier'])
        for transaction in group['transactions']:
            self._collection(info, transaction)

    def _scheme_identification(self, parent, tag, identifier):
        other = self._el(self._el(self._el(self._el(parent, tag), 'Id'), 'PrvtId'), 'Othr')
        self._el(other, 'Id', identifier)
        self._el(self._el(other, 'SchmeNm'), 'Prtry', 'SEPA')

    def _collection(self, parent, tx):
        node = self._el(parent, 'DrctDbtTxInf')
        self._el(self._el(node, 'PmtId'), 'EndToEndId', tx['end_to_end_id'])
        self._el(node, 'InstdAmt', sepa.amount_text(tx['cents']), Ccy='EUR')
        mandate = self._el(self._el(node, 'DrctDbtTx'), 'MndtRltdInf')
        self._el(mandate, 'MndtId', tx['mandate_id'])
        self._el(mandate, 'DtOfSgntr', tx['signature_date'].strftime('%Y-%m-%d'))
        amendment = tx.get('amendment')
        self._el(mandate, 'AmdmntInd', 'true' if amendment else 'false')
        if amendment:
            details = self._el(mandate, 'AmdmntInfDtls')
            if amendment.get('mandate_id'):
                self._el(details, 'OrgnlMndtId', amendment['mandate_id'])
            if amendment.get('creditor_id'):
                self._scheme_identification(details, 'OrgnlCdtrSchmeId', amendment['creditor_id'])
            if amendment.get('other_bank'):
                # same mandate, new debtor account at another bank
                account = self._el(self._el(details, 'OrgnlDbtrAcct'), 'Id')
                self._el(self._el(account, 'Othr'), 'Id', 'SMNDA')
            elif amendment.get('iban'):
                self._account(details, 'OrgnlDbtrAcct', amendment['iban'])
        self._agent(node, 'DbtrAgt', tx.get('bic'), required=True)
        self._party(node, 'Dbtr', tx['name'], tx.get('address'))
        self._account(node, 'DbtrAcct', tx['iban'])
        if tx.get('reference'):
            remittance = self._el(node, 'RmtInf')
            if tx.get('structured'):
                reference = self._el(self._el(remittance, 'Strd'), 'CdtrRefInf')
                kind = self._el(reference, 'Tp')
                self._el(self._el(kind, 'CdOrPrtry'), 'Cd', 'SCOR')
                self._el(kind, 'Issr', 'ISO')
                self._el(reference, 'Ref', tx['reference'])
            else:
                self._el(remittance, 'Ustrd', tx['reference'])
