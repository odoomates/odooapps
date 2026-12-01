from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAccountantBundle(TransactionCase):
    """What the bundle itself adds on top of the modules it installs."""

    def test_the_accounting_groups_are_renamed(self):
        self.assertEqual(self.env.ref('account.group_account_user').name, 'Accountant')
        self.assertEqual(self.env.ref('account.group_account_manager').name, 'Advisor')
        self.assertEqual(self.env.ref('account.group_account_readonly').name, 'Auditor')
        # an advisor is an accountant, which the standard groups do not say
        self.assertIn(self.env.ref('account.group_account_user'),
                      self.env.ref('account.group_account_manager').implied_ids)

    def test_invoices_can_be_in_payment(self):
        self.assertEqual(self.env['account.move']._get_invoice_in_payment_state(), 'in_payment')
