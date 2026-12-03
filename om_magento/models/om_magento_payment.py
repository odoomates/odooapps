from odoo import api, fields, models


class OmMagentoPayment(models.Model):
    """ A payment method of a Magento store (checkmo, banktransfer, cashondelivery, braintree…), and
    the workflow of the orders paid with it. Made when Odoo meets a new one in an order. """
    _name = 'om.magento.payment'
    _description = 'Magento Payment Method'
    _order = 'store_id, name'
    _check_company_auto = True

    name = fields.Char(string='Code', required=True, readonly=True)
    title = fields.Char(readonly=True)
    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    workflow_id = fields.Many2one('om.connector.order.workflow', string='Workflow', required=True, check_company=True)

    _sql_constraints = [
        ('store_name_unique', 'unique (store_id, name)',
         "A payment method is listed once per store."),
    ]

    @api.depends('name', 'title')
    def _compute_display_name(self):
        for payment in self:
            payment.display_name = f'{payment.title} ({payment.name})' if payment.title else payment.name

    @api.model
    def _mag_get(self, store, name, title=None):
        name = name or 'other'
        payment = self.search([('store_id', '=', store.id), ('name', '=', name)], limit=1)
        if payment:
            if title and not payment.title:
                payment.title = title
            return payment
        return self.create({'store_id': store.id, 'name': name, 'title': title or False,
                            'workflow_id': store.workflow_id.id})
