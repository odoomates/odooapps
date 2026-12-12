from odoo import fields, models


class OmCommissionLine(models.Model):
    _inherit = 'om.commission.line'

    pos_order_id = fields.Many2one('pos.order', string='POS Order', ondelete='set null', index='btree_not_null')

    def _is_source_valid(self):
        self.ensure_one()
        if not (self.source_key or '').startswith('posl,'):
            return super()._is_source_valid()
        order = self.pos_order_id
        if not order or order.state not in self.env['sale.report']._get_done_states():
            return False
        # On the Invoices and Payments bases, an order invoiced later counts with its invoice.
        return self.plan_id.base == 'order' or not order.account_move

    def _get_source_document(self):
        self.ensure_one()
        return self.pos_order_id or super()._get_source_document()

    def action_open_source(self):
        self.ensure_one()
        if self.pos_order_id and not self.move_id:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'pos.order',
                'res_id': self.pos_order_id.id,
                'views': [(False, 'form')],
            }
        return super().action_open_source()
