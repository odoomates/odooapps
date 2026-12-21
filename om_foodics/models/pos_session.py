from odoo import api, fields, models


def _foodics_date(env):
    """ The business day of the Foodics session being closed (``om_foodics_date`` in the context of
    the closing made by the connector), or None. """
    date = env.context.get('om_foodics_date')
    return fields.Date.to_date(date) if date else None


class PosSession(models.Model):
    """ The sessions of the Foodics sales are closed after their business day: their closing entry,
    statement lines and payments are dated on the business day. Only the closings made by the
    connector set ``om_foodics_date``; without it nothing changes. """
    _inherit = 'pos.session'

    def _create_account_move(self, balancing_account=False, amount_to_balance=0, bank_payment_method_diffs=None):
        data = super()._create_account_move(balancing_account, amount_to_balance, bank_payment_method_diffs)
        date = _foodics_date(self.env)
        if date and self.move_id and self.move_id.state == 'draft' and self.move_id.date != date:
            self.move_id.date = date
        return data

    def _get_combine_statement_line_vals(self, journal_id, amount, payment_method):
        vals = super()._get_combine_statement_line_vals(journal_id, amount, payment_method)
        date = _foodics_date(self.env)
        if date:
            vals['date'] = date
        return vals


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    @api.model_create_multi
    def create(self, vals_list):
        date = _foodics_date(self.env)
        if date:
            for vals in vals_list:
                if vals.get('pos_session_id') and not vals.get('date'):
                    vals['date'] = date
        return super().create(vals_list)


class AccountBankStatementLine(models.Model):
    """ The cash difference of a Foodics session is dated on its business day, also when the session
    has no cash statement line to take the date from. """
    _inherit = 'account.bank.statement.line'

    @api.model_create_multi
    def create(self, vals_list):
        date = _foodics_date(self.env)
        if date:
            for vals in vals_list:
                if vals.get('pos_session_id'):
                    vals['date'] = date
        return super().create(vals_list)
