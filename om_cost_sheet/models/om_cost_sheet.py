from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare, float_round

COST_TYPES = [
    ('material', "Material"),
    ('labour', "Labour"),
    ('machine', "Machine"),
    ('subcontract', "Subcontracting"),
    ('other', "Other"),
]
# set by the buttons, never by who writes on the sheet
PROTECTED_FIELDS = {'state', 'revision', 'root_id', 'approved_uid'}
# what the approval is about
LOCKED_FIELDS = {
    'line_ids', 'overhead_ids', 'break_ids', 'quantity', 'product_id', 'product_uom_id', 'company_id', 'price_method',
    'price_rate', 'price_fixed', 'is_template', 'template_id',
}


class OmCostSheet(models.Model):
    _name = 'om.cost.sheet'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Cost Sheet"
    _order = 'id desc'
    _rec_names_search = ('name', 'title', 'partner_id')
    _check_company_auto = True

    name = fields.Char(string="Number", readonly=True, copy=False, index='trigram')
    title = fields.Char(required=True, tracking=True, help="What is priced. It is the description on the quotation.")
    active = fields.Boolean(default=True, copy=False)
    is_template = fields.Boolean(string="Template")
    template_id = fields.Many2one(
        'om.cost.sheet', string="Based on Template", domain="[('is_template', '=', True)]", check_company=True,
        copy=False, help="Replaces the lines, the overheads and the price by those of the template.")
    state = fields.Selection([
        ('draft', "Draft"),
        ('to_approve', "To Approve"),
        ('approved', "Approved"),
        ('superseded', "Superseded"),
        ('cancel', "Cancelled"),
    ], string="Status", default='draft', required=True, readonly=True, copy=False, tracking=True, index=True)
    revision = fields.Integer(default=1, readonly=True, copy=False)
    root_id = fields.Many2one(
        'om.cost.sheet', string="First Revision", readonly=True, copy=False, index='btree_not_null',
        ondelete='restrict')
    revision_count = fields.Integer(compute='_compute_revision_count')
    approved_uid = fields.Many2one('res.users', string="Approved By", readonly=True, copy=False)

    partner_id = fields.Many2one('res.partner', string="Customer", check_company=True, tracking=True, index=True)
    user_id = fields.Many2one(
        'res.users', string="Responsible", default=lambda self: self.env.user, domain="[('share', '=', False)]",
        tracking=True)
    date = fields.Date(default=fields.Date.context_today, required=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    product_id = fields.Many2one(
        'product.product', domain="[('sale_ok', '=', True)]", check_company=True, index=True,
        help="The product sold. It is needed for the quotation only.")
    quantity = fields.Float(default=1.0, required=True, digits='Product Unit', tracking=True)
    product_uom_id = fields.Many2one(
        'uom.uom', string="Unit", compute='_compute_product_uom_id', store=True, readonly=False, precompute=True,
        required=True)
    note = fields.Html(string="Internal Notes")

    line_ids = fields.One2many('om.cost.sheet.line', 'sheet_id', string="Costs", copy=True)
    overhead_ids = fields.One2many('om.cost.sheet.overhead', 'sheet_id', string="Overheads", copy=True)
    break_ids = fields.One2many('om.cost.sheet.break', 'sheet_id', string="Quantity Breaks", copy=True)

    amount_material = fields.Monetary(string="Material", compute='_compute_amounts', store=True)
    amount_labour = fields.Monetary(string="Labour", compute='_compute_amounts', store=True)
    amount_machine = fields.Monetary(string="Machine", compute='_compute_amounts', store=True)
    amount_subcontract = fields.Monetary(string="Subcontracting", compute='_compute_amounts', store=True)
    amount_other = fields.Monetary(string="Other Costs", compute='_compute_amounts', store=True)
    amount_direct = fields.Monetary(string="Direct Cost", compute='_compute_amounts', store=True)
    amount_overhead = fields.Monetary(string="Overheads Cost", compute='_compute_amounts', store=True)
    amount_cost = fields.Monetary(string="Total Cost", compute='_compute_amounts', store=True, tracking=True)
    unit_cost = fields.Float(
        string="Cost per Unit", compute='_compute_amounts', store=True, digits='Product Price', aggregator='avg')

    price_method = fields.Selection([
        ('markup', "Markup on Cost"),
        ('margin', "Margin on Price"),
        ('fixed', "Fixed Price"),
    ], string="Selling Price", default='markup', required=True,
        help="Markup on Cost: 25% on a cost of 100 is a price of 125.\n"
             "Margin on Price: 20% on a cost of 100 is a price of 125, 20% of which is the margin.\n"
             "Fixed Price: you enter the price, the margin follows.")
    price_rate = fields.Float(string="Rate (%)", default=25.0)
    price_fixed = fields.Float(string="Fixed Price per Unit", digits='Product Price', help="Without taxes.")
    price_unit = fields.Float(
        string="Price per Unit", compute='_compute_price_unit', store=True, digits='Product Price',
        aggregator='avg', tracking=True, help="Without taxes.")
    amount_price = fields.Monetary(string="Total Price", compute='_compute_margin', store=True)
    margin = fields.Monetary(compute='_compute_margin', store=True)
    margin_percent = fields.Float(
        string="Margin (%)", compute='_compute_margin', store=True, aggregator='avg', help="In % of the price.")
    markup_percent = fields.Float(
        string="Markup (%)", compute='_compute_margin', store=True, aggregator='avg', help="In % of the cost.")
    is_below_minimum = fields.Boolean(compute='_compute_is_below_minimum')
    order_count = fields.Integer(string="Quotations", compute='_compute_order_count')

    _check_quantity = models.Constraint('CHECK(quantity > 0)', "The quantity of a cost sheet must be positive.")

    @api.depends('name', 'title', 'revision', 'is_template')
    def _compute_display_name(self):
        for sheet in self:
            if sheet.is_template or not sheet.name:
                sheet.display_name = sheet.title
            elif sheet.revision > 1:
                sheet.display_name = self.env._(
                    "%(number)s rev. %(revision)s: %(title)s", number=sheet.name, revision=sheet.revision,
                    title=sheet.title)
            else:
                sheet.display_name = f"{sheet.name}: {sheet.title}"

    @api.depends('product_id')
    def _compute_product_uom_id(self):
        unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        for sheet in self:
            sheet.product_uom_id = sheet.product_id.uom_id or sheet.product_uom_id or unit

    def _costs_at(self, quantity):
        """ The costs of the sheet for `quantity`.

        :return: {cost type: amount, 'direct', 'overhead', 'cost': amount, 'labour_hours', 'machine_hours': hours,
            'overheads': {overhead line: amount}} """
        self.ensure_one()
        currency = self.currency_id or self.env.company.currency_id
        costs = defaultdict(float)
        for line in self.line_ids:
            amount = line._amount_at(quantity)
            costs['direct'] += amount
            for key in line._cost_keys():
                costs[key] += amount
            if line.cost_type in ('labour', 'machine'):
                costs[f'{line.cost_type}_hours'] += line._hours_at(quantity)
        overheads = {}
        for overhead in self.overhead_ids.sorted(lambda line: (line.sequence, line._origin.id or float('inf'))):
            amount = overheads[overhead] = currency.round(overhead._amount_for(costs, quantity))
            costs['overhead'] += amount
        costs['cost'] = costs['direct'] + costs['overhead']
        costs['overheads'] = overheads
        return costs

    def _price_for(self, unit_cost, fixed_price):
        """ :return: the price of a unit that costs `unit_cost`, `fixed_price` when the prices are entered """
        self.ensure_one()
        if self.price_method == 'fixed':
            return fixed_price
        if self.price_method == 'margin':
            price = unit_cost / (1 - self.price_rate / 100) if self.price_rate < 100 else 0.0
        else:
            price = unit_cost * (1 + self.price_rate / 100)
        return float_round(price, precision_digits=self.env['decimal.precision'].precision_get('Product Price'))

    @api.depends(
        'quantity', 'company_id', 'line_ids.subtotal', 'line_ids.cost_type', 'line_ids.product_uom_id',
        'line_ids.quantity', 'line_ids.basis', 'line_ids.batch_size', 'line_ids.wastage', 'overhead_ids.sequence',
        'overhead_ids.method', 'overhead_ids.base', 'overhead_ids.rate')
    def _compute_amounts(self):
        for sheet in self:
            costs = sheet._costs_at(sheet.quantity)
            for key in ('material', 'labour', 'machine', 'subcontract', 'other', 'direct', 'overhead', 'cost'):
                sheet[f'amount_{key}'] = costs[key]
            sheet.unit_cost = costs['cost'] / sheet.quantity if sheet.quantity else 0.0

    @api.depends('amount_cost', 'quantity', 'price_method', 'price_rate', 'price_fixed')
    def _compute_price_unit(self):
        for sheet in self:
            sheet.price_unit = sheet._price_for(
                sheet.amount_cost / sheet.quantity if sheet.quantity else 0.0, sheet.price_fixed)

    @api.depends('price_unit', 'quantity', 'amount_cost')
    def _compute_margin(self):
        for sheet in self:
            sheet.amount_price = sheet.price_unit * sheet.quantity
            sheet.margin = sheet.amount_price - sheet.amount_cost
            sheet.margin_percent = sheet.margin / sheet.amount_price * 100 if sheet.amount_price else 0.0
            sheet.markup_percent = sheet.margin / sheet.amount_cost * 100 if sheet.amount_cost else 0.0

    @api.depends('margin', 'margin_percent', 'break_ids.margin_percent', 'company_id.om_cost_sheet_min_margin')
    def _compute_is_below_minimum(self):
        for sheet in self:
            minimum = sheet.company_id.sudo().om_cost_sheet_min_margin
            sheet.is_below_minimum = any(
                record.margin < 0 or float_compare(record.margin_percent, minimum, precision_digits=2) < 0
                for record in [sheet, *sheet.break_ids])

    def _compute_order_count(self):
        counts = dict(self.env['sale.order.line']._read_group(
            [('om_cost_sheet_id', 'in', self.ids)], ['om_cost_sheet_id'], ['order_id:count_distinct']))
        for sheet in self:
            sheet.order_count = counts.get(sheet, 0)

    def _compute_revision_count(self):
        for sheet in self:
            sheet.revision_count = len(sheet._get_revisions())

    @api.constrains('price_method', 'price_rate')
    def _check_price_rate(self):
        for sheet in self:
            if sheet.price_method != 'fixed' and sheet.price_rate < 0:
                raise ValidationError(self.env._("The markup or the margin cannot be negative."))
            if sheet.price_method == 'margin' and sheet.price_rate >= 100:
                raise ValidationError(self.env._("A margin on the price is lower than 100%."))

    @api.constrains('product_id', 'product_uom_id')
    def _check_product_uom_id(self):
        for sheet in self:
            if sheet.product_id and not sheet.product_uom_id._has_common_reference(sheet.product_id.uom_id):
                raise ValidationError(self.env._(
                    "%(product)s cannot be sold in %(unit)s.", product=sheet.product_id.display_name,
                    unit=sheet.product_uom_id.name))

    @api.onchange('price_method')
    def _onchange_price_method(self):
        if self.price_method == 'fixed' and not self.price_fixed:
            self.price_fixed = self._origin.price_unit

    @api.onchange('template_id')
    def _onchange_template_id(self):
        if self.template_id:
            self.update({'line_ids': [(5,)], 'overhead_ids': [(5,)], 'break_ids': [(5,)]})
            self.update(self.template_id._template_values())
            self.title = self.title or self.template_id.title

    def _template_values(self):
        """ :return: the values a sheet takes from this template """
        self.ensure_one()
        values = {
            name: [(0, 0, data) for data in self[name].with_context(om_cost_sheet_copy=True).copy_data()]
            for name in ('line_ids', 'overhead_ids', 'break_ids')
        }
        for commands in values.values():
            for command in commands:
                command[2].pop('sheet_id', None)
        values.update(price_method=self.price_method, price_rate=self.price_rate, price_fixed=self.price_fixed)
        return values

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not self.env.su:
                for name in PROTECTED_FIELDS:
                    vals.pop(name, None)
            if not vals.get('is_template', self.env.context.get('default_is_template')) and not vals.get('name'):
                company = vals.get('company_id') or self.env.company.id
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('om.cost.sheet')
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and PROTECTED_FIELDS & vals.keys():
            raise UserError(self.env._("Use the buttons of the cost sheet to change its status."))
        if LOCKED_FIELDS & vals.keys():
            self._check_open()
        res = super().write(vals)
        if 'is_template' in vals and not vals['is_template']:
            for sheet in self.filtered(lambda sheet: not sheet.name):
                sheet.name = self.env['ir.sequence'].with_company(sheet.company_id).next_by_code('om.cost.sheet')
        return res

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        if 'title' in (default or {}) or self.env.context.get('om_cost_sheet_copy'):
            return vals_list
        return [
            dict(vals, title=self.env._("%s (copy)", sheet.title)) for sheet, vals in zip(self, vals_list, strict=True)]

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        if any(sheet.state not in ('draft', 'cancel') for sheet in self):
            raise UserError(self.env._("Cancel a cost sheet before you delete it."))
        if self.env['sale.order.line'].sudo().search_count([('om_cost_sheet_id', 'in', self.ids)], limit=1):
            raise UserError(self.env._("A cost sheet with a quotation cannot be deleted."))

    def _check_open(self):
        if any(sheet.state != 'draft' for sheet in self):
            raise UserError(self.env._(
                "Only a draft cost sheet can be changed. Set it to draft, or make a new revision."))

    def _check_approver(self):
        if not self.env.su and not self.env.user.has_group('om_cost_sheet.group_cost_sheet_manager'):
            raise AccessError(self.env._("Only an administrator of the cost sheets can do this."))

    def _get_revisions(self):
        self.ensure_one()
        root = self.root_id or self
        if not root.id:
            return self
        return self.with_context(active_test=False).search(
            ['|', ('id', '=', root.id), ('root_id', '=', root.id)], order='revision')

    # === actions ===

    def action_confirm(self):
        for sheet in self:
            if sheet.state != 'draft' or sheet.is_template:
                raise UserError(self.env._("Only a draft cost sheet can be confirmed."))
            if not sheet.line_ids:
                raise UserError(self.env._("Add the costs first."))
            if not sheet.price_unit:
                raise UserError(self.env._("The selling price is zero."))
            if sheet.is_below_minimum and not self.env.user.has_group('om_cost_sheet.group_cost_sheet_manager'):
                sheet.sudo().state = 'to_approve'
                approver = sheet.company_id.sudo().om_cost_sheet_approver_id
                if approver:
                    sheet.activity_schedule(
                        'mail.mail_activity_data_todo', user_id=approver.id,
                        summary=self.env._("Cost sheet to approve"))
            else:
                sheet._approve()

    def _approve(self):
        self.sudo().write({'state': 'approved', 'approved_uid': self.env.uid})
        self.activity_feedback(['mail.mail_activity_data_todo'])

    def action_approve(self):
        self._check_approver()
        if any(sheet.state != 'to_approve' for sheet in self):
            raise UserError(self.env._("This cost sheet does not wait for an approval."))
        self._approve()

    def action_refuse(self):
        self._check_approver()
        if any(sheet.state != 'to_approve' for sheet in self):
            raise UserError(self.env._("This cost sheet does not wait for an approval."))
        self.sudo().state = 'draft'
        self.activity_feedback(['mail.mail_activity_data_todo'])
        for sheet in self:
            sheet.message_post(
                body=self.env._("The price was refused."), partner_ids=sheet.user_id.partner_id.ids,
                subtype_xmlid='mail.mt_note')

    def action_draft(self):
        for sheet in self:
            if sheet.state == 'superseded':
                raise UserError(self.env._("A newer revision replaces this one."))
            if self.env['sale.order.line'].sudo().search_count([('om_cost_sheet_id', '=', sheet.id)], limit=1):
                raise UserError(self.env._("This cost sheet has a quotation: make a new revision."))
        self.sudo().write({'state': 'draft', 'approved_uid': False})

    def action_cancel(self):
        if any(sheet.state == 'superseded' for sheet in self):
            raise UserError(self.env._("A newer revision replaces this one."))
        self.sudo().state = 'cancel'

    def action_new_revision(self):
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(self.env._("Only an approved cost sheet gets a new revision."))
        revision = self.with_context(om_cost_sheet_copy=True).copy({'name': self.name, 'title': self.title})
        revision.sudo().write({'revision': self.revision + 1, 'root_id': (self.root_id or self).id})
        self.sudo().write({'state': 'superseded', 'active': False})
        return self._open(revision)

    def action_update_costs(self):
        """ Take the costs of the products as they are now """
        self._check_open()
        for line in self.line_ids:
            cost = line._get_current_cost()
            if cost is not None:
                line.cost_unit = cost

    def action_save_template(self):
        self.ensure_one()
        return self._open(self.copy({
            'is_template': True, 'partner_id': False, 'title': self.env._("%s (template)", self.title)}))

    def action_use_template(self):
        self.ensure_one()
        return self._open(self.with_context(om_cost_sheet_copy=True).copy({'is_template': False}))

    def action_quote(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Create Quotation"),
            'res_model': 'om.cost.sheet.quote',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_sheet_id': self.id},
        }

    def action_view_orders(self):
        self.ensure_one()
        orders = self.env['sale.order.line'].search([('om_cost_sheet_id', '=', self.id)]).order_id
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._("Quotations"),
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', orders.ids)],
        }
        if len(orders) == 1:
            action.update(view_mode='form', res_id=orders.id)
        return action

    def action_view_revisions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Revisions"),
            'res_model': 'om.cost.sheet',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self._get_revisions().ids)],
            'context': {'active_test': False, 'create': False},
        }

    def action_excel(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': f'/om_cost_sheet/xlsx/{self.id}', 'target': 'download'}

    def _open(self, sheet):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'om.cost.sheet',
            'view_mode': 'form',
            'res_id': sheet.id,
        }

    def _get_groups(self):
        """ :return: [(label, lines, amount)] by cost type, for the PDF and the Excel file """
        self.ensure_one()
        lines_by_type = self.line_ids.grouped('cost_type')
        selection = self.env['om.cost.sheet.line']._fields['cost_type']._description_selection(self.env)
        return [
            (label, lines_by_type[key], sum(lines_by_type[key].mapped('subtotal')))
            for key, label in selection if key in lines_by_type]
