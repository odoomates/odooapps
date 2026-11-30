from odoo import fields, models


class OmMagentoOrderRule(models.Model):
    """ What an imported order gets when it matches: a workflow, a warehouse, or both. The first rule
    that matches gives each of them; what no rule gives comes from the payment method, then from the
    store. Covers for example "cash on delivery: no payment", or "store view B: shipped from B". """
    _name = 'om.magento.order.rule'
    _description = 'Magento Order Rule'
    _order = 'store_id, sequence, id'
    _check_company_auto = True

    sequence = fields.Integer(default=10)
    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    payment_id = fields.Many2one('om.magento.payment', string='Payment Method', check_company=True,
                                 domain="[('store_id', '=', store_id)]", help="Empty: any payment method.")
    status_id = fields.Many2one('om.magento.order.status', string='Status', help="Empty: any.")
    storeview_id = fields.Many2one('om.magento.storeview', string='Store View', domain="[('store_id', '=', store_id)]",
                                   help="Empty: any.")
    shipping_method = fields.Char(help="A shipping method of Magento: flatrate_flatrate, freeshipping_freeshipping… "
                                       "Empty: any.")
    workflow_id = fields.Many2one('om.connector.order.workflow', string='Workflow', check_company=True)
    warehouse_id = fields.Many2one('stock.warehouse', check_company=True)

    def _matches(self, data, payment, shipping_method):
        self.ensure_one()
        return (
            (not self.payment_id or self.payment_id == payment)
            and (not self.status_id or self.status_id.code == data.get('status'))
            and (not self.storeview_id or self.storeview_id.external_id == str(data.get('store_id')))
            and (not self.shipping_method or self.shipping_method.lower() == (shipping_method or '').lower())
        )
