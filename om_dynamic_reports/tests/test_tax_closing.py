from odoo.tests import Form, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

TX = 'om.dynamic.report.tax'
PERIOD = {'date_preset': 'custom', 'date_from': '2026-04-01', 'date_to': '2026-06-30'}


@tagged('post_install', '-at_install')
class TestTaxClosingButton(AccountTestInvoicingCommon):

    def buttons(self, report_model, **options):
        return [button['key'] for button in self.env[report_model].om_get_report({**PERIOD, **options})['buttons']]

    def closing_wizard(self, action):
        self.assertEqual(action['res_model'], 'account.tax.closing.wizard')
        return Form.from_action(self.env, action)

    def test_button_opens_the_closing_of_the_period(self):
        self.assertEqual(self.buttons(TX), ['tax_closing'])
        # a report without the button keeps none
        self.assertEqual(self.buttons('om.dynamic.report.trial.balance'), [])
        wizard = self.closing_wizard(self.env[TX].om_report_button(PERIOD, 'tax_closing'))
        self.assertEqual(wizard.company_id, self.env.company)
        self.assertEqual(str(wizard.date_from), '2026-04-01')
        self.assertEqual(str(wizard.date_to), '2026-06-30')
        self.assertFalse(wizard.odr_report_warning)

    def test_button_only_for_one_period_and_one_company(self):
        # a comparison shows several periods: no button, and its action is refused
        compare = {'compare': 'previous_period'}
        self.assertEqual(self.buttons(TX, **compare), [])
        self.assertFalse(self.env[TX].om_report_button({**PERIOD, **compare}, 'tax_closing'))
        other = self.setup_other_company(name='Other Company')['company']
        self.env.user.company_ids |= other
        both = self.env[TX].with_context(allowed_company_ids=(self.env.company | other).ids)
        self.assertEqual([b['key'] for b in both.om_get_report(PERIOD)['buttons']], [])
        self.assertFalse(both.om_report_button(PERIOD, 'tax_closing'))
        # the active company only: its taxes can be closed
        active = {**PERIOD, 'tax_companies': 'active'}
        self.assertEqual([b['key'] for b in both.om_get_report(active)['buttons']], ['tax_closing'])
        self.assertEqual(both.om_report_button(active, 'tax_closing')['context']['default_company_id'],
                         self.env.company.id)

    def test_button_only_for_the_users_who_close_taxes(self):
        user = new_test_user(self.env, login='tax_closing_bookkeeper', company_id=self.env.company.id,
                             groups='account.group_account_readonly,account.group_account_user')
        report = self.env[TX].with_user(user)
        self.assertEqual(report.om_get_report(PERIOD)['buttons'], [])
        self.assertFalse(report.om_report_button(PERIOD, 'tax_closing'))

    def test_filtered_report_warns_in_the_closing(self):
        journal = self.company_data['default_journal_sale']
        wizard = self.closing_wizard(self.env[TX].om_report_button(
            {**PERIOD, 'journal_ids': [journal.id], 'target_move': 'all'}, 'tax_closing'))
        self.assertIn('Journals', wizard.odr_report_warning)
        self.assertIn('draft entries', wizard.odr_report_warning)
        # the closing itself covers the period as before
        self.assertEqual(str(wizard.date_from), '2026-04-01')
