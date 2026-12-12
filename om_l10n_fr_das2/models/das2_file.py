"""The DAS2 file of the DGFiP: fees, commissions and royalties paid to third parties.

Fixed-width text file of the TD/bilateral procedure "salaires et honoraires" of the DGFiP, fees part only
(cahier des charges "Procédure bilatérale de transfert des déclarations de salaires et/ou honoraires sous
procédé informatique", records 010, 020, 210, 300 and 310). Every record is 672 characters long and ends with a
line feed; only the characters 0x20 to 0x7E are allowed; numeric zones are right-aligned with zeros, the other
zones left-aligned with spaces; amounts are in whole euros, rounded to the nearest euro.

Pure Python, no ORM: the declaration model gives plain values and gets the text back.
"""
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal

RECORD_LENGTH = 672

# zones 038 to 045 of the record 210, in the order of the file
CATEGORY_KEYS = ('fees', 'commissions', 'brokerage', 'rebates', 'attendance', 'copyright', 'inventor', 'other')
# zones 038 to 048 of the record 210 (and the eleven fee totals of the records 300 and 310)
AMOUNT_KEYS = CATEGORY_KEYS + ('allowances', 'benefits', 'withholding')

# street types of the FANTOIR directory (annex 5 of the specification): label -> code of four characters at most
STREET_TYPES = {
    'AERODROME': 'AER', 'AGGLOMERATION': 'AGL', 'AIRE': 'AIRE', 'ALLEE': 'ALL', 'ANCIEN CHEMIN': 'ACH',
    'ANCIENNE ROUTE': 'ART', 'ANGLE': 'ANGL', 'ARCADE': 'ARC', 'AUTOROUTE': 'AUT', 'AVENUE': 'AV', 'BARRIERE': 'BRE',
    'BASE': 'BASE', 'BASSIN': 'BSN', 'BERGE': 'BER', 'BORD': 'BORD', 'BOULEVARD': 'BD', 'BOURG': 'BRG',
    'BRETELLE D AUTOROUTE': 'BRTL', 'CALLE': 'CALL', 'CAMIN': 'CAMI', 'CAMP': 'CAMP', 'CAMPING': 'CPG',
    'CANAL': 'CAN', 'CARREFOUR': 'CAR', 'CARRIERA': 'CAE', 'CARRIERE': 'CARE', 'CASERNE': 'CASR', 'CENTRE': 'CTRE',
    'CHALET': 'CHL', 'CHAMP': 'CHP', 'CHASSE': 'CHA', 'CHATEAU': 'CHT', 'CHAUSSEE': 'CHS', 'CHEMIN': 'CHE',
    'CHEMIN COMMUNAL': 'CC', 'CHEMIN DEPARTEMENTAL': 'CD', 'CHEMIN FORESTIER': 'CF', 'CHEMIN RURAL': 'CR',
    'CHEMIN VICINAL': 'CHV', 'CHEMINEMENT': 'CHEM', 'CITE': 'CITE', 'CLOS': 'CLOS', 'COIN': 'COIN', 'COL': 'COL',
    'CONTOUR': 'CTR', 'CORNICHE': 'COR', 'CORON': 'CORO', 'COTE': 'COTE', 'COULOIR': 'CLR', 'COUR': 'COUR',
    'COURS': 'CRS', 'COURSIVE': 'CIVE', 'CROIX': 'CRX', 'DARSE': 'DARS', 'DESCENTE': 'DSC', 'DEVIATION': 'DEVI',
    'DIGUE': 'DIG', 'DOMAINE': 'DOM', 'DRAILLE': 'DRA', 'ECART': 'ECA', 'ECLUSE': 'ECL', 'EMBRANCHEMENT': 'EMBR',
    'ENCLAVE': 'ENV', 'ENCLOS': 'ENC', 'ESCALIER': 'ESC', 'ESPACE': 'ESPA', 'ESPLANADE': 'ESP', 'ETANG': 'ETNG',
    'FAUBOURG': 'FG', 'FERME': 'FRM', 'FONTAINE': 'FON', 'FORT': 'FORT', 'FOSSE': 'FOS', 'GALERIE': 'GAL',
    'GARE': 'GARE', 'GRAND BOULEVARD': 'GBD', 'GRAND PLACE': 'GPL', 'GRANDE PLACE': 'GPL', 'GRANDE RUE': 'GR',
    'GREVE': 'GREV', 'HABITATION': 'HAB', 'HALAGE': 'HLG', 'HALLE': 'HLE', 'HAMEAU': 'HAM', 'HLM': 'HLM',
    'ILE': 'ILE', 'ILOT': 'ILOT', 'IMPASSE': 'IMP', 'JARDIN': 'JARD', 'JETEE': 'JTE', 'LAC': 'LAC', 'LEVEE': 'LEVE',
    'LICES': 'LICE', 'LIGNE': 'LIGN', 'LOTISSEMENT': 'LOT', 'MAIL': 'MAIL', 'MAISON': 'MAIS', 'MARCHE': 'MAR',
    'MARINA': 'MRN', 'MAS': 'MAS', 'MONTEE': 'MTE', 'NOUVELLE ROUTE': 'NTE', 'PARC': 'PARC', 'PARKING': 'PKG',
    'PARVIS': 'PRV', 'PASSAGE': 'PAS', 'PASSE': 'PASS', 'PASSERELLE': 'PLE', 'PETIT CHEMIN': 'PCH',
    'PETITE ALLEE': 'PTA', 'PETITE AVENUE': 'PAE', 'PETITE ROUTE': 'PRT', 'PETITE RUE': 'PTR', 'PHARE': 'PHAR',
    'PISTE': 'PIST', 'PLACA': 'PLA', 'PLACE': 'PL', 'PLACETTE': 'PTTE', 'PLACIS': 'PLCI', 'PLAGE': 'PLAG',
    'PLAINE': 'PLN', 'PLAN': 'PLAN', 'PLATEAU': 'PLT', 'POINTE': 'PNT', 'PONT': 'PONT', 'PORT': 'PORT',
    'PORTE': 'PTE', 'PORTIQUE': 'PORQ', 'POSTE': 'POST', 'POTERNE': 'POT', 'PROMENADE': 'PROM', 'QUAI': 'QUAI',
    'QUARTIER': 'QUA', 'RACCOURCI': 'RAC', 'RAMPE': 'RPE', 'RAVINE': 'RVE', 'REMPART': 'REM', 'RESIDENCE': 'RES',
    'RIVE': 'RIVE', 'ROCADE': 'ROC', 'ROND POINT': 'RPT', 'ROTONDE': 'RTD', 'ROUTE': 'RTE',
    'ROUTE DEPARTEMENTALE': 'D', 'ROUTE NATIONALE': 'N', 'RUE': 'RUE', 'RUELLE': 'RLE', 'RUELLETTE': 'RULT',
    'RUETTE': 'RUET', 'RUISSEAU': 'RUIS', 'SAS': 'SAS', 'SENTIER': 'SEN', 'SQUARE': 'SQ', 'STADE': 'STDE',
    'TERRASSE': 'TSSE', 'TERRE PLEIN': 'TPL', 'TERREPLEIN': 'TPL', 'TERTRE': 'TRT', 'TOUR': 'TOUR',
    'TRAVERSE': 'TRA', 'TUNNEL': 'TUN', 'VAL': 'VAL', 'VALLON': 'VALL', 'VENELLE': 'VEN', 'VIA': 'VIA',
    'VIADUC': 'VIAD', 'VIEILLE ROUTE': 'VTE', 'VIEUX CHEMIN': 'VCHE', 'VILLA': 'VLA', 'VILLAGE': 'VGE',
    'VILLE': 'VIL', 'VOIE': 'VOIE', 'VOIE COMMUNALE': 'VC', 'VOIRIE': 'VOIR', 'VOUTE': 'VOUT', 'VOYEUL': 'VOY',
    'ZONE': 'ZONE', 'ZONE A URBANISER EN PRIORITE': 'ZUP', 'ZONE ARTISANALE': 'ZA', 'ZONE D ACTIVITES': 'ZONE',
    'ZONE D AMENAGEMENT CONCERTE': 'ZAC', 'ZONE D AMENAGEMENT DIFFERE': 'ZAD', 'ZONE INDUSTRIELLE': 'ZI',
}
STREET_CODES = frozenset(STREET_TYPES.values())
REPETITION = {'BIS': 'B', 'TER': 'T', 'QUATER': 'Q', 'QUINQUIES': 'C'}

# France and its overseas departments: French address format
FRANCE = frozenset({'FR', 'GP', 'MQ', 'GF', 'RE', 'YT'})
# overseas collectivities (COM): postal code 98999 by default
COM = frozenset({'NC', 'PF', 'WF', 'PM', 'BL', 'MF', 'TF'})
# INSEE codes given by the specification itself; any other foreign country gets the default code 99999
COUNTRY_CODES = {'MC': '99138', 'AD': '99130'}

SPECIAL = {'Œ': 'OE', 'œ': 'oe', 'Æ': 'AE', 'æ': 'ae', 'ß': 'ss', '’': "'", '‘': "'", '–': '-', '—': '-', '€': 'EUR'}


class FileError(ValueError):
    """A value that cannot be written in its zone."""


def ascii_text(value):
    """The text with accents removed and every character out of 0x20-0x7E replaced by a space."""
    text = ''.join(SPECIAL.get(char, char) for char in str(value or ''))
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(char for char in text if not unicodedata.combining(char))
    text = ''.join(char if 0x20 <= ord(char) <= 0x7E else ' ' for char in text)
    return ' '.join(text.split())


def euros(amount):
    """Amount rounded to the nearest euro: below 0.50 down, from 0.50 up."""
    return int(Decimal(str(amount or 0)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def digits(value):
    return re.sub(r'\D', '', str(value or ''))


def siret_valid(value):
    """True for 14 digits with a valid Luhn key (La Poste: the sum of the digits is a multiple of 5)."""
    value = str(value or '')
    if not re.fullmatch(r'\d{14}', value):
        return False
    if value.startswith('356000000'):
        return sum(int(char) for char in value) % 5 == 0
    total = 0
    for index, char in enumerate(reversed(value)):
        number = int(char) * (2 if index % 2 else 1)
        total += number - 9 if number > 9 else number
    return total % 10 == 0


def phone_digits(value):
    """A phone number as ten digits at most, +33 written as 0."""
    text = str(value or '').strip()
    if text.startswith('+33') or text.startswith('0033'):
        text = '0' + text.split('33', 1)[1]
    return digits(text)[:10]


def tail(text, length):
    """Left truncation: drop the first words, never the last one (address rules of the specification)."""
    words = text.split()
    while len(' '.join(words)) > length and len(words) > 1:
        words.pop(0)
    return ' '.join(words)[-length:]


def _x(value, length, upper=True):
    text = ascii_text(value)
    if upper:
        text = text.upper()
    return text[:length].ljust(length)


def _n(value, length):
    value = int(value or 0)
    text = str(value)
    if value < 0 or len(text) > length:
        raise FileError('%s does not fit in a numeric zone of %s digits' % (value, length))
    return text.zfill(length)


def record(zones):
    """One record of 672 characters from (start, length, kind, value) zones.

    kind: 'N' numeric, 'X' text in capitals, 'x' text as given (e-mail), 'R' text already formatted.
    Positions not given are spaces; zones may not overlap.
    """
    chars = [' '] * RECORD_LENGTH
    used = [False] * RECORD_LENGTH
    for start, length, kind, value in zones:
        if kind == 'N':
            text = _n(value, length)
        elif kind == 'R':
            text = value
        else:
            text = _x(value, length, upper=(kind == 'X'))
        if len(text) != length or start < 1 or start + length - 1 > RECORD_LENGTH:
            raise FileError('zone at %s: %r is not %s characters long' % (start, text, length))
        for position in range(start - 1, start - 1 + length):
            if used[position]:
                raise FileError('zones overlap at position %s' % (position + 1))
            used[position] = True
        chars[start - 1:start - 1 + length] = text
    line = ''.join(chars)
    if any(not 0x20 <= ord(char) <= 0x7E for char in line):
        raise FileError('character out of 0x20-0x7E in a record')
    return line


def split_street(street):
    """French street line -> (number, repetition index, street type code, street name)."""
    text = ascii_text(street).upper().replace(',', ' ')
    number, index, rest = 0, ' ', text
    match = re.match(r'^(\d+)\s*(?:-(\d)\b|(BIS|TER|QUATER|QUINQUIES|[A-Z](?=\s+[A-Z]))\b)?\s*(.*)$', text)
    if match and len(match.group(1)) <= 4:
        number = int(match.group(1))
        index = match.group(2) or REPETITION.get(match.group(3), match.group(3) or ' ')
        rest = match.group(4)
    words = rest.replace('-', ' ').replace("'", ' ').split()
    code = ''
    for size in range(min(5, len(words)), 0, -1):
        phrase = ' '.join(words[:size])
        if phrase in STREET_TYPES:
            code, words = STREET_TYPES[phrase], words[size:]
            break
    else:
        if len(words) > 1 and words[0] in STREET_CODES:
            code, words = words[0], words[1:]
    return number, index, code, ' '.join(words)


def address_block(address):
    """The 129 characters of an address: complement, street, commune, post office.

    address: dict with street, street2, zip, city, country_code, country_name.
    """
    country = (address.get('country_code') or 'FR').upper()
    complement = _x(address.get('street2'), 32)
    if country in FRANCE:
        number, index, code, name = split_street(address.get('street'))
        street = (code.ljust(4) + ' ' + tail(name, 21)).ljust(26) if (code or name) else ' ' * 26
        insee, commune = '00000', ''
        postal = digits(address.get('zip'))[:5].rjust(5, '0')
        office = re.sub(r'[^A-Z]+', ' ', ascii_text(address.get('city')).upper()).strip()
    else:
        number, index = 0, ' '
        street = tail(ascii_text(address.get('street')).upper(), 26).ljust(26)
        code = COUNTRY_CODES.get(country)
        insee = code or '00000'
        commune = ' '.join(filter(None, (ascii_text(address.get('zip')), ascii_text(address.get('city')))))
        postal = code or ('98999' if country in COM else '99999')
        office = address.get('city') if country in COM else address.get('country_name')
    return ''.join((
        complement, ' ', _n(number, 4), _x(index, 1), ' ', street,
        _n(insee, 5), ' ', _x(commune, 26), _n(postal, 5), ' ', _x(office, 26),
    ))


def build_file(declarer, beneficiaries):
    """The text of the file: 010, 020, 210 per beneficiary, 300, 310.

    declarer: dict with siret, name, ape, activity, year, type, address (see address_block), contact_name,
    contact_phone, contact_email. beneficiaries: list of dicts with siret, last_name, first_name, company_name,
    profession, address, amounts (dict of AMOUNT_KEYS), vat_copyright, benefits_nature (letters among NLVAT),
    allowances_method (letters among FRP), withholding_rate (letters among RD).
    """
    siret = digits(declarer['siret'])
    if len(siret) != 14:
        raise FileError('the SIRET of the declarer must have 14 digits')
    siren, nic = siret[:9], siret[9:]
    address = address_block(declarer['address'])
    indicative = siren + nic + '01' + _n(declarer['year'], 4) + _n(declarer['type'], 1)
    records = [record([
        (1, 9, 'X', siren), (10, 12, 'N', 0), (22, 3, 'N', 10), (39, 5, 'X', declarer.get('ape')),
        (48, 50, 'X', declarer['name']), (98, 129, 'R', address), (235, 1, 'X', 'X'), (236, 14, 'X', siret),
        (255, 129, 'R', address),
    ]), record([
        (1, 21, 'R', indicative), (22, 3, 'N', 20), (39, 5, 'X', declarer.get('ape')), (44, 9, 'X', '000000000'),
        (53, 5, 'N', 0), (99, 50, 'X', declarer['name']), (149, 129, 'R', address),
        (278, 40, 'X', declarer.get('activity')), (371, 1, 'X', 'N'), (375, 1, 'X', 'N'),
    ])]
    totals = dict.fromkeys(AMOUNT_KEYS, 0)
    for beneficiary in beneficiaries:
        amounts = {key: euros(beneficiary['amounts'].get(key)) for key in AMOUNT_KEYS}
        for key in AMOUNT_KEYS:
            totals[key] += amounts[key]
        zones = [
            (1, 21, 'R', indicative), (22, 3, 'N', 210), (25, 14, 'X', digits(beneficiary.get('siret'))),
            (39, 30, 'X', beneficiary.get('last_name')), (69, 20, 'X', beneficiary.get('first_name')),
            (89, 50, 'X', beneficiary.get('company_name')), (139, 30, 'X', beneficiary.get('profession')),
            (169, 129, 'R', address_block(beneficiary['address'])),
        ]
        zones += [(298 + 10 * position, 10, 'N', amounts[key]) for position, key in enumerate(AMOUNT_KEYS)]
        for start, letters in ((408, 'NLVAT'), (413, 'FRP'), (416, 'RD')):
            given = {'NLVAT': beneficiary.get('benefits_nature'), 'FRP': beneficiary.get('allowances_method'),
                     'RD': beneficiary.get('withholding_rate')}[letters] or ''
            zones += [(start + position, 1, 'X', letter if letter in given else ' ')
                      for position, letter in enumerate(letters)]
        zones.append((418, 10, 'N', euros(beneficiary.get('vat_copyright'))))
        records.append(record(zones))
    fee_totals = [(169 + 12 * position, 12, 'N', totals[key]) for position, key in enumerate(AMOUNT_KEYS)]
    records.append(record([
        (1, 21, 'R', indicative), (22, 3, 'N', 300),
        *[(61 + 12 * position, 12, 'N', 0) for position in range(9)],
        *fee_totals,
        (313, 12, 'N', 0), (325, 12, 'N', 0), (337, 6, 'N', 0), (391, 12, 'N', 0),
        (477, 50, 'X', declarer.get('contact_name')), (527, 10, 'X', phone_digits(declarer.get('contact_phone'))),
        (537, 60, 'x', declarer.get('contact_email')), (597, 9, 'X', siren),
    ]))
    records.append(record([
        (1, 9, 'X', siren), (10, 12, 'R', '9' * 12), (22, 3, 'N', 310), (25, 5, 'N', 1), (30, 6, 'N', 0),
        (36, 6, 'N', len(beneficiaries)),
        *[(78 + 12 * position, 12, 'N', 0) for position in range(9)],
        *[(186 + 12 * position, 12, 'N', totals[key]) for position, key in enumerate(AMOUNT_KEYS)],
        (330, 12, 'N', 0), (342, 12, 'N', 0), (354, 6, 'N', 0), (408, 12, 'N', 0),
    ]))
    return ''.join(line + '\n' for line in records)


def file_name(year, siren, order, timestamp):
    """DSAL_<year>_<SIREN>_<order on 3 digits>_<YYYYMMDDHHMMSS>.txt (naming rule of the DGFiP)."""
    return 'DSAL_%04d_%s_%03d_%s.txt' % (year, siren, order, timestamp.strftime('%Y%m%d%H%M%S'))
