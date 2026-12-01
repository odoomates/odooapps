from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


def _has_access(records, operation):
    """ has_access() of Odoo 17 and later: the access rights and the record rules """
    if not records.check_access_rights(operation, raise_exception=False):
        return False
    try:
        records.check_access_rule(operation)
    except AccessError:
        return False
    return True


@tagged('post_install', '-at_install')
class TestRecurringPayment(AccountTestInvoicingCommon):

    @classmethod
    def setup_other_currency(cls, code, rates=None):
        """ setup_other_currency() of Odoo 17 and later """
        rates = rates or [('1900-01-01', 1.0), ('2016-01-01', 3.0), ('2017-01-01', 2.0)]
        currency = cls.env['res.currency'].with_context(active_test=False).search([('name', '=', code)], limit=1)
        currency.rate_ids.unlink()
        currency.write({'active': True, 'rate_ids': [Command.create(
            {'name': rate_date, 'rate': rate, 'company_id': cls.env.company.id}) for rate_date, rate in rates]})
        return currency

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank_journal = cls.company_data['default_journal_bank']
        cls.template = cls._create_template()

    @classmethod
    def _create_template(cls, **vals):
        return cls.env['account.recurring.template'].create({
            'name': 'Monthly',
            'journal_id': cls.bank_journal.id,
            'recurring_period': 'months',
            'recurring_interval': 1,
            'journal_state': 'posted',
            'state': 'done',
            **vals,
        })

    def _create_recurring_payment(self, **vals):
        return self.env['recurring.payment'].create({
            'template_id': self.template.id,
            'partner_id': self.partner_a.id,
            'amount': 100.0,
            'date_begin': '2026-01-01',
            'date_end': '2026-03-31',
            **vals,
        })

    def test_interval_must_be_positive(self):
        for interval in (0, -1):
            with self.subTest(interval=interval), self.assertRaises(ValidationError):
                self._create_template(recurring_interval=interval)

        # a template saved before the constraint existed must not hang the confirmation
        recurring_payment = self._create_recurring_payment()
        self.env.cr.execute("UPDATE account_recurring_template SET recurring_interval = 0 WHERE id = %s",
                            [self.template.id])
        self.env.invalidate_all()
        with self.assertRaises(UserError):
            recurring_payment.action_done()

    def test_journal_change_stays_on_the_payment(self):
        other_journal = self.bank_journal.copy({'name': 'Second Bank', 'code': 'BNK2'})
        payment_1 = self._create_recurring_payment()
        payment_2 = self._create_recurring_payment()
        self.assertEqual(payment_1.journal_id, self.bank_journal)

        payment_1.journal_id = other_journal
        self.assertEqual(payment_1.journal_id, other_journal)
        self.assertEqual(self.template.journal_id, self.bank_journal)
        self.assertEqual(payment_2.journal_id, self.bank_journal)

    def test_payment_direction_sets_partner_type(self):
        for payment_type, partner_type, account_type in (
            ('outbound', 'supplier', 'liability_payable'),
            ('inbound', 'customer', 'asset_receivable'),
        ):
            with self.subTest(payment_type=payment_type):
                recurring_payment = self._create_recurring_payment(payment_type=payment_type, date_end='2026-01-01')
                recurring_payment.action_done()
                recurring_payment.line_ids.action_create_payment()
                payment = recurring_payment.line_ids.payment_id
                self.assertEqual(payment.payment_type, payment_type)
                self.assertEqual(payment.partner_type, partner_type)
                self.assertEqual(payment.destination_account_id.account_type, account_type)
                self.assertNotEqual(payment.state, 'draft')

    def test_create_several_records(self):
        recurring_payments = self.env['recurring.payment'].create([{
            'template_id': self.template.id,
            'partner_id': self.partner_a.id,
            'amount': amount,
            'date_begin': '2026-01-01',
            'date_end': '2026-03-31',
        } for amount in (10.0, 20.0, 30.0)])
        self.assertEqual(recurring_payments.mapped('amount'), [10.0, 20.0, 30.0])
        self.assertEqual(len(set(recurring_payments.mapped('name'))), 3)

    def test_cron_continues_after_a_failing_line(self):
        failing = self._create_recurring_payment(date_end='2026-01-01')
        failing.action_done()
        failing.line_ids.journal_id = self.company_data['default_journal_sale']
        working = self._create_recurring_payment(date_end='2026-01-01')
        working.action_done()

        with self.assertLogs('odoo.addons.om_recurring_payments.models.recurring_payment', 'WARNING') as logs:
            self.env['recurring.payment'].action_generate_payment()
        self.assertIn(failing.name, logs.output[0])
        self.assertEqual(failing.line_ids.state, 'draft')
        self.assertFalse(failing.line_ids.payment_id)
        self.assertEqual(working.line_ids.state, 'done')
        self.assertTrue(working.line_ids.payment_id)

    def test_a_line_of_a_locked_period_is_paid_on_the_first_open_day(self):
        """ A line dated in a locked period is paid on the first open day: the payment and its entry agree on that
        date, nothing is booked in the locked period, the recurring payment says so, and nothing is paid twice. """
        recurring_payment = self._create_recurring_payment(date_end='2026-02-28')
        recurring_payment.action_done()
        january, february = recurring_payment.line_ids.sorted('date')
        self.env.company.fiscalyear_lock_date = '2026-01-20'
        payments = self.env['account.payment'].search([])
        messages = recurring_payment.message_ids

        self.env['recurring.payment'].action_generate_payment()
        new_payments = self.env['account.payment'].search([]) - payments
        self.assertEqual(new_payments, january.payment_id | february.payment_id)
        self.assertEqual(len(new_payments), 2)
        self.assertEqual((january.state, february.state), ('done', 'done'))
        self.assertEqual(str(january.date), '2026-01-01')
        self.assertEqual(str(january.payment_id.date), '2026-01-21')
        self.assertEqual(str(january.payment_id.move_id.date), '2026-01-21')
        self.assertEqual(january.payment_id.move_id.state, 'posted')
        notes = (recurring_payment.message_ids - messages).mapped('body')
        self.assertEqual(len([note for note in notes if 'locked period' in str(note)]), 1)
        # a line of an open period is paid on its own date
        self.assertEqual(str(february.payment_id.date), '2026-02-01')
        self.assertEqual(str(february.payment_id.move_id.date), '2026-02-01')

        # the next runs pay nothing twice
        self.env['recurring.payment'].action_generate_payment()
        (january | february).action_create_payment()
        self.assertEqual(self.env['account.payment'].search([]) - payments, new_payments)

    def test_failed_payment_warns_the_responsible(self):
        responsible = new_test_user(self.env, login='recurring_responsible', groups='account.group_account_user')
        failing = self._create_recurring_payment(date_end='2026-01-01', user_id=responsible.id)
        failing.action_done()
        failing.line_ids.journal_id = self.company_data['default_journal_sale']
        activity_type = self.env.ref('om_recurring_payments.mail_activity_type_recurring_payment_failed')
        messages = failing.message_ids

        for _run in range(2):
            with self.assertLogs('odoo.addons.om_recurring_payments.models.recurring_payment', 'WARNING'):
                self.env['recurring.payment'].action_generate_payment()
        line = failing.line_ids
        self.assertTrue(line.error_message)
        self.assertTrue(failing.has_error)
        self.assertIn(failing, self.env['recurring.payment'].search([('has_error', '=', True)]))
        self.assertEqual(len(failing.message_ids - messages), 1, "the same error is told once")
        activity = failing.activity_ids
        self.assertEqual((activity.activity_type_id, activity.user_id), (activity_type, responsible))

        line.journal_id = self.bank_journal
        self.env['recurring.payment'].action_generate_payment()
        self.assertEqual(line.state, 'done')
        self.assertFalse(line.error_message)
        self.assertFalse(failing.has_error)
        self.assertFalse(failing.activity_ids)

    def test_changes_are_tracked(self):
        recurring_payment = self._create_recurring_payment().with_context(tracking_disable=False, mail_notrack=False)
        self.assertEqual(recurring_payment.user_id, self.env.user)
        # the changes made in the transaction creating a record are not tracked
        self.env.flush_all()
        self.env.cr.precommit.run()
        recurring_payment.amount = 250.0
        self.env.flush_all()
        self.env.cr.precommit.run()
        self.env.invalidate_all()
        tracked = recurring_payment.message_ids.tracking_value_ids
        self.assertEqual(tracked.field.name, 'amount')
        self.assertEqual((tracked.old_value_monetary, tracked.new_value_monetary), (100.0, 250.0))

    def test_write_amount_on_several_records(self):
        recurring_payments = self._create_recurring_payment() | self._create_recurring_payment()
        recurring_payments.write({'amount': 50.0})
        self.assertEqual(recurring_payments.mapped('amount'), [50.0, 50.0])
        with self.assertRaises(ValidationError):
            recurring_payments.write({'amount': 0.0})

    def test_end_date_is_included(self):
        recurring_payment = self._create_recurring_payment(date_end='2026-12-01')
        recurring_payment.action_done()
        self.assertEqual(len(recurring_payment.line_ids), 12)
        self.assertEqual(max(recurring_payment.line_ids.mapped('date')), date(2026, 12, 1))

        single_day = self._create_recurring_payment(date_begin='2026-05-01', date_end='2026-05-01')
        single_day.action_done()
        self.assertEqual(len(single_day.line_ids), 1)

        with self.assertRaises(ValidationError):
            self._create_recurring_payment(date_begin='2026-12-31', date_end='2026-01-01')

    def test_access_rights(self):
        models = ('account.recurring.template', 'recurring.payment', 'recurring.payment.line')
        administrator = new_test_user(self.env, login='recurring_admin',
                                      groups='account.group_account_manager,account.group_account_user')
        for model in models:
            self.assertTrue(_has_access(self.env[model].with_user(administrator), 'create'), model)

        billing_user = new_test_user(self.env, login='recurring_billing', groups='account.group_account_invoice')
        for model in models:
            self.assertFalse(_has_access(self.env[model].with_user(billing_user), 'read'), model)

    def test_deleted_payment_makes_the_line_due_again(self):
        self.template.journal_state = 'draft'
        recurring_payment = self._create_recurring_payment(date_end='2026-01-01')
        recurring_payment.action_done()
        line = recurring_payment.line_ids
        line.action_create_payment()
        self.assertEqual(line.state, 'done')

        line.payment_id.unlink()
        self.assertEqual(line.state, 'draft')
        self.assertFalse(line.payment_id)

        self.env['recurring.payment'].action_generate_payment()
        self.assertEqual(line.state, 'done')
        self.assertTrue(line.payment_id)

    def test_multi_company(self):
        company_2 = self.company_data_2['company']
        journal_2 = self.company_data_2['default_journal_bank']
        with self.assertRaises(UserError):
            self._create_template(company_id=company_2.id)

        template_2 = self._create_template(company_id=company_2.id, journal_id=journal_2.id)
        recurring_payment = self._create_recurring_payment(template_id=template_2.id, date_end='2026-01-01')
        self.assertEqual(recurring_payment.company_id, company_2)
        self.assertEqual(recurring_payment.journal_id, journal_2)
        recurring_payment.action_done()
        self.assertEqual(recurring_payment.line_ids.company_id, company_2)

        self.env['recurring.payment'].action_generate_payment()
        self.assertEqual(recurring_payment.line_ids.payment_id.company_id, company_2)

        user_1 = new_test_user(
            self.env, login='company_1_accountant', groups='account.group_account_user',
            company_id=self.env.company.id, company_ids=[Command.set(self.env.company.ids)],
        )
        for model, records in (('account.recurring.template', template_2), ('recurring.payment', recurring_payment),
                               ('recurring.payment.line', recurring_payment.line_ids)):
            self.assertFalse(self.env[model].with_user(user_1).search([('id', 'in', records.ids)]), model)

    def test_foreign_currency(self):
        other_currency = self.setup_other_currency('EUR')
        journal = self.bank_journal.copy({'name': 'EUR Bank', 'code': 'BEUR', 'currency_id': other_currency.id})
        template = self._create_template(journal_id=journal.id)
        recurring_payment = self._create_recurring_payment(template_id=template.id, date_end='2026-01-01')
        self.assertEqual(recurring_payment.currency_id, other_currency)

        recurring_payment.action_done()
        recurring_payment.line_ids.action_create_payment()
        payment = recurring_payment.line_ids.payment_id
        self.assertEqual(payment.currency_id, other_currency)
        self.assertEqual(payment.amount, 100.0)

    def test_skip_reset_and_stop(self):
        recurring_payment = self._create_recurring_payment()
        recurring_payment.action_done()
        first, second, third = recurring_payment.line_ids.sorted('date')

        first.action_skip()
        self.assertEqual(first.state, 'cancel')
        second.action_create_payment()
        with self.assertRaises(UserError):
            second.action_skip()

        first.action_reset()
        self.assertEqual(first.state, 'draft')
        first.action_skip()

        recurring_payment.action_stop()
        self.assertEqual(recurring_payment.state, 'cancel')
        self.assertEqual((first + second + third).mapped('state'), ['cancel', 'done', 'cancel'])
        with self.assertRaises(UserError):
            third.action_reset()

        self.env['recurring.payment'].action_generate_payment()
        self.assertFalse((first + third).payment_id)
        with self.assertRaises(ValidationError):
            recurring_payment.unlink()

    def test_payment_created_once(self):
        recurring_payment = self._create_recurring_payment(date_end='2026-01-01')
        recurring_payment.action_done()
        line = recurring_payment.line_ids
        line.action_create_payment()
        payment = line.payment_id
        line.action_create_payment()
        self.env['recurring.payment'].action_generate_payment()
        self.assertEqual(line.payment_id, payment)
        self.assertEqual(self.env['account.payment'].search_count([('ref', '=', recurring_payment.name)]), 1)

    def test_translations_are_loaded(self):
        self.env['res.lang']._activate_lang('es_MX')
        recurring_payment = self._create_recurring_payment(date_end='2026-01-01')
        recurring_payment.action_done()
        recurring_payment.line_ids.action_create_payment()
        english = 'Only the lines not paid yet can be skipped.'
        with self.assertRaisesRegex(UserError, english):
            recurring_payment.line_ids.with_context(lang='en_US').action_skip()
        with self.assertRaises(UserError) as error:
            recurring_payment.line_ids.with_context(lang='es_MX').action_skip()
        # the same message translated, whatever the wording of the translation
        message = str(error.exception)
        self.assertTrue(message)
        self.assertNotEqual(message, english)
