from datetime import date, datetime

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestTimeline(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Source = cls.env['om.timeline.source']
        # only the sources of the tests
        cls.Source.search([]).action_archive()
        cls.customer = cls.env['res.partner'].create({'name': 'Timeline Customer', 'is_company': True})
        cls.other = cls.env['res.partner'].create({'name': 'Someone Else'})
        cls.message_source = cls._source('Notes', 'mail.message', 'author_id', 'date', title='subject',
                                         domain="[('message_type', '=', 'comment')]")
        cls.contact_source = cls._source('Contacts', 'res.partner', 'parent_id', 'create_date', title='name')
        # activities assigned to the customer, a user here: a path through the users, a date field
        cls.customer_user = new_test_user(cls.env, login='timeline_customer', groups='base.group_user',
                                          partner_id=cls.customer.id)
        cls.activity_source = cls._source('Activities', 'mail.activity', 'user_id.partner_id', 'date_deadline',
                                          title='summary')

    @classmethod
    def _source(cls, name, model, partner_field, date_field, title=False, domain='[]', **values):
        return cls.Source.create({
            'name': name,
            'model_id': cls.env['ir.model']._get(model).id,
            'partner_field': partner_field,
            'date_field': date_field,
            'title_field': title,
            'domain': domain,
        } | values)

    def _message(self, subject, when, author=None):
        return self.env['mail.message'].create({
            'subject': subject,
            'body': f'<p>{subject}</p>',
            'message_type': 'comment',
            'model': 'res.partner',
            'res_id': self.other.id,
            'author_id': (author or self.customer).id,
            'date': when,
        })

    def _contact(self, name, when, **values):
        contact = self.env['res.partner'].create({'name': name, 'parent_id': self.customer.id, **values})
        self.env.cr.execute('UPDATE res_partner SET create_date = %s WHERE id = %s', (when, contact.id))
        contact.invalidate_recordset(['create_date'])
        return contact

    def _activity(self, summary, day):
        return self.env['mail.activity'].create({
            'summary': summary,
            'res_model_id': self.env['ir.model']._get('res.partner').id,
            'res_id': self.other.id,
            'user_id': self.customer_user.id,
            'date_deadline': day,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
        })

    def _all_pages(self, Source, partner, limit, **filters):
        events, cursor, pages = [], None, 0
        while True:
            page = Source.get_timeline_events(partner.id, cursor=cursor, limit=limit, **filters)
            events += page['events']
            cursor = page['cursor']
            pages += 1
            self.assertLessEqual(len(page['events']), limit)
            if not page['has_more']:
                return events, pages

    # -------------------------------------------------------------------------
    # Views and sources
    # -------------------------------------------------------------------------

    def _view(self, arch):
        return self.env['ir.ui.view'].create({
            'name': 'test timeline view',
            'model': 'res.partner',
            'type': 'timeline',
            'arch': arch,
        })

    def test_view_arch_validation(self):
        self._view('<timeline date="create_date" title="name" color="type" amount="partner_latitude" '
                   'icon="person" scale="year" limit="20"><field name="email"/><field name="phone"/></timeline>')
        wrong_archs = [
            ('<timeline><field name="email"/></timeline>', 'must define the attribute date'),
            ('<timeline date="name"/>', 'stored date or datetime field'),
            ('<timeline date="no_field"/>', 'stored date or datetime field'),
            ('<timeline date="create_date" title="no_field"/>', 'used in attribute title does not exist'),
            ('<timeline date="create_date" color="partner_latitude"/>', 'Attribute color must be'),
            ('<timeline date="create_date" amount="email"/>', 'Attribute amount must be'),
            ('<timeline date="create_date" icon="fa-user"/>', 'Attribute icon'),
            ('<timeline date="create_date" scale="week"/>', 'Attribute scale must be one of'),
            ('<timeline date="create_date" limit="0"/>', 'Attribute limit'),
            ('<timeline date="create_date" colour="type"/>', 'Invalid attributes'),
            ('<timeline date="create_date"><group/></timeline>', 'children can only be fields'),
            ('<timeline date="create_date"><field name="no_field"/></timeline>', 'does not exist'),
            ('<timeline date="create_date"><field name="email" best="min"/></timeline>', 'Invalid attributes'),
        ]
        for arch, message in wrong_archs:
            with self.subTest(arch=arch), self.assertRaisesRegex(ValidationError, message):
                self._view(arch)

    def test_source_validation(self):
        wrong_sources = [
            ({'partner_field': 'email'}, 'path of relational fields'),
            ({'partner_field': 'user_id'}, 'must end with a many2one or many2many field to contacts'),
            ({'date_field': 'name'}, 'stored date or datetime'),
            ({'title_field': 'no_field'}, 'does not exist'),
            ({'amount_field': 'email'}, 'number or amount'),
            ({'currency_field': 'parent_id'}, 'currency field'),
            ({'state_field': 'child_ids'}, 'Status field'),
            ({'icon': 'fa fa-user'}, 'not a valid icon'),
            ({'domain': "[('no_field', '=', 1)]"}, 'not valid'),
            ({'source_type': 'messages'}, 'Message model'),
        ]
        for values, message in wrong_sources:
            with self.subTest(values=values), self.assertRaisesRegex(ValidationError, message):
                self.Source.create({
                    'name': 'Wrong',
                    'model_id': self.env['ir.model']._get('res.partner').id,
                    'partner_field': 'parent_id',
                    'date_field': 'create_date',
                } | values)

    # -------------------------------------------------------------------------
    # Feed
    # -------------------------------------------------------------------------

    def test_merge_sort_paging(self):
        tie = datetime(2026, 5, 10, 9, 30)
        events = [
            self._message('Message 1', datetime(2026, 5, 12, 8, 0)),
            self._message('Message 2', tie),
            self._message('Message 3', tie),
            self._message('Message 4', datetime(2026, 1, 3, 12, 0)),
            self._contact('Contact 1', tie),
            self._contact('Contact 2', datetime(2026, 5, 11, 0, 0)),
            self._contact('Contact 3', datetime(2025, 12, 31, 23, 0)),
            self._activity('Activity 1', date(2026, 5, 11)),
            self._activity('Activity 2', date(2026, 5, 10)),
            self._activity('Activity 3', date(2026, 2, 1)),
        ]
        # an event of another contact is not in the feed
        self._message('Not mine', tie, author=self.other)
        self.assertEqual(len(events), 10)

        def expected_key(record):
            value = record.date if record._name == 'mail.message' else (
                record.create_date if record._name == 'res.partner' else record.date_deadline)
            if not isinstance(value, datetime):
                value = datetime.combine(value, datetime.min.time())
            source = {
                'mail.message': self.message_source,
                'res.partner': self.contact_source,
                'mail.activity': self.activity_source,
            }[record._name]
            return (-value.timestamp(), source.id, -record.id)

        expected = [(record._name, record.id) for record in sorted(events, key=expected_key)]
        Source = self.Source
        full = Source.get_timeline_events(self.customer.id, limit=50)
        self.assertFalse(full['has_more'])
        self.assertEqual([(event['model'], event['res_id']) for event in full['events']], expected)
        # same feed page by page, whatever the size of the pages, no event twice or missing
        for limit in (1, 2, 3, 4, 7):
            with self.subTest(limit=limit):
                paged, pages = self._all_pages(Source, self.customer, limit)
                self.assertEqual([(event['model'], event['res_id']) for event in paged], expected)
                self.assertEqual(pages, -(-len(expected) // limit))

        # filters: sources, dates (both days included), text
        only = Source.get_timeline_events(self.customer.id, source_ids=[self.activity_source.id])['events']
        self.assertEqual({event['source_id'] for event in only}, {self.activity_source.id})
        self.assertEqual(len(only), 3)
        in_may = Source.get_timeline_events(self.customer.id, date_from='2026-05-10', date_to='2026-05-11')
        self.assertEqual(len(in_may['events']), 6)
        found = Source.get_timeline_events(self.customer.id, search='Contact 2')['events']
        self.assertEqual([event['title'] for event in found], ['Contact 2'])

        # counts of the smart button and of the filter chips
        self.assertEqual(self.customer.om_timeline_count, 10)
        sources = {item['id']: item['count'] for item in Source.get_timeline_sources(self.customer.id)['sources']}
        self.assertEqual(sources, {self.message_source.id: 4, self.contact_source.id: 3, self.activity_source.id: 3})

    def test_access(self):
        """ A source the user cannot read is skipped, records the user cannot read are left out. """
        self._source('Outgoing mails', 'mail.mail', 'author_id', 'date', title='subject')
        mail = self.env['mail.mail'].create({
            'subject': 'Outgoing', 'body_html': '<p>Outgoing</p>', 'author_id': self.customer.id,
        })
        self._message('Visible', datetime(2026, 3, 1, 10, 0))
        admin_events = self.Source.get_timeline_events(self.customer.id)['events']
        self.assertIn(('mail.mail', mail.id), [(event['model'], event['res_id']) for event in admin_events])

        user = new_test_user(self.env, login='timeline_user', groups='base.group_user')
        Source = self.Source.with_user(user)
        names = [item['name'] for item in Source.get_timeline_sources(self.customer.id)['sources']]
        self.assertNotIn('Outgoing mails', names)
        events = Source.get_timeline_events(self.customer.id)['events']
        self.assertNotIn('mail.mail', {event['model'] for event in events})
        self.assertIn('Visible', [event['title'] for event in events])
        self.assertEqual(self.customer.with_user(user).om_timeline_count, len(events))

    def test_multi_company(self):
        company_a = self.env.company
        company_b = self.env['res.company'].create({'name': 'Timeline Company B'})
        self._contact('Shared contact', datetime(2026, 4, 1, 10, 0))
        self._contact('Contact of B', datetime(2026, 4, 2, 10, 0), company_id=company_b.id)
        self._source('Notes of B', 'mail.message', 'author_id', 'date', company_id=company_b.id)
        self._message('Note', datetime(2026, 4, 3, 10, 0))

        user = new_test_user(self.env, login='timeline_mc', groups='base.group_user',
                             company_id=company_a.id, company_ids=[company_a.id])
        Source = self.Source.with_user(user)
        titles = [event['title'] for event in Source.get_timeline_events(self.customer.id)['events']]
        self.assertIn('Shared contact', titles)
        self.assertNotIn('Contact of B', titles)
        names = [item['name'] for item in Source.get_timeline_sources(self.customer.id)['sources']]
        self.assertNotIn('Notes of B', names)

        # a user of both companies sees the company B source only when B is allowed
        user.write({'company_ids': [(4, company_b.id)]})
        Source = self.Source.with_user(user).with_context(allowed_company_ids=[company_a.id])
        names = [item['name'] for item in Source.get_timeline_sources(self.customer.id)['sources']]
        self.assertNotIn('Notes of B', names)
        Source = self.Source.with_user(user).with_context(allowed_company_ids=[company_a.id, company_b.id])
        result = Source.get_timeline_events(self.customer.id)
        self.assertIn('Contact of B', [event['title'] for event in result['events']])
        self.assertIn('Notes of B', [item['name'] for item in Source.get_timeline_sources(self.customer.id)['sources']])

    def test_history_action(self):
        action = self.customer.action_om_timeline_history()
        self.assertEqual(action['tag'], 'om_timeline_history')
        self.assertEqual(action['context']['active_id'], self.customer.id)

    def test_messages_and_activities(self):
        """ Built-in sources: messages on the contact, from it or sent to it, and its done activities. """
        sources = self.env.ref('om_web_timeline.timeline_source_messages') | self.env.ref(
            'om_web_timeline.timeline_source_activities')
        sources.action_unarchive()
        self.customer.message_post(body='Call notes', message_type='comment', subtype_xmlid='mail.mt_note')
        self.other.message_post(body='Sent to the customer', subject='Offer', message_type='comment',
                                subtype_xmlid='mail.mt_comment', partner_ids=self.customer.ids)
        self.other.message_post(body='Not about the customer', message_type='comment',
                                subtype_xmlid='mail.mt_comment')
        activity = self.customer.activity_schedule('mail.mail_activity_data_todo', summary='Send the catalogue')
        activity.action_feedback(feedback='Catalogue sent')
        result = self.Source.get_timeline_events(self.customer.id, source_ids=sources.ids)
        titles = sorted(event['title'] for event in result['events'])
        self.assertEqual(titles, ['Note', 'Offer', 'To-Do'])
        offer = next(event for event in result['events'] if event['title'] == 'Offer')
        self.assertEqual((offer['open_model'], offer['open_res_id']), ('res.partner', self.other.id))
        found = self.Source.get_timeline_events(self.customer.id, source_ids=sources.ids, search='catalogue')
        self.assertEqual([event['title'] for event in found['events']], ['To-Do'])
