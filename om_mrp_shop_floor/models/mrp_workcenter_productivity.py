from odoo import api, models


class MrpWorkcenterProductivity(models.Model):
    _inherit = 'mrp.workcenter.productivity'

    @api.model_create_multi
    def create(self, vals_list):
        logs = super().create(vals_list)
        self.env['om.mrp.shop.floor']._notify(logs.workcenter_id)
        return logs

    def write(self, vals):
        res = super().write(vals)
        self.env['om.mrp.shop.floor']._notify(self.workcenter_id)
        return res
