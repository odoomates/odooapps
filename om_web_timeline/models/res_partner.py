from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_timeline_count = fields.Integer(
        string="History Events", compute='_compute_om_timeline_count',
        help="Documents, messages and activities of the contact and its child contacts, in all the apps.")

    def _compute_om_timeline_count(self):
        Source = self.env['om.timeline.source']
        sources = Source._timeline_sources()
        for partner in self:
            if not partner._origin.id:
                partner.om_timeline_count = 0
                continue
            partner_ids = Source._timeline_partner_ids(partner._origin.id)
            partner.om_timeline_count = sum(Source._timeline_count(partner_ids, sources).values())

    def action_om_timeline_history(self):
        """ History of the contact: events of all the sources, newest first. """
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'om_timeline_history',
            'name': self.env._("History of %s", self.display_name),
            'context': {'active_id': self.id},
            'params': {'partner_id': self.id},
        }
