from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_de_zm_period = fields.Selection(
        [('monthly', 'Monthly'), ('quarterly', 'Quarterly')], string='EC Sales List Period', default='monthly',
        help="The period of the German EC sales list (Zusammenfassende Meldung): monthly, or quarterly when the "
             "intra-Community supplies and triangular transactions stayed at 50,000 EUR or less in each of the four "
             "previous quarters (§ 18a (1) UStG).")
