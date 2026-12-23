from odoo import api, fields, models
from odoo.exceptions import UserError


class OmCostSheetQuote(models.TransientModel):
    _name = 'om.cost.sheet.quote'
    _description = "Quotation of a Cost Sheet"
    _check_company_auto = True

    sheet_id = fields.Many2one('om.cost.sheet', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='sheet_id.company_id')
    currency_id = fields.Many2one(related='sheet_id.currency_id')
    partner_id = fields.Many2one(
        'res.partner', string="Customer", compute='_compute_partner_id', store=True, readonly=False,
        precompute=True, required=True, check_company=True)
    order_id = fields.Many2one(
        'sale.order', string="Add to Quotation", check_company=True,
        domain="[('partner_id', '=', partner_id), ('state', 'in', ('draft', 'sent'))]",
        help="Empty makes a new quotation.")
    has_breaks = fields.Boolean(compute='_compute_has_breaks')
    break_id = fields.Many2one(
        'om.cost.sheet.break', string="Quantity Break", domain="[('sheet_id', '=', sheet_id)]",
        help="Empty takes the quantity of the cost sheet.")
    quantity = fields.Float(compute='_compute_price', digits='Product Unit')
    price_unit = fields.Float(string="Price per Unit", compute='_compute_price', digits='Product Price')
    amount_price = fields.Monetary(string="Total Price", compute='_compute_price')

    @api.depends('sheet_id')
    def _compute_partner_id(self):
        for wizard in self:
            wizard.partner_id = wizard.sheet_id.partner_id

    @api.depends('sheet_id')
    def _compute_has_breaks(self):
        for wizard in self:
            wizard.has_breaks = bool(wizard.sheet_id.break_ids)

    @api.depends('sheet_id', 'break_id')
    def _compute_price(self):
        for wizard in self:
            source = wizard.break_id or wizard.sheet_id
            wizard.quantity = source.quantity
            wizard.price_unit = source.price_unit
            wizard.amount_price = source.amount_price

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.order_id.partner_id != self.partner_id:
            self.order_id = False

    def action_create(self):
        self.ensure_one()
        sheet = self.sheet_id
        if sheet.state != 'approved':
            raise UserError(self.env._("Confirm the cost sheet first."))
        if not sheet.product_id:
            raise UserError(self.env._("Set the product of the cost sheet, it is needed on the quotation."))
        if self.break_id and self.break_id.sheet_id != sheet:
            raise UserError(self.env._("This quantity is not one of the cost sheet."))
        order = self.order_id
        if order and (order.state not in ('draft', 'sent') or order.partner_id != self.partner_id):
            raise UserError(self.env._("Choose a quotation of this customer that is not confirmed."))
        if not order:
            order = self.env['sale.order'].with_company(sheet.company_id).create({
                'partner_id': self.partner_id.id, 'company_id': sheet.company_id.id})
        self._create_line(order)
        if not sheet.partner_id:
            sheet.partner_id = self.partner_id
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'res_id': order.id,
        }

    def _create_line(self, order):
        sheet, source = self.sheet_id, self.break_id or self.sheet_id
        line = self.env['sale.order.line'].create({
            'order_id': order.id,
            'product_id': sheet.product_id.id,
            'product_uom_id': sheet.product_uom_id.id,
            'product_uom_qty': source.quantity,
            'name': sheet.title,
            'om_cost_sheet_id': sheet.id,
        })
        values = {'price_unit': self._to_order_price(line, source.price_unit), 'discount': 0.0}
        # the unit cost of the margins on the quotation, when they are in use
        if 'purchase_price' in line._fields:
            values['purchase_price'] = self._to_order_currency(order, source.amount_cost / source.quantity)
        line.write(values)
        return line

    def _to_order_currency(self, order, amount):
        return self.currency_id._convert(
            amount, order.currency_id, order.company_id, order.date_order or fields.Date.context_today(self),
            round=False)

    def _to_order_price(self, line, price):
        """ :return: `price` (without taxes) in the currency of the quotation, with the taxes its prices include """
        price = self._to_order_currency(line.order_id, price)
        taxes = line.tax_ids.flatten_taxes_hierarchy()
        mode = line.document_tax_mode
        included = taxes.filtered(lambda tax: tax._is_price_included(document_tax_mode=mode))
        if included:
            details = line.tax_ids._get_tax_details(
                price, 1.0, rounding_method='round_globally', product=line.product_id,
                product_uom=line.product_uom_id, document_tax_mode=mode, special_mode='total_excluded')
            price += sum(data['tax_amount'] for data in details['taxes_data'] if data['tax'] in included)
        return price
