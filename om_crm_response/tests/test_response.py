from datetime import datetime, timedelta

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import MONDAY, ResponseCase


@tagged('post_install', '-at_install')
class TestResponse(ResponseCase):

    def test_due_and_answer(self):
        lead = self.lead()
        response = self.response(lead)
        self.assertEqual(
            (response.rule_id, response.due_date, response.warn_date, response.state),
            (self.rule, datetime(2026, 3, 2, 13), datetime(2026, 3, 2, 11), 'waiting'))
        for at, state in ((9, 'waiting'), (12, 'soon'), (13, 'late')):
            with self.at(datetime(2026, 3, 2, at)):
                lead.invalidate_recordset()
                self.assertEqual(lead.om_response_state, state)
                for value in ('waiting', 'soon', 'late', 'paused', False):
                    found = self.env['crm.lead'].search([('om_response_state', '=', value), ('id', '=', lead.id)])
                    self.assertEqual(bool(found), value == state, value)
        self.answer(lead, datetime(2026, 3, 2, 12, 30))
        self.assertEqual(
            (response.state, response.answer_kind, response.answer_user_id, response.late, response.on_time),
            ('answered', 'email', self.seller, False, 100))
        self.assertAlmostEqual(response.answer_hours, 3.5)
        self.assertFalse(lead.om_response_state)
        self.assertTrue(self.env['crm.lead'].search([('om_response_state', '=', False), ('id', '=', lead.id)]))

    def test_late_answer(self):
        lead = self.lead()
        self.answer(lead, datetime(2026, 3, 2, 14))
        response = self.response(lead)
        self.assertTrue(response.late)
        self.assertEqual((response.on_time, response.answer_hours), (0, 5))

    def test_what_is_no_answer(self):
        lead = self.lead()
        at = datetime(2026, 3, 2, 9)
        self.answer(lead, at, subtype_xmlid='mail.mt_note', partner_ids=[])
        self.answer(lead, at, partner_ids=self.leader.partner_id.ids)
        self.answer(lead, at, partner_ids=[])
        self.answer(lead, at, message_type='notification')
        self.answer(lead, at, message_type='auto_comment')
        self.answer(lead, at, partner_ids=self.env['res.partner'].create(
            {'name': 'Supplier', 'email': 'supplier@test.example.com'}).ids)
        with self.at(at):
            lead.with_user(self.seller).activity_schedule(
                'mail.mail_activity_data_todo', user_id=self.seller.id).action_done()
        self.assertEqual(self.response(lead).state, 'waiting')
        self.answer(lead, at)
        self.assertEqual(self.response(lead).state, 'answered')

    def test_answer_by_activity(self):
        for xmlid, kind in (('mail.mail_activity_data_call', 'call'), ('mail.mail_activity_data_meeting', 'meeting')):
            lead = self.lead()
            with self.at(datetime(2026, 3, 2, 9)):
                lead.with_user(self.seller).activity_schedule(xmlid, user_id=self.seller.id).action_done()
            self.assertEqual(self.response(lead).answer_kind, kind)

    def test_answer_from_a_mailbox(self):
        """ The salesperson answers from their own mailbox, with the customer
        among the recipients. """
        lead = self.lead()
        parent = lead.message_ids[:1]
        source = (f"From: seller@test.example.com\nTo: ann@customer.example.com, catchall@test.mycompany.com\n"
                  f"Subject: Re\nMessage-Id: <mailbox@seller>\nIn-Reply-To: {parent.message_id}\n"
                  f"MIME-Version: 1.0\nContent-Type: text/plain\n\nHello Ann\n")
        with self.at(datetime(2026, 3, 2, 9)), self.mock_mail_gateway():
            self.env['mail.thread'].message_process('crm.lead', source)
        self.assertEqual(self.response(lead).answer_user_id, self.seller)

    def test_lead_without_contact(self):
        lead = self.lead(partner_id=False, email_from='bob@nowhere.example.com')
        self.answer(lead, datetime(2026, 3, 2, 9), partner_ids=[], outgoing_email_to='bob@nowhere.example.com')
        self.assertEqual(self.response(lead).state, 'answered')

    def test_next_answers(self):
        lead = self.lead()
        self.answer(lead, datetime(2026, 3, 2, 9))
        self.customer_email(lead, datetime(2026, 3, 2, 10))
        response = self.response(lead)
        # two hours: 11:00 to 12:00 and 13:00 to 14:00 in Brussels
        self.assertEqual((response.kind, response.state, response.due_date),
                         ('next', 'waiting', datetime(2026, 3, 2, 13)))
        self.customer_email(lead, datetime(2026, 3, 2, 10, 30))
        self.assertEqual(self.response(lead), response, "the customer waits since the first message")
        self.answer(lead, datetime(2026, 3, 2, 12, 30))
        self.assertEqual((response.state, response.answer_hours), ('answered', 1.5))
        # no target for the next answers
        self.rule.next_hours = 0
        self.customer_email(lead, datetime(2026, 3, 2, 13))
        self.assertEqual(self.response(lead), response)

    def test_absence_message(self):
        lead = self.lead()
        self.answer(lead, datetime(2026, 3, 2, 9))
        answered = self.response(lead)
        self.customer_email(lead, datetime(2026, 3, 2, 10), headers='Auto-Submitted: auto-replied\n')
        self.assertEqual(self.response(lead), answered)

    def test_new_lead_by_email(self):
        """ The email that makes the lead is waited for once. """
        self.env['mail.alias'].create({
            'alias_name': 'resp.team', 'alias_model_id': self.env['ir.model']._get_id('crm.lead'),
            'alias_defaults': {'type': 'opportunity', 'team_id': self.team.id}})
        source = ("From: new@customer.example.com\nTo: resp.team@test.mycompany.com\nSubject: Price?\n"
                  "Message-Id: <new-lead@customer>\nMIME-Version: 1.0\nContent-Type: text/plain\n\nHow much?\n")
        self.rule.hand_made = False
        with self.at(MONDAY), self.mock_mail_gateway():
            self.env['mail.thread'].message_process('crm.lead', source)
        lead = self.env['crm.lead'].search([('email_from', 'ilike', 'new@customer')])
        self.assertEqual(len(lead.om_response_ids), 1)
        self.assertEqual((lead.om_response_ids.kind, lead.om_response_ids.due_date),
                         ('first', datetime(2026, 3, 2, 13)))

    def test_only_next_answers(self):
        """ Without a target for the first answer, the email that makes the
        lead is not taken for a later message. """
        self.rule.first_hours = 0
        lead = self.env['crm.lead'].with_context(om_response_new_lead=True).create({
            'name': 'By email', 'team_id': self.team.id, 'email_from': 'new@customer.example.com'})
        lead.message_post(body='How much?', message_type='email', author_id=self.customer.id)
        self.assertFalse(lead.om_response_state)
        lead.with_context(om_response_new_lead=False).message_post(
            body='And?', message_type='email', author_id=self.customer.id)
        self.assertEqual(lead.om_response_ids.filtered('rule_id').kind, 'next')

    def test_pause(self):
        lead = self.lead()
        response = self.response(lead)
        with self.at(datetime(2026, 3, 2, 10)):
            lead.stage_id = self.stage
        self.assertEqual((response.state, response.used_hours, response.due_date), ('paused', 2, False))
        self.cron(datetime(2026, 3, 4, 10))
        self.assertFalse(response.escalated)
        with self.at(datetime(2026, 3, 4, 8)):
            lead.stage_id = self.new_stage
        # two of the four hours are left: Wednesday 9:00 to 11:00
        self.assertEqual((response.state, response.due_date, response.warn_date),
                         ('waiting', datetime(2026, 3, 4, 10), datetime(2026, 3, 4, 9)))
        self.answer(lead, datetime(2026, 3, 4, 9))
        self.assertEqual((response.answer_hours, response.late), (3, False))

    def test_lead_created_paused(self):
        lead = self.lead(stage_id=self.stage.id)
        self.assertEqual(lead.om_response_state, 'paused')
        with self.at(datetime(2026, 3, 3, 7)):
            lead.stage_id = self.new_stage
        self.assertEqual(lead.om_response_due, datetime(2026, 3, 3, 11))

    def test_closed_and_open_again(self):
        lead = self.lead()
        response = self.response(lead)
        with self.at(datetime(2026, 3, 2, 9)):
            lead.action_set_lost()
        self.assertEqual(response.state, 'closed')
        self.cron(datetime(2026, 3, 3, 9))
        self.assertFalse(response.warned or response.escalated)
        with self.at(datetime(2026, 3, 3, 7)):
            lead.action_restore()
        self.assertEqual((response.state, response.due_date), ('waiting', datetime(2026, 3, 3, 10)))

    def test_target_changes(self):
        lead = self.lead()
        response = self.response(lead)
        urgent = self.env['om.crm.response.rule'].create({
            'name': 'Urgent', 'sequence': 1, 'priority': '2', 'first_hours': 1})
        self.assertEqual(response.rule_id, self.rule)
        with self.at(MONDAY):
            lead.priority = '3'
        self.assertEqual((response.rule_id, response.due_date), (urgent, datetime(2026, 3, 2, 9)))
        urgent.unlink()
        self.assertEqual((response.rule_id, response.due_date), (self.rule, datetime(2026, 3, 2, 13)))
        self.rule.first_hours = 2
        self.assertEqual(response.due_date, datetime(2026, 3, 2, 10))
        with self.at(MONDAY):
            lead.team_id = False
        self.assertFalse(response.rule_id or response.due_date or lead.om_response_state)
        with self.assertRaises(ValidationError):
            self.rule.first_hours = -1

    def test_late_until_there_is_more_time(self):
        lead = self.lead()
        response = self.response(lead)
        self.cron(datetime(2026, 3, 2, 13, 5))
        self.assertTrue(response.late)
        with self.at(datetime(2026, 3, 2, 13, 10)):
            self.rule.first_hours = 6
        self.assertEqual((response.late, response.due_date), (False, datetime(2026, 3, 2, 15)))
        # late, then paused: late again when the clock goes on
        self.cron(datetime(2026, 3, 2, 15, 5))
        with self.at(datetime(2026, 3, 2, 15, 10)):
            lead.stage_id = self.stage
        with self.at(datetime(2026, 3, 3, 8)):
            lead.stage_id = self.new_stage
        self.assertTrue(response.late)

    def test_which_leads(self):
        tag = self.env['crm.tag'].create({'name': 'Reply tag'})
        source = self.env['utm.source'].create({'name': 'Reply source'})
        self.rule.write({'tag_ids': tag.ids, 'source_ids': source.ids})
        self.assertFalse(self.response(self.lead()).rule_id)
        self.assertFalse(self.response(self.lead(tag_ids=tag.ids)).rule_id)
        self.assertFalse(self.response(self.lead(source_id=source.id)).rule_id)
        self.assertEqual(self.response(self.lead(tag_ids=tag.ids, source_id=source.id)).rule_id, self.rule)

    def test_leads_entered_by_hand(self):
        self.rule.hand_made = False
        Lead = self.env['crm.lead'].with_user(self.seller)
        values = {'name': 'By hand', 'team_id': self.team.id, 'user_id': self.seller.id}
        self.assertFalse(Lead.create(values).om_response_state)
        self.assertTrue(Lead.sudo().create(values).om_response_state)
        imported = Lead.sudo().with_context(import_file=True).create(values)
        self.assertFalse(self.response(imported))

    def test_notices_once(self):
        lead = self.lead()
        response = self.response(lead)
        self.cron(datetime(2026, 3, 2, 10, 55))
        self.assertFalse(response.warned)
        self.cron(datetime(2026, 3, 2, 12, 5))
        self.cron(datetime(2026, 3, 2, 12, 10))
        self.assertEqual(len(self.notices(self.seller)), 1)
        self.assertFalse(self.notices(self.leader))
        self.cron(datetime(2026, 3, 2, 13, 5))
        self.cron(datetime(2026, 3, 2, 13, 10))
        self.assertEqual((len(self.notices(self.seller)), len(self.notices(self.leader))), (1, 1))
        self.assertIn('Ann Customer', self.notices(self.leader).body)
        self.assertTrue(response.late)
        self.assertEqual(response.state, 'waiting', "a notice is no answer")

    def test_notices_as_activities(self):
        self.rule.write({'warn_notice': 'activity', 'late_notice': 'activity'})
        lead = self.lead(user_id=False)
        self.cron(datetime(2026, 3, 2, 12, 5))
        self.assertEqual(lead.activity_ids.user_id, self.leader, "nobody has the lead")
        lead.user_id = self.seller
        self.cron(datetime(2026, 3, 2, 14))
        self.assertEqual(lead.activity_ids.mapped('user_id'), self.leader)
        self.assertEqual(len(lead.activity_ids), 2)

    def test_merge(self):
        first = self.lead()
        second = self.lead(at=datetime(2026, 3, 2, 10), probability=90)
        with self.at(datetime(2026, 3, 2, 10)):
            merged = (first + second).merge_opportunity()
        self.assertEqual(merged, second)
        response = merged.om_response_ids
        self.assertEqual((len(response), response.start_date), (1, MONDAY))
        self.assertEqual(merged.om_response_due, datetime(2026, 3, 2, 13))

    def test_copy_and_convert(self):
        lead = self.lead(type='lead')
        with self.at(datetime(2026, 3, 2, 9)):
            copy = lead.copy()
            lead.convert_opportunity(self.customer)
        self.assertEqual(self.response(lead).due_date, datetime(2026, 3, 2, 13))
        self.assertEqual(self.response(copy).due_date, datetime(2026, 3, 2, 14))

    def test_company_change(self):
        lead = self.lead()
        company = self.env['res.company'].create({'name': 'Elsewhere', 'tz': 'America/New_York'})
        self.rule.team_ids = False
        self.rule.company_id = False
        with self.at(MONDAY):
            lead.write({'team_id': False, 'company_id': company.id, 'user_id': False})
        response = self.response(lead)
        self.assertEqual(response.company_id, company)
        calendar, tz = lead.team_id._om_response_calendar(company)
        self.assertEqual((calendar, tz), (company.resource_calendar_id, 'America/New_York'))
        self.rule.company_id = self.env.ref('base.main_company')
        self.assertFalse(response.rule_id)

    def test_rights(self):
        mine, theirs = self.lead(), self.lead(user_id=self.other.id)
        Response = self.env['om.crm.response'].with_user(self.seller)
        self.assertEqual(Response.search([('lead_id', 'in', (mine + theirs).ids)]).lead_id, mine)
        with self.assertRaises(AccessError):
            Response.search([('lead_id', '=', mine.id)]).write({'late': False})
        with self.assertRaises(AccessError):
            self.rule.with_user(self.seller).write({'first_hours': 100})
        self.assertEqual(mine.with_user(self.seller).om_response_state, mine.om_response_state)

    def test_two_lines_one_answer(self):
        """ Two messages of a customer at the same moment may start two
        clocks: one answer stops both. """
        lead = self.lead()
        self.response(lead).copy({'start_date': MONDAY + timedelta(minutes=1)})
        self.answer(lead, datetime(2026, 3, 2, 9))
        self.assertEqual(lead.om_response_ids.mapped('state'), ['answered'])
