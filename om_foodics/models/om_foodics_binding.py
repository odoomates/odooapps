from odoo import api, fields, models


class OmFoodicsBinding(models.AbstractModel):
    """ The link between a Foodics object and an Odoo record. The Foodics IDs live only in these
    links: the Odoo records stay as they are when the app is uninstalled. """
    _name = 'om.foodics.binding'
    _inherit = 'om.connector.binding.mixin'
    _description = 'Foodics Link'
    _order = 'id desc'

    backend_id = fields.Many2one('om.foodics.backend', string='Foodics Account', required=True, index=True,
                                 ondelete='cascade', readonly=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True, index=True)
    name = fields.Char(readonly=True)

    _external_unique = models.Constraint(
        'unique (backend_id, external_id)',
        "A Foodics object is linked once per account.",
    )

    def _fdk_report_value(self):
        """ The amount of the link in the switch report (a balance, a total), or ''. """
        return ''

    @api.model
    def _fdk_record(self, backend, external_id):
        """ The Odoo record linked to ``external_id``, or an empty record. """
        binding = self._connector_find(backend, external_id) if external_id else self
        return binding[:1][self._connector_record_field] if binding else self[self._connector_record_field]


class OmFoodicsBranch(models.Model):
    _name = 'om.foodics.branch'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Branch'
    _order = 'sequence, name'

    sequence = fields.Integer(default=10)
    record_id = fields.Many2one('pos.config', string='Point of Sale', ondelete='set null', index='btree_not_null',
                                check_company=True)
    reference = fields.Char(readonly=True)
    import_orders = fields.Boolean(string='Import', default=True,
                                   help="The sales of this branch come into its point of sale.")
    warehouse_id = fields.Many2one('stock.warehouse', check_company=True,
                                   help="The warehouse of the point of sale made for the branch. Empty: the first "
                                        "warehouse of the company.")
    pricelist_id = fields.Many2one('product.pricelist', string='Branch Prices', readonly=True,
                                   help="The prices of the products set for this branch in Foodics.")
    deleted = fields.Boolean(readonly=True, help="Deleted in Foodics.")
    cash_method_id = fields.Many2one(
        'pos.payment.method', string='Cash Method', ondelete='set null', check_company=True,
        help="The cash payment method of the point of sale of the branch (Odoo needs one cash method and journal "
             "per point of sale): the Foodics cash payments of the branch go to it.")
    last_day = fields.Date(string='Imported Up To', readonly=True,
                           help="The last business day of the branch imported by the daily sync.")


class OmFoodicsCategory(models.Model):
    _name = 'om.foodics.category'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Category'

    record_id = fields.Many2one('pos.category', string='POS Category', ondelete='cascade', index=True)


class OmFoodicsTax(models.Model):
    _name = 'om.foodics.tax'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Tax'

    record_id = fields.Many2one('account.tax', string='Tax', ondelete='cascade', index=True)
    rate = fields.Float(readonly=True)


class OmFoodicsTaxGroup(models.Model):
    _name = 'om.foodics.tax.group'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Tax Group'
    _connector_record_field = 'tax_ids'

    tax_ids = fields.Many2many('account.tax', string='Taxes')

    @api.model
    def _connector_bind(self, backend, external_id, record, vals=None):
        binding = self.with_context(active_test=False)._connector_find(backend, external_id)
        values = {'tax_ids': [fields.Command.set(record.ids)], 'sync_date': fields.Datetime.now(), **(vals or {})}
        if binding:
            binding.write(values)
            return binding
        return self.create({'backend_id': backend.id, 'external_id': str(external_id), **values})


class OmFoodicsPaymentMethod(models.Model):
    _name = 'om.foodics.payment.method'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Payment Method'

    record_id = fields.Many2one('pos.payment.method', string='Odoo Payment Method', ondelete='set null',
                                index='btree_not_null',
                                help="Not used for the cash methods: each branch has its own cash method.")
    method_type = fields.Selection([
        ('1', 'Cash'), ('2', 'Card'), ('3', 'Other'), ('4', 'Gift Card'), ('5', 'House Account'),
        ('6', 'Loyalty'), ('7', 'Third Party'),
    ], string='Foodics Type', readonly=True)


class OmFoodicsProduct(models.Model):
    """ A Foodics product, modifier option, charge or combo size, and its Odoo product. """
    _name = 'om.foodics.product'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Product'

    record_id = fields.Many2one('product.product', string='Product', ondelete='cascade', index=True)
    kind = fields.Selection([
        ('product', 'Product'),
        ('option', 'Modifier Option'),
        ('combo', 'Combo'),
        ('charge', 'Charge'),
    ], required=True, default='product', readonly=True, index=True)
    sku = fields.Char(string='SKU', readonly=True)
    group = fields.Char(string='Modifier', readonly=True, help="The modifier of a modifier option.")
    owned = fields.Boolean(string='Made by the Import', readonly=True,
                           help="The product was made by the import, and follows Foodics. A product of Odoo linked "
                                "by its SKU or barcode is not changed.")
    branch_prices = fields.Json(readonly=True, help="The prices of the product per Foodics branch.")


class OmFoodicsCustomer(models.Model):
    _name = 'om.foodics.customer'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Customer'

    record_id = fields.Many2one('res.partner', string='Contact', ondelete='cascade', index=True)
    house_balance = fields.Float(string='House Account Balance', readonly=True,
                                 help="What the customer owes on the house account in Foodics (read with the "
                                      "customers).")

    def _fdk_report_value(self):
        return self.house_balance


class OmFoodicsSession(models.Model):
    """ A business day or a till of a Foodics branch, and its Odoo POS session. """
    _name = 'om.foodics.session'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Business Day or Till'
    _order = 'business_date desc, id desc'

    record_id = fields.Many2one('pos.session', string='POS Session', ondelete='cascade', index=True)
    branch_id = fields.Many2one('om.foodics.branch', ondelete='cascade', readonly=True, index=True)
    business_date = fields.Date(readonly=True, index=True)
    kind = fields.Selection([('day', 'Business Day'), ('till', 'Till'), ('summary', 'Daily Summary')],
                            required=True, default='day', readonly=True)
    opened_at = fields.Datetime(readonly=True)
    closed_at = fields.Datetime(readonly=True)
    session_state = fields.Selection(related='record_id.state', string='Session Status')
    currency_id = fields.Many2one(related='backend_id.currency_id')
    till_counted = fields.Boolean(string='Cash Counted in Foodics', readonly=True,
                                  help="The closing of the session took the cash counted in the Foodics tills.")
    cash_expected = fields.Monetary(string='Foodics Expected Cash', readonly=True)
    cash_counted = fields.Monetary(string='Foodics Counted Cash', readonly=True)
    cash_difference = fields.Monetary(readonly=True, help="Counted minus expected in the Foodics tills: posted as "
                                                          "the cash difference of the session.")


class OmFoodicsOrder(models.Model):
    _name = 'om.foodics.order'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Order'
    _rec_name = 'name'

    record_id = fields.Many2one('pos.order', string='POS Order', ondelete='cascade', index=True)
    branch_id = fields.Many2one('om.foodics.branch', ondelete='cascade', readonly=True, index=True)
    business_date = fields.Date(readonly=True, index=True)
    kind = fields.Selection([('order', 'Sale'), ('return', 'Return'), ('summary', 'In a Daily Summary')],
                            required=True, default='order', readonly=True)
    foodics_total = fields.Float(readonly=True)
    adjustment = fields.Float(readonly=True, help="The amount of the adjustment line that keeps the total of the "
                                                  "order equal to Foodics (rounding, taxable discounts).")
    tip = fields.Float(readonly=True, help="The tips paid with the order: a line of the Odoo order, not in the "
                                           "Foodics total.")

    def _fdk_report_value(self):
        return self.foodics_total
