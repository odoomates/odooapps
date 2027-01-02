from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    om_cost_sheet_count = fields.Integer(
        string="Cost Sheets", compute='_compute_om_cost_sheet_count', groups='om_cost_sheet.group_cost_sheet_user')

    @api.depends('order_line.om_cost_sheet_id')
    def _compute_om_cost_sheet_count(self):
        for order in self:
            order.om_cost_sheet_count = len(order.order_line.om_cost_sheet_id)

    def action_view_om_cost_sheets(self):
        self.ensure_one()
        sheets = self.order_line.om_cost_sheet_id
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._("Cost Sheets"),
            'res_model': 'om.cost.sheet',
            'view_mode': 'list,form',
            'domain': [('id', 'in', sheets.ids)],
            'context': {'active_test': False, 'create': False},
        }
        if len(sheets) == 1:
            action.update(view_mode='form', res_id=sheets.id)
        return action


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    om_cost_sheet_id = fields.Many2one(
        'om.cost.sheet', string="Cost Sheet", readonly=True, copy=False, index='btree_not_null',
        ondelete='restrict', groups='om_cost_sheet.group_cost_sheet_user')
