"""The lines of the Hungarian VAT return (form 2665A, pages 01-01 to 01-05) and the lines a tax feeds.

Line numbers, columns and totals follow the form and the filling guide published by NAV for 2026 (2665). Column b is the
tax base, column c the tax, column a an "of which" figure of column c."""
from odoo.tools import LazyTranslate

_lt = LazyTranslate(__name__)

PAYABLE, DETAIL, DEDUCTIBLE, SETTLEMENT, INFORMATION, SUMMARY = (
    'payable', 'detail', 'deductible', 'settlement', 'information', 'summary')

# (line, section, columns), in the order of the form
LINES = [
    ('01', PAYABLE, 'b'), ('02', PAYABLE, 'b'), ('03', PAYABLE, 'b'), ('04', PAYABLE, 'b'), ('110', PAYABLE, 'b'),
    ('05', PAYABLE, 'bc'), ('06', PAYABLE, 'bc'), ('07', PAYABLE, 'bc'), ('08', PAYABLE, 'b'), ('09', PAYABLE, 'bc'),
    ('10', PAYABLE, 'bc'), ('11', PAYABLE, 'b'), ('112', PAYABLE, 'b'), ('12', PAYABLE, 'bc'),
    ('13', PAYABLE, 'bc'), ('14', PAYABLE, 'bc'), ('15', PAYABLE, 'bc'), ('16', PAYABLE, 'bc'), ('17', PAYABLE, 'b'),
    ('18', PAYABLE, 'bc'), ('19', PAYABLE, 'bc'), ('113', PAYABLE, 'b'), ('20', PAYABLE, 'bc'),
    ('21', PAYABLE, 'bc'), ('22', PAYABLE, 'bc'), ('23', PAYABLE, 'b'), ('114', PAYABLE, 'b'),
    ('24', PAYABLE, 'bc'), ('25', PAYABLE, 'bc'), ('26', PAYABLE, 'bc'), ('27', PAYABLE, 'bc'),
    ('28', PAYABLE, 'bc'), ('29', PAYABLE, 'bc'), ('30', PAYABLE, 'bc'), ('31', PAYABLE, 'abc'),
    ('35', PAYABLE, 'bc'), ('36', PAYABLE, 'bc'),
    ('37', DETAIL, 'b'), ('38', DETAIL, 'bc'), ('39', DETAIL, 'b'), ('40', DETAIL, 'bc'), ('41', DETAIL, 'bc'),
    ('42', DETAIL, 'bc'), ('43', DETAIL, 'bc'), ('44', DETAIL, 'bc'), ('45', DETAIL, 'bc'), ('46', DETAIL, 'b'),
    ('47', DETAIL, 'b'), ('48', DETAIL, 'b'), ('49', DETAIL, 'bc'), ('50', DETAIL, 'bc'), ('51', DETAIL, 'bc'),
    ('52', DETAIL, 'bc'), ('53', DETAIL, 'bc'), ('54', DETAIL, 'bc'), ('55', DETAIL, 'bc'), ('56', DETAIL, 'b'),
    ('57', DETAIL, 'b'), ('58', DETAIL, 'b'), ('59', DETAIL, 'b'), ('60', DETAIL, 'bc'), ('61', DETAIL, 'bc'),
    ('62', DETAIL, 'bc'),
    ('63', DEDUCTIBLE, 'b'), ('111', DEDUCTIBLE, 'b'), ('64', DEDUCTIBLE, 'abc'), ('65', DEDUCTIBLE, 'abc'),
    ('66', DEDUCTIBLE, 'abc'), ('67', DEDUCTIBLE, 'bc'), ('68', DEDUCTIBLE, 'abc'), ('69', DEDUCTIBLE, 'bc'),
    ('70', DEDUCTIBLE, 'abc'), ('71', DEDUCTIBLE, 'abc'), ('72', DEDUCTIBLE, 'bc'), ('73', DEDUCTIBLE, 'bc'),
    ('74', DEDUCTIBLE, 'bc'), ('75', DEDUCTIBLE, 'bc'), ('76', DEDUCTIBLE, 'bc'), ('77', DEDUCTIBLE, 'bc'),
    ('78', DEDUCTIBLE, 'bc'), ('79', DEDUCTIBLE, 'bc'),
    ('82', SETTLEMENT, 'c'), ('83', SETTLEMENT, 'c'), ('84', SETTLEMENT, 'c'), ('85', SETTLEMENT, 'c'),
    ('86', SETTLEMENT, 'c'),
    ('88', INFORMATION, 'b'), ('89', INFORMATION, 'b'), ('90', INFORMATION, 'b'), ('91', INFORMATION, 'b'),
    ('92', INFORMATION, 'b'), ('93', INFORMATION, 'b'), ('94', INFORMATION, 'b'), ('95', INFORMATION, 'b'),
    ('102', INFORMATION, 'b'), ('103', INFORMATION, 'bc'),
    ('105', SUMMARY, 'bc'), ('106', SUMMARY, 'bc'), ('108', SUMMARY, 'bc'), ('109', SUMMARY, 'ac'),
]

# the totals of the form, worked out from the other lines
TOTALS = ('36', '76', '83', '84', '85', '86', '105', '106', '108', '109')
TOTAL_PAYABLE = [line for line, section, _columns in LINES if section == PAYABLE and line != '36']
TOTAL_DEDUCTIBLE = [line for line, section, _columns in LINES
                    if section == DEDUCTIBLE and line not in ('76', '77', '78', '79')]
# the turnover of the 50 million HUF limit of the yearly returns, less lines 57 and 58
TURNOVER = ('01', '02', '03', '04', '05', '06', '07', '08', '09', '110', '89', '90', '91')
TURNOVER_LESS = ('57', '58')

LABELS = {
    '01': _lt("Exports of goods, services treated the same way, and supplies linked to international transport"),
    '02': _lt("Exempt intra-Community supplies of goods with the right to deduct (without new means of transport)"),
    '03': _lt("Intra-Community supplies of new means of transport"),
    '04': _lt("Supplies under section 142 (domestic reverse charge) and exempt domestic supplies with the right to "
              "deduct"),
    '110': _lt("Supplies at 0%"),
    '05': _lt("Supplies at 5%"),
    '06': _lt("Supplies at 18%"),
    '07': _lt("Supplies at 27%"),
    '08': _lt("Supplies exempt for their public interest or other special nature"),
    '09': _lt("Tax assessed under a special scheme"),
    '10': _lt("Tax payable on own capital investment"),
    '11': _lt("Exempt intra-Community acquisitions of goods"),
    '112': _lt("Intra-Community acquisitions of goods at 0%"),
    '12': _lt("Intra-Community acquisitions of goods at 5%"),
    '13': _lt("Intra-Community acquisitions of goods at 18%"),
    '14': _lt("Intra-Community acquisitions of goods at 27%"),
    '15': _lt("Intra-Community acquisitions of new means of transport (27%)"),
    '16': _lt("Intra-Community acquisitions of excise goods (27%)"),
    '17': _lt("Exempt services received from EU and third-country taxable persons"),
    '18': _lt("Services received from EU taxable persons under section 37 (1) (27%)"),
    '19': _lt("Other services received from EU taxable persons"),
    '113': _lt("Triangular transactions, section 91 (2): base at 0% owed by the final customer"),
    '20': _lt("Triangular transactions, section 91 (2): tax at 5% owed by the final customer"),
    '21': _lt("Triangular transactions, section 91 (2): tax at 18% owed by the final customer"),
    '22': _lt("Triangular transactions, section 91 (2): tax at 27% owed by the final customer"),
    '23': _lt("Exempt imports of goods"),
    '114': _lt("Imports of goods at 0%"),
    '24': _lt("Tax payable on imports of goods at 5%"),
    '25': _lt("Tax payable on imports of goods at 18%"),
    '26': _lt("Tax payable on imports of goods at 27%"),
    '27': _lt("Tax payable on services received from third-country taxable persons"),
    '28': _lt("Acquisitions of goods under sections 32 and 34 (27%)"),
    '29': _lt("Tax payable under the domestic reverse charge, section 142"),
    '30': _lt("Reduction of the tax payable under section 99 (9)"),
    '31': _lt("Increase of the tax payable under section 153/C, of which: tax of corrected invoices"),
    '35': _lt("Other"),
    '36': _lt("Total tax payable (lines 01 to 35, 110 and 112 to 114)"),
    '37': _lt("Exports of goods under section 98, included in line 01"),
    '38': _lt("Goods put in, resold in or taken out of a tax warehouse"),
    '39': _lt("Goods from intra-Community acquisitions put in a tax warehouse exempt from tax, included in line 11"),
    '40': _lt("Goods assembled or installed in Hungary for an EU customer, included in lines 05 to 07"),
    '41': _lt("Distance sales, included in lines 05 to 07 and 110"),
    '42': _lt("Acquisitions of goods assembled or installed in Hungary for an EU customer, included in line 28"),
    '43': _lt("Sales of fixed assets, included in line 36 (without contributions in kind)"),
    '44': _lt("Supplies as contributions in kind, included in line 36"),
    '45': _lt("Advances received, included in lines 05 to 07 and 110"),
    '46': _lt("Advances received, included in lines 01 and 04"),
    '47': _lt("New means of transport supplied to persons who are not taxable in the EU, included in line 03"),
    '48': _lt("Excise duty included in the base of lines 11 and 16"),
    '49': _lt("Tax payable on travel services, included in line 09"),
    '50': _lt("Tax on supplies under chapter XVI, included in line 09"),
    '51': _lt("Reverse charge on real estate, included in line 29"),
    '52': _lt("Reverse charge on waste, included in line 29"),
    '53': _lt("Reverse charge on greenhouse gas emission rights, included in line 29"),
    '54': _lt("Reverse charge on services under section 142, included in line 29"),
    '55': _lt("Supplies covered by a tax guarantee of the tax warehousing procedure, included in line 36"),
    '56': _lt("Supplies by the importer covered by a tax guarantee of an exempt import, included in line 02"),
    '57': _lt("Exempt intra-Community supplies declared by the indirect customs representative or the tax warehouse "
              "keeper, included in line 02"),
    '58': _lt("Exempt supplies of new means of transport declared by the persons of line 57, included in line 03"),
    '59': _lt("Exempt imports declared by the indirect customs representative, included in line 23"),
    '60': _lt("Imports at 5% declared by the indirect customs representative, included in line 24"),
    '61': _lt("Imports at 18% declared by the indirect customs representative, included in line 25"),
    '62': _lt("Imports at 27% declared by the indirect customs representative, included in line 26"),
    '63': _lt("Base of exempt domestic purchases of goods"),
    '111': _lt("Domestic purchases at 0%"),
    '64': _lt("Domestic purchases at 5%, of which: deducted under the reverse charge"),
    '65': _lt("Domestic purchases at 18%, of which: deducted under the reverse charge"),
    '66': _lt("Domestic purchases at 27%, of which: deducted under the reverse charge"),
    '67': _lt("Deductible tax on services received from EU and third-country taxable persons and on goods for which "
              "the customer owes the tax"),
    '68': _lt("Deductible part of the apportioned tax (full base, apportioned tax), of which: under the reverse "
              "charge"),
    '69': _lt("Deductible tax on intra-Community acquisitions of goods"),
    '70': _lt("Deductible part of the tax paid on imports by assessment, of which: deduction assigned to the indirect "
              "customs representative"),
    '71': _lt("Deductible part of the self-assessed tax on imports, of which: deduction assigned to the indirect "
              "customs representative"),
    '72': _lt("Agricultural compensation surcharge of 7%"),
    '73': _lt("Agricultural compensation surcharge of 12%"),
    '74': _lt("Deductible tax on own capital investment"),
    '75': _lt("Other deductible tax"),
    '76': _lt("Total deductible tax (lines 63 to 75 and 111)"),
    '77': _lt("Deductible tax on purchases of fixed assets, included in line 76 (without contributions in kind)"),
    '78': _lt("Deductible tax on contributions in kind received, included in line 76"),
    '79': _lt("Own investment not yet put into use, included in line 76"),
    '82': _lt("Reduction brought forward from the previous period"),
    '83': _lt("Difference between the tax payable and the deductible tax (line 36 - line 76 - line 82)"),
    '84': _lt("Tax to pay"),
    '85': _lt("Tax to reclaim"),
    '86': _lt("Claim carried forward to the next period"),
    '88': _lt("Goods acquired for resale as the intermediary of a triangular transaction"),
    '89': _lt("Goods resold as the intermediary of a triangular transaction"),
    '90': _lt("Supplies of goods outside the territorial scope of the VAT Act"),
    '91': _lt("Supplies of services outside the territorial scope of the VAT Act"),
    '92': _lt("Services to EU taxable persons under section 37 (1), included in line 91"),
    '93': _lt("Other services to EU taxable persons, included in line 91"),
    '94': _lt("Goods assembled or installed in another Member State, included in line 90"),
    '95': _lt("Distance sales taxed in another Member State, included in line 90"),
    '102': _lt("Gas supplied under the reverse charge, section 142 (1) k), included in line 04"),
    '103': _lt("Gas acquired under the reverse charge, section 142 (1) k), included in line 29"),
    '105': _lt("Purchase invoices of the summary reports (2665M, line 04)"),
    '106': _lt("Corrections of purchase invoices of the summary reports (2665M, line 05)"),
    '108': _lt("Total of the summary reports (lines 105 and 106)"),
    '109': _lt("Deducted tax charged by Hungarian suppliers, of which: above the tax of the summary reports"),
}

# what a tax is on the form: the selection of the tax form
KINDS = {
    'domestic': _lt("Domestic, by rate"),
    'reverse': _lt("Domestic reverse charge (section 142)"),
    'exempt': _lt("Exempt for its public interest or special nature (line 08)"),
    'special': _lt("Special scheme: margin, travel agency (line 09)"),
    'export': _lt("Export of goods (lines 01 and 37)"),
    'export_other': _lt("Treated as an export (line 01)"),
    'eu_goods': _lt("Intra-Community goods"),
    'eu_goods_represented': _lt("Intra-Community goods, as customs representative or tax warehouse keeper"),
    'eu_vehicle': _lt("Intra-Community new means of transport"),
    'eu_service': _lt("Service with another EU Member State, section 37 (1)"),
    'eu_service_other': _lt("Other service with another EU Member State"),
    'eu_intermediary': _lt("Triangular transaction, as the intermediary"),
    'eu_final': _lt("Triangular transaction, as the final customer"),
    'outside_goods': _lt("Goods outside the territorial scope (line 90)"),
    'outside_service': _lt("Service outside the territorial scope (line 91)"),
    'asset': _lt("Domestic fixed asset, by rate"),
    'compensation': _lt("Agricultural compensation surcharge"),
    'domestic_exempt': _lt("Exempt domestic goods, sections 111 to 118 (line 63)"),
    'eu_asset': _lt("Intra-Community fixed asset"),
    'eu_excise': _lt("Intra-Community excise goods"),
    'eu_exempt': _lt("Exempt intra-Community acquisition (line 11)"),
    'third_service': _lt("Service received from a third country"),
    'installation': _lt("Goods of sections 32 and 34 (line 28)"),
    'foreign_exempt_service': _lt("Exempt service received from abroad (line 17)"),
    'import_self': _lt("Import, self-assessed tax"),
    'import_assessed': _lt("Import, tax assessed by the customs authority (line 70)"),
    'import_exempt': _lt("Exempt import, self-assessed (line 23)"),
    'none': _lt("Not in the return"),
}

RATES = (0, 5, 18, 27)
_DOMESTIC_SALE = {0: '110', 5: '05', 18: '06', 27: '07'}
_DOMESTIC_PURCHASE = {0: '111', 5: '64', 18: '65', 27: '66'}
_EU_GOODS = {0: '112', 5: '12', 18: '13', 27: '14'}
_EU_FINAL = {0: '113', 5: '20', 18: '21', 27: '22'}
_IMPORT = {0: '114', 5: '24', 18: '25', 27: '26'}
_COMPENSATION = {7: '72', 12: '73'}

_SALES = {
    'reverse': ('04',), 'exempt': ('08',), 'special': ('09',), 'export': ('01', '37'), 'export_other': ('01',),
    'eu_goods': ('02',), 'eu_goods_represented': ('02', '57'), 'eu_vehicle': ('03',), 'eu_intermediary': ('89',),
    'eu_service': ('91', '92'), 'eu_service_other': ('91', '93'), 'outside_goods': ('90',),
    'outside_service': ('91',), 'none': (),
}
# purchases: (lines of the tax payable by rate or fixed, lines of the base only, lines of the deductible tax)
_PURCHASES = {
    'domestic': ((), (), _DOMESTIC_PURCHASE),
    'asset': ((), (), _DOMESTIC_PURCHASE),
    'reverse': ('29', (), _DOMESTIC_PURCHASE),
    'compensation': ((), (), _COMPENSATION),
    'domestic_exempt': ((), ('63',), None),
    'eu_goods': (_EU_GOODS, (), '69'),
    'eu_goods_represented': (_EU_GOODS, (), '69'),
    'eu_asset': (_EU_GOODS, (), '69'),
    'eu_vehicle': ('15', (), '69'),
    'eu_excise': ('16', (), '69'),
    'eu_exempt': ((), ('11',), None),
    'eu_intermediary': ((), ('88',), None),
    'eu_final': (_EU_FINAL, ('11',), '69'),
    'eu_service': ('18', (), '67'),
    'eu_service_other': ('19', (), '67'),
    'third_service': ('27', (), '67'),
    'installation': ('28', (), '67'),
    'foreign_exempt_service': ((), ('17',), None),
    'import_self': (_IMPORT, (), '71'),
    'import_assessed': ((), (), '70'),
    'import_exempt': ((), ('23',), None),
    'none': ((), (), None),
}
SALE_KINDS = ('domestic', *_SALES)
PURCHASE_KINDS = tuple(_PURCHASES)


def _line(target, rate):
    return target.get(rate) if isinstance(target, dict) else target or None


def sale_lines(kind, rate):
    """The lines of a sale tax, None when the rate has no line."""
    if kind == 'domestic':
        line = _DOMESTIC_SALE.get(rate)
        return (line,) if line else None
    return _SALES.get(kind)


def purchase_lines(kind, rate):
    """(line of the tax payable, lines of the base only, line of the deductible tax) of a purchase tax, None when
    the rate has no line."""
    if kind not in _PURCHASES:
        return None
    payable, base_only, deductible = _PURCHASES[kind]
    result = (_line(payable, rate), base_only, _line(deductible, rate))
    if (isinstance(payable, dict) and not result[0]) or (isinstance(deductible, dict) and not result[2]):
        return None
    return result


def thousands(amount):
    """An amount of the form: thousand HUF by the general rule of rounding (499 down, 500 up)."""
    whole = int(abs(amount) + 0.5)
    result = (whole + 500) // 1000
    return float(-result if amount < 0 else result)
