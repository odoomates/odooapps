from contextlib import contextmanager
from datetime import datetime
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command, fields

from odoo.addons.mail.tests.common import MailCommon, mail_new_test_user

# Monday 2 March 2026, 9:00 in Brussels
MONDAY = datetime(2026, 3, 2, 8, 0)


class ResponseCase(MailCommon):
    """ A team that works from Monday to Friday, 8:00 to 12:00 and 13:00 to
    17:00, in Brussels: 7:00 to 11:00 and 12:00 to 16:00 UTC in the winter. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['om.crm.response.rule'].search([]).active = False
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Office', 'company_id': False,
            'attendance_ids': [Command.clear()] + [
                Command.create({'dayofweek': str(day), 'hour_from': start, 'hour_to': stop})
                for day in range(5) for start, stop in ((8, 12), (13, 17))],
        })
        cls.leader = mail_new_test_user(
            cls.env, login='resp_leader', groups='sales_team.group_sale_manager', email='leader@test.example.com')
        cls.seller = mail_new_test_user(
            cls.env, login='resp_seller', groups='sales_team.group_sale_salesman', email='seller@test.example.com')
        cls.other = mail_new_test_user(
            cls.env, login='resp_other', groups='sales_team.group_sale_salesman', email='other@test.example.com')
        cls.team = cls.env['crm.team'].create({
            'name': 'Reply Team', 'user_id': cls.leader.id, 'om_response_calendar_id': cls.calendar.id,
            'om_response_tz': 'Europe/Brussels', 'member_ids': [Command.set([cls.seller.id, cls.other.id])],
        })
        cls.stage = cls.env['crm.stage'].create({'name': 'On Hold', 'sequence': 2, 'team_ids': [cls.team.id]})
        cls.new_stage = cls.env['crm.stage'].create({'name': 'Start', 'sequence': 1, 'team_ids': [cls.team.id]})
        cls.rule = cls.env['om.crm.response.rule'].create({
            'name': 'Four hours', 'team_ids': cls.team.ids, 'first_hours': 4, 'next_hours': 2, 'warn_hours': 1,
            'pause_stage_ids': cls.stage.ids,
        })
        cls.customer = cls.env['res.partner'].create({'name': 'Ann Customer', 'email': 'ann@customer.example.com'})

    @contextmanager
    def at(self, date):
        """ Everything inside happens at ``date``, and is saved. """
        with freeze_time(date):
            yield
            self.env['crm.lead']._om_response_run()

    def lead(self, at=MONDAY, **values):
        with self.at(at):
            return self.env['crm.lead'].create({
                'name': 'A question', 'type': 'opportunity', 'team_id': self.team.id, 'user_id': self.seller.id,
                'stage_id': self.new_stage.id, 'partner_id': self.customer.id, **values})

    def response(self, lead):
        return self.env['om.crm.response'].search([('lead_id', '=', lead.id)], order='id desc', limit=1)

    def answer(self, lead, at, user=None, **kwargs):
        with self.at(at), self.mock_mail_gateway():
            return lead.with_user(user or self.seller).message_post(**{
                'body': 'Hello', 'message_type': 'comment', 'subtype_xmlid': 'mail.mt_comment',
                'partner_ids': self.customer.ids, **kwargs})

    def customer_email(self, lead, at, headers='', email='ann@customer.example.com'):
        """ The customer answers the last message of the lead by email. """
        parent = lead.message_ids.filtered('message_id')[:1]
        source = (f"From: {email}\nTo: catchall@test.mycompany.com\nSubject: Re: A question\n"
                  f"Message-Id: <{fields.Datetime.now().timestamp()}.{len(lead.message_ids)}@customer.example.com>\n"
                  f"In-Reply-To: {parent.message_id}\n{headers}"
                  "MIME-Version: 1.0\nContent-Type: text/plain\n\nAny news?\n")
        with self.at(at), self.mock_mail_gateway():
            self.env['mail.thread'].message_process('crm.lead', source)

    def cron(self, at):
        def progress(cron, processed=0, **kwargs):
            """ The test keeps its one transaction. """
            cron.env.flush_all()
            return 60.0

        with self.at(at), self.mock_mail_gateway(), \
                patch.object(self.env.registry['ir.cron'], '_commit_progress', progress):
            self.env['om.crm.response']._cron_notify()

    def notices(self, user):
        return self.env['mail.message'].search([
            ('partner_ids', 'in', user.partner_id.ids), ('message_type', '=', 'user_notification'),
            ('subject', 'ilike', 'answer')])
