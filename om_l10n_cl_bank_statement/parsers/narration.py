"""The descriptions of the transfers, supplier payments, card payments and fees written by the Chilean banks.

The banks write the details of a transaction in its description, for example (Banco BICE)::

    Abono por transferencia de EMPRESA EJEMPLO UNO SPA desde Banco Ejemplo el 09/12/2026     (transfer received)
    Transferencia a terceros vía Internet a cuenta 1000000000 Banco Ejemplo, PERSONA EJEMPLO, el 08/12/2026
                                                                                             (transfer sent)
    Abono por Pago Proveedores vía CCA, originador EMPRESA EJEMPLO DOS                       (supplier payment)
    Cargo por Pago Tarjeta VISA Nro. XXXX XXXX XXXX 0001.                                     (credit card)
    Pago Previsional Nro 900000004, vía INTERNET el 05/12/2026                                (social security)
    Comisión por Transferencia vía Internet el 03/12/2026                                     (bank fee)

The other party is taken only from the words that announce it in a transfer or a supplier payment (transferencia
de, traspaso de / a, originador, beneficiario, the name after the bank of the account a transfer is sent to), and
only when it is a name of two words at least: a wrong partner is worse than none. The wordings of Banco BICE above
are checked against a statement in its layout; the other ones (traspaso, beneficiario, PAC, giro, depósito) are
those commonly seen in the statements of the Chilean banks, not confirmed (UNCONFIRMED).
"""
import re
import unicodedata

# the kind of a transaction, by the words of its description written without accents; the first one that fits
CHANNELS = (
    ('Bank fee', re.compile(r'\b(?:COMISION|COM\.|MANTENCION|CARGO POR SERVICIO)')),
    ('Social security', re.compile(r'\b(?:PAGO PREVISIONAL|PREVIRED|COTIZACIONES?)\b')),
    ('Tax', re.compile(r'\b(?:IMPUESTOS?|TESORERIA|TGR|F29|SII)\b')),
    ('Supplier payment', re.compile(r'\b(?:PAGO (?:A )?PROVEEDORES|PAGO DE PROVEEDORES|NOMINA)\b')),
    ('Salary', re.compile(r'\b(?:REMUNERACION(?:ES)?|SUELDOS?)\b')),
    ('Card', re.compile(r'\b(?:TARJETA|VISA|MASTERCARD|REDCOMPRA|COMPRA)\b')),
    ('Automatic payment', re.compile(r'\b(?:PAC|PAGO AUTOMATICO|CARGO AUTOMATICO)\b')),
    ('Cheque', re.compile(r'\b(?:CHEQUES?|CHQ|DOCUMENTO)\b')),
    ('ATM', re.compile(r'\b(?:GIRO|CAJERO|ATM)\b')),
    ('Cash deposit', re.compile(r'\bDEPOSITO\b')),
    ('Interest', re.compile(r'\bINTERES(?:ES)?\b')),
    ('Transfer', re.compile(r'\b(?:TRANSFERENCIAS?|TRASPASOS?|TEF)\b')),
)
PARTIES = ('Transfer', 'Supplier payment', 'Salary')
# the name of the other party, ending before the words that follow it ("desde Banco X", "el 09/12/2026", a RUT,
# an account...)
_END = (r'(?=\s*(?:$|[,;/|]|\.\s|\.$|\bDESDE\b|\bEL\s+\d|\bV[IÍ]A\b|\bRUT\b|\bA\s+CUENTA\b|\bCTA\b|\bCUENTA\b'
        r'|\bNRO\b|\d))')
_NAME = r"(?P<name>[A-ZÁÉÍÓÚÑÜ][A-ZÁÉÍÓÚÑÜ0-9 .&'()-]*?)"
PARTY = (
    # Abono por transferencia de NAME desde Banco X / Transferencia de NAME / Traspaso de: NAME / Traspaso a: NAME
    re.compile(r'\b(?:TRANSFERENCIA|TRASPASO|TEF)\s+(?:DE\s+FONDOS\s+|RECIBIDA\s+|INTERNET\s+)?(?:DE|DESDE|A)\s*:?\s+'
               + _NAME + _END, re.IGNORECASE),
    # Abono por Pago Proveedores vía CCA, originador NAME / beneficiario: NAME / ordenante NAME
    re.compile(r'\b(?:ORIGINADOR|BENEFICIARIO|ORDENANTE|DESTINATARIO|REMITENTE)\s*:?\s+' + _NAME + _END,
               re.IGNORECASE),
)
# Transferencia a terceros vía Internet a cuenta 1000000000 Banco Ejemplo, PERSONA EJEMPLO, el 08/12/2026
TO_ACCOUNT = re.compile(
    r'\bA\s+(?:LA\s+)?(?:CUENTA|CTA\.?)\s*(?:N[°ºRO.]*\s*)?(?P<account>\d[\d-]{4,24}\d)'
    r'(?:\s+(?P<bank>[^,]+?))?\s*,\s*(?P<name>[^,]+?)\s*(?:,|$)', re.IGNORECASE)
REF = re.compile(r'\b(?:NRO\.?|N[°º]|NUMERO|OPERACION|FOLIO)\s*:?\s*(?P<ref>\d{4,20})\b', re.IGNORECASE)
DATE = re.compile(r'\bEL\s+\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b', re.IGNORECASE)
# the words that are never the name of the other party
NOT_NAMES = {
    'CUENTA', 'CTA', 'TERCEROS', 'INTERNET', 'BANCO', 'CAJA', 'CAJERO', 'TARJETA', 'SUCURSAL', 'OFICINA', 'LINEA',
    'TRANSFERENCIA', 'TRASPASO', 'PAGO', 'PROVEEDORES', 'ABONO', 'CARGO', 'COMISION', 'CLIENTE',
    'VIA', 'APP', 'WEB', 'MOVIL', 'CCA', 'TEF', 'OTRO', 'OTROS', 'BANCOS', 'MISMO', 'PROPIA', 'PROPIO',
}


def parse(text):
    """ :return: ``{'channel', 'partner_name', 'ref', 'iban'}`` read from a description (``iban``: the account a
    transfer is sent to, Chile has no IBAN), the values not found being None, or an empty dict when no channel is
    recognised """
    original = ' '.join((text or '').split())
    upper = _plain(original).upper()
    channel = next((name for name, pattern in CHANNELS if pattern.search(upper)), None)
    if not channel:
        return {}
    ref = REF.search(original)
    values = {'channel': channel, 'partner_name': None, 'ref': ref['ref'] if ref else None, 'iban': None}
    if channel not in PARTIES:
        return values
    names = set()
    without_dates = DATE.sub(' ', original)
    to_account = TO_ACCOUNT.search(without_dates)
    if to_account:
        values['iban'] = to_account['account']
        names.add(_clean_name(to_account['name']))
    else:
        for pattern in PARTY:
            names |= {_clean_name(match['name']) for match in pattern.finditer(without_dates)}
    names = {name for name in names if _is_name(name)}
    if len(names) == 1:
        values['partner_name'] = names.pop()
    return values


def _plain(text):
    """the text without accents: Comisión -> Comision"""
    return ''.join(char for char in unicodedata.normalize('NFKD', text) if not unicodedata.combining(char))


def _clean_name(name):
    return ' '.join((name or '').strip(' .-&:').split())


def _is_name(name):
    words = _plain(name).upper().split()
    if len(words) < 2 or sum(char.isalpha() for char in name) < 4:
        return False
    return words[0] not in NOT_NAMES and not all(word in NOT_NAMES for word in words)
