from odoo import fields, models

STATES = [
    ('new', 'New'),
    ('pending_payment', 'Pending Payment'),
    ('payment_review', 'Payment Review'),
    ('processing', 'Processing'),
    ('complete', 'Complete'),
    ('closed', 'Closed'),
    ('canceled', 'Canceled'),
    ('holded', 'On Hold'),
]


class OmMagentoOrderStatus(models.Model):
    """ A status of the Magento orders, and its state. The statuses of Magento are given; a custom
    status is added with its code and the state it belongs to: what Odoo does follows the state. """
    _name = 'om.magento.order.status'
    _description = 'Magento Order Status'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, help="The status in Magento (pending, processing, complete…).")
    state = fields.Selection(STATES, required=True, default='processing', help="The order state of the status.")
    sequence = fields.Integer(default=10)

    _sql_constraints = [
        ('code_unique', 'unique (code)',
         "An order status is listed once."),
    ]
