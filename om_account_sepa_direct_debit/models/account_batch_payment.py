import base64
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from odoo.addons.base_iban.models.res_partner_bank import normalize_iban
from odoo.addons.om_account_sepa import sepa

from .. import sepa_dd

SDD_CODE = 'sepa_dd'


class AccountBatchPayment(models.Model):
    _inherit = 'account.batch.payment'

    def _om_is_sepa_dd(self):
        self.ensure_one()
        return self.payment_method_code == SDD_CODE

    @api.depends('journal_id', 'batch_type')
    def _compute_layout_id(self):
        res = super()._compute_layout_id()
        for batch in self:
            # the SEPA file replaces the CSV / Excel layouts
            if batch.payment_method_code == SDD_CODE:
                batch.layout_id = False
        return res

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def action_validate_batch(self):
        # checked before the payments are posted: nothing changes when the file cannot be made
        sdd_batches = self.filtered(lambda batch: batch._om_is_sepa_dd())
        for batch in sdd_batches:
            if batch.state == 'draft' and batch._om_active_payments():
                batch._om_sdd_check()
                batch._om_sdd_prepare()
                if batch.layout_id:
                    batch.layout_id = False
        res = super().action_validate_batch()
        for batch in sdd_batches:
            batch._om_generate_file()
            batch._om_sdd_close_mandates()
        return res

    def action_generate_file(self):
        sdd_batches = self.filtered(lambda batch: batch._om_is_sepa_dd())
        for batch in sdd_batches:
            if batch.state == 'draft':
                raise UserError(self.env._('Validate the batch %s to get its direct debit file.', batch.name))
            if batch.payment_ids.filtered('om_sdd_return_reason'):
                raise UserError(self.env._('The bank already processed the file of the batch %s and returned '
                                           'collections: '
                                           'download the file attached to the batch instead.', batch.name))
            batch._om_sdd_check(regenerate=True)
            if batch.layout_id:
                batch.layout_id = False
            batch._om_generate_file()
        return super(AccountBatchPayment, self - sdd_batches).action_generate_file()

    def action_draft(self):
        sdd_payments = self.filtered(
            lambda batch: batch._om_is_sepa_dd() and batch.state != 'draft')._om_active_payments()
        closing = sdd_payments.filtered(lambda payment: payment.om_sdd_sequence_type in ('OOFF', 'FNAL'))
        res = super().action_draft()
        # the collections are no longer sent: the mandates they closed are open again
        closing.om_sdd_mandate_id.filtered(
            lambda mandate: mandate.state == 'closed' and mandate.closed_by_collection
        ).write({'state': 'active', 'closed_by_collection': False})
        sdd_payments.write({'om_sdd_sequence_type': False, 'om_sdd_file_values': False})
        return res

    def action_om_sdd_send_prenotifications(self):
        payments = self._om_active_payments().filtered(lambda payment: not payment.om_sdd_prenotified_date)
        if not payments:
            raise UserError(self.env._('Every customer of the batch was already pre-notified.'))
        payments._om_sdd_send_prenotification()
        return True

    def _om_generate_file(self):
        if not self._om_is_sepa_dd():
            return super()._om_generate_file()
        self.ensure_one()
        content, filename = self._om_sdd_render()
        self.write({
            'export_file': base64.b64encode(content),
            'export_filename': filename,
            'export_date': fields.Datetime.now(),
        })
        self.message_post(
            body=self.env._('SEPA direct debit file generated (%(version)s).',
                            version=self.journal_id.om_sdd_pain_version),
            attachments=[(filename, content)])
        return True

    def _om_sdd_close_mandates(self):
        for payment in self._om_active_payments():
            mandate = payment.om_sdd_mandate_id
            if payment.om_sdd_sequence_type in ('OOFF', 'FNAL') and mandate.state == 'active':
                mandate.write({'state': 'closed', 'closed_by_collection': True})
                mandate.message_post(body=self.env._('Closed after its last collection %(payment)s (batch %(batch)s).',
                                                     payment=payment.name, batch=self.name))

    # -------------------------------------------------------------------------
    # Checks
    # -------------------------------------------------------------------------

    def _om_sdd_check(self, regenerate=False):
        """ Everything the bank would reject, listed at once. """
        self.ensure_one()
        journal = self.journal_id
        errors = []
        if self.batch_type != 'inbound':
            errors.append(self.env._('A SEPA direct debit file collects money: use it for customer payments only.'))
        if self.currency_id.name != 'EUR':
            errors.append(self.env._('SEPA direct debits are in EUR only; the bank %(journal)s is in %(currency)s.',
                                     journal=journal.display_name, currency=self.currency_id.name))
        creditor_country = False
        if not journal.bank_account_id:
            errors.append(self.env._('Set the bank account (IBAN) of the bank journal %s.', journal.display_name))
        else:
            iban, error = self._om_sepa_iban(journal.bank_account_id)
            if error:
                errors.append(self.env._('Bank journal %(journal)s: %(error)s.',
                                         journal=journal.display_name, error=error))
            else:
                creditor_country = iban[:2]
            bic = (journal.bank_account_id.bank_bic or '').replace(' ', '').upper()
            if bic and not sepa.is_valid_bic(bic):
                errors.append(self.env._('Bank journal %(journal)s: the BIC %(bic)s is not valid.',
                                         journal=journal.display_name, bic=bic))
            elif not bic and creditor_country and creditor_country not in sepa.EEA_COUNTRIES:
                errors.append(self.env._('Bank journal %s: set the BIC of the bank, needed outside the EEA.',
                                         journal.display_name))
        creditor_id = journal._om_sdd_creditor_identifier()
        if not creditor_id:
            errors.append(self.env._('Set the SEPA creditor identifier of the company (Accounting settings) or '
                                     'of the bank '
                                     'journal %s.', journal.display_name))
        elif not sepa_dd.is_valid_creditor_identifier(creditor_id):
            errors.append(self.env._('The SEPA creditor identifier %s is not valid.', creditor_id))
        if not sepa.cut(self._om_sepa_initiating_name(), sepa.NAME_LENGTH):
            errors.append(self.env._('Set the name of the company or the initiating party name of the journal.'))
        earliest = sepa_dd.earliest_collection_date(fields.Date.context_today(self))
        payments = self._om_active_payments()
        for payment in payments:
            problems = self._om_sdd_payment_problems(payment, creditor_country, earliest, regenerate)
            if problems:
                errors.append(self.env._('%(payment)s (%(partner)s): %(problems)s.',
                                         payment=self._om_sepa_payment_label(payment),
                                         partner=payment.partner_id.display_name, problems='; '.join(problems)))
        if not regenerate:
            for mandate, count in self._om_sdd_mandate_counts(payments).items():
                if count > 1 and self._om_sdd_single_collection(mandate, payments):
                    errors.append(self.env._('The mandate %s allows one collection in this file only (one-off, '
                                             'first or '
                                             'final collection).', mandate.name))
        if errors:
            raise UserError(self.env._('The direct debit file of the batch %(batch)s cannot be made:\n%(errors)s',
                                       batch=self.name, errors='\n'.join('- %s' % error for error in errors)))

    @staticmethod
    def _om_sdd_mandate_counts(payments):
        counts = defaultdict(int)
        for payment in payments.filtered('om_sdd_mandate_id'):
            counts[payment.om_sdd_mandate_id] += 1
        return counts

    def _om_sdd_single_collection(self, mandate, payments):
        return mandate.mandate_type == 'oneoff' or mandate.final_collection or (
            self.journal_id.om_sdd_use_frst and not mandate._om_collections(exclude=payments))

    def _om_sdd_payment_problems(self, payment, creditor_country, earliest, regenerate):
        problems = []
        cents = round(payment.amount * 100)
        if cents <= 0:
            problems.append(self.env._('the amount must be positive'))
        elif cents > sepa.MAX_AMOUNT_CENTS:
            problems.append(self.env._('the amount is above 999,999,999.99 EUR'))
        if payment.currency_id.name != 'EUR':
            problems.append(self.env._('the payment is in %s, not EUR', payment.currency_id.name))
        if payment.date < earliest:
            problems.append(self.env._('the collection date %(date)s is too early: the bank needs the file one '
                                       'business day '
                                       'before, the first possible date is %(earliest)s',
                                       date=format_date(self.env, payment.date),
                                       earliest=format_date(self.env, earliest)))
        mandate = payment.om_sdd_mandate_id
        if not mandate:
            problems.append(self.env._('the customer has no active direct debit mandate'))
            return problems
        if mandate.partner_id not in (payment.partner_id | payment.partner_id.commercial_partner_id):
            problems.append(self.env._('the mandate %s belongs to another customer', mandate.name))
        if mandate.company_id != payment.company_id:
            problems.append(self.env._('the mandate %s belongs to another company', mandate.name))
        if not regenerate:
            problems += self._om_sdd_new_file_problems(payment, mandate)
        if not sepa.cut(self._om_sdd_debtor_name(payment), sepa.NAME_LENGTH):
            problems.append(self.env._('the customer has no name in Latin characters'))
        iban = (payment.om_sdd_file_values or {}).get('iban') if regenerate else mandate._om_iban()
        bic = (payment.om_sdd_file_values or {}).get('bic') if regenerate else mandate._om_bic()
        outside_eea = (iban and iban[:2] not in sepa.EEA_COUNTRIES) or (
            creditor_country and creditor_country not in sepa.EEA_COUNTRIES)
        if outside_eea:
            if not bic:
                problems.append(self.env._('the BIC of the bank of the customer is needed outside the EEA'))
            if not self._om_sepa_address(payment.partner_id):
                problems.append(self.env._('the city and country of the customer are needed outside the EEA'))
        return problems

    def _om_sdd_new_file_problems(self, payment, mandate):
        """Checks of a first file only: a regenerated file repeats the collections already sent."""
        problems = []
        reason = mandate._om_is_usable(payment.date)
        if reason:
            problems.append(reason)
        if mandate.mandate_type == 'oneoff' and mandate._om_collections(exclude=self.payment_ids):
            problems.append(self.env._('the one-off mandate %s was already used', mandate.name))
        problems.extend(self._om_sdd_prenotification_problems(payment))
        bank_problem = mandate._om_bank_problem()
        if bank_problem:
            problems.append(self.env._('mandate %(mandate)s: %(problem)s', mandate=mandate.name, problem=bank_problem))
        if mandate.scheme == 'b2b' and not mandate.partner_id.commercial_partner_id.is_company:
            problems.append(self.env._('a B2B mandate is for business customers only (the customer is not a company)'))
        return problems

    def _om_sdd_prenotification_problems(self, payment):
        company = payment.company_id
        if not company.om_sdd_prenotification_email:
            return []
        days = payment.om_sdd_mandate_id.prenotification_days
        notified = payment.om_sdd_prenotified_date
        if not notified:
            return [self.env._('the customer was not pre-notified (Send Pre-notifications)')]
        if (payment.date - notified).days < days:
            return [self.env._('the customer was pre-notified on %(date)s, less than %(days)s days before the '
                               'collection',
                               date=format_date(self.env, notified), days=days)]
        return []

    # -------------------------------------------------------------------------
    # File
    # -------------------------------------------------------------------------

    def _om_sdd_debtor_name(self, payment):
        mandate = payment.om_sdd_mandate_id
        return mandate.partner_bank_id.acc_holder_name or mandate.partner_id.name or payment.partner_id.name

    def _om_sdd_prepare(self):
        """ The sequence type and the mandate data of every collection, as the bank receives them; kept on the
        payment so that a regenerated file says the same. """
        journal = self.journal_id
        creditor_id = journal._om_sdd_creditor_identifier()
        payments = self._om_active_payments()
        for payment in payments.sorted(lambda payment: (payment.date, payment.id)):
            mandate = payment.om_sdd_mandate_id
            iban, bic = mandate._om_iban(), mandate._om_bic()
            previous = mandate._om_last_collection(exclude=payments).om_sdd_file_values or {}
            amendment = {}
            if previous:
                if previous.get('mandate_id') != mandate.name:
                    amendment['mandate_id'] = previous['mandate_id']
                if previous.get('creditor_id') != creditor_id:
                    amendment['creditor_id'] = previous['creditor_id']
                if previous.get('iban') != iban:
                    amendment['iban'] = previous['iban']
                    amendment['other_bank'] = sepa_dd.other_bank(previous['iban'], previous.get('bic'), iban, bic)
            if mandate.mandate_type == 'oneoff':
                sequence = 'OOFF'
            elif mandate.final_collection:
                sequence = 'FNAL'
            elif journal.om_sdd_use_frst and (not previous or amendment.get('other_bank')):
                sequence = 'FRST'
            else:
                sequence = 'RCUR'
            payment.write({
                'om_sdd_sequence_type': sequence,
                'om_sdd_file_values': {
                    'mandate_id': mandate.name,
                    'signature_date': fields.Date.to_string(mandate.signature_date),
                    'scheme': sepa_dd.SCHEMES[mandate.scheme],
                    'iban': iban,
                    'bic': bic,
                    'creditor_id': creditor_id,
                    'amendment': amendment or None,
                },
            })

    def _om_sdd_render(self):
        """ :return: (content as bytes, file name) """
        self.ensure_one()
        journal = self.journal_id
        self.om_sepa_file_count += 1
        suffix = '-%d' % self.om_sepa_file_count
        base = sepa.identifier(self.name, sepa.ID_LENGTH - len(suffix) - 4) + suffix
        creditor_bank = journal.bank_account_id
        groups = defaultdict(list)
        used = set()
        creditor_id = False
        for payment in self._om_active_payments().sorted(lambda payment: (payment.date, payment.id)):
            values = payment.om_sdd_file_values
            creditor_id = values['creditor_id']
            end_to_end = sepa.identifier(payment.name or '')
            if not end_to_end or end_to_end in used:
                end_to_end = 'PAY%d' % payment.id
            used.add(end_to_end)
            payment.om_sepa_end_to_end_id = end_to_end
            reference, structured = self._om_sepa_remittance(payment)
            groups[(payment.date, values['scheme'], payment.om_sdd_sequence_type)].append({
                'end_to_end_id': end_to_end,
                'cents': round(payment.amount * 100),
                'mandate_id': values['mandate_id'],
                'signature_date': fields.Date.to_date(values['signature_date']),
                'amendment': values.get('amendment'),
                'bic': values['bic'],
                'name': sepa.cut(self._om_sdd_debtor_name(payment), sepa.NAME_LENGTH),
                'address': self._om_sepa_address(payment.partner_id),
                'iban': values['iban'],
                'reference': reference,
                'structured': structured,
            })
        values = {
            'version': journal.om_sdd_pain_version,
            'msg_id': base,
            'created': fields.Datetime.context_timestamp(self, fields.Datetime.now()),
            'initiating_name': sepa.cut(self._om_sepa_initiating_name(), sepa.NAME_LENGTH),
            'initiating_id': sepa.identifier(journal.om_sepa_initiating_id or ''),
            'initiating_issuer': sepa.cut(journal.om_sepa_initiating_issuer, sepa.ID_LENGTH),
            'batch_booking': journal.om_sdd_batch_booking,
            'creditor': {
                'name': sepa.cut(creditor_bank.acc_holder_name or self.company_id.name, sepa.NAME_LENGTH),
                'iban': normalize_iban(creditor_bank.acc_number).upper(),
                'bic': (creditor_bank.bank_bic or '').replace(' ', '').upper(),
                'address': self._om_sepa_address(self.company_id.partner_id),
                'identifier': creditor_id or journal._om_sdd_creditor_identifier(),
            },
            'groups': [
                {'id': '%s-%d' % (base, index), 'date': date, 'scheme': scheme, 'sequence': sequence,
                 'transactions': transactions}
                for index, ((date, scheme, sequence), transactions) in enumerate(sorted(groups.items()), start=1)
            ],
        }
        content = sepa_dd.SepaDirectDebit(values).render()
        filename = '%s.xml' % self.name.replace('/', '_')
        return content, filename
