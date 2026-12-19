from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMapGeocode(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Partner = cls.env['res.partner']
        # only the partners of this test are in the queue
        Partner.search([('om_map_geocode_state', '!=', False)]).om_map_geocode_state = False
        address = {'street': '1 Main Street', 'city': 'Springfield', 'country_id': cls.env.ref('base.us').id}
        # first in the queue, but already located
        cls.queued_located = Partner.create({
            'name': 'Queued but located', 'om_map_geocode_state': 'queued',
            'partner_latitude': 10.0, 'partner_longitude': 20.0, **address,
        })
        cls.queued = Partner.create([
            {'name': f'Queued {index}', 'om_map_geocode_state': 'queued', **address} for index in range(5)
        ])
        cls.not_queued = Partner.create({'name': 'Not queued', **address})

    def _run_cron(self, batch_size):
        located = []

        def fake_geo_localize(partner, *args, **kwargs):
            located.append(partner.id)
            return (45.0, 5.0)

        with patch.object(type(self.env['res.partner']), '_geo_localize', fake_geo_localize), \
                patch.object(type(self.env['ir.cron']), '_commit_progress', return_value=float('inf')):
            self.env['res.partner']._om_map_cron_geocode(batch_size=batch_size)
        return self.env['res.partner'].browse(located)

    def test_cron_batch_only_partners_without_coordinates(self):
        located = self._run_cron(batch_size=2)
        # the batch size is respected, in the order of the queue
        self.assertEqual(located, self.queued[:2])
        self.assertEqual(self.queued[:2].mapped('partner_latitude'), [45.0, 45.0])
        self.assertEqual(self.queued[:2].mapped('om_map_geocode_state'), [False, False])
        # partners already located are never sent to the geocoding service and leave the queue
        self.assertEqual(self.queued_located.partner_latitude, 10.0)
        self.assertFalse(self.queued_located.om_map_geocode_state)
        # partners not queued are left alone
        self.assertFalse(self.not_queued.partner_latitude)
        self.assertEqual(self.queued[2:].mapped('om_map_geocode_state'), ['queued'] * 3)

        located = self._run_cron(batch_size=10)
        self.assertEqual(located, self.queued[2:])
        self.assertFalse(self.not_queued.partner_latitude)

    def test_not_found_marked(self):
        with patch.object(type(self.env['res.partner']), '_geo_localize', lambda *args, **kwargs: None), \
                patch.object(type(self.env['ir.cron']), '_commit_progress', return_value=float('inf')):
            self.env['res.partner']._om_map_cron_geocode(batch_size=10)
        self.assertEqual(set(self.queued.mapped('om_map_geocode_state')), {'failed'})
