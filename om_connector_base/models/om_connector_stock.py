from odoo import api, fields, models


class OmConnectorBackendMixin(models.AbstractModel):
    """ The stock sent to the shops: which products, which quantity. Shared by the connectors, so that
    they all count the stock the same way.

    A connection chooses the quantity (``stock_field``: free to use, on hand or forecasted) and the
    warehouse (``warehouse_id``), or gives its own warehouse or location per place of the shop (a
    location of Shopify, a source of Magento) with ``_connector_stock_context``. """
    _inherit = 'om.connector.backend.mixin'

    stock_include_kits = fields.Boolean(
        string='Send the Stock of Kits',
        help="With Manufacturing installed: kits (products with a bill of materials of type Kit) get the number "
             "of kits their components make, and are sent again when the stock of a component moves. Off: only "
             "the products tracked in stock are sent.")

    def _connector_stock_field(self):
        """ The quantity sent: ``free_qty``, ``qty_available`` or ``virtual_available``. """
        self.ensure_one()
        return (self.stock_field if 'stock_field' in self._fields else False) or 'free_qty'

    def _connector_stock_kits(self):
        """ The kits are sent: asked by the connection, and Manufacturing is installed. """
        self.ensure_one()
        return bool(self.stock_include_kits) and 'is_kits' in self.env['product.product']._fields

    def _connector_stock_domain(self, path='product_id'):
        """ The domain of the products whose stock is sent, on the product field ``path`` of the
        model searched (a binding): the products tracked in stock, and the kits when sent. """
        self.ensure_one()
        storable = [(f'{path}.is_storable', '=', True)]
        if self._connector_stock_kits():
            return ['|', *storable, (f'{path}.is_kits', '=', True)]
        return storable

    def _connector_stock_tracked(self, product):
        """ The stock of ``product`` is sent: tracked in stock, or a kit when kits are sent. """
        self.ensure_one()
        return product.is_storable or (self._connector_stock_kits() and product.is_kits)

    def _connector_stock_components(self, products):
        """ ``{kit: components}`` of the kits among ``products``, when kits are sent. """
        self.ensure_one()
        if not self._connector_stock_kits() or not products:
            return {}
        Product = self.env['product.product']
        return {kit: Product.browse(kit.with_company(self.company_id).get_components())
                for kit in products.filtered('is_kits')}

    def _connector_stock_changed(self, products, since):
        """ The products of ``products`` whose stock moved since ``since`` (a stock move written since
        then); a kit, when one of its components moved. """
        self.ensure_one()
        components = self._connector_stock_components(products)
        watched = products.browse().union([products, *components.values()]) if components else products
        moved = self.env['stock.move'].search([
            ('product_id', 'in', watched.ids),
            ('write_date', '>=', since),
        ]).product_id
        return products.filtered(lambda p: p in moved or bool(components.get(p, moved.browse()) & moved))

    @api.model
    def _connector_stock_context(self, warehouse=None, location=None):
        """ The context that counts the stock of ``location``, else of ``warehouse``, else of the
        warehouse of the connection. """
        if location:
            return {'location': location.id}
        return {'warehouse_id': (warehouse or self.warehouse_id).id}

    def _connector_stock_quantities(self, products, context=None):
        """ ``{product id: quantity}``: the stock of ``products`` in the warehouse or location of
        ``context`` (the warehouse of the connection by default), as the connection counts it. With
        Manufacturing, the stock of a kit is the number of kits its components make. """
        self.ensure_one()
        field = self._connector_stock_field()
        products = products.with_context(**(context if context is not None else self._connector_stock_context()))
        if self._connector_stock_kits():
            # the stock of a kit follows its components, which its cached value does not watch
            products.filtered('is_kits').invalidate_recordset([field])
        return {product.id: product[field] for product in products}
