from odoo import models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    def action_open_mtd_connection(self):
        """The HMRC connection of the company, created on first use."""
        Connection = self.env['om.l10n.uk.mtd.connection']
        connection = Connection.search([('company_id', '=', self.company_id.id)], limit=1) or \
            Connection.create({'company_id': self.company_id.id})
        return {'type': 'ir.actions.act_window', 'res_model': Connection._name, 'res_id': connection.id,
                'view_mode': 'form', 'name': self.env._("HMRC Connection")}
