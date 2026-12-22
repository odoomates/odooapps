from odoo import api, fields, models


def _foodics_date(env):
    """ The business day of the Foodics session being closed (``om_foodics_date`` in the context of
    the closing made by the connector), or None. """
    date = env.context.get('om_foodics_date')
    return fields.Date.to_date(date) if date else None


class PosSession(models.Model):
    """ The sessions of the Foodics sales are closed after their business day: their closing entries,
    statement lines and payments are dated on the business day. Only the closings made by the
    connector set ``om_foodics_date``; without it nothing changes. """
    _inherit = 'pos.session'

    def _prepare_session_move_vals(self, orders):
        vals = super()._prepare_session_move_vals(orders)
        date = _foodics_date(self.env)
        if date:
            vals.update(date=date, invoice_date=date, invoice_date_due=date)
        return vals

    def _handle_cash_statement_entries(self, *args, **kwargs):
        """ At the closing made by the connector, the cash counted is what Odoo expects plus the difference
        Foodics found in its tills (``om_foodics_cash_difference``). """
        difference = self.env.context.get('om_foodics_cash_difference')
        if difference is not None and self.bank_statement_id:
            cash_method = self.config_id._get_cash_payment_method()
            if cash_method:
                closing = dict((args[0] if args else kwargs.pop('payment_method_closing', None)) or {})
                closing[cash_method.id] = self.bank_statement_id.balance_end + difference
                args = (closing, *args[1:])
        return super()._handle_cash_statement_entries(*args, **kwargs)


class PosPaymentMethod(models.Model):
    _inherit = 'pos.payment.method'

    def _create_pay_later_payment_line(self, session, amount, account=None, message=None, partner=None,
                                       foreign_currency=None, amount_currency=None):
        method = self.with_context(om_foodics_pay_later=True) if _foodics_date(self.env) else self
        return super(PosPaymentMethod, method)._create_pay_later_payment_line(
            session, amount, account, message, partner, foreign_currency, amount_currency)


class AccountMove(models.Model):
    """ The entry moving a customer account payment of a Foodics session to the customer is dated on the
    business day too. """
    _inherit = 'account.move'

    @api.model_create_multi
    def create(self, vals_list):
        date = _foodics_date(self.env)
        if date and self.env.context.get('om_foodics_pay_later'):
            for vals in vals_list:
                vals['date'] = date
        return super().create(vals_list)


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
    """ The cash lines and the cash difference of a Foodics session are dated on its business day. """
    _inherit = 'account.bank.statement.line'

    @api.model_create_multi
    def create(self, vals_list):
        date = _foodics_date(self.env)
        if date:
            for vals in vals_list:
                if vals.get('pos_session_id'):
                    vals['date'] = date
        return super().create(vals_list)
