import base64
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_date

from odoo.addons.account.tools import is_valid_structured_reference_iso
from odoo.addons.base_iban.models.res_partner_bank import normalize_iban, validate_iban

from .. import sepa

SEPA_CODE = 'sepa_ct'


class AccountBatchPayment(models.Model):
    _inherit = 'account.batch.payment'

    om_sepa_instant = fields.Boolean(
        string='Instant Transfer', copy=False,
        help="Asks the bank for a SEPA Instant Credit Transfer: the money reaches the vendor within seconds. "
             "Your bank must offer it for files.")
    om_sepa_file_count = fields.Integer(string='SEPA Files Generated', copy=False, readonly=True)

    def _om_is_sepa(self):
        self.ensure_one()
        return self.payment_method_code == SEPA_CODE

    @api.depends('journal_id', 'batch_type')
    def _compute_layout_id(self):
        res = super()._compute_layout_id()
        for batch in self:
            # the SEPA file replaces the CSV / Excel layouts
            if batch.payment_method_code == SEPA_CODE:
                batch.layout_id = False
        return res

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def action_validate_batch(self):
        # checked before the payments are posted: nothing changes when the file cannot be made
        sepa_batches = self.filtered(lambda batch: batch._om_is_sepa())
        for batch in sepa_batches:
            if batch.state == 'draft' and batch._om_active_payments():
                batch._om_sepa_check()
                if batch.layout_id:
                    batch.layout_id = False
        res = super().action_validate_batch()
        for batch in sepa_batches:
            batch._om_generate_file()
        return res

    def action_generate_file(self):
        sepa_batches = self.filtered(lambda batch: batch._om_is_sepa())
        for batch in sepa_batches:
            batch._om_sepa_check()
            if batch.layout_id:
                batch.layout_id = False
            batch._om_generate_file()
        return super(AccountBatchPayment, self - sepa_batches).action_generate_file()

    def _om_generate_file(self):
        if not self._om_is_sepa():
            return super()._om_generate_file()
        self.ensure_one()
        content, filename, notes = self._om_sepa_render()
        self.write({
            'export_file': base64.b64encode(content),
            'export_filename': filename,
            'export_date': fields.Datetime.now(),
        })
        body = self.env._('SEPA credit transfer file generated (%(version)s).',
                          version=self.journal_id.om_sepa_pain_version)
        if notes:
            body = '%s %s' % (body, ' '.join(notes))
        self.message_post(body=body, attachments=[(filename, content)])
        return True

    # -------------------------------------------------------------------------
    # Checks
    # -------------------------------------------------------------------------

    def _om_sepa_countries(self):
        return set(self.env.ref('base.sepa_zone').country_ids.mapped('code'))

    def _om_sepa_iban(self, bank_account):
        """ :return: (normalized IBAN or False, error or False) """
        number = normalize_iban(bank_account.acc_number).upper()
        try:
            validate_iban(number)
        except ValidationError:
            return False, self.env._('the account %s is not a valid IBAN', bank_account.acc_number)
        if number[:2] not in self._om_sepa_countries():
            return False, self.env._('the IBAN %s is not in a SEPA country', bank_account.acc_number)
        return number, False

    def _om_sepa_payment_label(self, payment):
        return payment.name if payment.name and payment.name != '/' else self.env._('Draft payment')

    def _om_sepa_check(self):
        """ Everything the bank would reject, listed at once. """
        self.ensure_one()
        journal = self.journal_id
        errors = []
        if self.batch_type != 'outbound':
            errors.append(self.env._('A SEPA credit transfer file sends money: use it for vendor payments only.'))
        if self.currency_id.name != 'EUR':
            errors.append(self.env._('SEPA credit transfers are in EUR only; the bank %(journal)s is in %(currency)s.',
                                     journal=journal.display_name, currency=self.currency_id.name))
        debtor_country = False
        if not journal.bank_account_id:
            errors.append(self.env._('Set the bank account (IBAN) of the bank journal %s.', journal.display_name))
        else:
            iban, error = self._om_sepa_iban(journal.bank_account_id)
            if error:
                errors.append(self.env._('Bank journal %(journal)s: %(error)s.',
                                         journal=journal.display_name, error=error))
            else:
                debtor_country = iban[:2]
            bic = (journal.bank_account_id.bank_bic or '').replace(' ', '').upper()
            if bic and not sepa.is_valid_bic(bic):
                errors.append(self.env._('Bank journal %(journal)s: the BIC %(bic)s is not valid.',
                                         journal=journal.display_name, bic=bic))
            elif not bic and debtor_country and debtor_country not in sepa.EEA_COUNTRIES:
                errors.append(self.env._('Bank journal %s: set the BIC of the bank, needed outside the EEA.',
                                         journal.display_name))
        if not sepa.cut(self._om_sepa_initiating_name(), sepa.NAME_LENGTH):
            errors.append(self.env._('Set the name of the company or the initiating party name of the journal.'))
        for payment in self._om_active_payments():
            problems = self._om_sepa_payment_problems(payment, debtor_country)
            if problems:
                errors.append(self.env._('%(payment)s (%(partner)s): %(problems)s.',
                                         payment=self._om_sepa_payment_label(payment),
                                         partner=payment.partner_id.display_name, problems='; '.join(problems)))
        if errors:
            raise UserError(self.env._('The SEPA file of the batch %(batch)s cannot be made:\n%(errors)s',
                                       batch=self.name, errors='\n'.join('- %s' % error for error in errors)))

    def _om_sepa_payment_problems(self, payment, debtor_country):
        problems = []
        cents = round(payment.amount * 100)
        if cents <= 0:
            problems.append(self.env._('the amount must be positive'))
        elif cents > sepa.MAX_AMOUNT_CENTS:
            problems.append(self.env._('the amount is above 999,999,999.99 EUR'))
        if payment.currency_id.name != 'EUR':
            problems.append(self.env._('the payment is in %s, not EUR', payment.currency_id.name))
        if not sepa.cut(self._om_sepa_creditor_name(payment), sepa.NAME_LENGTH):
            problems.append(self.env._('the vendor has no name in Latin characters'))
        bank = payment.partner_bank_id
        if not bank:
            problems.append(self.env._('the bank account of the vendor is missing'))
            return problems
        iban, error = self._om_sepa_iban(bank)
        if error:
            problems.append(error)
        bic = (bank.bank_bic or '').replace(' ', '').upper()
        if bic and not sepa.is_valid_bic(bic):
            problems.append(self.env._('the BIC %s is not valid', bic))
        outside_eea = (iban and iban[:2] not in sepa.EEA_COUNTRIES) or (
            debtor_country and debtor_country not in sepa.EEA_COUNTRIES)
        if outside_eea:
            if not bic:
                problems.append(self.env._('the BIC of the bank of the vendor is needed outside the EEA'))
            if not self._om_sepa_address(payment.partner_id):
                problems.append(self.env._('the city and country of the vendor are needed outside the EEA'))
        return problems

    # -------------------------------------------------------------------------
    # File
    # -------------------------------------------------------------------------

    def _om_sepa_initiating_name(self):
        return self.journal_id.om_sepa_initiating_name or self.company_id.name

    def _om_sepa_creditor_name(self, payment):
        return payment.partner_bank_id.acc_holder_name or payment.partner_id.name

    @staticmethod
    def _om_sepa_address(partner):
        if not partner.country_id or not partner.city:
            return None
        return {
            'street': ' '.join(filter(None, [partner.street, partner.street2])),
            'zip': partner.zip,
            'city': partner.city,
            'country': partner.country_id.code,
        }

    def _om_sepa_remittance(self, payment):
        """ :return: (reference, structured) """
        memo = (payment.memo or '').strip()
        compact = memo.replace(' ', '').upper()
        if compact.startswith('RF') and len(compact) <= sepa.ID_LENGTH and is_valid_structured_reference_iso(compact):
            return compact, True
        return sepa.cut(memo, sepa.REMITTANCE_LENGTH) or sepa.cut(payment.name, sepa.REMITTANCE_LENGTH), False

    def _om_sepa_execution_dates(self):
        """ :return: ({date: payments}, notes) """
        today = fields.Date.context_today(self)
        groups = defaultdict(lambda: self.env['account.payment'])
        notes = []
        for payment in self._om_active_payments().sorted(lambda payment: (payment.date, payment.id)):
            wanted = payment.date if self.journal_id.om_sepa_date_per_payment else self.date
            groups[max(wanted, today)] |= payment
            if wanted < today:
                note = self.env._('The execution date %(date)s is in the past: the file asks for today, %(today)s.',
                                  date=format_date(self.env, wanted), today=format_date(self.env, today))
                if note not in notes:
                    notes.append(note)
        return dict(sorted(groups.items())), notes

    def _om_sepa_render(self):
        """ :return: (content as bytes, file name, notes for the chatter) """
        self.ensure_one()
        journal = self.journal_id
        self.om_sepa_file_count += 1
        suffix = '-%d' % self.om_sepa_file_count
        base = sepa.identifier(self.name, sepa.ID_LENGTH - len(suffix) - 4) + suffix
        debtor_bank = journal.bank_account_id
        groups, notes = self._om_sepa_execution_dates()
        used = set()
        values = {
            'version': journal.om_sepa_pain_version,
            'msg_id': base,
            'created': fields.Datetime.context_timestamp(self, fields.Datetime.now()),
            'initiating_name': sepa.cut(self._om_sepa_initiating_name(), sepa.NAME_LENGTH),
            'initiating_id': sepa.identifier(journal.om_sepa_initiating_id or ''),
            'initiating_issuer': sepa.cut(journal.om_sepa_initiating_issuer, sepa.ID_LENGTH),
            'batch_booking': journal.om_sepa_batch_booking,
            'instant': self.om_sepa_instant,
            'debtor': {
                'name': sepa.cut(debtor_bank.acc_holder_name or self.company_id.name, sepa.NAME_LENGTH),
                'iban': normalize_iban(debtor_bank.acc_number).upper(),
                'bic': (debtor_bank.bank_bic or '').replace(' ', '').upper(),
                'address': self._om_sepa_address(self.company_id.partner_id),
            },
            'groups': [],
        }
        for index, (date, payments) in enumerate(groups.items(), start=1):
            transactions = []
            for payment in payments:
                end_to_end = sepa.identifier(payment.name or '')
                if not end_to_end or end_to_end in used:
                    end_to_end = 'PAY%d' % payment.id
                used.add(end_to_end)
                payment.om_sepa_end_to_end_id = end_to_end
                reference, structured = self._om_sepa_remittance(payment)
                bank = payment.partner_bank_id
                transactions.append({
                    'end_to_end_id': end_to_end,
                    'cents': round(payment.amount * 100),
                    'bic': (bank.bank_bic or '').replace(' ', '').upper(),
                    'name': sepa.cut(self._om_sepa_creditor_name(payment), sepa.NAME_LENGTH),
                    'address': self._om_sepa_address(payment.partner_id),
                    'iban': normalize_iban(bank.acc_number).upper(),
                    'reference': reference,
                    'structured': structured,
                })
            values['groups'].append({'id': '%s-%d' % (base, index), 'date': date, 'transactions': transactions})
        content = sepa.SepaCreditTransfer(values).render()
        filename = '%s.xml' % self.name.replace('/', '_')
        return content, filename, notes
