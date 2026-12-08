from odoo import SUPERUSER_ID, api
from odoo.tools.sql import column_exists, create_column, table_exists


def migrate(cr, version):
    """ The stores get the Discount Product (the product of the discount lines, shared by the connectors,
    from om_connector_base; made again when it was deleted) and "Post Imported Credit
    Notes", ticked as the credit notes were posted until now. The columns are filled before the
    module adds them, so that the required column is set without a warning. The orders, invoices and
    credit notes imported before are left as they are. Run again, it changes nothing. """
    if not table_exists(cr, 'om_woocommerce_store'):
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    product = env['product.product']._connector_discount_product()
    if not column_exists(cr, 'om_woocommerce_store', 'discount_product_id'):
        create_column(cr, 'om_woocommerce_store', 'discount_product_id', 'int4')
    cr.execute("UPDATE om_woocommerce_store SET discount_product_id = %s WHERE discount_product_id IS NULL", [product.id])
    if not column_exists(cr, 'om_woocommerce_store', 'refund_post'):
        create_column(cr, 'om_woocommerce_store', 'refund_post', 'bool')
        cr.execute("UPDATE om_woocommerce_store SET refund_post = TRUE")
