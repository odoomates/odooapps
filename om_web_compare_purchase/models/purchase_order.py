from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    om_compare_lead_days = fields.Integer(
        string="Lead Time (Days)", compute='_compute_om_compare_lead_days',
        help="Days from the order date (the deadline of an RFQ) to the expected arrival.")

    @api.depends('date_order', 'date_approve', 'date_planned')
    def _compute_om_compare_lead_days(self):
        for order in self:
            start = order.date_approve or order.date_order
            if not start or not order.date_planned:
                order.om_compare_lead_days = 0
                continue
            start = fields.Datetime.context_timestamp(order, start).date()
            arrival = fields.Datetime.context_timestamp(order, order.date_planned).date()
            order.om_compare_lead_days = (arrival - start).days
