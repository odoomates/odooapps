from odoo import models


class PosSession(models.Model):
    _inherit = 'pos.session'

    def _get_pos_ui_pos_config(self, params):
        config = super()._get_pos_ui_pos_config(params)
        config_sudo = self.config_id.sudo()
        config['_om_receipt'] = config_sudo._om_receipt_pos_options(config_sudo.om_receipt_layout_id)
        if config['_om_receipt']:
            # company address of the designs (the point of sale loads no address of the company)
            company = config_sudo.company_id
            config['_om_company'] = {
                'street': company.street or False,
                'city': company.city or False,
                'state_code': company.state_id.code or False,
                'zip': company.zip or False,
            }
        return config
