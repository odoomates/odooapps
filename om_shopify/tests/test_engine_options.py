from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import ShopifyCase, line, mock_shopify, order


class ShopifyOrderCase(ShopifyCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store.state = 'connected'
        cls.mug = cls.env['product.product'].create({
            'name': 'Mug', 'default_code': 'MUG-1', 'list_price': 10.0, 'invoice_policy': 'order', 'taxes_id': False})
        template = cls.env['om.shopify.product.template'].create({
            'store_id': cls.store.id, 'external_id': 'gid://shopify/Product/1', 'product_tmpl_id': cls.mug.product_tmpl_id.id})
        cls.env['om.shopify.product'].create({
            'store_id': cls.store.id, 'external_id': 'gid://shopify/ProductVariant/11', 'product_id': cls.mug.id,
            'template_binding_id': template.id, 'inventory_item_gid': 'gid://shopify/InventoryItem/11', 'tracked': True})
        cls.SaleOrder = cls.env['sale.order']

    def _import(self, answer, gid='gid://shopify/Order/1001'):
        """ Import through the job, which runs with the options of the store. """
        job = self.store._connector_enqueue('_connector_job_shopify_import_order', {'id': gid}, model_name='sale.order',
                                            dedupe_key=gid)
        with mock_shopify({'OmShopifyOrder': answer}):
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        return job._get_record()

    def _address(self, **values):
        return {'firstName': 'Jane', 'lastName': 'Doe', 'name': 'Jane Doe', 'company': None,
                'address1': '1 Rue de Rivoli', 'address2': None, 'city': 'Paris', 'zip': '75001',
                'provinceCode': None, 'countryCodeV2': 'FR', 'phone': None, **values}


@tagged('post_install', '-at_install')
class TestCustomerOptions(ShopifyOrderCase):
    """ The customer reference prefix and tags of the engine, on the contacts of a Shopify store. """

    def test_customer_reference_and_tags(self):
        Partner = self.env['res.partner']
        partner = Partner.create({'name': 'Ann Lee'})
        delivery = Partner.create({'name': 'Ann Lee', 'type': 'delivery', 'parent_id': partner.id})
        self.store._connector_customer_imported(partner, '4273', new=True, addresses=delivery)
        self.assertEqual((partner.ref, delivery.ref, partner.category_id), (False, False, Partner.category_id),
                         "no prefix, no tags: nothing changes")
        tag = self.env['res.partner.category'].create({'name': 'Internet Customer'})
        self.store.write({'partner_ref_prefix': 'SHOP-', 'partner_category_ids': [fields.Command.set(tag.ids)]})
        other = Partner.create({'name': 'Ann Lee', 'type': 'delivery', 'parent_id': partner.id})
        self.store._connector_customer_imported(partner, '4273', new=True, addresses=delivery | other)
        self.assertEqual((partner.ref, delivery.ref, other.ref), ('SHOP-4273', 'SHOP-4273-CONTACT', 'SHOP-4273-CONTACT-2'))
        self.assertEqual(partner.category_id, tag)
        partner.write({'ref': 'KEEP', 'category_id': False})
        self.store._connector_customer_imported(partner, '4273', addresses=delivery)
        self.assertEqual((partner.ref, partner.category_id), ('KEEP', Partner.category_id),
                         "a reference set is kept; tags only for a new contact")


@tagged('post_install', '-at_install')
class TestMissingState(ShopifyOrderCase):

    def test_create_missing_state(self):
        State = self.env['res.country.state']
        france = self.env.ref('base.fr')
        address = self._address(provinceCode='ZZ')

        def imported(gid):
            data = order(gid=gid, name=f'#{gid}', lines=[line(1, 11, 1, 1, 10)], total=10, email=f'jane{gid}@example.com',
                         billingAddress=address, shippingAddress=address)
            return self._import(data, f'gid://shopify/Order/{gid}')

        self.assertFalse(imported(2001).partner_invoice_id.state_id, "off: no state, as before")
        self.assertFalse(State.search([('country_id', '=', france.id), ('code', '=', 'ZZ')]))
        self.store.partner_create_state = True
        state = imported(2002).partner_invoice_id.state_id
        self.assertEqual((state.country_id, state.code), (france, 'ZZ'))
        self.assertEqual(imported(2003).partner_invoice_id.state_id, state, "never created twice")
        self.assertEqual(State.search_count([('country_id', '=', france.id), ('code', '=', 'ZZ')]), 1)


@tagged('post_install', '-at_install')
class TestFiscalPositionByOrigin(ShopifyOrderCase):

    def test_fiscal_position_by_origin(self):
        warehouse = self.store.warehouse_id or self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1)
        origin = warehouse.partner_id.country_id or self.env.company.country_id
        if not origin:
            warehouse.partner_id.country_id = origin = self.env.ref('base.be')
        fiscal_position = self.env['account.fiscal.position'].create({'name': 'OSS France'})
        self.env['om.connector.fiscal.rule'].create([
            {'origin_country_id': origin.id, 'country_ids': [fields.Command.set(self.env.ref('base.de').ids)],
             'fiscal_position_id': self.env['account.fiscal.position'].create({'name': 'OSS Germany'}).id},
            {'origin_country_id': origin.id, 'country_ids': [fields.Command.set(self.env.ref('base.fr').ids)],
             'fiscal_position_id': fiscal_position.id},
        ])
        address = self._address()

        def imported(gid):
            data = order(gid=gid, name=f'#{gid}', lines=[line(1, 11, 1, 1, 10)], total=10,
                         billingAddress=address, shippingAddress=address)
            return self._import(data, f'gid://shopify/Order/{gid}')

        self.assertNotEqual(imported(3001).fiscal_position_id, fiscal_position, "off: as Odoo chooses it")
        self.store.fiscal_position_by_origin = True
        sale = imported(3002)
        self.assertEqual(sale.partner_shipping_id.country_id.code, 'FR')
        self.assertEqual(sale.fiscal_position_id, fiscal_position)


@tagged('post_install', '-at_install')
class TestDigestKpis(ShopifyOrderCase):
    """ The KPIs of the shops in the digest (all connectors), and the Shopify orders KPI kept. """

    def test_digest_kpis(self):
        def imported(gid, qty, **extra):
            data = order(gid=gid, name=f'#{gid}', lines=[line(gid, 11, 1, qty, 10)], total=10 * qty, **extra)
            return self._import(data, f'gid://shopify/Order/{gid}')

        a, b = imported(4001, 1), imported(4002, 2)
        c = imported(4003, 1, financial='PENDING')
        c.action_cancel()
        self.assertEqual((a.state, b.state, c.state), ('sale', 'sale', 'cancel'))
        now = fields.Datetime.now()
        a.commitment_date = fields.Datetime.to_datetime('2026-11-20')  # still to deliver: late
        b.commitment_date = now + timedelta(days=2)
        b._connector_deliver()  # delivered on time
        b._connector_credit_note([(b.order_line.filtered('product_id'), 1)], 10.0, 'R1')
        other = self.SaleOrder.create({'partner_id': a.partner_id.id, 'date_order': '2026-11-16 09:00:00',
                                       'order_line': [fields.Command.create({'product_id': self.mug.id,
                                                                             'price_unit': 100.0})]})
        other.action_confirm()
        digest = self.env['digest.digest'].create({'name': 'Test', 'company_id': self.env.company.id,
                                                   'kpi_om_shopify_orders': True, 'kpi_om_connector_revenue': True})
        digest = digest.with_context(start_datetime=fields.Datetime.to_datetime('2026-11-15'),
                                     end_datetime=now + timedelta(days=1))
        self.assertEqual({name: digest[f'{name}_value'] for name in (
            'kpi_om_connector_revenue', 'kpi_om_connector_orders', 'kpi_om_connector_average',
            'kpi_om_connector_shipped', 'kpi_om_connector_ontime', 'kpi_om_connector_late',
            'kpi_om_connector_cancelled', 'kpi_om_connector_refunds', 'kpi_om_shopify_orders')}, {
            'kpi_om_connector_revenue': 30.0, 'kpi_om_connector_orders': 2, 'kpi_om_connector_average': 15.0,
            'kpi_om_connector_shipped': 1, 'kpi_om_connector_ontime': 100.0, 'kpi_om_connector_late': 1,
            'kpi_om_connector_cancelled': 1, 'kpi_om_connector_refunds': 10.0, 'kpi_om_shopify_orders': 2})
        settings = digest._get_kpi_custom_settings(self.env.company, self.env.user)
        self.assertEqual(settings['kpi_action']['kpi_om_connector_revenue'], 'sale.action_orders')
