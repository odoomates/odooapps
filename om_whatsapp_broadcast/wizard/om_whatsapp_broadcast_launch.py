from collections import Counter

from odoo import api, fields, models
from odoo.exceptions import UserError


class OmWhatsappBroadcastLaunch(models.TransientModel):
    """ The last look before a broadcast: who gets it, who does not and why. """
    _name = 'om.whatsapp.broadcast.launch'
    _description = 'Send a WhatsApp Broadcast'

    broadcast_id = fields.Many2one('om.whatsapp.broadcast', required=True, ondelete='cascade', readonly=True)
    template_category = fields.Selection(related='broadcast_id.template_category')
    when = fields.Selection([('now', 'Now'), ('later', 'At a date')], 'Send', required=True, default='now')
    date = fields.Datetime('Send On')
    ready_count = fields.Integer('Will Get It', compute='_compute_counts')
    no_number_count = fields.Integer('No Number', compute='_compute_counts')
    invalid_count = fields.Integer('Invalid Number', compute='_compute_counts')
    duplicate_count = fields.Integer('Same Number as Another Contact', compute='_compute_counts')
    optout_count = fields.Integer('Opted Out', compute='_compute_counts')
    no_optin_count = fields.Integer('Without a Recorded Opt-in', compute='_compute_counts')
    limit_warning = fields.Text(compute='_compute_counts')

    @api.depends('broadcast_id')
    def _compute_counts(self):
        for wizard in self:
            broadcast = wizard.broadcast_id
            values, partners = broadcast._get_recipient_values()
            reasons = Counter(value['skip_reason'] for value in values)
            wizard.ready_count = reasons[False]
            wizard.no_number_count = reasons['no_number']
            wizard.invalid_count = reasons['invalid']
            wizard.duplicate_count = reasons['duplicate']
            wizard.optout_count = reasons['optout']
            ready = {value['partner_id'] for value in values if not value['skip_reason']}
            wizard.no_optin_count = len(
                partners.filtered(lambda p, ready=ready: p.id in ready and not p.om_whatsapp_optin_date))
            account = broadcast.account_id
            limit = account._om_broadcast_limit()
            left = max(limit - account._om_broadcast_used()[0], 0) if limit is not None else None
            wizard.limit_warning = self.env._(
                "This number may write to %(limit)s customers in 24 hours, %(left)s now: the rest of the broadcast "
                "goes by itself as the limit allows.", limit=limit, left=left,
            ) if left is not None and wizard.ready_count > left else False

    def action_launch(self):
        self.ensure_one()
        if self.when == 'later' and not self.date:
            raise UserError(self.env._("Choose the date."))
        if not self.ready_count:
            raise UserError(self.env._("None of the contacts can get the broadcast."))
        self.broadcast_id._launch(self.date if self.when == 'later' else False)
        return {'type': 'ir.actions.act_window_close'}
