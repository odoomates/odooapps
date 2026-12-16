from odoo import fields, models


class Website(models.Model):
    _inherit = 'website'

    om_reservation_hide_kept = fields.Boolean(
        'Hide Kept-back Stock', default=True,
        help="The shop does not offer the quantities kept back for sales teams or operations other than its own.")

    def _get_product_available_qty(self, product, **kwargs):
        """ Tell the product for which website it is asked: a cart can be checked outside of a page. """
        return super()._get_product_available_qty(product, **{'om_website': self, **kwargs})
