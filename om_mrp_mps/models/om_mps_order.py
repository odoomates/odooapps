from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.stock.models.stock_rule import ProcurementException


class OmMpsOrder(models.Model):
    """ What was ordered from the plan, when it was needed, and the documents Odoo made of it. """
    _name = 'om.mps.order'
    _description = 'Order of the Material Plan'
    _order = 'id desc'
    _rec_name = 'product_id'

    product_id = fields.Many2one('product.product', required=True, readonly=True, index=True, ondelete='cascade')
    warehouse_id = fields.Many2one('stock.warehouse', required=True, readonly=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='warehouse_id.company_id', store=True, index=True)
    quantity = fields.Float(digits='Product Unit', readonly=True)
    uom_id = fields.Many2one(related='product_id.uom_id')
    kind = fields.Selection([
        ('manufacture', 'Manufacture'),
        ('transfer', 'Transfer'),
    ], 'Supply', readonly=True)
    date_needed = fields.Date('Needed On', readonly=True)
    date_arrival = fields.Date('Planned Arrival', readonly=True)
    production_ids = fields.One2many('mrp.production', 'om_mps_order_id', 'Manufacturing Orders', readonly=True)
    move_ids = fields.One2many('stock.move', 'om_mps_order_id', 'Stock Moves', readonly=True)
    documents = fields.Char(compute='_compute_documents', compute_sudo=True)

    @api.depends('production_ids', 'move_ids.picking_id')
    def _compute_documents(self):
        for order in self:
            order.documents = ', '.join(document.display_name for document in order._get_documents())

    def _get_documents(self):
        """ The documents made for an order, as a list of records. """
        self.ensure_one()
        return [*self.production_ids, *self.move_ids.picking_id]

    def action_open_documents(self):
        self.ensure_one()
        documents = self.sudo()._get_documents()
        if not documents:
            raise UserError(self.env._("The documents of this order were deleted."))
        model = documents[0]._name
        ids = [document.id for document in documents if document._name == model]
        action = {'type': 'ir.actions.act_window', 'res_model': model, 'name': self.product_id.display_name}
        if len(ids) == 1:
            return {**action, 'views': [(False, 'form')], 'res_id': ids[0]}
        return {**action, 'views': [(False, 'list'), (False, 'form')], 'domain': [('id', 'in', ids)]}

    # ------------------------------------------------------------------
    # Procurement
    # ------------------------------------------------------------------

    @api.model
    def _order_from_plan(self, plan, node, planned):
        """ Order one line of the plan with the procurement of Odoo.

        :return: the order, or the reason why there is none
        """
        self = self.sudo().with_company(plan.company)
        try:
            with self.env.cr.savepoint():
                order = self.create(self._prepare_order_vals(plan, node, planned))
                order._run_procurement(plan, node, planned)
                order.invalidate_recordset()
                if not order._get_documents():
                    raise UserError(self.env._("Odoo made no order for it: check its routes."))
        except ProcurementException as error:
            return '\n'.join(str(message) for _procurement, message in error.procurement_exceptions)
        except UserError as error:
            return str(error)
        return order

    @api.model
    def _prepare_order_vals(self, plan, node, planned):
        return {
            'product_id': node.product.id,
            'warehouse_id': node.warehouse.id,
            'quantity': planned['quantity'],
            'kind': node.kind,
            'date_needed': plan.date(planned['needed']),
            'date_arrival': plan.date(planned['received_on']),
        }

    def _run_procurement(self, plan, node, planned):
        self.ensure_one()
        StockRule = self.env['stock.rule'].with_context(from_orderpoint=True, manual_replenishment=True)
        # the name is the one that keeps Odoo from adding to an existing manufacturing order
        StockRule.run([StockRule.Procurement(
            node.product, planned['quantity'], node.product.uom_id, node.warehouse.lot_stock_id,
            'MPS', 'MPS', plan.company, self._prepare_procurement_values(plan, node, planned))], raise_user_error=False)

    def _prepare_procurement_values(self, plan, node, planned):
        def noon(day):
            return datetime.combine(
                plan.date(day), time(12), tzinfo=ZoneInfo(plan.tz)).astimezone(UTC).replace(tzinfo=None)

        values = {
            'company_id': plan.company,
            'warehouse_id': node.warehouse,
            'route_ids': node.orderpoint.route_id if node.orderpoint else self.env['stock.route'],
            'date_planned': noon(planned['arrival']),
            'date_deadline': noon(planned['needed']),
            'om_mps_order_id': self,
        }
        if node.kind == 'manufacture':
            values['bom_id'] = node.bom
        return values
