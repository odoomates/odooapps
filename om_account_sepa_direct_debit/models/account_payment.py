from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date
from odoo.tools.sql import column_exists, create_column

from .. import sepa_dd

SDD_CODE = 'sepa_dd'
# a change of these after the pre-notification needs a new one
PRENOTIFIED_FIELDS = ('amount', 'date', 'partner_id', 'om_sdd_mandate_id', 'currency_id')


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    om_sdd_mandate_id = fields.Many2one(
        'om.sdd.mandate', string='Direct Debit Mandate', index='btree_not_null', check_company=True,
        compute='_compute_om_sdd_mandate_id', store=True, readonly=False,
        domain="[('partner_id', 'parent_of', partner_id), ('state', '=', 'active')]",
        help="The mandate of the customer the collection is taken under.")
    om_sdd_sequence_type = fields.Selection(
        [('FRST', 'First'), ('RCUR', 'Recurrent'), ('OOFF', 'One-off'), ('FNAL', 'Final')],
        string='Sequence Type', readonly=True, copy=False,
        help="How the collection was sent to the bank, set when its batch is validated.")
    om_sdd_file_values = fields.Json(readonly=True, copy=False)
    om_sdd_prenotified_date = fields.Date(
        string='Pre-notified On', readonly=True, copy=False,
        help="When the customer was told the amount and the date of the collection.")
    om_sdd_return_reason = fields.Selection(
        sepa_dd.RETURN_REASONS, string='Return Reason', readonly=True, copy=False)
    om_sdd_return_date = fields.Date(string='Returned On', readonly=True, copy=False)
    om_sdd_return_move_id = fields.Many2one('account.move', string='Return Entry', readonly=True, copy=False)
    om_sdd_creditor_identifier = fields.Char(
        string='Creditor Identifier', compute='_compute_om_sdd_creditor_identifier')
    om_sdd_masked_iban = fields.Char(string='Debited Account', compute='_compute_om_sdd_masked_iban')

    def _auto_init(self):
        # no payment uses a mandate before the module is installed: create the column instead of computing it
        # for every existing payment
        if not column_exists(self.env.cr, 'account_payment', 'om_sdd_mandate_id'):
            create_column(self.env.cr, 'account_payment', 'om_sdd_mandate_id', 'int4')
        return super()._auto_init()

    @api.depends('partner_id', 'payment_method_line_id', 'payment_type', 'company_id')
    def _compute_om_sdd_mandate_id(self):
        for payment in self:
            if payment.payment_method_line_id.code != SDD_CODE or payment.payment_type != 'inbound' \
                    or not payment.partner_id:
                payment.om_sdd_mandate_id = False
                continue
            partners = payment.partner_id | payment.partner_id.commercial_partner_id
            current = payment.om_sdd_mandate_id
            if current and current.partner_id in partners and current.company_id == payment.company_id:
                continue
            payment.om_sdd_mandate_id = self.env['om.sdd.mandate'].search([
                ('partner_id', 'in', partners.ids),
                ('company_id', '=', payment.company_id.id),
                ('state', '=', 'active'),
            ], order='signature_date desc, id desc', limit=1)

    @api.depends('journal_id')
    def _compute_om_sdd_creditor_identifier(self):
        for payment in self:
            payment.om_sdd_creditor_identifier = payment.journal_id._om_sdd_creditor_identifier() \
                if payment.journal_id else False

    @api.depends('om_sdd_mandate_id.partner_bank_id.acc_number')
    def _compute_om_sdd_masked_iban(self):
        for payment in self:
            payment.om_sdd_masked_iban = payment.om_sdd_mandate_id._om_masked_iban() \
                if payment.om_sdd_mandate_id else False

    def write(self, vals):
        fnames = [fname for fname in PRENOTIFIED_FIELDS if fname in vals]
        before = {}
        if fnames and 'om_sdd_prenotified_date' not in vals:
            for payment in self.filtered(lambda payment: payment.om_sdd_prenotified_date and not payment.is_sent):
                before[payment] = payment._om_cache_values(fnames)
        res = super().write(vals)
        # the customer was told another amount, date or mandate: they are told again
        stale = self.browse([payment.id for payment, values in before.items()
                             if payment._om_cache_values(fnames) != values])
        if stale:
            stale.write({'om_sdd_prenotified_date': False})
        return res

    def _om_cache_values(self, fnames):
        return [self._fields[fname].convert_to_cache(self[fname], self) for fname in fnames]

    # -------------------------------------------------------------------------
    # Pre-notification
    # -------------------------------------------------------------------------

    def _om_sdd_send_prenotification(self):
        """ Email the customers the amount, the date and the mandate of their collection. """
        payments = self.filtered(
            lambda payment: payment.payment_method_code == SDD_CODE and payment.payment_type == 'inbound'
            and not payment.is_sent and payment.state not in ('canceled', 'rejected'))
        missing = payments.filtered(lambda payment: not payment.om_sdd_mandate_id)
        if missing:
            raise UserError(self.env._('These collections have no active mandate: %s',
                                       ', '.join(missing.mapped('partner_id.display_name'))))
        no_email = payments.filtered(lambda payment: not payment.partner_id.email)
        if no_email:
            raise UserError(self.env._('Set the email address of these customers to pre-notify them: %s',
                                       ', '.join(sorted(set(no_email.mapped('partner_id.display_name'))))))
        template = self.env.ref('om_account_sepa_direct_debit.mail_template_sdd_prenotification')
        today = fields.Date.context_today(self)
        for payment in payments:
            payment.message_post_with_source(template, message_type='comment', subtype_xmlid='mail.mt_comment')
            payment.om_sdd_prenotified_date = today
        return True

    def action_om_sdd_send_prenotification(self):
        self._om_sdd_send_prenotification()
        return True

    # -------------------------------------------------------------------------
    # Returns
    # -------------------------------------------------------------------------

    def action_om_sdd_return(self):
        return {
            'name': self.env._('Register a Return'),
            'type': 'ir.actions.act_window',
            'res_model': 'om.sdd.return',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_payment_ids': self.ids},
        }

    def _om_sdd_register_return(self, reason, return_date, revoke_mandate=False):
        """ The bank returned the collections: the customer was not debited (reject, return) or was refunded. The
        journal entry of each payment is reversed and the invoices are open again. """
        labels = dict(sepa_dd.RETURN_REASONS)
        for payment in self:
            if payment.payment_method_code != SDD_CODE or not payment.is_sent \
                    or payment.state not in ('in_process', 'paid'):
                raise UserError(self.env._('Only a direct debit collection sent to the bank can be returned: %s.',
                                           payment.display_name))
            reversal = payment._om_sdd_reverse(return_date, reason) if payment.move_id else self.env['account.move']
            mandate = payment.om_sdd_mandate_id
            closing = payment.om_sdd_sequence_type in ('OOFF', 'FNAL')
            payment.write({
                'om_sdd_return_reason': reason,
                'om_sdd_return_date': return_date,
                'om_sdd_return_move_id': reversal.id,
                'state': 'rejected',
            })
            body = self.env._('Collection returned by the bank on %(date)s: %(reason)s.',
                              date=format_date(self.env, return_date), reason=labels[reason])
            if reversal:
                body = self.env._('%(body)s Reversal entry: %(entry)s.', body=body, entry=reversal.name)
            payment.message_post(body=body)
            if not mandate:
                continue
            if revoke_mandate and mandate.state in ('active', 'closed'):
                mandate.write({'state': 'revoked', 'closed_by_collection': False})
                mandate.message_post(body=self.env._('Revoked after the return of %(payment)s: %(reason)s.',
                                                     payment=payment.name, reason=labels[reason]))
            elif closing and mandate.state == 'closed' and mandate.closed_by_collection:
                # the last collection did not go through: the mandate may be used again
                mandate.write({'state': 'active', 'closed_by_collection': False})
                mandate.message_post(body=self.env._('Active again after the return of %s.', payment.name))
        return True

    def _om_sdd_reverse(self, return_date, reason):
        self.ensure_one()
        move = self.move_id
        liquidity, counterpart, writeoff = self._seek_for_lines()
        bank_cleared = self.is_matched
        # the invoices are open again
        (counterpart + writeoff).filtered(lambda line: line.account_id.reconcile).remove_move_reconcile()
        reversal = move._reverse_moves([{
            'date': return_date,
            'ref': self.env._('Return of %(payment)s (%(reason)s)', payment=self.name, reason=reason),
        }])
        reversal.action_post()
        for account in move.line_ids.account_id.filtered('reconcile'):
            if account in liquidity.account_id and bank_cleared:
                # the bank credited the collection: the reversal waits for the debit of the return on the statement
                continue
            lines = (move.line_ids + reversal.line_ids).filtered(
                lambda line: line.account_id == account and not line.reconciled)
            if len(lines) > 1:
                lines.reconcile()
        return reversal
