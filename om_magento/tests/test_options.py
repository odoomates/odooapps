from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import address, filters_of, item, listing, mock_magento, order
from .test_order import MagentoOrderCase


@tagged('post_install', '-at_install')
class TestStoreOptions(MagentoOrderCase):
    """ Import Orders From on the date of creation, customer reference prefix and tags, comments as
    notes, and the messages of the optional APIs. """

    def _fetch_orders(self, orders):
        job = self.store._connector_enqueue('_connector_job_mag_fetch_orders')
        with mock_magento({'GET orders': listing(orders)}) as fake:
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        return fake, sorted(j.payload['id'] for j in self.env['om.connector.job'].search(
            [('method_name', '=', '_connector_job_mag_import_order')]))

    def test_import_orders_from_creation_date(self):
        known = self._sync(order(entity_id=3, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10))
        self.env['om.connector.job'].search([]).unlink()
        self.store.order_import_from = '2026-11-01 00:00:00'
        orders = [
            # created before the date, changed after: an old order, not imported
            {'entity_id': 1, 'status': 'processing', 'created_at': '2026-10-01 10:00:00',
             'updated_at': '2026-11-20 10:00:00'},
            # created after the date
            {'entity_id': 2, 'status': 'processing', 'created_at': '2026-11-02 10:00:00',
             'updated_at': '2026-11-20 10:01:00'},
            # created before the date but imported (or linked) before: keeps its changes
            {'entity_id': 3, 'status': 'processing', 'created_at': '2026-10-01 10:00:00',
             'updated_at': '2026-11-20 10:02:00'},
        ]
        fake, queued = self._fetch_orders(orders)
        self.assertEqual(queued, [2, 3])
        params = fake.params('GET orders')[0]
        self.assertEqual(filters_of(params)['updated_at'], ('2026-11-01 00:00:00', 'gteq'),
                         "the first fetch starts at the date, on the date of change")
        self.assertIn('created_at', params['fields'])
        self.assertEqual(str(self.store.order_cursor), '2026-11-20 10:02:00', "the cursor stays on updated_at")
        self.assertTrue(known)

    def test_import_orders_without_date(self):
        self.store.order_cursor = '2026-11-01 00:00:00'
        orders = [{'entity_id': 1, 'status': 'processing', 'created_at': '2020-10-01 10:00:00',
                   'updated_at': '2026-11-20 10:00:00'}]
        fake, queued = self._fetch_orders(orders)
        self.assertEqual(queued, [1], "no date: every changed order, as before")
        self.assertEqual(filters_of(fake.params('GET orders')[0])['updated_at'], ('2026-11-01 00:00:00', 'gteq'))

    def _customer(self, mag_id=4273, **extra):
        return {'id': mag_id, 'email': f'c{mag_id}@example.com', 'firstname': 'Ann', 'lastname': 'Lee',
                'addresses': [
                    dict(address(firstname='Ann', lastname='Lee'), id=1, default_billing=True),
                    dict(address(firstname='Ann', lastname='Lee', street=['9 Dock St'], city='Houston'), id=2,
                         default_shipping=True)], **extra}

    def test_customer_reference_prefix(self):
        Customer = self.env['om.magento.customer']
        partner = Customer._mag_import_customer(self.store, 4273, data=self._customer())
        self.assertFalse(partner.ref, "no prefix: no reference, as before")
        self.assertFalse(any(partner.child_ids.mapped('ref')))
        self.store.partner_ref_prefix = 'MAG-'
        partner = Customer._mag_import_customer(self.store, 4274, data=self._customer(4274))
        self.assertEqual(partner.ref, 'MAG-4274')
        delivery = partner.child_ids.filtered(lambda c: c.type == 'delivery')
        self.assertEqual(delivery.ref, 'MAG-4274-CONTACT')
        # an order to another address of this customer: the next contact number
        sale = self._sync(order(entity_id=9, customer_id=4274, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10,
                                billing_address=address(firstname='Ann', lastname='Lee'),
                                extension_attributes={'shipping_assignments': [{'shipping': {
                                    'address': address(firstname='Ann', lastname='Lee', street=['1 Pier Rd'],
                                                       city='Galveston')}}]}))
        self.assertEqual(sale.partner_id, partner)
        self.assertEqual(sale.partner_shipping_id.ref, 'MAG-4274-CONTACT-2')
        self.assertEqual(self.env['om.magento.customer']._connector_find(self.store, 4274).external_id, '4274',
                         "the binding is unchanged")
        # a reference already set is never replaced; the previous customer gets its reference on update
        partner.ref = 'KEEP'
        Customer._mag_import_customer(self.store, 4274, data=self._customer(4274))
        self.assertEqual(partner.ref, 'KEEP')
        first = Customer._mag_import_customer(self.store, 4273, data=self._customer())
        self.assertEqual(first.ref, 'MAG-4273', "an import that updates the contact fills its empty reference")
        # guests have no customer ID: no reference
        guest = self._sync(order(entity_id=10, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10,
                                 customer_email='guest@example.com'))
        self.assertFalse(guest.partner_id.ref)

    def test_customer_tags(self):
        tag = self.env['res.partner.category'].create({'name': 'Internet Customer'})
        Customer = self.env['om.magento.customer']
        untagged = Customer._mag_import_customer(self.store, 1, data=self._customer(1))
        self.assertFalse(untagged.category_id, "no tags set: none added, as before")
        self.store.partner_category_ids = tag
        partner = Customer._mag_import_customer(self.store, 2, data=self._customer(2))
        self.assertEqual(partner.category_id, tag)
        partner.category_id = False
        Customer._mag_import_customer(self.store, 2, data=self._customer(2))
        self.assertFalse(partner.category_id, "added when the contact is made or linked, never again")
        sale = self._sync(order(entity_id=11, customer_id=3, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10,
                                customer_email='new@example.com'))
        self.assertEqual(sale.partner_id.category_id, tag, "a new customer met in an order")
        guest = self._sync(order(entity_id=12, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10,
                                 customer_email='guest2@example.com'))
        self.assertFalse(guest.partner_id.category_id, "a guest is not a customer of the store")

    def test_comments_as_notes(self):
        histories = [
            {'entity_id': 801, 'comment': 'Please gift wrap', 'created_at': '2026-11-16 09:01:00',
             'status': 'processing', 'is_customer_notified': 1, 'entity_name': 'order'},
            {'entity_id': 802, 'comment': None, 'created_at': '2026-11-16 09:02:00', 'status': 'processing'},
        ]
        data = order(items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10, status_histories=histories)
        sale = self._sync(data)
        self.assertNotIn('GET invoices', self.fake.paths(), "off by default: Magento is not asked")
        self.assertFalse(sale.message_ids.filtered(lambda m: 'gift wrap' in (m.body or '')))
        self.store.comment_import = True
        invoices = listing([{'entity_id': 41, 'increment_id': '000000041', 'order_id': 5, 'comments': [
            {'entity_id': 901, 'comment': 'Paid by <b>transfer</b>', 'created_at': '2026-11-16 09:03:00'}]}])
        sale = self._sync(data, {'GET invoices': invoices})
        notes = sale.message_ids.filtered(lambda m: 'Magento' in (m.body or '') and 'comment' in (m.body or ''))
        self.assertEqual(len(notes), 2, "the order comment and the invoice comment, not the empty one")
        self.assertTrue(all(n.subtype_id == self.env.ref('mail.mt_note') for n in notes), "internal notes")
        gift = notes.filtered(lambda m: 'gift wrap' in m.body)
        self.assertIn('2026-11-16 09:01:00', gift.body)
        self.assertIn('customer notified', gift.body)
        transfer = notes.filtered(lambda m: 'transfer' in m.body)
        self.assertIn('&lt;b&gt;transfer', transfer.body, "the text of Magento is escaped")
        self.assertIn('000000041', transfer.body)
        self._sync(data, {'GET invoices': invoices})
        self.assertEqual(len(sale.message_ids.filtered(lambda m: 'gift wrap' in (m.body or ''))), 1, "once")

    def test_comment_on_linked_invoice(self):
        self.store.comment_import = True
        data = order(items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10)
        sale = self._sync(data, {'GET invoices': listing([])})
        sale.invoice_ids.write({'mag_invoice_id': '41', 'mag_store_id': self.store.id})
        invoices = listing([{'entity_id': 41, 'increment_id': '000000041', 'order_id': 5, 'comments': [
            {'entity_id': 902, 'comment': 'Checked', 'created_at': '2026-11-16 09:03:00'}]}])
        self._sync(data, {'GET invoices': invoices})
        self.assertTrue(sale.invoice_ids.message_ids.filtered(lambda m: 'Checked' in (m.body or '')))
        self.assertFalse(sale.message_ids.filtered(lambda m: 'Checked' in (m.body or '')))

    def test_optional_api_message(self):
        self.store.stock_api = 'msi'
        with mock_magento({'GET inventory/sources': (404, {'message': 'Request does not match any route.'})}), \
                self.assertRaisesRegex(UserError, 'Multi-Source Inventory'):
            self.store.action_mag_import_sources()


@tagged('post_install', '-at_install')
class TestDigestKpis(MagentoOrderCase):
    """ The KPIs of the shops in the digest (all connectors), and the Magento orders KPI. """

    def test_digest_kpis(self):
        self.store.refund_import = False
        a = self._sync(order(entity_id=11, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10.0))
        b = self._sync(order(entity_id=12, status='complete', state='complete',
                             items=[item(1, 10, 'MUG-1', 2, 10.0)], total=20.0))
        d = self._sync(order(entity_id=13, status='complete', state='complete',
                             items=[item(1, 10, 'MUG-1', 3, 10.0)], total=30.0))
        c = self._sync(order(entity_id=14, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10.0, paid=False))
        self._sync(order(entity_id=14, status='canceled', state='canceled', paid=False,
                         items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10.0))
        self.assertEqual((a.state, b.state, c.state, d.state), ('sale', 'sale', 'cancel', 'sale'))
        now = fields.Datetime.now()
        a.commitment_date = fields.Datetime.to_datetime('2026-11-20')  # still to deliver: late
        b.commitment_date = now + timedelta(days=2)  # delivered on time
        d.commitment_date = fields.Datetime.to_datetime('2026-11-17')  # delivered late
        b._connector_credit_note([(b.order_line[0], 1)], 10.0, 'R1')
        other = self.SaleOrder.create({'partner_id': a.partner_id.id, 'date_order': '2026-11-16 09:00:00',
                                       'order_line': [fields.Command.create({'product_id': self.mug.id,
                                                                             'price_unit': 100.0})]})
        other.action_confirm()
        digest = self.env['digest.digest'].create({'name': 'Test', 'company_id': self.env.company.id,
                                                   'kpi_om_magento_orders': True, 'kpi_om_connector_revenue': True})
        digest = digest.with_context(start_datetime=fields.Datetime.to_datetime('2026-11-15'),
                                     end_datetime=now + timedelta(days=1))
        self.assertEqual({name: digest[f'{name}_value'] for name in (
            'kpi_om_connector_revenue', 'kpi_om_connector_orders', 'kpi_om_connector_average',
            'kpi_om_connector_shipped', 'kpi_om_connector_ontime', 'kpi_om_connector_late',
            'kpi_om_connector_cancelled', 'kpi_om_connector_refunds', 'kpi_om_magento_orders')}, {
            'kpi_om_connector_revenue': 60.0, 'kpi_om_connector_orders': 3, 'kpi_om_connector_average': 20.0,
            'kpi_om_connector_shipped': 2, 'kpi_om_connector_ontime': 50.0, 'kpi_om_connector_late': 1,
            'kpi_om_connector_cancelled': 1, 'kpi_om_connector_refunds': 10.0, 'kpi_om_magento_orders': 3})
        self.assertIn('kpi_om_connector_ontime', digest._get_kpi_custom_settings(self.env.company,
                                                                                  self.env.user)['kpi_sequence'])


@tagged('post_install', '-at_install')
class TestMissingState(MagentoOrderCase):
    """ Create Missing States: a region of a Magento address unknown in Odoo is created in its country,
    once; without the option, the address gets no state, as before. """

    def _import(self, entity_id):
        billing = address(region_code='ZZ', region='Zed Region', country_id='FR', postcode='75001', city='Paris')
        data = order(entity_id=entity_id, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10.0, billing_address=billing)
        data['customer_email'] = f'jane{entity_id}@example.com'
        job = self.store._connector_enqueue('_connector_job_mag_import_order', {'id': entity_id}, model_name='sale.order')
        with mock_magento({f'GET orders/{entity_id}': data}):
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        return job._get_record()

    def test_create_missing_state(self):
        State = self.env['res.country.state']
        france = self.env.ref('base.fr')
        self.assertFalse(self._import(21).partner_invoice_id.state_id, "off: no state")
        self.assertFalse(State.search([('country_id', '=', france.id), ('code', '=', 'ZZ')]))
        self.store.partner_create_state = True
        sale = self._import(22)
        state = State.search([('country_id', '=', france.id), ('code', '=', 'ZZ')])
        self.assertEqual((len(state), state.name), (1, 'Zed Region'))
        self.assertEqual(sale.partner_invoice_id.state_id, state)
        self.assertEqual(self._import(23).partner_invoice_id.state_id, state, "never created twice")
        self.assertEqual(len(State.search([('country_id', '=', france.id), ('code', '=', 'ZZ')])), 1)


@tagged('post_install', '-at_install')
class TestFiscalPositionByOrigin(MagentoOrderCase):
    """ Fiscal Position by Origin: the rule of the country of the warehouse and of the delivery address
    gives the fiscal position of the order; off, the fiscal position is the one Odoo chooses, as before. """

    def test_fiscal_position_by_origin(self):
        origin = self.store.warehouse_id.partner_id.country_id or self.env.company.country_id
        if not origin:
            self.store.warehouse_id.partner_id.country_id = origin = self.env.ref('base.be')
        fiscal_position = self.env['account.fiscal.position'].create({'name': 'OSS France'})
        self.env['om.connector.fiscal.rule'].create([
            {'origin_country_id': origin.id, 'country_ids': [fields.Command.set(self.env.ref('base.de').ids)],
             'fiscal_position_id': self.env['account.fiscal.position'].create({'name': 'OSS Germany'}).id},
            {'origin_country_id': origin.id, 'country_ids': [fields.Command.set(self.env.ref('base.fr').ids)],
             'fiscal_position_id': fiscal_position.id},
        ])
        shipping = address(country_id='FR', region_code=None, postcode='75001', city='Paris', email=None)

        def imported(entity_id):
            data = order(entity_id=entity_id, items=[item(1, 10, 'MUG-1', 1, 10.0)], total=10.0)
            data['extension_attributes']['shipping_assignments'][0]['shipping']['address'] = shipping
            return self._sync(data)

        before = imported(31)
        self.assertNotEqual(before.fiscal_position_id, fiscal_position, "off: as Odoo chooses it")
        self.store.fiscal_position_by_origin = True
        sale = imported(32)
        self.assertEqual(sale.partner_shipping_id.country_id.code, 'FR')
        self.assertEqual(sale.fiscal_position_id, fiscal_position)
