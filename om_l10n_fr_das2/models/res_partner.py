from odoo import fields, models

DAS2_TYPES = [
    ('fees', 'Fees (honoraires, vacations)'),
    ('commissions', 'Commissions'),
    ('brokerage', 'Brokerage (courtages)'),
    ('rebates', 'Rebates (ristournes)'),
    ('attendance', 'Attendance fees (jetons de présence)'),
    ('copyright', "Copyright royalties (droits d'auteur)"),
    ('inventor', "Inventor royalties (droits d'inventeur)"),
    ('other', 'Other remuneration'),
]


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_das2_type = fields.Selection(
        DAS2_TYPES, string='DAS2 Type',
        help="Column of the DAS2 declaration for the sums paid to this beneficiary. Empty: the column follows the "
             "expense account (commissions on 6221/6222, copyright royalties on 6516, fees otherwise).")
    om_das2_profession = fields.Char(
        string='Profession', size=30,
        help="Profession of the beneficiary as printed in the DAS2 declaration (30 characters).")
    om_das2_excluded = fields.Boolean(
        string='Not in the DAS2',
        help="Leave this partner out of the DAS2 declarations, e.g. a supplier booked on a fee account whose sums "
             "are not fees to declare.")
