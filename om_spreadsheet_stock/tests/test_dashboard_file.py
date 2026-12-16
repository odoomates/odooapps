import json

from odoo.tests import TransactionCase, new_test_user, tagged

from .common import DASHBOARD, DASHBOARD_FILE, built_files, shipped_file


@tagged('post_install', '-at_install')
class TestDashboardFile(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dashboard = cls.env.ref(DASHBOARD)

    def test_files_are_built_from_the_script(self):
        """ The shipped files are the ones the build script writes: run it after changing the dashboard """
        files = built_files()
        self.assertIn(DASHBOARD_FILE, files)
        for file_name, content in files.items():
            with self.subTest(file=file_name):
                self.assertEqual(shipped_file(file_name), content)

    def test_every_period_figure_has_the_filters(self):
        """ The open work has no period; the counts and the stock have no operation type """
        snapshot = shipped_file()
        labels = {item['id']: item['label'] for item in snapshot['globalFilters']}
        expected = {
            'Transfers Done': {'Period', 'Warehouse', 'Operation Type'},
            'Transfers Done Late': {'Period', 'Warehouse', 'Operation Type'},
            'Transfers Done With a Backorder': {'Period', 'Warehouse', 'Operation Type'},
            'Lines Done': {'Period', 'Warehouse', 'Operation Type'},
            'Counts': {'Period', 'Warehouse'},
            'Counts With a Difference': {'Period', 'Warehouse'},
        }
        for source in [*snapshot['pivots'].values(), *snapshot['lists'].values()]:
            default = {'Warehouse'} if source['model'] == 'stock.quant' else {'Warehouse', 'Operation Type'}
            with self.subTest(source=source['name']):
                self.assertEqual(
                    {labels[filter_id] for filter_id in source['fieldMatching']}, expected.get(source['name'], default))
        for figure in snapshot['sheets'][0]['figures']:
            for matching in figure['data'].get('fieldMatching', {}).values():
                self.assertEqual({labels[filter_id] for filter_id in matching}, expected['Transfers Done'])

    def test_cards_open_the_records_they_count(self):
        """ A card is linked to a list with the domain of its pivot """
        snapshot = shipped_file()
        links = snapshot['odooLinkReferences']
        by_name = {}
        for pivot in snapshot['pivots'].values():
            by_name[pivot['name']] = pivot['domain']
        cards = [figure for figure in snapshot['sheets'][0]['figures'] if figure['data'].get('type') == 'scorecard']
        self.assertEqual(len(cards), 11)
        for figure in cards:
            self.assertIn(figure['id'], links, figure['data']['title']['text'])
        for source in snapshot['lists'].values():
            if source['name'] in by_name:
                self.assertEqual(source['domain'], by_name[source['name']], source['name'])

    def test_sample_holds_values_only(self):
        sample = self.dashboard._get_sample_dashboard()
        self.assertFalse(sample['pivots'] or sample['lists'] or sample['globalFilters'])
        cells = [value for sheet in sample['sheets'] for value in sheet['cells'].values()]
        self.assertTrue(cells)
        self.assertFalse([value for value in cells if isinstance(value, str) and value.startswith('=')])
        self.assertNotIn('"type": "odoo"', json.dumps(sample))

    def test_expiring_lots_only_with_expiration_dates(self):
        """ The card of the expiring lots is there when the lots have expiration dates, without a trace of it when
        they have not """
        snapshot = json.loads(self.dashboard._get_serialized_readonly_dashboard())['snapshot']
        expiry = 'expiration_date' in self.env['stock.quant']._fields
        figures = [figure['data']['title']['text'] for figure in snapshot['sheets'][0]['figures']]
        self.assertEqual('Lots Expiring in 30 Days' in figures, expiry)
        self.assertEqual('expiration_date' in json.dumps(snapshot), expiry)
        for link in snapshot['odooLinkReferences'].values():
            self.assertIn(link['dataSourceCoreId'], snapshot['lists'])
        # the part added on request fits in the dashboard
        self.dashboard._om_add_expiring_lots(snapshot := shipped_file())
        self.assertEqual(len(snapshot['sheets']), 3)
        self.assertEqual(len(snapshot['pivots']), snapshot['pivotNextId'] - 1)
        self.assertEqual(len(snapshot['lists']), snapshot['listNextId'] - 1)

    def test_stock_users_only(self):
        worker = new_test_user(self.env, login='dashboard_stock', groups='stock.group_stock_user')
        employee = new_test_user(self.env, login='dashboard_employee', groups='base.group_user')
        Dashboard = self.env['spreadsheet.dashboard']
        self.assertIn(self.dashboard, Dashboard.with_user(worker).search([]))
        self.assertNotIn(self.dashboard, Dashboard.with_user(employee).search([]))
