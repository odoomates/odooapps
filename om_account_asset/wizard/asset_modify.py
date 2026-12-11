from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import formatLang


class AssetModify(models.TransientModel):
    _name = 'asset.modify'
    _description = 'Modify Asset'

    name = fields.Text(string='Reason', required=True)
    method_number = fields.Integer(string='Number of Depreciation')
    method_period = fields.Integer(string='Period Length')
    method_end = fields.Date(string='Ending date')
    method_rate = fields.Float(string='Depreciation Rate (%)')
    asset_method_time = fields.Char(
        compute='_get_asset_method_time', string='Asset Method Time', readonly=True
    )
    asset_id = fields.Many2one(
        'account.asset.asset', string='Asset', default=lambda self: self.env.context.get('active_id'))
    currency_id = fields.Many2one(related='asset_id.currency_id')
    company_id = fields.Many2one(related='asset_id.company_id')
    change_value = fields.Boolean(
        string='Change the Value',
        help="Re-evaluate the asset on a date: a lower value is recorded by a re-evaluation entry, a higher one "
             "raises its gross value by an entry on its asset account.")
    date = fields.Date(
        string='Date', default=fields.Date.context_today,
        help="The depreciation lines due up to this date are posted before the value changes.")
    value_at_date = fields.Monetary(
        string='Current Depreciable Value', compute='_compute_value_at_date',
        help="Value left to depreciate once the depreciation lines due up to the date are posted.")
    new_depreciable_value = fields.Monetary(
        string='New Depreciable Value', compute='_compute_new_depreciable_value', store=True, readonly=False)
    increase_counterpart_account_id = fields.Many2one(
        'account.account', string='Value Increase Counterpart', check_company=True,
        help="Account credited by the entry increasing the gross value of the asset.")
    is_value_increase = fields.Boolean(compute='_compute_is_value_increase')

    @api.depends('asset_id', 'date')
    def _compute_value_at_date(self):
        for wizard in self:
            asset = wizard.asset_id
            due = asset.depreciation_line_ids.filtered(
                lambda line: not line.move_check and wizard.date and line.depreciation_date <= wizard.date)
            wizard.value_at_date = asset.value_residual - sum(due.mapped('amount'))

    @api.depends('value_at_date')
    def _compute_new_depreciable_value(self):
        for wizard in self:
            wizard.new_depreciable_value = wizard.value_at_date

    @api.depends('value_at_date', 'new_depreciable_value')
    def _compute_is_value_increase(self):
        for wizard in self:
            wizard.is_value_increase = wizard.currency_id.compare_amounts(
                wizard.new_depreciable_value, wizard.value_at_date) > 0

    def _get_asset_method_time(self):
        if self.env.context.get('active_id'):
            asset = self.env['account.asset.asset'].browse(self.env.context.get('active_id'))
            self.asset_method_time = asset.method_time

    @api.model
    def default_get(self, fields):
        res = super(AssetModify, self).default_get(fields)
        asset_id = self.env.context.get('active_id')
        asset = self.env['account.asset.asset'].browse(asset_id)
        if 'name' in fields:
            res.update({'name': asset.name})
        if 'method_number' in fields and asset.method_time == 'number':
            res.update({'method_number': asset.method_number})
        if 'method_period' in fields:
            res.update({'method_period': asset.method_period})
        if 'method_end' in fields and asset.method_time == 'end':
            res.update({'method_end': asset.method_end})
        if 'method_rate' in fields and asset.method_time == 'rate':
            res.update({'method_rate': asset.method_rate})
        if self.env.context.get('active_id'):
            active_asset = self.env['account.asset.asset'].browse(self.env.context.get('active_id'))
            res['asset_method_time'] = active_asset.method_time
        return res

    def modify(self):
        """ Modifies the duration of asset for calculating depreciation
        and maintains the history of old values, in the chatter.
        """
        asset_id = self.env.context.get('active_id', False)
        asset = self.env['account.asset.asset'].browse(asset_id)
        if asset.state == 'paused':
            raise UserError(_('Resume "%s" before modifying its depreciation.', asset.name))
        old_values = {
            'method_number': asset.method_number,
            'method_period': asset.method_period,
            'method_end': asset.method_end,
        }
        if asset.method_time == 'rate':
            old_values['method_rate'] = asset.method_rate
        asset_vals = {'method_period': self.method_period}
        # only write the duration field that matches the asset's own time method:
        # method_number is hidden (and left at 0) for 'end' assets and vice-versa
        if asset.method_time == 'end':
            if not self.method_end:
                raise UserError(_('Set an ending date to modify this asset.'))
            if self.method_end <= asset.date:
                raise UserError(_('The ending date must be after the purchase date of the asset.'))
            asset_vals['method_end'] = self.method_end
        elif asset.method_time == 'rate':
            if self.method_rate <= 0:
                raise UserError(_('The depreciation rate must be greater than 0.'))
            asset_vals['method_rate'] = self.method_rate
        else:
            if self.method_number <= asset.entry_count:
                raise UserError(_('The number of depreciations must be greater than the number of posted or draft entries '
                                  'to allow for complete depreciation of the asset.'))
            asset_vals['method_number'] = self.method_number
        if self.method_period <= 0:
            raise UserError(_('The period length must be greater than 0.'))
        difference = 0.0
        if self.change_value:
            if not self.date:
                raise UserError(_('Set the date of the change of value.'))
            previous_book_value = self.value_at_date + asset.salvage_value
            difference = asset._revaluate(self.date, self.new_depreciable_value,
                                          self.increase_counterpart_account_id)
        asset.write(asset_vals)
        asset.compute_depreciation_board()
        tracked_fields = self.env['account.asset.asset'].fields_get(list(old_values))
        changes, tracking_value_ids = asset._mail_track(tracked_fields, old_values)
        body = self.name
        if not asset.currency_id.is_zero(difference):
            body = _('%(note)s. Book value changed from %(before)s to %(after)s.', note=self.name,
                     before=formatLang(self.env, previous_book_value, currency_obj=asset.currency_id),
                     after=formatLang(self.env, previous_book_value + difference, currency_obj=asset.currency_id))
        if changes or not asset.currency_id.is_zero(difference):
            asset.message_post(subject=_('Depreciation board modified'), body=body, tracking_value_ids=tracking_value_ids)
        return {'type': 'ir.actions.act_window_close'}
