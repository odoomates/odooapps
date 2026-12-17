from unittest.mock import patch

from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestDynamicReportHint(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups = 'base.group_system,account.group_account_manager'
        cls.admin = new_test_user(cls.env, login='hint_admin', groups=groups)
        cls.other_admin = new_test_user(cls.env, login='hint_other_admin', groups=groups)
        cls.accountant = new_test_user(cls.env, login='hint_accountant', groups='account.group_account_user')

    def _url(self, user, model='account.balance.report'):
        return self.env[model].with_user(user).new().dynamic_report_url

    def _with_app(self, model):
        return patch.object(type(self.env['account.balance.report']), '_dynamic_report_modules',
                            {'om_dynamic_reports': model})

    def test_shown_to_administrators_until_ignored(self):
        with self._with_app('om.not.installed'):
            self.assertIn('/om_dynamic_reports', self._url(self.admin))
            self.assertFalse(self._url(self.accountant))

            wizard = self.env['account.balance.report'].with_user(self.admin).create({'display_account': 'all'})
            action = wizard.action_ignore_dynamic_report()
            self.assertEqual(action['res_id'], wizard.id)
            self.assertEqual(wizard.display_account, 'all')
            self.assertFalse(self._url(self.admin))
            self.assertTrue(self._url(self.other_admin))

    def test_hidden_with_the_app_or_without_a_dynamic_version(self):
        with self._with_app('account.balance.report'):
            self.assertFalse(self._url(self.admin))
        self.assertFalse(self._url(self.admin, 'account.annual.report'))
