from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestLinkExistingRecords(TransactionCase):
    """ Link Existing Records, with a partner as the connection and its hooks patched on res.partner:
    a dry run that writes nothing, a confirmation that links only what is ticked and matches once,
    and linked orders that become update only. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Partner = cls.env['res.partner']
        cls.backend = Partner.create({'name': 'Test connection'})
        cls.jane = Partner.create({'name': 'Jane Doe', 'email': 'jane@example.com'})
        cls.bob1 = Partner.create({'name': 'Bob One', 'email': 'bob@example.com'})
        cls.bob2 = Partner.create({'name': 'Bob Two', 'email': 'bob@example.com'})
        cls.product = cls.env['product.product'].create({
            'name': 'Mug', 'list_price': 10.0, 'invoice_policy': 'order', 'taxes_id': False})
        cls.sale = cls.env['sale.order'].create({
            'partner_id': cls.jane.id, 'client_order_ref': '#5',
            'order_line': [Command.create({'product_id': cls.product.id, 'product_uom_qty': 1, 'price_unit': 10.0})]})
        cls.Model = type(Partner)

    def setUp(self):
        super().setUp()
        self.bound = []
        test = self

        def kinds(backend):
            return ['customer', 'order', 'invoice']

        def candidates(backend, kind, memo, date_from=None, date_to=None, limit=None):
            Partner = backend.env['res.partner']
            if kind == 'customer':
                return [
                    {'external_id': 21, 'label': 'jane@example.com', 'records': test.jane, 'reason': 'email'},
                    {'external_id': 22, 'label': 'bob@example.com', 'records': test.bob1 | test.bob2},
                    {'external_id': 23, 'label': 'nobody@example.com', 'records': Partner},
                ], 3
            if kind == 'order':
                return [{'external_id': 5, 'label': '#5', 'records': test.sale}], 1
            order = memo.get('order', {}).get('5')
            return [{'external_id': 41, 'label': 'INV 41', 'records': order or Partner,
                     'values': {'depends_on': ['order', '5']}}], 1

        def bind(backend, kind, external_id, record, values):
            test.bound.append((kind, external_id, record))

        for name, func in (('_connector_link_kinds', kinds), ('_connector_link_candidates', candidates),
                           ('_connector_link_bind', bind)):
            patcher = patch.object(self.Model, name, create=True, new=func)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _wizard(self):
        action = self.env['om.connector.link.wizard']._action_open(self.backend)
        return self.env['om.connector.link.wizard'].browse(action['res_id'])

    def _status(self, wizard):
        return {(line.kind, line.external_id): line.status for line in wizard.line_ids}

    def test_dry_run_writes_nothing(self):
        counts = {model: self.env[model].search_count([]) for model in ('res.partner', 'sale.order', 'account.move')}
        wizard = self._wizard()
        wizard.action_dry_run()
        self.assertEqual(self.bound, [], "a dry run links nothing")
        self.assertFalse(self.sale.connector_update_only)
        self.assertEqual({model: self.env[model].search_count([]) for model in counts}, counts)
        self.assertEqual(self._status(wizard), {
            ('customer', '21'): 'matched', ('customer', '22'): 'ambiguous', ('customer', '23'): 'not_found',
            ('order', '5'): 'matched', ('invoice', '41'): 'matched'})
        self.assertIn('Bob One', wizard.line_ids.filtered(lambda l: l.external_id == '22').candidate_names)
        self.assertEqual((wizard.matched_count, wizard.ambiguous_count, wizard.not_found_count), (3, 1, 1))

    def test_confirm_links_ticked_matches_only(self):
        wizard = self._wizard()
        wizard.action_dry_run()
        wizard.line_ids.filtered(lambda l: l.kind == 'order').to_link = False
        wizard.action_confirm()
        self.assertEqual(self.bound, [('customer', '21', self.jane)], "the ambiguous and unticked are not linked")
        self.assertEqual(self._status(wizard)[('invoice', '41')], 'skipped', "an invoice is linked with its order")
        self.assertFalse(self.sale.connector_update_only)
        wizard = self._wizard()
        wizard.action_dry_run()
        wizard.action_confirm()
        self.assertIn(('order', '5', self.sale), self.bound)
        self.assertTrue(self.sale.connector_update_only, "a linked order is update only")

    def test_link_in_background(self):
        wizard = self._wizard()
        wizard.action_dry_run()
        job = self.env['om.connector.job']._enqueue(
            self.backend, '_connector_job_link_records', {'kinds': ['customer', 'order'], 'tz': 'UTC'},
            model_name='om.connector.link.wizard')
        job._run()
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(sorted(kind for kind, _id, _record in self.bound), ['customer', 'order'])
        self.assertTrue(self.sale.connector_update_only)

    def test_only_connector_administrators(self):
        user = self.env['res.users'].create({
            'name': 'Connector user', 'login': 'connector_user_link',
            'groups_id': [Command.link(self.env.ref('om_connector_base.group_om_connector_user').id)]})
        with self.assertRaises(AccessError):
            self.env['om.connector.link.wizard'].with_user(user)._action_open(self.backend)


@tagged('post_install', '-at_install')
class TestLinkedOrderUpdateOnly(TransactionCase):
    """ An order linked by Link Existing Records is update only: the connector never confirms it,
    invoices, pays, credits, returns or delivers it. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env['product.product'].create({
            'name': 'Mug', 'list_price': 10.0, 'invoice_policy': 'order', 'taxes_id': False, 'is_storable': True})
        cls.partner = cls.env['res.partner'].create({'name': 'Shop customer'})
        cls.bank = cls.env['account.journal'].search(
            [('type', '=', 'bank'), ('company_id', '=', cls.env.company.id)], limit=1)
        cls.workflow = cls.env['om.connector.order.workflow'].create({
            'name': 'Paid online', 'register_payment': True, 'journal_id': cls.bank.id})

    def _order(self):
        return self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 2, 'price_unit': 10.0})],
        })

    def test_draft_linked_order_is_left_as_it_is(self):
        order = self._order()
        order.connector_update_only = True
        self.assertFalse(self.workflow._connector_process(order, paid=True))
        self.assertEqual((order.state, order.invoice_ids), ('draft', self.env['account.move']))

    def test_linked_order_is_never_paid_credited_returned_or_delivered(self):
        order = self._order()
        invoice = self.workflow._connector_process(order)
        self.assertEqual(invoice.state, 'posted', "an imported order runs its workflow")
        credit_note = order._connector_credit_note([(order.order_line, 1)], 10.0, 'R1')
        self.assertTrue(credit_note)
        order.connector_update_only = True
        self.assertFalse(self.workflow._connector_register_payment(order))
        self.assertFalse(self.workflow._connector_refund_payment(credit_note))
        self.assertFalse(order._connector_credit_note([(order.order_line, 1)], 10.0, 'R2'))
        self.assertFalse(order._connector_deliver())
        self.assertTrue(order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')), "still to deliver")
        self.assertIsNone(order._connector_return({order.order_line: 1}))
        self.assertEqual(len(order.invoice_ids), 2, "nothing else made")
