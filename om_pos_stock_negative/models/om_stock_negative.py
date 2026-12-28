import logging

from odoo import api, models
from odoo.tools import float_compare

_logger = logging.getLogger(__name__)


class OmStockNegative(models.AbstractModel):
    _inherit = 'om.stock.negative'

    @api.model
    def _enforce(self, lines, previous=None):
        if not {'om_negative_pos_order_id', 'om_negative_pos_session_id'} & self.env.context.keys():
            return super()._enforce(lines, previous=previous)
        try:
            with self.env.cr.savepoint():
                return super()._enforce(lines, previous=previous)
        except Exception:
            # The orders are paid: nothing here may refuse them or keep the session open.
            _logger.exception("Negative stock check of the Point of Sale failed")

    @api.model
    def _create_logs(self, shortages, reason):
        session_id = self.env.context.get('om_negative_pos_session_id')
        if session_id:
            # The closing moves the stock of the orders: do not log again what was logged with each order.
            logged = dict(self.env['om.stock.negative.log'].sudo()._read_group([
                ('document_model', '=', 'pos.order'),
                ('document_id', 'in', self.env['pos.session'].browse(session_id).sudo().order_ids.ids),
                ('product_id', 'in', [shortage['product'].id for shortage in shortages]),
            ], ['product_id'], ['quantity_missing:sum']))
            shortages = [
                shortage for shortage in shortages
                if float_compare(
                    shortage['missing'], logged.get(shortage['product'], 0.0),
                    precision_rounding=shortage['product'].uom_id.rounding) > 0
            ]
        return super()._create_logs(shortages, reason)

    @api.model
    def _prepare_log_vals(self, shortage, reason):
        vals = super()._prepare_log_vals(shortage, reason)
        order_id = self.env.context.get('om_negative_pos_order_id')
        if order_id:
            order = self.env['pos.order'].browse(order_id).sudo()
            vals.update(document_model=order._name, document_id=order.id, document_name=order.display_name)
            if order.om_negative_override and shortage['result'] == 'not_enforced':
                vals.update(result='overridden', reason=order.om_negative_override)
        return vals
