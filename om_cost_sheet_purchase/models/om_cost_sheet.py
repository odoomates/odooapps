from odoo import fields, models


class OmCostSheet(models.Model):
    _inherit = 'om.cost.sheet'

    offer_count = fields.Integer(
        string="Supplier Prices", compute='_compute_offer_count', groups='purchase.group_purchase_user')

    def _compute_offer_count(self):
        for sheet in self:
            sheet.offer_count = len(sheet._get_offers())

    def _get_offers(self):
        return self.env['purchase.order.line'].search([
            ('om_cost_sheet_line_id', 'in', self.line_ids.ids), ('state', '!=', 'cancel')])

    def action_request_prices(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Request Prices"),
            'res_model': 'om.cost.sheet.rfq',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_sheet_id': self.id},
        }

    def action_view_offers(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Supplier Prices"),
            'res_model': 'purchase.order.line',
            'view_mode': 'list',
            'views': [(self.env.ref('om_cost_sheet_purchase.purchase_order_line_view_list_offer').id, 'list')],
            'domain': [('id', 'in', self._get_offers().ids)],
            'context': {'group_by': ['om_cost_sheet_line_id'], 'create': False},
        }
