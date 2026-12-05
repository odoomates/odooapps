from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_sdd_mandate_ids = fields.One2many('om.sdd.mandate', 'partner_id', string='Direct Debit Mandates')
    om_sdd_mandate_count = fields.Integer(compute='_compute_om_sdd_mandate_count', string='Mandates')

    def _compute_om_sdd_mandate_count(self):
        groups = dict(self.env['om.sdd.mandate']._read_group(
            [('partner_id', 'in', self.ids)], ['partner_id'], ['__count']))
        for partner in self:
            partner.om_sdd_mandate_count = groups.get(partner._origin, 0)

    def action_om_sdd_open_mandates(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_account_sepa_direct_debit.action_sdd_mandate')
        action['domain'] = [('partner_id', '=', self.id)]
        action['context'] = {'default_partner_id': self.id}
        return action
