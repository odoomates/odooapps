from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, Command, _
from odoo.exceptions import UserError, ValidationError


class AccountMove(models.Model):
    _inherit = 'account.move'

    asset_ids = fields.One2many(
        'account.asset.asset', 'invoice_id', string="Assets"
    )
    asset_count = fields.Integer(
        compute='_compute_asset_count', string='# Assets', groups='account.group_account_invoice')

    @api.depends('asset_ids')
    def _compute_asset_count(self):
        for move in self:
            move.asset_count = len(move.asset_ids)

    has_assets_to_cancel = fields.Boolean(
        compute='_compute_has_assets_to_cancel',
        groups='account.group_account_invoice',
    )

    @api.depends('asset_ids', 'asset_ids.state')
    def _compute_has_assets_to_cancel(self):
        for move in self:
            move.has_assets_to_cancel = any(
                asset.state in ('draft', 'open', 'paused')
                for asset in move.asset_ids
            )

    def action_view_assets(self):
        self.ensure_one()
        return self.asset_ids._get_assets_action(_('Assets of %s', self.name))

    def button_draft(self):
        for move in self:
            closed_assets = move.asset_ids.filtered(lambda a: a.state == 'close')
            if closed_assets:
                raise ValidationError(_(
                    'You cannot reset to draft an entry whose assets are closed, sold or disposed: %s',
                    ', '.join(closed_assets.mapped('name'))))
            # the assets are created again when the entry is posted again
            running_assets = move.asset_ids.filtered(lambda a: a.state in ('open', 'paused'))
            for asset in running_assets:
                asset.sudo().set_to_cancelled()
                asset.sudo().message_post(body=_("Vendor bill reset to draft."))
            move.asset_ids.filtered(lambda a: a.state == 'draft').sudo().unlink()
        return super().button_draft()

    def button_cancel(self):
        res = super().button_cancel()
        assets = self.env['account.asset.asset'].sudo().search(
            [('invoice_id', 'in', self.ids)])
        if assets:
            assets.sudo().write({'active': False})
            for asset in assets:
                asset.sudo().message_post(body=_("Vendor bill cancelled."))
        return res

    def _post(self, soft=True):
        # not action_post: the entries posted automatically on their date, and the recurring
        # ones, are posted by _post only and create their assets too
        for bill in self.filtered(lambda m: m.move_type in ('in_invoice', 'in_refund')):
            bill.invoice_line_ids.filtered(lambda line: not line.asset_category_id)._set_bill_asset_category()
        self.filtered(lambda m: m.move_type == 'out_invoice').invoice_line_ids._set_revenue_category_account()
        posted = super()._post(soft=soft)
        context = dict(self.env.context)
        context.pop('default_type', None)
        # a vendor refund of an asset creates a negative asset, depreciated the other way round; the customer credit
        # notes keep the category of the reversed lines but do not create deferred revenues
        for inv in posted.filtered(lambda m: m.move_type in ('in_invoice', 'out_invoice', 'in_refund')):
            lines = inv.invoice_line_ids
            if inv.move_type == 'in_refund':
                lines = lines.filtered(lambda line: line.asset_category_id.type == 'purchase')
            for mv_line in lines:
                mv_line.with_context(context).asset_create()
        return posted


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    asset_category_id = fields.Many2one(
        'account.asset.category', string='Asset Category'
    )
    asset_start_date = fields.Date(
        string='Asset Start Date', compute='_get_asset_date',
        readonly=True, store=True
    )
    asset_end_date = fields.Date(
        string='Asset End Date', compute='_get_asset_date',
        readonly=True, store=True
    )
    asset_mrr = fields.Float(
        string='Monthly Recurring Revenue', compute='_get_asset_date',
        readonly=True, store=True
    )

    @api.depends('asset_category_id', 'move_id.invoice_date', 'balance')
    def _get_asset_date(self):
        for rec in self:
            rec.asset_mrr = 0
            rec.asset_start_date = False
            rec.asset_end_date = False
            cat = rec.asset_category_id
            if cat:
                if cat.method_time == 'rate' and cat.method_rate > 0:
                    # a yearly rate: 20% a year is a life of 5 years
                    months = max(round(1200 / cat.method_rate), 1)
                elif cat.method_number == 0 or cat.method_period == 0:
                    raise UserError(_('The number of depreciations or the period length of '
                                      'your asset category cannot be 0.'))
                else:
                    months = cat.method_number * cat.method_period
                if rec.move_id.move_type in ['out_invoice', 'out_refund']:
                    # the amount booked in the company currency, at the rate of the invoice
                    rec.asset_mrr = abs(rec.balance) / months
                if rec.move_id.invoice_date:
                    start_date = rec.move_id.invoice_date.replace(day=1)
                    end_date = (start_date + relativedelta(months=months, days=-1))
                    rec.asset_start_date = start_date
                    rec.asset_end_date = end_date

    def _set_bill_asset_category(self):
        """ Give the vendor bill lines booked on the asset account of a category creating its assets
        from bills the category of that account. """
        Category = self.env['account.asset.category']
        for line in self:
            if line.display_type == 'product' and line.account_id:
                # the category set on the account in the chart of accounts, else the category creating its assets
                # from the bills booked on that account
                category = line.account_id.with_company(line.company_id).asset_category_id \
                    or Category._get_bill_categories(line.account_id, line.company_id)
                if len(category) == 1:
                    line.asset_category_id = category

    def _set_revenue_category_account(self):
        """ Book the customer invoice lines of a revenue recognition category on the account of the category, as
        the form does, also the lines made by code, imported or invoiced from a sales order: the category recognises
        their revenue from that account, period by period. Left on a revenue account, the revenue would be booked
        by the invoice and recognised again by the category. """
        for line in self:
            category = line.asset_category_id
            if line.display_type == 'product' and category.type == 'sale' \
                    and line.account_id != category.account_asset_id:
                line.account_id = category.account_asset_id

    def _get_asset_capitalized_tax(self):
        """ :return: the taxes of the line booked on its own account, e.g. a tax that cannot be recovered and whose
        repartition has no account: they are part of the cost of the asset. In company currency, signed like the line.
        A tax line shared by several lines is split by their amounts. """
        self.ensure_one()
        move = self.move_id
        amount = 0.0
        tax_lines = move.line_ids.filtered(
            lambda line: line.tax_line_id and line.account_id == self.account_id and line.display_type == 'tax')
        for tax_line in tax_lines:
            bases = move.line_ids.filtered(
                lambda line: line.display_type == 'product' and line.account_id == self.account_id
                and tax_line.tax_line_id in line.tax_ids.flatten_taxes_hierarchy())
            total = sum(bases.mapped('balance'))
            if self in bases and not move.company_currency_id.is_zero(total):
                amount += tax_line.balance * self.balance / total
        return move.company_currency_id.round(amount)

    def _get_asset_creation(self):
        """ :return: (confirm, per unit) of the assets of the line: as the account of the line says when its category
        comes from the chart of accounts, as its category says otherwise """
        self.ensure_one()
        category = self.asset_category_id
        account_category, confirm, per_unit = self.account_id.with_company(self.company_id)._get_asset_setup()
        if account_category and account_category == category and self.move_id.move_type in ('in_invoice', 'in_refund'):
            return confirm, per_unit
        return category.open_asset, category.asset_per_unit

    def _prepare_asset_vals(self):
        """ :return: list of values of the assets created by the line, one per unit when the category says so; a
        vendor refund creates negative assets """
        self.ensure_one()
        move = self.move_id
        category = self.asset_category_id
        date = move.invoice_date or move.date
        currency = move.company_currency_id
        # the amount booked on the asset account, in the company currency at the rate of the bill (which the user
        # may have changed), not the amount converted again at the rate of the day, with the taxes booked on it
        sign = -1 if move.move_type == 'in_refund' else 1
        price_subtotal = sign * currency.round(abs(self.balance + self._get_asset_capitalized_tax()))
        base_vals = {
            # the label holds the product and its description, the name of the line only the description
            'name': self.label or category.name,
            # the first line of the label: the product, without its description
            'code': (self.label or '').split('\n')[0].strip() or False,
            'category_id': category.id,
            'value': price_subtotal,
            'partner_id': move.partner_id.id,
            'company_id': move.company_id.id,
            'currency_id': currency.id,
            'date': date,
            'invoice_id': move.id,
            'original_move_line_ids': [Command.set(self.ids)],
        }
        refunded = self.env['account.asset.asset']
        if sign < 0:
            # the assets of the refunded bill line: one per unit when the bill created one per unit
            refunded = move.reversed_entry_id.asset_ids.filtered(
                lambda asset: asset.category_id == category and asset.value > 0).sorted('id')
            base_vals.update({
                'name': _('Refund: %s', base_vals['name']),
                'refunded_asset_id': refunded[:1].id,
            })
        base_vals.update(self.env['account.asset.asset'].onchange_category_id_values(category.id)['value'])
        if self.analytic_distribution:
            # the analytic of the bill line goes to the asset and its depreciation, before the one of the category
            base_vals['analytic_distribution'] = self.analytic_distribution
        base_vals['salvage_value'] = category._get_salvage_value(price_subtotal)
        units = self.quantity
        if category.type != 'purchase' or not self._get_asset_creation()[1] or units <= 1 or units != int(units):
            return [base_vals]
        units = int(units)
        unit_value = currency.round(price_subtotal / units)
        vals_list = []
        for index in range(units):
            # the last asset takes the rounding difference
            value = unit_value if index < units - 1 else currency.round(price_subtotal - unit_value * (units - 1))
            vals_list.append({
                **base_vals,
                'name': _('%(name)s (%(index)s/%(count)s)', name=base_vals['name'], index=index + 1, count=units),
                'value': value,
                'salvage_value': category._get_salvage_value(value),
                **({'refunded_asset_id': refunded[index].id} if len(refunded) == units else {}),
            })
        return vals_list

    def asset_create(self):
        for line in self.filtered('asset_category_id'):
            # the users posting bills cannot confirm assets
            assets = self.env['account.asset.asset'].sudo().create(line._prepare_asset_vals())
            for asset in assets:
                if asset.date_first_depreciation == 'manual':
                    asset.first_depreciation_manual_date = asset.date
            if line._get_asset_creation()[0]:
                assets.validate()
        return True

    @api.onchange('account_id')
    def _onchange_account_asset_category(self):
        for line in self:
            if line.move_id.move_type in ('in_invoice', 'in_refund') and not line.asset_category_id:
                line._set_bill_asset_category()

    @api.onchange('asset_category_id', 'product_uom_id')
    def onchange_asset_category_id(self):
        if self.move_id.move_type == 'out_invoice' and self.asset_category_id:
            self.account_id = self.asset_category_id.account_asset_id.id
        elif self.move_id.move_type in ('in_invoice', 'in_refund') and self.asset_category_id:
            self.account_id = self.asset_category_id.account_asset_id.id

    @api.onchange('product_id')
    def _inverse_product_id(self):
        res = super()._inverse_product_id()
        for rec in self:
            if rec.product_id:
                if rec.move_id.move_type == 'out_invoice':
                    rec.asset_category_id = rec.product_id.product_tmpl_id.deferred_revenue_category_id.id
                elif rec.move_id.move_type in ('in_invoice', 'in_refund'):
                    rec.asset_category_id = rec.product_id.product_tmpl_id.asset_category_id.id
