from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_ae_related_party = fields.Selection(
        [('related', 'Related Party'), ('connected', 'Connected Person')], string="UAE Related Party",
        help="For the related parties and connected persons schedule of the UAE corporate tax return: a related "
             "party (common ownership or control, family up to the fourth degree, a branch...) or a connected "
             "person (an owner, a director or officer, or their related parties).")
    om_ae_relationship = fields.Char(string="Relationship", help="How the partner is related, for the schedule.")

    @api.model
    def _commercial_fields(self):
        return super()._commercial_fields() + ['om_ae_related_party', 'om_ae_relationship']
