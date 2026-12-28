import logging
from collections import defaultdict

from odoo import fields, models
from odoo.tools import float_compare

_logger = logging.getLogger(__name__)


class PosOrder(models.Model):
    _inherit = 'pos.order'

    om_negative_override = fields.Char(
        'Negative Stock Override', readonly=True, copy=False,
        help="Who allowed this order to take more than the stock on hand.")

    def _create_order_picking(self):
        res = super(PosOrder, self.with_context(om_negative_pos_order_id=self.id))._create_order_picking()
        if not self.shipping_date and not self._should_create_picking_real_time():
            # The stock moves later, when the session is closed: log what is missing now, with the order.
            try:
                with self.env.cr.savepoint():
                    self.sudo()._om_negative_log()
            except Exception:
                # The customer has paid: nothing here may refuse the order.
                _logger.exception("Negative stock check of the order %s failed", self.name)
        return res

    def _om_negative_log(self):
        self.ensure_one()
        needed = defaultdict(float)
        for line in self.lines:
            if line.product_id.type == 'consu' and line.qty > 0:
                needed[line.product_id] += line.qty
        if not needed:
            return
        stock, kits = self.config_id._om_negative_get_stock(self.env['product.product'].union(*needed))
        for kit, components in kits.items():
            quantity = needed.pop(kit, 0.0)
            for component, component_quantity in components.items():
                needed[component] += quantity * component_quantity
        vals_list = []
        location = self.config_id.picking_type_id.default_location_src_id
        for product, data in stock.items():
            remaining = data['quantity']
            rounding = product.uom_id.rounding
            tolerance = max(product.om_negative_tolerance, 0.0)
            if data['policy'] == 'allow' \
                    or float_compare(needed[product], 0.0, precision_rounding=rounding) <= 0 \
                    or float_compare(remaining, -tolerance, precision_rounding=rounding) >= 0:
                continue
            if data['exception']:
                result = 'exception'
            elif data['policy'] == 'warn':
                result = 'warned'
            else:
                result = 'overridden' if self.om_negative_override else 'not_enforced'
            vals_list.append({
                'user_id': self.env.user.id,
                'company_id': self.company_id.id,
                'document_model': self._name,
                'document_id': self.id,
                'document_name': self.display_name,
                'product_id': product.id,
                'location_id': location.id,
                'quantity_needed': needed[product],
                'quantity_on_hand': remaining + needed[product],
                'quantity_missing': min(needed[product], -remaining),
                'policy': data['policy'],
                'policy_source': data['source'].display_name,
                'result': result,
                'reason': self.om_negative_override if result == 'overridden' else False,
            })
        self.env['om.stock.negative.log'].create(vals_list)
