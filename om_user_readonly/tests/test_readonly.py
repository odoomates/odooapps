# A read-only user reads and changes nothing but what a session needs.
from lxml import etree

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

REFUSED = 'You are a read-only user'


@tagged('post_install', '-at_install')
class TestReadonlyUser(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.reader = new_test_user(cls.env, 'om_ro_reader', groups='base.group_user,base.group_partner_manager')
        cls.reader.om_readonly = True
        cls.colleague = new_test_user(cls.env, 'om_ro_colleague', groups='base.group_user,base.group_partner_manager')
        cls.partner = cls.env['res.partner'].create({'name': 'Read-only Partner'})

    def as_reader(self, model):
        return self.env[model].with_user(self.reader)

    @mute_logger('odoo.models')
    def test_no_data_is_changed(self):
        Partner = self.as_reader('res.partner')
        self.assertEqual(Partner.browse(self.partner.id).name, 'Read-only Partner')
        with self.assertRaisesRegex(AccessError, REFUSED):
            Partner.create({'name': 'Created'})
        with self.assertRaisesRegex(AccessError, REFUSED):
            Partner.browse(self.partner.id).write({'name': 'Changed'})
        with self.assertRaisesRegex(AccessError, REFUSED):
            Partner.browse(self.partner.id).unlink()
        with self.assertRaises(AccessError):
            self.as_reader('ir.attachment').create({
                'name': 'file.txt', 'raw': b'x', 'res_model': 'res.partner', 'res_id': self.partner.id})
        # another user is not touched
        self.env['res.partner'].with_user(self.colleague).browse(self.partner.id).write({'name': 'By a Colleague'})
        self.assertEqual(self.partner.name, 'By a Colleague')

    def test_no_chatter(self):
        partner = self.as_reader('res.partner').browse(self.partner.id)
        with self.assertRaisesRegex(UserError, REFUSED):
            partner.message_post(body='Hello')
        with self.assertRaisesRegex(UserError, REFUSED):
            partner.message_post(body='A note', subtype_xmlid='mail.mt_note')
        with self.assertRaisesRegex(UserError, REFUSED):
            partner.message_subscribe(partner_ids=self.reader.partner_id.ids)
        with self.assertRaisesRegex(UserError, REFUSED):
            partner.message_unsubscribe(partner_ids=self.reader.partner_id.ids)
        with self.assertRaisesRegex(UserError, REFUSED):
            partner.activity_schedule('mail.mail_activity_data_todo', user_id=self.reader.id)
        activity = self.partner.activity_schedule('mail.mail_activity_data_todo', user_id=self.reader.id)
        with self.assertRaisesRegex(UserError, REFUSED):
            activity.with_user(self.reader).action_feedback(feedback='Done')
        self.assertTrue(activity.exists())
        message = self.partner.message_post(body='By the administrator')
        with self.assertRaisesRegex(UserError, REFUSED):
            message.with_user(self.reader)._message_reaction('👍', 'add', self.reader.partner_id, self.env['mail.guest'])
        # posting matches no record: refused before an upload too
        operation = self.as_reader('res.partner')._get_mail_message_access(self.partner.ids, 'create')
        self.assertFalse(self.as_reader('res.partner').browse(self.partner.id).has_access(operation))

    def test_what_a_session_needs(self):
        reader = self.reader.with_user(self.reader)
        reader.write({'tz': 'Europe/Brussels', 'signature': '<p>Reader</p>'})
        self.assertEqual(self.reader.tz, 'Europe/Brussels')
        settings = self.env['res.users.settings'].with_user(self.reader)._find_or_create_for_user(self.reader)
        settings.write({'channel_notifications': 'no_notif'})
        self.reader.with_user(self.reader)._update_last_login()
        self.assertTrue(self.as_reader('res.users.identitycheck').create({}))
        message = self.partner.message_post(body='For the reader', partner_ids=self.reader.partner_id.ids)
        notification = self.env['mail.notification'].search([
            ('mail_message_id', '=', message.id), ('res_partner_id', '=', self.reader.partner_id.id)])
        notification.with_user(self.reader).write({'is_read': True})
        self.assertTrue(notification.is_read)
        # but nothing else on their own user, nor another user
        with self.assertRaisesRegex(UserError, REFUSED):
            reader.write({'login': 'om_ro_renamed'})
        with self.assertRaises(AccessError):
            self.colleague.with_user(self.reader).write({'tz': 'Europe/Brussels'})

    def test_views_offer_no_change(self):
        def attributes(model, view_type):
            arch = self.env[model].with_user(self.reader).get_view(view_type=view_type)['arch']
            tree = etree.fromstring(arch)
            return {name: tree.get(name) for name in ('create', 'edit', 'delete')}
        self.assertEqual(attributes('res.partner', 'form'), {'create': 'False', 'edit': 'False', 'delete': 'False'})
        self.assertEqual(attributes('res.partner', 'list'), {'create': 'False', 'edit': 'False', 'delete': 'False'})
        # the users as for anybody: the own preferences stay editable
        reader_users = attributes('res.users', 'form')
        self.reader.om_readonly = False
        self.assertEqual(attributes('res.users', 'form'), reader_users)
        self.assertIsNone(attributes('res.partner', 'form')['edit'])

    def test_who_can_be_read_only(self):
        admin = new_test_user(self.env, 'om_ro_admin', groups='base.group_user,base.group_system')
        with self.assertRaises(ValidationError):
            admin.om_readonly = True
        with self.assertRaises(ValidationError):
            self.reader.groups_id |= self.env.ref('base.group_system')
        with self.assertRaises(ValidationError):
            self.env.ref('base.user_admin').om_readonly = True
        # a user manager made read only cannot free themselves
        manager = new_test_user(self.env, 'om_ro_manager', groups='base.group_user,base.group_erp_manager')
        manager.om_readonly = True
        with self.assertRaisesRegex(UserError, 'your own read-only setting'):
            manager.with_user(manager).write({'om_readonly': False})
        # and back to normal once unticked
        self.reader.om_readonly = False
        self.as_reader('res.partner').browse(self.partner.id).write({'name': 'Writable Again'})
        self.assertEqual(self.partner.name, 'Writable Again')
