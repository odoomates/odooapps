from datetime import UTC, datetime

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

# the service messages Meta gives each number for free, every month
FREE_SERVICE_MESSAGES = 1000

CATEGORIES = {
    'service': 'service',
    'utility': 'utility',
    'marketing': 'marketing',
    'marketing_lite': 'marketing',
    'authentication': 'authentication',
    'authentication_international': 'authentication',
    'referral_conversion': 'referral',
}
FREE_REASONS = {
    'free_customer_service': 'service_window',
    'free_entry_point': 'entry_point',
    'free_group_customer_service': 'service_window',
}


class OmWhatsappMetaCharge(models.Model):
    """ Whether Meta charges a message sent, and as what: it says so with the
    status of the message. The amount is on the invoice of Meta only: it
    depends on the country of the customer and on the volume. """
    _name = 'om.whatsapp.meta.charge'
    _description = 'WhatsApp Message Charge'
    _order = 'date desc, id desc'
    _rec_name = 'whatsapp_id'

    account_id = fields.Many2one('om.social.account', string='Account', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one('res.company', related='account_id.company_id', store=True)
    whatsapp_id = fields.Char('Message ID', required=True)
    date = fields.Datetime(required=True, index=True)
    category = fields.Selection([
        ('service', 'Service'),
        ('utility', 'Utility'),
        ('marketing', 'Marketing'),
        ('authentication', 'Authentication'),
        ('referral', 'After an Ad'),
        ('other', 'Other'),
    ], required=True, help="Service: free text and files, within 24 hours of the last message of the customer. The other "
                           "ones are templates.")
    charged = fields.Boolean(help="Meta puts this message on its invoice.")
    free_reason = fields.Selection([
        ('free_tier', 'Free Messages of the Month'),
        ('service_window', 'Open Conversation'),
        ('entry_point', 'After an Ad'),
        ('exempt', 'Exempt Organization'),
        ('other', 'Other'),
    ], string='Why Free')
    message_count = fields.Integer('Messages', default=1, readonly=True)

    _message_unique = models.Constraint('unique (account_id, whatsapp_id)', 'A message is counted once.')

    @api.model
    def _record_status(self, account, status):
        """ Keep the ``pricing`` of a status of Meta. It comes with the sent
        status, and again with the next one: the message is counted once. """
        pricing = status.get('pricing')
        if not pricing or not status.get('id'):
            return self.browse()
        kind = pricing.get('type')
        charged = kind == 'regular' if kind else bool(pricing.get('billable'))
        category = (pricing.get('category') or '').replace('-', '_')
        values = {
            'category': CATEGORIES.get(category.removeprefix('group_'), 'other'),
            'charged': charged,
            'free_reason': False if charged else {
                'free_tier': 'free_tier', 'paid_exempt': 'exempt',
            }.get(pricing.get('subtype')) or FREE_REASONS.get(kind, 'other'),
        }
        charge = self.search([('account_id', '=', account.id), ('whatsapp_id', '=', status['id'])], limit=1)
        if charge:
            changed = {name: value for name, value in values.items() if charge[name] != value}
            if changed:
                charge.write(changed)
            return charge
        try:
            date = datetime.fromtimestamp(int(status['timestamp']), UTC).replace(tzinfo=None)
        except (KeyError, TypeError, ValueError):
            date = fields.Datetime.now()
        return self.create({**values, 'account_id': account.id, 'whatsapp_id': status['id'], 'date': date})

    @api.model
    def _service_messages_this_month(self, accounts):
        """ {account id: the service messages of this month that count in the
        free ones of its number}. """
        start = fields.Datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return {account.id: count for account, count in self._read_group([
            ('account_id', 'in', accounts.ids), ('category', '=', 'service'),
            '|', ('charged', '=', True), ('free_reason', '=', 'free_tier'),
            ('date', '>=', start), ('date', '<', start + relativedelta(months=1)),
        ], ['account_id'], ['__count'])}
