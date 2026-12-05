from odoo import fields, models

from . import msme_rules


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_msme_warning_days = fields.Integer(
        string="MSME Warning Days", default=7,
        help="Warn on vendor bills of micro and small enterprises this many days before their payment limit.")
    om_msme_interest_account_id = fields.Many2one(
        'account.account', string="MSME Interest Account", check_company=True,
        domain="[('account_type', 'in', ('expense', 'expense_other'))]",
        help="Expense account of the journal entries of interest on late payments to MSMEs (section 16). This "
             "interest is not deductible for income tax (section 23 of the MSMED Act).")
    om_msme_interest_journal_id = fields.Many2one(
        'account.journal', string="MSME Interest Journal", check_company=True, domain="[('type', '=', 'general')]")

    def _om_msme_schedule3_dues(self, date_to, date_from=None):
        """Figures of the dues to micro and small enterprises for the notes to the accounts (Schedule III of the
        Companies Act and section 22 of the MSMED Act), in the currency of the company, as of ``date_to``.

        ``date_from`` (default: start of the financial year of ``date_to``) bounds the payments of the year.
        Returns a dict:

        - ``principal_unpaid``: payables owed to micro and small enterprises at ``date_to``, read as the Schedule
          III trade payables of om_l10n_in_reports read them (payable balances partner by partner, vendors in credit
          only, partners whose MSME category is micro or small), without the interest booked by this module;
        - ``partner_principal``: {partner id: its part of ``principal_unpaid``};
        - ``principal_unpaid_covered``: part of it on bills covered by the MSMED Act (not traders, accepted
          after the registration is valid);
        - ``interest_unpaid``: interest of section 16 due on those covered bills at ``date_to``;
        - ``principal_paid_late``: principal paid during the period after the payment limit;
        - ``interest_on_paid_late``: interest due on bills fully paid late (up to their payment);
        - ``interest_booked``: interest booked as journal entries up to ``date_to``;
        - ``interest_paid``: part of the booked interest paid (matched) up to ``date_to``.
        """
        self.ensure_one()
        if date_from is None:
            date_from = msme_rules.financial_year(date_to)[0]
        result = dict(principal_unpaid=0.0, partner_principal={}, principal_unpaid_covered=0.0,
                      interest_unpaid=0.0, principal_paid_late=0.0, interest_on_paid_late=0.0,
                      interest_booked=0.0, interest_paid=0.0)
        Line = self.env['account.move.line'].sudo()
        groups = Line._read_group([
            ('company_id', 'child_of', self.id),
            ('parent_state', '=', 'posted'),
            ('account_id.account_type', '=', 'liability_payable'),
            ('date', '<=', date_to),
            ('partner_id', '!=', False),
            ('om_msme_interest_bill_id', '=', False),
        ], ['account_id', 'partner_id'], ['balance:sum'])
        msme = self.env['om.l10n.in.report']._in_msme_partners({partner.id for _account, partner, _b in groups})
        for _account, partner, balance in groups:
            # As the Schedule III statements: account by account and partner by partner, vendors in credit only.
            if partner.id in msme and balance < 0:
                key = partner.commercial_partner_id.id
                result['partner_principal'][key] = result['partner_principal'].get(key, 0.0) - balance
                result['principal_unpaid'] -= balance
        result['partner_principal'] = {
            key: self.currency_id.round(value) for key, value in result['partner_principal'].items()}
        bills = self.env['account.move'].sudo().search([
            ('company_id', 'child_of', self.id),
            ('move_type', '=', 'in_invoice'),
            ('state', '=', 'posted'),
            ('om_msme_covered', '=', True),
            ('date', '<=', date_to),
        ])
        rate_at = self.env['om.l10n.in.msme.bank.rate']._om_rate_function()
        for bill in bills:
            amount, settlements = bill._om_msme_settlements()
            due = bill.om_msme_due_date
            unpaid = msme_rules.outstanding_at(amount, settlements, date_to)
            if unpaid > 0.005:
                result['principal_unpaid_covered'] += unpaid
                result['interest_unpaid'] += msme_rules.interest(amount, settlements, due, date_to, rate_at)
            late = sum(value for when, value in settlements if date_from <= when <= date_to and when > due)
            if late:
                result['principal_paid_late'] += late
                if unpaid <= 0.005:
                    result['interest_on_paid_late'] += msme_rules.interest(
                        amount, settlements, due, date_to, rate_at)
        lines = Line.search([
            ('company_id', 'child_of', self.id),
            ('om_msme_interest_bill_id', '!=', False),
            ('parent_state', '=', 'posted'),
            ('date', '<=', date_to),
        ])
        result['interest_booked'] = -sum(lines.mapped('balance'), 0.0)
        result['interest_paid'] = 0.0 + sum(
            partial.amount for partial in lines.matched_debit_ids if partial.max_date <= date_to)
        for key, value in result.items():
            if isinstance(value, float):
                result[key] = self.currency_id.round(value)
        return result
