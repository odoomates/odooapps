""" SEPA Credit Transfer initiation (ISO 20022 pain.001) built from the public standards: the ISO 20022 message
definitions of pain.001.001.03 and pain.001.001.09 and the rules of the EPC SEPA Credit Transfer customer-to-bank
implementation guidelines (Latin character set, field lengths). """
import re
import unicodedata

from lxml import etree

PAIN_03 = 'pain.001.001.03'
PAIN_09 = 'pain.001.001.09'
NAMESPACES = {
    PAIN_03: 'urn:iso:std:iso:20022:tech:xsd:pain.001.001.03',
    PAIN_09: 'urn:iso:std:iso:20022:tech:xsd:pain.001.001.09',
}

# EPC: amounts of 0.01 to 999 999 999.99 EUR
MAX_AMOUNT_CENTS = 99999999999
# EPC field lengths
NAME_LENGTH = 70
ADDRESS_LINE_LENGTH = 70
TOWN_LENGTH = 35
POST_CODE_LENGTH = 16
ID_LENGTH = 35
REMITTANCE_LENGTH = 140

# countries of the European Economic Area by IBAN country code: a transfer that involves a SEPA country outside
# it needs the BIC of the banks and the address of the parties
EEA_COUNTRIES = {
    'AT', 'BE', 'BG', 'CY', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'FR', 'GR', 'HR', 'HU', 'IE', 'IT', 'LT', 'LU',
    'LV', 'MT', 'NL', 'PL', 'PT', 'RO', 'SE', 'SI', 'SK', 'IS', 'LI', 'NO',
    # territories that are part of a member state and use its IBAN or their own
    'GF', 'GP', 'MQ', 'RE', 'YT', 'BL', 'MF', 'PM', 'AX',
}

# the Latin character set of the EPC guidelines
_ALLOWED = re.compile(r"[^A-Za-z0-9/\-?:().,'+ ]")
# letters NFKD does not split into a base letter and an accent
_SPECIAL = {
    'ß': 'ss', 'ẞ': 'SS', 'Æ': 'AE', 'æ': 'ae', 'Œ': 'OE', 'œ': 'oe', 'Ø': 'O', 'ø': 'o', 'Ł': 'L', 'ł': 'l',
    'Đ': 'D', 'đ': 'd', 'Ð': 'D', 'ð': 'd', 'Þ': 'TH', 'þ': 'th', 'ı': 'i', 'Ħ': 'H', 'ħ': 'h',
    '&': '+', '‘': "'", '’': "'", '´': "'", '`': "'", '«': '', '»': '', '"': '', '–': '-', '—': '-',
    '_': '-', '\n': ' ', '\r': ' ', '\t': ' ',
}
_BIC = re.compile(r'^[A-Z]{6}[A-Z2-9][A-NP-Z0-9]([A-Z0-9]{3})?$')


def transliterate(text):
    """ The text in the EPC Latin character set: accents dropped (é -> e), a few letters spelled out (ß -> ss,
    & -> +), every other character replaced by a space, spaces collapsed. """
    if not text:
        return ''
    text = ''.join(_SPECIAL.get(char, char) for char in str(text))
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(char for char in text if not unicodedata.combining(char))
    text = _ALLOWED.sub(' ', text)
    return ' '.join(text.split())


def cut(text, length):
    """ The transliterated text cut to the EPC length. """
    return transliterate(text)[:length].strip()


def identifier(text, length=ID_LENGTH):
    """ A reference of the file (MsgId, PmtInfId, EndToEndId): the Latin set without spaces, never starting or
    ending with '/' nor containing '//'. """
    text = transliterate(text).replace(' ', '')
    text = re.sub('/+', '/', text)[:length]
    return text.strip('/')


def is_valid_bic(bic):
    return bool(bic and _BIC.match(bic))


def amount_text(cents):
    return '%d.%02d' % divmod(cents, 100)


class SepaCreditTransfer:
    """ The pain.001 document of one payment run.

    values = {
        'version', 'msg_id', 'created' (datetime), 'initiating_name', 'initiating_id', 'initiating_issuer',
        'batch_booking', 'instant',
        'debtor': {'name', 'iban', 'bic', 'address'},
        'groups': [{'id', 'date', 'transactions': [
            {'end_to_end_id', 'cents', 'bic', 'name', 'address', 'iban', 'reference', 'structured'}]}],
    }
    address = {'street', 'zip', 'city', 'country'} or None
    """

    def __init__(self, values):
        self.values = values
        self.version = values['version']
        self.ns = NAMESPACES[self.version]

    def _el(self, parent, tag, text=None, **attrs):
        node = etree.SubElement(parent, '{%s}%s' % (self.ns, tag), **attrs)
        if text is not None:
            node.text = text
        return node

    def render(self):
        root = etree.Element('{%s}Document' % self.ns, nsmap={None: self.ns})
        initiation = self._el(root, 'CstmrCdtTrfInitn')
        self._group_header(initiation)
        for group in self.values['groups']:
            self._payment_information(initiation, group)
        return etree.tostring(root, pretty_print=True, xml_declaration=True, encoding='UTF-8')

    @staticmethod
    def _count_and_sum(transactions):
        return str(len(transactions)), amount_text(sum(tx['cents'] for tx in transactions))

    def _group_header(self, parent):
        values = self.values
        header = self._el(parent, 'GrpHdr')
        self._el(header, 'MsgId', values['msg_id'])
        self._el(header, 'CreDtTm', values['created'].strftime('%Y-%m-%dT%H:%M:%S'))
        count, total = self._count_and_sum([tx for group in values['groups'] for tx in group['transactions']])
        self._el(header, 'NbOfTxs', count)
        self._el(header, 'CtrlSum', total)
        party = self._el(header, 'InitgPty')
        self._el(party, 'Nm', values['initiating_name'])
        if values.get('initiating_id'):
            other = self._el(self._el(self._el(party, 'Id'), 'OrgId'), 'Othr')
            self._el(other, 'Id', values['initiating_id'])
            if values.get('initiating_issuer'):
                self._el(other, 'Issr', values['initiating_issuer'])

    def _payment_information(self, parent, group):
        values = self.values
        info = self._el(parent, 'PmtInf')
        self._el(info, 'PmtInfId', group['id'])
        self._el(info, 'PmtMtd', 'TRF')
        self._el(info, 'BtchBookg', 'true' if values['batch_booking'] else 'false')
        count, total = self._count_and_sum(group['transactions'])
        self._el(info, 'NbOfTxs', count)
        self._el(info, 'CtrlSum', total)
        payment_type = self._el(info, 'PmtTpInf')
        self._el(self._el(payment_type, 'SvcLvl'), 'Cd', 'SEPA')
        if values.get('instant'):
            self._el(self._el(payment_type, 'LclInstrm'), 'Cd', 'INST')
        date = group['date'].strftime('%Y-%m-%d')
        if self.version == PAIN_03:
            self._el(info, 'ReqdExctnDt', date)
        else:
            self._el(self._el(info, 'ReqdExctnDt'), 'Dt', date)
        debtor = values['debtor']
        self._party(info, 'Dbtr', debtor['name'], debtor.get('address'))
        self._account(info, 'DbtrAcct', debtor['iban'])
        self._agent(info, 'DbtrAgt', debtor.get('bic'), required=True)
        self._el(info, 'ChrgBr', 'SLEV')
        for transaction in group['transactions']:
            self._transaction(info, transaction)

    def _transaction(self, parent, tx):
        node = self._el(parent, 'CdtTrfTxInf')
        self._el(self._el(node, 'PmtId'), 'EndToEndId', tx['end_to_end_id'])
        self._el(self._el(node, 'Amt'), 'InstdAmt', amount_text(tx['cents']), Ccy='EUR')
        if tx.get('bic'):
            self._agent(node, 'CdtrAgt', tx['bic'])
        self._party(node, 'Cdtr', tx['name'], tx.get('address'))
        self._account(node, 'CdtrAcct', tx['iban'])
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

    def _party(self, parent, tag, name, address):
        party = self._el(parent, tag)
        self._el(party, 'Nm', name)
        if address and address.get('country'):
            self._address(party, address)

    def _address(self, parent, address):
        node = self._el(parent, 'PstlAdr')
        if self.version == PAIN_03:
            # the EPC guidelines of pain.001.001.03 allow the country and two lines of address
            self._el(node, 'Ctry', address['country'])
            lines = [address.get('street'), ' '.join(filter(None, [address.get('zip'), address.get('city')]))]
            for line in filter(None, (cut(line, ADDRESS_LINE_LENGTH) for line in lines)):
                self._el(node, 'AdrLine', line)
            return
        # pain.001.001.09: structured address
        if street := cut(address.get('street'), ADDRESS_LINE_LENGTH):
            self._el(node, 'StrtNm', street)
        if post_code := cut(address.get('zip'), POST_CODE_LENGTH):
            self._el(node, 'PstCd', post_code)
        if town := cut(address.get('city'), TOWN_LENGTH):
            self._el(node, 'TwnNm', town)
        self._el(node, 'Ctry', address['country'])

    def _account(self, parent, tag, iban):
        self._el(self._el(self._el(parent, tag), 'Id'), 'IBAN', iban)

    def _agent(self, parent, tag, bic, required=False):
        if not bic and not required:
            return
        institution = self._el(self._el(parent, tag), 'FinInstnId')
        if bic:
            self._el(institution, 'BIC' if self.version == PAIN_03 else 'BICFI', bic)
        else:
            self._el(self._el(institution, 'Othr'), 'Id', 'NOTPROVIDED')
