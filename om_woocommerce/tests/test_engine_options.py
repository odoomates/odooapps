from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import address, item, mock_woo, order
from .test_order import WooOrderCase


class WooImportCase(WooOrderCase):

    def _import(self, data):
        """ Import through the job, which runs with the options of the store. """
        job = self.store._connector_enqueue('_connector_job_woo_import_order', {'id': data['id']},
                                            model_name='sale.order', dedupe_key=str(data['id']))
        with mock_woo({f"GET orders/{data['id']}": data}):
            job.action_run_now()
        self.assertEqual(job.state, 'done', job.error)
        return job._get_record()


@tagged('post_install', '-at_install')
class TestMissingState(WooImportCase):

    def test_create_missing_state(self):
        State = self.env['res.country.state']
        france = self.env.ref('base.fr')
        where = {'state': 'ZZ', 'country': 'FR', 'city': 'Paris', 'postcode': '75001'}

        def imported(order_id):
            data = order(order_id=order_id, items=[item(1, 10, 1, 10)], total=10.0)
            data.update(billing=address(email=f'jane{order_id}@example.com', **where),
                        shipping=address(email=None, phone='', **where))
            return self._import(data)

        self.assertFalse(imported(2001).partner_invoice_id.state_id, "off: no state, as before")
        self.assertFalse(State.search([('country_id', '=', france.id), ('code', '=', 'ZZ')]))
        self.store.partner_create_state = True
        state = imported(2002).partner_invoice_id.state_id
        self.assertEqual((state.country_id, state.code), (france, 'ZZ'))
        self.assertEqual(imported(2003).partner_invoice_id.state_id, state, "never created twice")
        self.assertEqual(State.search_count([('country_id', '=', france.id), ('code', '=', 'ZZ')]), 1)


@tagged('post_install', '-at_install')
class TestFiscalPositionByOrigin(WooImportCase):

    def test_fiscal_position_by_origin(self):
        warehouse = self.store.warehouse_id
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
        where = {'country': 'FR', 'city': 'Paris', 'postcode': '75001'}

        def imported(order_id):
            data = order(order_id=order_id, items=[item(1, 10, 1, 10)], total=10.0)
            data.update(billing=address(**where), shipping=address(email=None, phone='', **where))
            return self._import(data)

        self.assertNotEqual(imported(3001).fiscal_position_id, fiscal_position, "off: as Odoo chooses it")
        self.store.fiscal_position_by_origin = True
        sale = imported(3002)
        self.assertEqual(sale.partner_shipping_id.country_id.code, 'FR')
        self.assertEqual(sale.fiscal_position_id, fiscal_position)


@tagged('post_install', '-at_install')
class TestDigestKpis(WooImportCase):

    def test_digest_kpis(self):
        a = self._import(order(order_id=4001, items=[item(1, 10, 1, 10)], total=10.0))
        b = self._import(order(order_id=4002, items=[item(1, 10, 2, 20)], total=20.0))
        self.SaleOrder.create({'partner_id': a.partner_id.id, 'order_line': [
            fields.Command.create({'product_id': self.mug.id, 'price_unit': 100.0})]}).action_confirm()
        self.assertEqual((a.state, b.state), ('sale', 'sale'))
        digest = self.env['digest.digest'].create({'name': 'Test', 'company_id': self.env.company.id,
                                                   'kpi_om_woocommerce_orders': True})
        digest = digest.with_context(start_datetime=fields.Datetime.to_datetime('2026-11-15'),
                                     end_datetime=fields.Datetime.now() + timedelta(days=1))
        self.assertEqual((digest.kpi_om_woocommerce_orders_value, digest.kpi_om_connector_orders_value,
                          digest.kpi_om_connector_revenue_value), (2, 2, 30.0))
