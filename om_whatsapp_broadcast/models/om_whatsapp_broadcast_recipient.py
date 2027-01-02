from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

# a later or repeated status never moves a message back
STATE_RANK = {'sent': 1, 'delivered': 2, 'read': 3}
# a message still being sent after this long was cut short: the server stopped
SENDING_TIMEOUT = timedelta(minutes=15)
# what Meta gives back with the status of a message
REFERENCE = 'om_broadcast'


class OmWhatsappBroadcastRecipient(models.Model):
    """ One contact of a broadcast, with what became of their message. The
    state is ``sending``, saved, before Meta is called: whatever happens then,
    the message is never sent a second time by itself. """
    _name = 'om.whatsapp.broadcast.recipient'
    _description = 'WhatsApp Broadcast Recipient'
    _order = 'id'
    _rec_name = 'partner_name'

    broadcast_id = fields.Many2one(
        'om.whatsapp.broadcast', required=True, ondelete='cascade', index=True, readonly=True)
    account_id = fields.Many2one('om.social.account', required=True, ondelete='restrict', readonly=True)
    company_id = fields.Many2one(related='account_id.company_id', store=True)
    partner_id = fields.Many2one('res.partner', 'Contact', ondelete='set null', index='btree_not_null', readonly=True)
    partner_name = fields.Char('Name', readonly=True)
    number = fields.Char('WhatsApp Number', readonly=True, index='btree_not_null')
    state = fields.Selection([
        ('queued', 'Queued'),
        ('sending', 'Sending'),
        ('sent', 'Sent'),
        ('delivered', 'Delivered'),
        ('read', 'Read'),
        ('failed', 'Failed'),
        ('skipped', 'Left Out'),
        ('canceled', 'Cancelled'),
    ], string='Status', required=True, default='queued', readonly=True)
    skip_reason = fields.Selection([
        ('no_number', 'No number'),
        ('invalid', 'Invalid number'),
        ('duplicate', 'Number of another contact of the broadcast'),
        ('optout', 'Opted out'),
        ('deleted', 'Contact deleted'),
    ], string='Why Left Out', readonly=True)
    failure_reason = fields.Text(readonly=True)
    uncertain = fields.Boolean(
        'May Have Gone Out', readonly=True,
        help="Meta did not answer, or Odoo stopped meanwhile: the message may have reached the contact, so it is never "
             "sent again.")
    attempt = fields.Integer('Tries', readonly=True)
    send_date = fields.Datetime('Sent On', readonly=True)
    body = fields.Text('Message', readonly=True)
    message_id = fields.Char('WhatsApp Message ID', readonly=True, index='btree_not_null')
    wa_id = fields.Char(
        'WhatsApp ID', readonly=True, index='btree_not_null',
        help="The digits WhatsApp knows the customer by: in a few countries not the ones of their number.")
    reply_date = fields.Datetime('Replied On', readonly=True)
    optout_date = fields.Datetime('Opted Out On', readonly=True)
    conversation_message_id = fields.Many2one(
        'mail.message', 'Message in Discuss', ondelete='set null', readonly=True, index='btree_not_null')

    _number_unique = models.UniqueIndex(
        '(broadcast_id, number) WHERE skip_reason IS NULL', 'A number gets a broadcast once.')
    _queue_idx = models.Index("(account_id, id) WHERE state = 'queued'")
    _sent_idx = models.Index('(account_id, send_date) WHERE send_date IS NOT NULL')

    def action_retry(self):
        """ Queue the failed messages again, by hand; never the ones that may
        have gone out. """
        self.broadcast_id.check_access('write')
        failed = self.sudo().filtered(lambda r: r.state == 'failed' and not r.uncertain)
        failed = failed.filtered(lambda r: r.broadcast_id.state in ('running', 'paused', 'done'))
        if not failed:
            raise UserError(self.env._(
                "No message to send again: only the failed ones of a broadcast that is not cancelled can go again, and "
                "not the ones that may have reached the contact."))
        failed.write({'state': 'queued', 'failure_reason': False, 'message_id': False})
        failed.broadcast_id.filtered(lambda b: b.state == 'done').write({'state': 'running', 'done_date': False})
        self.env['om.whatsapp.broadcast']._trigger_cron()
        return True

    def action_open_conversation(self):
        self.ensure_one()
        message = self.sudo().conversation_message_id
        if not message:
            raise UserError(self.env._("The contact has not answered: there is no conversation yet."))
        return self.env['discuss.channel'].browse(message.res_id).open_chat_window_action()

    def _skip(self, reason, explanation=False):
        self.write({'state': 'skipped', 'skip_reason': reason, 'failure_reason': explanation, 'uncertain': False})

    @api.model
    def _recover_interrupted(self):
        """ The messages whose sending was cut short: they may have gone out,
        so they never go again by themselves. """
        stuck = self.search([('state', '=', 'sending'), ('send_date', '<', fields.Datetime.now() - SENDING_TIMEOUT)])
        stuck.write({'state': 'failed', 'uncertain': True, 'failure_reason': self.env._(
            "Odoo stopped while sending: the message may have reached the contact, it is not sent again.")})

    # ------------------------------------------------------------
    # WHAT META SAYS LATER
    # ------------------------------------------------------------

    def _reference(self):
        """ Given to Meta with the message, and back with each status: it
        finds the message even when its id was never received. """
        self.ensure_one()
        return f'{REFERENCE}:{self.id}:{self.attempt}'

    @api.model
    def _find_by_status(self, account, status):
        """ (recipient, whether the status is of their last try) """
        recipient = self.search([('account_id', '=', account.id), ('message_id', '=', status['id'])], limit=1)
        if recipient:
            return recipient, True
        prefix, _sep, rest = (status.get('biz_opaque_callback_data') or '').partition(':')
        record_id, _sep, attempt = rest.partition(':')
        if prefix != REFERENCE or not record_id.isdecimal() or not attempt.isdecimal():
            return self.browse(), False
        recipient = self.search([('account_id', '=', account.id), ('id', '=', int(record_id))])
        # a message already known by another id: the status is of an earlier try
        return recipient, recipient.attempt == int(attempt) and not recipient.message_id

    def _receive_status(self, status, reason, current=True, optout=False):
        """ A status of Meta: sent, delivered, read or failed. """
        self.ensure_one()
        values = {}
        if status.get('recipient_id') and self.wa_id != status['recipient_id']:
            values['wa_id'] = status['recipient_id']
        state = status.get('status')
        if state == 'sent':
            # Meta may tell it late, after the failure of the same message
            if self.state == 'sending' or self.uncertain:
                values.update(state='sent', message_id=status['id'], failure_reason=False, uncertain=False)
        elif state in STATE_RANK:
            # it reached the contact after all, be it by an earlier try: nothing goes again
            if STATE_RANK[state] > STATE_RANK.get(self.state, 0):
                values.update(state=state, failure_reason=False, uncertain=False, skip_reason=False)
                if not self.message_id:
                    values['message_id'] = status['id']
        elif state == 'failed' and current and (self.state in ('sending', 'sent') or self.uncertain):
            values.update(message_id=status['id'], uncertain=False)
            if optout:
                values.update(state='skipped', skip_reason='optout', failure_reason=reason)
            else:
                values.update(state='failed', failure_reason=reason or self.env._("Meta did not deliver the message."))
        if values:
            self.write(values)
