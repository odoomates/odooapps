from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

# Share of the total value reached by the products of class A, then of class B; the rest is C.
ABC_LIMITS = (('a', 0.80), ('b', 0.95))


class OmStockCountList(models.Model):
    """What somebody has to count: the stock lines picked by the filters, counted in the Barcode app. The counted
    quantities stay on the stock lines (stock.quant), as everywhere in Inventory."""

    _name = 'om.stock.count.list'
    _description = "Inventory Count List"
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(required=True, readonly=True, copy=False, default=lambda self: self.env._("New"))
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    state = fields.Selection([
        ('draft', "Draft"),
        ('open', "To Count"),
        ('done', "Done"),
        ('cancel', "Cancelled"),
    ], default='draft', required=True, readonly=True, copy=False, index=True)
    date = fields.Date(string="Count Date", required=True, default=fields.Date.context_today)
    user_ids = fields.Many2many(
        'res.users', string="Counted By",
        domain=lambda self: [('all_group_ids', 'in', self.env.ref('stock.group_stock_user').ids)],
        help="Only these users, and the users who approve counts, can count this list. Empty: anyone.")
    location_id = fields.Many2one(
        'stock.location', required=True, check_company=True,
        domain="[('usage', 'in', ('internal', 'transit', 'view'))]",
        default=lambda self: self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1).lot_stock_id)
    category_ids = fields.Many2many('product.category', string="Product Categories")
    abc_class = fields.Selection([
        ('a', "A: 80% of the value"),
        ('b', "B: the next 15%"),
        ('c', "C: the last 5%"),
    ], string="Value Class")
    abc_basis = fields.Selection([
        ('usage', "Value used in the last 12 months"),
        ('stock', "Value on hand"),
    ], string="Class Based On", default='usage', required=True)
    never_counted = fields.Boolean(string="Never Counted Only")
    max_lines = fields.Integer(
        string="Maximum Lines", default=200,
        help="The lines due first are taken. 0: no limit.")
    quant_ids = fields.One2many('stock.quant', 'om_count_list_id', string="Lines", readonly=True)
    line_count = fields.Integer(string="Lines to Process", compute='_compute_progress')
    counted_count = fields.Integer(string="Lines Counted", compute='_compute_progress')
    submitted_count = fields.Integer(string="Lines to Approve", compute='_compute_progress')
    applied_count = fields.Integer(string="Lines Applied", readonly=True, copy=False)
    applied_diff_count = fields.Integer(string="Differences Applied", readonly=True, copy=False)

    def _compute_progress(self):
        Quant = self.env['stock.quant']
        domain = Domain('om_count_list_id', 'in', self.ids)
        total = dict(Quant._read_group(domain, ['om_count_list_id'], ['__count']))
        counted = dict(Quant._read_group(
            domain & Domain('inventory_quantity_set', '=', True), ['om_count_list_id'], ['__count']))
        submitted = dict(Quant._read_group(
            domain & Domain('om_count_status', '=', 'submitted'), ['om_count_list_id'], ['__count']))
        for count_list in self:
            count_list.line_count = total.get(count_list, 0)
            count_list.counted_count = counted.get(count_list, 0)
            count_list.submitted_count = submitted.get(count_list, 0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            company_id = vals.get('company_id') or self.env.company.id
            vals['name'] = self.env['ir.sequence'].with_company(company_id).next_by_code('om.stock.count.list') or '/'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_open(self):
        if any(count_list.state == 'open' for count_list in self):
            raise UserError(self.env._("Cancel the count list before deleting it."))

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------

    def _product_values(self):
        """ Value per product, for the value classes: {product: value}. """
        self.ensure_one()
        if self.abc_basis == 'stock':
            groups = self.env['stock.quant']._read_group(
                Domain('company_id', '=', self.company_id.id) & Domain('location_id.usage', '=', 'internal'),
                ['product_id'], ['quantity:sum'])
        else:
            since = fields.Datetime.now() - timedelta(days=365)
            groups = self.env['stock.move.line']._read_group(
                Domain('state', '=', 'done') & Domain('date', '>=', since)
                & Domain('company_id', '=', self.company_id.id)
                & Domain('location_id.usage', '=', 'internal')
                & Domain('location_dest_id.usage', 'in', ('customer', 'production')),
                ['product_id'], ['quantity_product_uom:sum'])
        products = self.env['product.product'].browse(product.id for product, _quantity in groups)
        cost = {product.id: product.standard_price for product in products.with_company(self.company_id).sudo()}
        return {product: max(quantity, 0.0) * cost[product.id] for product, quantity in groups}

    def _abc_products(self):
        """ Product ids of each class: {'a': [...], 'b': [...]}; every other product is of class C. """
        values = sorted(self._product_values().items(), key=lambda item: (-item[1], item[0].id))
        total = sum(value for _product, value in values)
        if not total:
            raise UserError(self.env._(
                "There is no value to rank the products by: check their cost, or choose the other basis."))
        classes = {'a': [], 'b': []}
        reached = 0.0
        for product, value in values:
            if not value:
                break
            for name, limit in ABC_LIMITS:
                if reached < limit * total:
                    classes[name].append(product.id)
                    break
            reached += value
        return classes

    def _quant_domain(self):
        self.ensure_one()
        domain = (
            Domain('location_id', 'child_of', self.location_id.id)
            & Domain('location_id.usage', 'in', ('internal', 'transit'))
            & Domain('company_id', '=', self.company_id.id)
            & Domain('quantity', '!=', 0)
            & Domain('inventory_quantity_set', '=', False)
            & Domain('om_count_list_id', '=', False))
        if self.category_ids:
            domain &= Domain('product_id.categ_id', 'child_of', self.category_ids.ids)
        if self.abc_class == 'c':
            classes = self._abc_products()
            domain &= Domain('product_id', 'not in', classes['a'] + classes['b'])
        elif self.abc_class:
            domain &= Domain('product_id', 'in', self._abc_products()[self.abc_class])
        return domain

    def _search_quants(self):
        """ The stock lines of the filters, due first. The last count date is not searchable: never counted is
        filtered on the lines found. """
        self.ensure_one()
        order = 'inventory_date, location_id, product_id, id'
        limit = self.max_lines or None
        Quant = self.env['stock.quant']
        if not self.never_counted:
            return Quant.search(self._quant_domain(), order=order, limit=limit)
        return Quant.search(self._quant_domain(), order=order).filtered(lambda quant: not quant.last_count_date)[:limit]

    def _check_manager(self):
        if not self.env.user.has_group('stock.group_stock_manager'):
            raise UserError(self.env._("Only an inventory administrator can prepare count lists."))

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def action_open(self):
        """ Take the stock lines of the filters in the list. """
        self._check_manager()
        for count_list in self.filtered(lambda rec: rec.state == 'draft'):
            quants = count_list._search_quants()
            if not quants:
                raise UserError(self.env._(
                    "Nothing to count with these filters. Lines already counted or in another list are left out."))
            vals = {'om_count_list_id': count_list.id, 'inventory_date': count_list.date}
            if len(count_list.user_ids) == 1:
                vals['user_id'] = count_list.user_ids.id
            quants.with_context(inventory_mode=True).write(vals)
            count_list.state = 'open'
        return True

    def action_cancel(self):
        """ Give the lines back; what was counted and not applied is dropped. """
        self._check_manager()
        for count_list in self.filtered(lambda rec: rec.state in ('draft', 'open')):
            quants = count_list.quant_ids.with_context(inventory_mode=True)
            quants.action_clear_inventory_quantity()
            quants.write({'om_count_list_id': False})
            count_list.state = 'cancel'
        return True

    def action_draft(self):
        self._check_manager()
        self.filtered(lambda rec: rec.state == 'cancel').state = 'draft'
        return True

    def action_view_lines(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'stock.quant',
            'view_mode': 'list',
            'views': [(self.env.ref('stock.view_stock_quant_tree_inventory_editable').id, 'list')],
            'domain': [('om_count_list_id', '=', self.id)],
            'context': {'inventory_mode': True, 'create': False},
        }

    def action_count(self):
        """ The list in the Barcode app. """
        self.ensure_one()
        action = self.env['ir.actions.client']._for_xml_id('om_stock_barcode.action_om_stock_barcode')
        action['params'] = {'count_list_id': self.id}
        return action

    # ------------------------------------------------------------------
    # From the count
    # ------------------------------------------------------------------

    def _register_applied(self, lines, differences):
        """ Lines of the list went into stock; the list is done with its last line. """
        self.ensure_one()
        self.applied_count += lines
        self.applied_diff_count += differences
        self._close_without_lines()

    def _close_without_lines(self):
        """ An open list is done once nothing is left to count: applied, or not in stock anymore. """
        open_lists = self.filtered(lambda count_list: count_list.state == 'open')
        if open_lists:
            groups = self.env['stock.quant'].sudo()._read_group(
                [('om_count_list_id', 'in', open_lists.ids)], ['om_count_list_id'])
            open_lists.filtered(lambda count_list: (count_list,) not in groups).state = 'done'
