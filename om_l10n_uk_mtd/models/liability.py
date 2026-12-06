from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class OmL10nUkMtdLiability(models.Model):
    """What HMRC says the company owes (liabilities) and has paid (payments) for VAT, as last retrieved."""
    _name = 'om.l10n.uk.mtd.liability'
    _description = 'HMRC VAT Liability or Payment'
    _order = 'kind, date desc, id desc'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, readonly=True, ondelete='cascade')
    currency_id = fields.Many2one(related='company_id.currency_id')
    kind = fields.Selection([('liability', 'Liability'), ('payment', 'Payment')], required=True, readonly=True)
    charge_type = fields.Char(string='Type', readonly=True)
    period_from = fields.Date(string='Period Start', readonly=True)
    period_to = fields.Date(string='Period End', readonly=True)
    date = fields.Date(string='Due / Received', readonly=True)
    original_amount = fields.Monetary(string='Amount', readonly=True)
    outstanding_amount = fields.Monetary(string='Outstanding', readonly=True)
    retrieved_on = fields.Datetime(readonly=True)

    @api.model
    def _mtd_sync(self, connection, client_info, server_info):
        """Replace the liabilities and payments of the company with those of the last twelve months at HMRC."""
        company = connection.company_id
        vrn = connection._mtd_vrn(company)
        today = fields.Date.context_today(self)
        params = {'from': fields.Date.to_string(today - relativedelta(days=365)), 'to': fields.Date.to_string(today)}
        _status, liabilities = connection._mtd_call('GET', '/organisations/vat/%s/liabilities' % vrn, client_info,
                                                    server_info, params=params)
        _status, payments = connection._mtd_call('GET', '/organisations/vat/%s/payments' % vrn, client_info,
                                                 server_info, params=params)
        now = fields.Datetime.now()
        values = [{
            'company_id': company.id, 'kind': 'liability', 'charge_type': item.get('type'),
            'period_from': (item.get('taxPeriod') or {}).get('from') or False,
            'period_to': (item.get('taxPeriod') or {}).get('to') or False, 'date': item.get('due') or False,
            'original_amount': item.get('originalAmount') or 0.0,
            'outstanding_amount': item.get('outstandingAmount') or 0.0, 'retrieved_on': now,
        } for item in liabilities.get('liabilities') or []] + [{
            'company_id': company.id, 'kind': 'payment', 'date': item.get('received') or False,
            'original_amount': item.get('amount') or 0.0, 'retrieved_on': now,
        } for item in payments.get('payments') or []]
        self.search([('company_id', '=', company.id)]).unlink()
        return self.create(values)

    def action_retrieve_from_hmrc(self):
        """Retrieve the liabilities of the current company from HMRC (through the page that collects the browser
        data of the fraud prevention headers)."""
        connection = self.env['om.l10n.uk.mtd.connection']._mtd_for_company(self.env.company)
        return connection._mtd_browser_action('liabilities')
