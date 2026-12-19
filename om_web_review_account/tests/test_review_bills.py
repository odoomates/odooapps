from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestReviewBills(AccountTestInvoicingCommon):

    def test_posted_bill_leaves_pile(self):
        bill = self.init_invoice('in_invoice', amounts=[100.0])
        view = self.env.ref('om_web_review_account.account_move_view_review_bill')
        Move = self.env['account.move']
        domain = [('move_type', '=', 'in_invoice')]
        self.assertIn(bill.id, Move.web_review_pile(domain, None, view.id))
        bill.action_post()
        self.assertEqual(Move.web_review_pile(domain, None, view.id, [bill.id]), [],
                         "a posted bill is done")
        self.assertNotIn(bill.id, Move.web_review_pile(domain, None, view.id))
