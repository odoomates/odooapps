from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .fake_meta import WABA_ID, fake_meta
from .test_om_whatsapp_meta import MetaCase


@tagged('post_install', '-at_install')
class TestOmWhatsappMetaButtons(MetaCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.alice.ref = 'C 042/é'
        cls.template = cls.env['om.whatsapp.template'].create({
            'name': 'Delivery Tomorrow',
            'model_id': cls.env['ir.model']._get_id('res.partner'),
            'account_id': cls.account.id,
            'body': 'Hello {{ object.name }}, we come tomorrow.',
            'button_ids': [
                Command.create({'sequence': 1, 'type': 'quick_reply', 'text': 'Confirm', 'key': 'delivery_ok'}),
                Command.create({'sequence': 2, 'type': 'quick_reply', 'text': 'Another day'}),
                Command.create({'sequence': 3, 'type': 'url', 'text': 'Follow',
                                'value': 'https://example.com/orders/{{ object.ref }}', 'sample': 'S00042'}),
                Command.create({'sequence': 4, 'type': 'phone', 'text': 'Call us', 'value': '+32 470 99 99 99'}),
                Command.create({'sequence': 5, 'type': 'copy_code', 'value': 'SUMMER20'}),
            ],
        })

    def _approve(self, template=None):
        (template or self.template).with_context(om_whatsapp_meta_sync=True).write(
            {'meta_status': 'APPROVED', 'meta_template_id': 'tpl-1', 'meta_waba_id': WABA_ID})

    def _send(self, meta, template=None):
        meta.sent.clear()
        self.env['om.whatsapp.composer'].with_user(self.manager).with_context(
            active_model='res.partner', active_ids=self.alice.ids, active_id=self.alice.id,
        ).create({'account_id': self.account.id, 'template_id': (template or self.template).id}).action_send()
        return meta.sent

    def test_submit_and_send(self):
        with fake_meta() as meta:
            self._connect()
            self.template.action_meta_submit()
            self.assertEqual(meta.templates[0]['components'][-1], {'type': 'BUTTONS', 'buttons': [
                {'type': 'QUICK_REPLY', 'text': 'Confirm'},
                {'type': 'QUICK_REPLY', 'text': 'Another day'},
                {'type': 'URL', 'text': 'Follow', 'url': 'https://example.com/orders/{{1}}', 'example': ['S00042']},
                {'type': 'PHONE_NUMBER', 'text': 'Call us', 'phone_number': '+32 470 99 99 99'},
                {'type': 'COPY_CODE', 'example': 'SUMMER20'},
            ]})
            self._approve()
            sent = self._send(meta)
        self.assertEqual(sent[0]['template']['components'], [
            {'type': 'body', 'parameters': [{'type': 'text', 'text': 'Alice'}]},
            {'type': 'button', 'index': 0, 'sub_type': 'quick_reply',
             'parameters': [{'type': 'payload', 'payload': 'delivery_ok'}]},
            {'type': 'button', 'index': 2, 'sub_type': 'url',
             'parameters': [{'type': 'text', 'text': 'C%20042/%C3%A9'}]},
            {'type': 'button', 'index': 4, 'sub_type': 'copy_code', 'parameters': [
                {'type': 'coupon_code', 'coupon_code': 'SUMMER20'}]},
        ])

    def test_a_link_without_its_end_does_not_go(self):
        self._approve()
        with fake_meta() as meta:
            self._connect()
            self.alice.ref = False
            self.assertFalse(self._send(meta))
        notification = self.env['mail.notification'].search([('res_partner_id', '=', self.alice.id),
                                                             ('notification_type', '=', 'om_social')], limit=1)
        self.assertIn('its field is empty', notification.failure_reason)

    def test_the_whole_link_in_the_field(self):
        button = self.template.button_ids[2]
        button.value = "https://example.com/{{ 'https://example.com/my/1?access_token=a-b' }}"
        self.assertEqual(button._field_value(self.alice), 'my/1?access_token=a-b')
        button.value = "https://example.com/{{ '/my/1' }}"
        self.assertEqual(button._field_value(self.alice), 'my/1')

    def test_limits_of_meta(self):
        def refused(message, *buttons, **values):
            template = self.template.copy({'button_ids': [Command.clear()], **values})
            template.button_ids = [Command.create({'sequence': index, 'text': 'Go', **button})
                                   for index, button in enumerate(buttons)]
            with self.assertRaisesRegex(UserError, message):
                template._meta_check()

        reply, link = {'type': 'quick_reply'}, {'type': 'url', 'value': 'https://example.com/a'}
        refused('10 buttons', *[reply] * 11)
        refused('2 button', link, link, link)
        refused('1 button', *[{'type': 'phone', 'value': '+32470999999'}] * 2)
        refused('side by side', reply, link, reply)
        refused('side by side', link, reply, link)
        refused('25 characters', {'type': 'quick_reply', 'text': 'x' * 26})
        refused('no label', {'type': 'quick_reply', 'text': False})
        refused('starts with https', {'type': 'url', 'value': 'example.com'})
        refused('at its end', {'type': 'url', 'value': 'https://example.com/{{ object.ref }}/x'})
        refused('needs a /', {'type': 'url', 'value': 'https://example.com{{ object.ref }}'})
        refused('country code', {'type': 'phone', 'value': 'call me'})
        refused('20 characters', {'type': 'copy_code', 'value': 'x' * 21})
        refused('authentication', reply, meta_category='AUTHENTICATION')

    def test_what_needs_a_new_approval(self):
        self._approve()
        link, code = self.template.button_ids[2], self.template.button_ids[4]
        self.template.button_ids = [Command.update(link.id, {'value': 'https://example.com/orders/{{ object.email }}'}),
                                    Command.update(code.id, {'value': 'WINTER20'}),
                                    Command.update(self.template.button_ids[0].id, {'key': 'ok'})]
        self.assertEqual(self.template.meta_status, 'APPROVED')
        link.value = 'https://example.com/invoices/{{ object.email }}'
        self.assertEqual(self.template.meta_status, 'draft')
        self._approve()
        self.template.button_ids = [Command.delete(link.id)]
        self.assertEqual(self.template.meta_status, 'draft')

    def test_sync(self):
        remote = {'id': 'tpl-9', 'name': 'made_in_meta', 'language': 'en', 'status': 'APPROVED', 'category': 'UTILITY',
                  'components': [{'type': 'BODY', 'text': 'Hi'}, {'type': 'BUTTONS', 'buttons': [
                      {'type': 'QUICK_REPLY', 'text': 'Stop'},
                      {'type': 'URL', 'text': 'Pay', 'url': 'https://example.com/pay/{{1}}',
                       'example': ['https://example.com/pay/42']},
                      {'type': 'PHONE_NUMBER', 'text': 'Call', 'phone_number': '+32470999999'},
                      {'type': 'COPY_CODE', 'text': 'Copy offer code', 'example': ['SAVE']},
                      {'type': 'FLOW', 'text': 'Book', 'flow_id': 1},
                  ]}]}
        with fake_meta() as meta:
            self._connect()
            meta.templates.append(remote)
            self.account._meta_sync_templates()
            template = self.env['om.whatsapp.template'].with_context(active_test=False).search(
                [('meta_template_id', '=', 'tpl-9')])
            self.assertEqual(template.button_ids.mapped('type'), ['quick_reply', 'url', 'phone', 'copy_code', 'other'])
            self.assertEqual(template.button_ids[1].sample, '42')
            remote_buttons = remote['components'][1]['buttons']
            self.assertEqual(template._meta_button_signature(),
                             [template.button_ids._meta_signature_of(button) for button in remote_buttons])
            # its fields are not chosen yet: refused, rather than a link to nothing
            self.assertFalse(self._send(meta, template))
            # a template known before the buttons were: they come, its approval stays
            template.with_context(om_whatsapp_meta_sync=True).button_ids = [Command.clear()]
            self.account._meta_sync_templates()
            self.assertEqual((len(template.button_ids), template.meta_status), (5, 'APPROVED'))
            # changed in Odoo, not submitted: what Meta approved is another one
            template.button_ids[4].unlink()
            self.assertEqual(template.meta_status, 'draft')
            self.account._meta_sync_templates()
            self.assertEqual(template.meta_status, 'draft')

    def test_preview(self):
        preview = str(self.template.preview)
        self.assertEqual(preview.count('class="o_om_whatsapp_preview_button"'), 3)
        self.assertIn('Confirm', preview)
        self.assertIn('See all options', preview)
        self.template.button_ids = [Command.clear(), Command.create({'type': 'quick_reply', 'text': '<b>Yes</b>'})]
        self.assertIn('&lt;b&gt;Yes', str(self.template.preview))

    def test_a_tapped_button(self):
        """ The answer goes to the conversation and the document, with its
        key; the hook is called once, even when Meta posts it again. """
        self._approve()
        calls = []
        with fake_meta() as meta:
            self._connect()
            self._send(meta)
            # another document of the same customer, written to since
            company = self.env['res.partner'].create({'name': 'Alice & Co'})
            company._message_om_whatsapp(self.account, 'News', '+32470123456', partner=self.alice, status='pending')
            quoted = self.alice.message_ids.filtered('om_social_message_id').om_social_message_id
            tapped = {'contacts': [{'wa_id': '32470123456', 'profile': {'name': 'Alice'}}], 'messages': [{
                'from': '32470123456', 'id': 'wamid.tap', 'type': 'button', 'context': {'id': quoted},
                'button': {'payload': 'delivery_ok', 'text': 'Confirm'}}]}
            with patch.object(type(self.account), '_om_whatsapp_button_tapped', autospec=True,
                              side_effect=lambda account, *args: calls.append(args)):
                self.account._meta_process_webhook('messages', tapped)
                self.account._meta_process_webhook('messages', tapped)
        messages = self.env['mail.message'].search([('om_social_message_id', '=', 'wamid.tap')])
        self.assertEqual(set(messages.mapped('model')), {'res.partner', 'discuss.channel'})
        self.assertEqual(set(messages.mapped('om_whatsapp_button')), {'delivery_ok'})
        self.assertEqual({message._om_social_text() for message in messages}, {'Confirm'})
        self.assertEqual(messages.filtered(lambda m: m.model == 'res.partner').res_id, self.alice.id)
        conversation = messages.filtered(lambda m: m.model == 'discuss.channel')
        self.assertEqual(calls, [(conversation, 'delivery_ok', 'Confirm', self.alice, self.template)])

    def test_automation_rule(self):
        """ A rule on the messages, with the key of the button. """
        if 'base.automation' not in self.env:
            self.skipTest("Automation Rules is not installed")
        rule = self.env['base.automation'].create({
            'name': 'Delivery confirmed', 'model_id': self.env['ir.model']._get_id('mail.message'),
            'trigger': 'on_create',
            'filter_domain': "[('om_whatsapp_button', '=', 'delivery_ok'), ('model', '=', 'res.partner')]",
        })
        rule.action_server_ids = [Command.create({
            'name': 'Note it', 'model_id': rule.model_id.id, 'state': 'code',
            'code': "env[record.model].browse(record.res_id).write({'function': 'Confirmed'})",
        })]
        self.alice._message_om_whatsapp(self.account, 'Tomorrow?', '+32470123456', partner=self.alice, status='pending')
        for key in ('other', 'delivery_ok'):
            self.assertNotEqual(self.alice.function, 'Confirmed')
            self.account._meta_receive_message({'from': '32470123456', 'id': f'wamid.{key}', 'type': 'button',
                                                'button': {'payload': key, 'text': 'Confirm'}})
        self.assertEqual(self.alice.function, 'Confirmed')
