from datetime import datetime

from odoo.addons.om_connector_base.tests.test_queue_upgrade import load_migration


class SyncTakeOverMixin:
    """ The update of a connector to the Sync Schedule, on the scheduled actions of its previous
    version (made here: a new database has none). To mix with a TransactionCase that has ``store``
    and sets ``MODULE``, ``VERSION`` (of the migration) and ``CRONS``: ``{sync key: (xml id of the
    old scheduled action, its code)}``. """
    MODULE = VERSION = None
    CRONS = {}

    def _old_cron(self, xmlid, code, **vals):
        module, name = xmlid.split('.')
        cron = self.env['ir.cron'].with_context(active_test=False).search(
            [('id', '=', self.env['ir.model.data']._xmlid_to_res_id(xmlid, raise_if_not_found=False) or 0)])
        if cron:
            cron.write(vals)
            return cron
        cron = self.env['ir.cron'].create({
            'name': name, 'model_id': self.env['ir.model']._get_id(self.store._name), 'state': 'code', 'code': code,
            'interval_number': 15, 'interval_type': 'minutes', **vals})
        self.env['ir.model.data'].create({'module': module, 'name': name, 'model': 'ir.cron', 'res_id': cron.id,
                                          'noupdate': True})
        return cron

    def _take_over_case(self, changed_key, off_key):
        """ The sync ``changed_key`` keeps the timing changed by hand, the one of ``off_key`` (its
        scheduled action off) is turned off; the scheduled actions are retired, once. """
        crons = {}
        for key, (xmlid, code) in self.CRONS.items():
            vals = {'nextcall': datetime(2026, 12, 3, 6, 7), 'lastcall': datetime(2026, 12, 3, 5, 52)}
            if key == changed_key:
                vals.update(interval_number=7, interval_type='minutes')
            if key == off_key:
                vals['active'] = False
            crons[key] = self._old_cron(xmlid, code, **vals)
        field = next(d['field'] for d in self.store._connector_syncs() if d['key'] == off_key)
        self.store[field] = True
        self.env['om.connector.sync'].search([('backend_model', '=', self.store._name)]).unlink()
        self.env.flush_all()
        migrate = load_migration(self.MODULE, self.VERSION)
        migrate(self.env.cr, 'previous')
        self.env.invalidate_all()
        syncs = {s.key: s for s in self.store.connector_sync_ids}
        self.assertEqual(set(syncs), {d['key'] for d in self.store._connector_syncs()})
        changed = syncs[changed_key]
        self.assertEqual((changed.interval_number, changed.interval_type), (7, 'minutes'))
        self.assertEqual(changed.next_run, datetime(2026, 12, 3, 6, 7), "the next run of the scheduled action")
        self.assertEqual(changed.last_run, datetime(2026, 12, 3, 5, 52))
        self.assertFalse(self.store[field], "a scheduled action that was off turns its sync off")
        self.assertFalse(any(c.active for c in crons.values()), "the scheduled actions are retired")
        # once: a second run changes nothing, even after the user changed a timing
        changed.interval_number = 20
        self.store[field] = True
        migrate(self.env.cr, 'previous')
        self.env.invalidate_all()
        self.assertEqual(changed.interval_number, 20)
        self.assertTrue(self.store[field])

    def _runner_case(self, expected):
        """ All syncs due: the runner queues the jobs of ``expected`` (job methods) for the store, as
        the scheduled actions did; with the settings off, nothing. """
        Job = self.env['om.connector.job']
        domain = self.store._connector_job_domain()
        self.store.connector_sync_ids.write({'next_run': datetime(2026, 1, 1)})
        self.env['om.connector.sync']._cron_run_syncs()
        self.assertEqual(set(Job.search(domain).mapped('method_name')), set(expected))
        Job.search(domain).unlink()
        for definition in self.store._connector_syncs():
            self.store[definition['field']] = False
        self.store.connector_sync_ids.write({'next_run': datetime(2026, 1, 1)})
        self.env['om.connector.sync']._cron_run_syncs()
        self.assertFalse(Job.search(domain))
