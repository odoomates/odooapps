from odoo import api, fields, models
from odoo.tools import plaintext2html
from odoo.tools.misc import clean_context


class OmAppointmentBooking(models.Model):
    _inherit = 'om.appointment.booking'

    lead_id = fields.Many2one(
        'crm.lead',
        string="Opportunity",
        index='btree_not_null',
        ondelete='set null',
        copy=False,
        groups='sales_team.group_sale_salesman',
    )

    @api.model
    def _get_link_fields(self):
        return super()._get_link_fields() | {'lead_id'}

    def _sync_event(self):
        # before the meeting, which is linked to the opportunity
        if not self.env.context.get('om_appointment_sync'):
            self._create_missing_leads()
        return super()._sync_event()

    def _create_missing_leads(self):
        for booking in self.sudo():
            if (
                booking.is_online
                and not booking.lead_id
                and booking.state in ('request', 'confirmed')
                and booking.type_id.create_lead
            ):
                booking.lead_id = (
                    self.env['crm.lead']
                    .sudo()
                    .with_context(
                        clean_context(self.env.context),
                        mail_create_nosubscribe=True,
                        mail_auto_subscribe_no_notify=True,
                    )
                    .with_company(booking.company_id)
                    .create(booking._prepare_lead_values())
                )

    def _get_salesperson(self):
        self.ensure_one()
        return self.user_id or self.type_id.user_id

    def _prepare_lead_values(self):
        self.ensure_one()
        partner = self.partner_id
        lines = [f'{answer.name}\n{answer.value or ""}' for answer in self.answer_ids]
        # an opportunity writes its email and phone on the contact: what a visitor typed stays in the notes
        if self.email_normalized != partner.email_normalized:
            lines.append(self.env._("Email given: %s", self.email))
        if self.phone and self.phone != partner.phone:
            lines.append(self.env._("Phone given: %s", self.phone))
        values = {
            'type': 'opportunity',
            'name': self.name,
            'partner_id': partner.id,
            'contact_name': self.contact_name,
            'user_id': self._get_salesperson().id,
            'company_id': self.company_id.id,
            'description': plaintext2html('\n\n'.join(lines)) if lines else False,
        }
        if self.type_id.lead_team_id:
            values['team_id'] = self.type_id.lead_team_id.id
        return values

    def _prepare_event_values(self):
        return {**super()._prepare_event_values(), 'opportunity_id': self.sudo().lead_id.id}

    def write(self, vals):
        before = {booking.id: (booking.state, booking.start, booking._get_salesperson()) for booking in self}
        res = super().write(vals)
        if vals.keys() & {'state', 'start', 'user_id', 'resource_id', 'type_id'}:
            for booking in self.sudo().filtered('lead_id'):
                booking._update_lead(*before[booking.id])
        return res

    def _update_lead(self, old_state, old_start, old_salesperson):
        """The opportunity follows what happens to the appointment, as long as the sales team has not
        taken it further."""
        self.ensure_one()
        lead = self.lead_id.with_context(clean_context(self.env.context), mail_auto_subscribe_no_notify=True)
        if lead.user_id == old_salesperson != self._get_salesperson():
            lead.user_id = self._get_salesperson()
        if self.state == 'cancelled' != old_state:
            reason = self.cancel_reason or ''
            lead.message_post(
                body=(
                    self.env._("Appointment cancelled by the customer. %s", reason)
                    if self.cancelled_by == 'customer'
                    else self.env._("Appointment cancelled by the team. %s", reason)
                )
            )
        elif self.state == 'no_show' != old_state:
            lead.message_post(body=self.env._("The customer did not come to the appointment."))
        elif self.state in ('request', 'confirmed') and self.start != old_start:
            lead.message_post(
                body=self.env._(
                    "Appointment moved to %s.", self._format_when(lead.user_id.tz or self.type_id.tz, lead.user_id.lang)
                )
            )

    def action_open_lead(self):
        self.ensure_one()
        return self.lead_id._get_records_action()
