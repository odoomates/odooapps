from odoo import api, models


class MrpUnbuild(models.Model):
    _inherit = 'mrp.unbuild'

    @api.constrains('bom_id')
    def _check_om_bom_not_proposed(self):
        self.bom_id._om_plm_check_not_proposed()
