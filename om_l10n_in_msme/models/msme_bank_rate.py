from odoo import api, fields, models


class OmL10nInMsmeBankRate(models.Model):
    _name = 'om.l10n.in.msme.bank.rate'
    _description = 'MSME Interest Rate (RBI Bank Rate)'
    _order = 'date_from desc'
    _rec_name = 'date_from'

    date_from = fields.Date(string="From", required=True)
    bank_rate = fields.Float(string="RBI Bank Rate (%)", digits=(5, 2), required=True)
    interest_rate = fields.Float(
        string="Interest Rate (%)", digits=(5, 2), compute='_compute_interest_rate', store=True, readonly=False,
        help="Annual rate of the interest on late payments to MSMEs: three times the bank rate notified by the "
             "Reserve Bank of India (section 16 of the MSMED Act), compounded with monthly rests.")
    note = fields.Char(string="Source")

    _date_uniq = models.Constraint('unique (date_from)', 'A rate already starts on this date.')

    @api.depends('bank_rate')
    def _compute_interest_rate(self):
        for rate in self:
            rate.interest_rate = rate.bank_rate * 3

    @api.model
    def _om_rate_function(self):
        """A function day -> annual interest rate (%) of the period holding the day (0 before the first)."""
        periods = [(rate.date_from, rate.interest_rate) for rate in self.sudo().search([], order='date_from')]

        def rate_at(day):
            value = 0.0
            for start, rate in periods:
                if start > day:
                    break
                value = rate
            return value
        return rate_at
