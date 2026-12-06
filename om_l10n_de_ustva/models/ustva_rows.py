"""The rows of the German VAT advance return (Umsatzsteuer-Voranmeldung, form USt 1 A 2026, BMF letter of
29.12.2025) as data: the row of the form, its Kennzahlen (Kz) for the base and for the tax, and the line of the
German tax report of the localization (``l10n_de.tax_report``) that gives the figures.

Nothing here reads the database: the return reads the figures, these tables say where they go on the form.
"""
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

TAX_REPORT = 'l10n_de.tax_report'

# (row of the form, section, Kz of the base, Kz of the tax, line code of l10n_de.tax_report); a Kz False means the
# form has no field there. The tax of rows 13 and 14 has no Kz of its own on the form (ELSTER computes it from the
# base) but is shown, as the paper form does.
ROWS = [
    (13, 'A', '81', False, 'DE_81'),
    (14, 'A', '86', False, 'DE_86'),
    (15, 'A', '87', False, 'DE_87'),
    (16, 'A', '35', '36', 'DE_35'),
    (17, 'A', '77', False, 'DE_77'),
    (18, 'A', '76', '80', 'DE_76'),
    (19, 'B', '41', False, 'DE_41'),
    (20, 'B', '44', False, 'DE_44'),
    (21, 'B', '49', False, 'DE_49'),
    (22, 'B', '43', False, 'DE_43'),
    (23, 'B', '48', False, 'DE_48'),
    (24, 'C', '91', False, 'DE_91'),
    (25, 'C', '89', False, 'DE_89'),
    (26, 'C', '93', False, 'DE_93'),
    (27, 'C', '90', False, 'DE_90'),
    (28, 'C', '95', '98', 'DE_95'),
    (29, 'C', '94', '96', 'DE_94'),
    (30, 'D', '46', '47', 'DE_46'),
    (31, 'D', '73', '74', 'DE_73'),
    (32, 'D', '84', '85', 'DE_84'),
    (33, 'E', '42', False, 'DE_42'),
    (34, 'E', '60', False, 'DE_60'),
    (35, 'E', '21', False, 'DE_21'),
    (36, 'E', '45', False, 'DE_45_BASE'),
    (37, 'F', False, False, 'DE_LINE36'),
    (38, 'F', False, '66', 'DE_66'),
    (39, 'F', False, '61', 'DE_61'),
    (40, 'F', False, '62', 'DE_62'),
    (41, 'F', False, '67', 'DE_67'),
    (42, 'F', False, '63', 'DE_63'),
    (43, 'F', False, '59', 'DE_59'),
    (44, 'F', False, '64', 'DE_64'),
    (45, 'F', False, False, 'DE_LINE44'),
    (46, 'G', False, '65', 'DE_65'),
    (47, 'G', False, '69', 'DE_69'),
    (48, 'H', False, False, 'DE_LINE47'),
    (49, 'H', False, '39', 'DE_39'),
    (50, 'H', False, '83', 'DE_83'),
    (51, 'I', '50', False, '50'),
    (52, 'I', False, '37', '37'),
]

# Kz 60 is the supplier's side of § 13b (5) UStG only: the localization adds the recipient's grid (60rc) to its line,
# whose base the form asks in row 32 (Kz 84). The return takes the sales expression of the line alone.
KZ60_CODE = 'DE_60'
KZ60_LABEL = 'sales'
# Kz 39 (deduction of the special advance payment), Kz 83 (remaining advance payment), row 48 (advance payment or
# surplus before Kz 39)
SPECIAL_PREPAYMENT_CODE = 'DE_39'
RESULT_CODE = 'DE_83'
ADVANCE_CODE = 'DE_LINE47'
TOTAL_ROWS = (37, 45, 48, 50)

SECTIONS = {
    'A': _lt("A. Taxable supplies, other services and free-of-charge supplies"),
    'B': _lt("B. Tax-exempt supplies, other services and free-of-charge supplies"),
    'C': _lt("C. Intra-Community acquisitions"),
    'D': _lt("D. Recipient of the supply as the person liable for the tax (§ 13b UStG)"),
    'E': _lt("E. Additional information on supplies"),
    'F': _lt("F. Deductible input VAT and adjustment of the input VAT deduction"),
    'G': _lt("G. Other tax amounts"),
    'H': _lt("H. Advance payment or surplus"),
    'I': _lt("I. Additional information on reductions under § 17 (1) sentences 1 and 2 UStG"),
}

# the labels of the rows, by row of the form (a dict: the .pot extractor misreads _lt() calls inside tuple rows)
LABELS = {
    13: _lt("Taxable supplies at the rate of 19 %"),
    14: _lt("Taxable supplies at the rate of 7 %"),
    15: _lt("Taxable supplies at the rate of 0 %"),
    16: _lt("Taxable supplies at other rates"),
    17: _lt("Supplies of agricultural and forestry businesses (§ 24 UStG) to customers with a VAT ID"),
    18: _lt("Supplies for which tax under § 24 UStG is payable (sawmill products, beverages, alcoholic liquids)"),
    19: _lt("Intra-Community supplies to customers with a VAT ID"),
    20: _lt("Intra-Community supplies of new vehicles to customers without a VAT ID"),
    21: _lt("Intra-Community supplies of new vehicles outside a business (§ 2a UStG)"),
    22: _lt("Other tax-exempt supplies with input VAT deduction (e.g. exports, § 4 Nos. 2 to 7 UStG)"),
    23: _lt("Tax-exempt supplies without input VAT deduction (§ 4 Nos. 8 to 29, § 19 (1) UStG)"),
    24: _lt("Tax-free intra-Community acquisitions of certain goods and investment gold (§§ 4b, 25c UStG)"),
    25: _lt("Taxable intra-Community acquisitions at the rate of 19 %"),
    26: _lt("Taxable intra-Community acquisitions at the rate of 7 %"),
    27: _lt("Taxable intra-Community acquisitions at the rate of 0 %"),
    28: _lt("Taxable intra-Community acquisitions at other rates"),
    29: _lt("New vehicles from suppliers without a VAT ID at the standard rate"),
    30: _lt("Services under § 3a (2) UStG of a business established in another EU country (§ 13b (1) UStG)"),
    31: _lt("Supplies falling under the GrEStG (§ 13b (2) No. 3 UStG)"),
    32: _lt("Other services (§ 13b (2) Nos. 1, 2, 4 to 12 UStG)"),
    33: _lt("Supplies of the first customer in intra-Community triangular transactions (§ 25b UStG)"),
    34: _lt("Taxable supplies for which the recipient owes the tax under § 13b (5) UStG"),
    35: _lt("Non-taxable other services under § 18b sentence 1 No. 2 UStG"),
    36: _lt("Other non-taxable supplies (place of supply not in Germany)"),
    37: _lt("VAT (total of rows 13 to 18 and 25 to 32)"),
    38: _lt("Input VAT from invoices of other businesses, § 27 (40a) UStG and triangular transactions"),
    39: _lt("Input VAT from intra-Community acquisitions of goods"),
    40: _lt("Import VAT incurred"),
    41: _lt("Input VAT from services within the meaning of § 13b UStG"),
    42: _lt("Input VAT calculated by general average rates (§ 23a UStG)"),
    43: _lt("Input VAT deduction for intra-Community supplies of new vehicles outside a business and of small "
            "businesses (§ 15 (4a) UStG)"),
    44: _lt("Adjustment of the input VAT deduction (§ 15a UStG)"),
    45: _lt("Remaining amount (row 37 less rows 38 to 44)"),
    46: _lt("Tax due to a change of the form of taxation and additional tax on taxed prepayments due to a change "
            "of the tax rate"),
    47: _lt("Tax amounts shown incorrectly or without entitlement in invoices (§ 14c UStG) and other tax owed"),
    48: _lt("VAT advance payment or surplus (total of rows 45 to 47)"),
    49: _lt("Deduction of the special advance payment for the permanent extension (Dauerfristverlängerung)"),
    50: _lt("Remaining VAT advance payment or remaining surplus"),
    51: _lt("Reduction of the tax base (included in rows 13 to 18)"),
    52: _lt("Reduction of the deductible input VAT (included in rows 38, 42 and 43)"),
}
