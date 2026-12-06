from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes, format_date

from .. import bacs

BACS_CODE = 'om_bacs_ct'


def next_weekday(day):
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


class AccountBatchPayment(models.Model):
    _inherit = 'account.batch.payment'

    om_bacs_serial = fields.Char(string='Bacs File Serial', copy=False, readonly=True,
                                 help="The serial number of the last Bacs file of the batch.")

    def _om_is_bacs(self):
        self.ensure_one()
        return self.payment_method_code == BACS_CODE

    @api.depends('journal_id', 'batch_type')
    def _compute_layout_id(self):
        super()._compute_layout_id()
        for batch in self:
            # the Bacs file replaces the CSV / Excel layouts
            if batch.payment_method_code == BACS_CODE:
                batch.layout_id = False

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def action_validate_batch(self):
        # checked before the payments are posted: nothing changes when the file cannot be made
        bacs_batches = self.filtered(lambda batch: batch._om_is_bacs())
        for batch in bacs_batches:
            if batch.state == 'draft' and batch._om_active_payments():
                batch._om_bacs_check()
                if batch.layout_id:
                    batch.layout_id = False
        res = super().action_validate_batch()
        for batch in bacs_batches:
            if batch.state != 'draft' and batch._om_active_payments():
                batch._om_generate_file()
        return res

    def action_generate_file(self):
        bacs_batches = self.filtered(lambda batch: batch._om_is_bacs())
        for batch in bacs_batches:
            batch._om_bacs_check()
            if batch.layout_id:
                batch.layout_id = False
            batch._om_generate_file()
        return super(AccountBatchPayment, self - bacs_batches).action_generate_file()

    def _om_generate_file(self):
        if not self._om_is_bacs():
            return super()._om_generate_file()
        self.ensure_one()
        content, filename, notes = self._om_bacs_render()
        self.write({
            'export_file': BinaryBytes(content),
            'export_filename': filename,
            'export_date': fields.Datetime.now(),
        })
        body = _('Bacs Standard 18 file generated (serial %(serial)s, processing day %(day)s).',
                 serial=self.om_bacs_serial, day=format_date(self.env, self._om_bacs_dates()[1]))
        if notes:
            body = '%s %s' % (body, ' '.join(notes))
        self.message_post(body=body, attachments=[(filename, content)])
        return True

    # -------------------------------------------------------------------------
    # Checks
    # -------------------------------------------------------------------------

    def _om_bacs_dates(self):
        """ :return: (creation day, processing day, expiration day, notes). Faster Payments are processed the
        day the file is made. A Bacs file is processed on the date of the batch, at the earliest the next
        working day after today (Monday to Friday; UK bank holidays are not known here). """
        self.ensure_one()
        today = fields.Date.context_today(self)
        if self.journal_id.om_bacs_work == 'fps':
            return today, today, today, []
        earliest = next_weekday(today + timedelta(days=1))
        processing = next_weekday(max(self.date or earliest, earliest))
        notes = []
        if self.date and processing != self.date:
            notes.append(_('The date of the batch, %(date)s, is not a processing day Bacs takes: the file asks '
                           'for %(day)s.', date=format_date(self.env, self.date),
                           day=format_date(self.env, processing)))
        return today, processing, processing + timedelta(days=1), notes

    def _om_bacs_user_name(self):
        return self.journal_id.om_bacs_user_name or self.company_id.name

    def _om_bacs_check(self):
        """ Everything the bank would reject, listed at once. """
        self.ensure_one()
        journal = self.journal_id
        errors = []
        if self.batch_type != 'outbound':
            errors.append(_('A Bacs direct credit file sends money: use it for vendor payments only.'))
        if self.currency_id.name != 'GBP':
            errors.append(_('Bacs payments are in GBP only; the bank %(journal)s is in %(currency)s.',
                            journal=journal.display_name, currency=self.currency_id.name))
        if not journal.om_bacs_sun:
            errors.append(_('Set the Service User Number of the bank journal %s.', journal.display_name))
        if not journal.bank_account_id:
            errors.append(_('Set the bank account of the bank journal %s.', journal.display_name))
        elif not journal.bank_account_id._om_uk_sort_code_account()[0]:
            errors.append(_('Bank journal %s: the bank account needs a 6-digit sort code and an 8-digit account '
                            'number (or a GB IBAN).', journal.display_name))
        if not bacs.clean(self._om_bacs_user_name()).strip():
            errors.append(_('Set the account name in Bacs files of the journal %s.', journal.display_name))
        limit = bacs.MAX_PENCE[journal.om_bacs_work]
        total = 0
        for payment in self._om_active_payments():
            problems = []
            pence = round(payment.amount * 100)
            total += pence
            if pence <= 0:
                problems.append(_('the amount must be positive'))
            elif pence > limit:
                problems.append(_('the amount is above the limit of %s GBP per payment', '{:,.2f}'.format(limit / 100)))
            if payment.currency_id.name != 'GBP':
                problems.append(_('the payment is in %s, not GBP', payment.currency_id.name))
            if not bacs.clean(self._om_bacs_payee_name(payment)).strip():
                problems.append(_('the vendor has no name in Latin characters'))
            bank = payment.partner_bank_id
            if not bank:
                problems.append(_('the bank account of the vendor is missing'))
            elif not bank._om_uk_sort_code_account()[0]:
                problems.append(_('the bank account %s needs a 6-digit sort code and an 8-digit account number (or '
                                  'a GB IBAN)', bank.account_number))
            if problems:
                errors.append(_('%(payment)s (%(partner)s): %(problems)s.',
                                payment=payment.name if payment.name and payment.name != '/' else _('Draft payment'),
                                partner=payment.partner_id.display_name, problems='; '.join(problems)))
        if total > bacs.MAX_FILE_PENCE:
            errors.append(_('The total of the batch is too large for one file: split the batch.'))
        if errors:
            raise UserError(_('The Bacs file of the batch %(batch)s cannot be made:\n%(errors)s',
                              batch=self.name, errors='\n'.join('- %s' % error for error in errors)))

    # -------------------------------------------------------------------------
    # File
    # -------------------------------------------------------------------------

    def _om_bacs_payee_name(self, payment):
        return payment.partner_bank_id.holder_name or payment.partner_id.name

    def _om_bacs_reference(self, payment):
        return payment.memo or payment.payment_reference or payment.name

    def _om_bacs_next_serial(self):
        serial = self.env['ir.sequence'].sudo().next_by_code('om.l10n.uk.bacs.serial') or '1'
        return serial[-6:].rjust(6, '0')

    def _om_bacs_render(self):
        """ :return: (content as bytes, file name, notes for the chatter) """
        self.ensure_one()
        journal = self.journal_id
        created, processing, expires, notes = self._om_bacs_dates()
        sort_code, account = journal.bank_account_id._om_uk_sort_code_account()
        self.om_bacs_serial = self._om_bacs_next_serial()
        payments = []
        for payment in self._om_active_payments().sorted(lambda payment: (payment.partner_id.name or '', payment.id)):
            payee_sort_code, payee_account = payment.partner_bank_id._om_uk_sort_code_account()
            payments.append({
                'sort_code': payee_sort_code,
                'account': payee_account,
                'pence': round(payment.amount * 100),
                'reference': self._om_bacs_reference(payment),
                'name': self._om_bacs_payee_name(payment),
            })
        content = bacs.Standard18({
            'serial': self.om_bacs_serial,
            'sun': journal.om_bacs_sun,
            'work': journal.om_bacs_work,
            'created': created,
            'processing': processing,
            'expires': expires,
            'sort_code': sort_code,
            'account': account,
            'user_name': self._om_bacs_user_name(),
            'narrative': self.name,
            'file_number': 1,
            'payments': payments,
        }).render()
        filename = '%s-%s.txt' % (self.name.replace('/', '_'), self.om_bacs_serial)
        return content, filename, notes
