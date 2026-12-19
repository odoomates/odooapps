from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user


class QueueCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, 'queue_user', groups='om_queue.group_om_queue_user')
        cls.queue = cls.env['om.queue'].create({'name': "Clinic", 'tz': 'UTC'})
        cls.general, cls.payments = cls.env['om.queue.service'].create([
            {'name': "General", 'prefix': "A", 'queue_id': cls.queue.id, 'sequence': 1},
            {'name': "Payments", 'prefix': "B", 'queue_id': cls.queue.id, 'sequence': 2},
        ])
        cls.counter_1, cls.counter_2 = cls.env['om.queue.counter'].create([
            {'name': "Counter 1", 'queue_id': cls.queue.id},
            {'name': "Counter 2", 'queue_id': cls.queue.id, 'service_ids': [Command.set(cls.payments.ids)]},
        ])
        cls.partner = cls.env['res.partner'].create({'name': "Jane Private", 'phone': "+1 555 0100"})

    def issue(self, service, **kwargs):
        return self.env['om.queue'].issue_token(service, **kwargs)
