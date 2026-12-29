from odoo import api, models
from odoo.exceptions import ValidationError


class StockWarehouseOrderpoint(models.Model):
    _inherit = 'stock.warehouse.orderpoint'

    @api.constrains('bom_id')
    def _check_om_bom_in_use(self):
        for orderpoint in self:
            if orderpoint.bom_id.sudo().om_revision_state not in (False, 'current'):
                raise ValidationError(self.env._(
                    "%(bom)s is not in use: a reordering rule needs the revision in use.",
                    bom=orderpoint.bom_id.display_name))
