from odoo import api, fields, models


class OmConnectorBackendMixin(models.AbstractModel):
    """ The stock sent to the shops: which products, which quantity. Shared by the connectors, so that
    they all count the stock the same way.

    A connection chooses the quantity (``stock_field``: free to use, on hand or forecasted) and the
    warehouse (``warehouse_id``), or gives its own warehouse or location per place of the shop (a
    location of Shopify, a source of Magento) with ``_connector_stock_context``. """
    _inherit = 'om.connector.backend.mixin'

    shop_pricelist_id = fields.Many2one(
        'product.pricelist', string='Shop Prices Into', domain="[('company_id', 'in', [False, company_id])]",
        help="The product imports write the price of each product in the shop into this pricelist (a fixed price "
             "per variant), e.g. to keep the prices of the shop for a website or a second currency. Choose a "
             "pricelist in the currency of the shop. Empty: the prices of the shop are not kept in a pricelist.")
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

    def _connector_set_inventory(self, counts, apply=False):
        """ Count the stock of the shop in Odoo: ``counts`` is a list of ``(product, location, quantity)``
        (a negative quantity counts as 0), set as the counted quantity of the quant of the product in the
        location (without lot), created when there is none; a product counted twice in a location keeps
        its last count. ``apply``: the counts are applied at once (an inventory adjustment). Products
        tracked by lots or serial numbers are left out. Gives the quants counted. """
        self.ensure_one()
        Quant = self.env['stock.quant'].with_context(inventory_mode=True)
        counts = [(product, location, quantity) for product, location, quantity in counts
                  if product.tracking in (False, 'none')]
        if not counts:
            return Quant.browse()
        products = self.env['product.product'].union(c[0] for c in counts)
        locations = self.env['stock.location'].union(c[1] for c in counts)
        found = {}
        # one search for all: the first quant of each product and location, as a search of each would give
        for quant in Quant.search([('product_id', 'in', products.ids), ('location_id', 'in', locations.ids),
                                   ('lot_id', '=', False)]):
            found.setdefault((quant.product_id.id, quant.location_id.id), quant)
        quants = Quant.browse()
        for product, location, quantity in counts:
            vals = {'inventory_quantity': max(float(quantity or 0.0), 0.0), 'inventory_quantity_set': True}
            quant = found.get((product.id, location.id))
            if quant:
                quant.write(vals)
            else:
                quant = found[product.id, location.id] = Quant.create(
                    {'product_id': product.id, 'location_id': location.id, **vals})
            quants |= quant
        if apply and quants:
            quants.action_apply_inventory()
        return quants

    def _connector_shop_price(self, product, price):
        """ Keep ``price``, the price of ``product`` in the shop, in the pricelist of the connection (Shop
        Prices Into), when it has one: the fixed price of the product, updated when it changes. """
        self.ensure_one()
        pricelist = self.shop_pricelist_id
        if not pricelist or not product or price in (None, '', False):
            return self.env['product.pricelist.item']
        try:
            price = float(price)
        except (TypeError, ValueError):
            return self.env['product.pricelist.item']
        Item = self.env['product.pricelist.item'].sudo()
        item = Item.search([('pricelist_id', '=', pricelist.id), ('applied_on', '=', '0_product_variant'),
                            ('product_id', '=', product.id), ('min_quantity', '<=', 1),
                            ('date_start', '=', False), ('date_end', '=', False)], order='min_quantity desc, id',
                           limit=1)
        vals = {'compute_price': 'fixed', 'fixed_price': price}
        if item:
            if item.compute_price != 'fixed' or pricelist.currency_id.compare_amounts(item.fixed_price, price):
                item.write(vals)
            return item
        return Item.create({'pricelist_id': pricelist.id, 'applied_on': '0_product_variant',
                            'product_id': product.id, 'product_tmpl_id': product.product_tmpl_id.id,
                            'min_quantity': 0, **vals})
