from odoo import api, fields, models
from odoo.exceptions import UserError


class OmAppointmentBooking(models.Model):
    _inherit = 'om.appointment.booking'

    queue_service_id = fields.Many2one(related='type_id.queue_service_id')
    queue_token_ids = fields.One2many(
        'om.queue.token', 'booking_id', string="Queue Tokens", groups='om_queue.group_om_queue_user')
    queue_token_name = fields.Char(string="Queue Token", compute='_compute_queue_token', compute_sudo=True)
    queue_token_state = fields.Selection(
        lambda self: self.env['om.queue.token']._fields['state'].selection, string="Token Status",
        compute='_compute_queue_token', compute_sudo=True)

    @api.depends('queue_token_ids.state')
    def _compute_queue_token(self):
        for booking in self:
            token = booking.queue_token_ids[:1]
            booking.queue_token_name = token.name
            booking.queue_token_state = token.state

    def action_queue_check_in(self):
        """ The customer arrived: a token of the queue service of the appointment type. """
        for booking in self:
            # sudo: the reception of appointments may not read the queues
            service = booking.type_id.sudo().queue_service_id
            if not service:
                raise UserError(self.env._("The appointment %s has no queue service.", booking.type_id.name))
            if booking.state != 'confirmed':
                raise UserError(self.env._("Only a confirmed booking can be checked in."))
            if booking.sudo().queue_token_ids.filtered(lambda token: token.state in ('waiting', 'called', 'serving')):
                raise UserError(self.env._("%s is already checked in.", booking.name))
        names = []
        for booking in self:
            # the reception of appointments may not use the queue screens: the token is issued for them
            token = self.env['om.queue'].sudo().issue_token(
                booking.type_id.sudo().queue_service_id, partner=booking.partner_id, origin=booking.name,
                phone=booking.phone)
            token.booking_id = booking
            names.append(token.name)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': self.env._("Checked in: token %s", ', '.join(names)),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
