from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


class OmL10nHuNavAsk(models.TransientModel):
    _name = 'om.l10n.hu.nav.ask'
    _description = 'Ask NAV for Vendor Invoices'

    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        domain="[('account_fiscal_country_id.code', '=', 'HU')]")
    date_from = fields.Date(string='Invoice Dates', required=True, default=lambda self: self._default_date_from())
    date_to = fields.Date(string='To', required=True, default=fields.Date.context_today)

    @api.model
    def _default_date_from(self):
        """The start of the quarter before: the last one to file."""
        today = fields.Date.context_today(self)
        return today.replace(day=1) - relativedelta(months=(today.month - 1) % 3 + 3)

    def action_ask(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(self.env._("The first date is after the last one."))
        if self.date_to > self.date_from + relativedelta(years=1):
            raise UserError(self.env._("Ask for one year at most at a time."))
        self.env['om.l10n.hu.nav.invoice']._hu_fetch(self.company_id, self.date_from, self.date_to)
        action = self.env['ir.actions.client']._for_xml_id('om_l10n_hu_nav_check.action_nav_vendor_check')
        action['context'] = {
            'om_report_model': 'om.l10n.hu.nav.vendor.check', 'om_report_app': 'accounting', 'om_options': {
                'date_preset': 'custom', 'date_from': str(self.date_from), 'date_to': str(self.date_to)}}
        return action
