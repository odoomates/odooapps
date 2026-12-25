import logging
import mimetypes
import secrets
from datetime import datetime, timedelta
from urllib.parse import urlparse

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.http.router import db_list

from odoo.addons.om_social_base.tools import SecretKeyError, raise_conflict
from odoo.addons.om_whatsapp.tools import MetaApi, MetaApiError

from .om_whatsapp_meta_charge import FREE_SERVICE_MESSAGES
from .om_whatsapp_template import HEADER_TYPES, META_STATES, META_VARIABLE

_logger = logging.getLogger(__name__)

# what Meta says of a message sent, as the status of Odoo
META_STATUS = {'sent': 'sent', 'delivered': 'delivered', 'read': 'read', 'failed': 'failed'}
# kinds of messages received with a file
MEDIA_RECEIVED = {'image', 'document', 'audio', 'video', 'sticker'}

# what Meta sends as such, with its limits (bytes); the rest goes as a document
MEDIA_KINDS = {
    'image': ({'image/jpeg', 'image/png'}, 5 * 1024 * 1024),
    'video': ({'video/mp4', 'video/3gpp'}, 16 * 1024 * 1024),
    'audio': ({'audio/aac', 'audio/amr', 'audio/mpeg', 'audio/mp4', 'audio/ogg'}, 16 * 1024 * 1024),
}
CAPTIONED = {'image', 'video', 'document'}
# the error of Meta for a customer who stopped the marketing messages of the business
MARKETING_STOPPED = 131050
MAX_CAPTION = 1024


def media_kind(attachment):
    for kind, (mimetypes, size) in MEDIA_KINDS.items():
        if attachment.mimetype in mimetypes and attachment.file_size <= size:
            return kind
    return 'document'


# what the webhook of the app brings
WEBHOOK_FIELDS = ['messages', 'message_template_status_update', 'phone_number_quality_update', 'account_update',
                  'business_capability_update', 'user_preferences']
WEBHOOK_PATH = '/om_whatsapp/webhook'


class OmWhatsappAccount(models.Model):
    """ Meta: the WhatsApp Cloud API, from the app of the company in Meta for
    Developers. The setup assistant needs its App ID, App Secret and access
    token, and does the rest: the number, its registration, the webhook. """
    _inherit = 'om.social.account'

    provider = fields.Selection(selection_add=[('meta', 'Meta (Cloud API)')], ondelete={'meta': 'set default'})
    meta_app_id = fields.Char('App ID', groups='om_whatsapp_base.group_om_whatsapp_manager', copy=False)
    # written, never read back: the server reads them with _om_social_secret
    meta_app_secret = fields.Char(
        'App Secret', compute='_compute_meta_secrets', inverse='_inverse_meta_app_secret',
        groups='om_whatsapp_base.group_om_whatsapp_manager', copy=False)
    meta_access_token = fields.Char(
        'Access Token', compute='_compute_meta_secrets', inverse='_inverse_meta_access_token',
        groups='om_whatsapp_base.group_om_whatsapp_manager', copy=False)
    meta_app_secret_encrypted = fields.Char(
        'App Secret (Encrypted)', groups=fields.NO_ACCESS, copy=False, readonly=True, prefetch=False)
    meta_access_token_encrypted = fields.Char(
        'Access Token (Encrypted)', groups=fields.NO_ACCESS, copy=False, readonly=True, prefetch=False)
    meta_secret_problem = fields.Char(compute='_compute_meta_secret_problem', compute_sudo=True)
    meta_waba_id = fields.Char('WhatsApp Business Account ID', readonly=True, copy=False)
    meta_waba_name = fields.Char('Business Account', readonly=True, copy=False)
    meta_phone_number_id = fields.Char('Phone Number ID', readonly=True, copy=False, index='btree_not_null')
    meta_verified_name = fields.Char('WhatsApp Name', readonly=True, copy=False,
                                     help="The name of the business shown in WhatsApp, approved by Meta.")
    meta_quality_rating = fields.Char('Quality Rating', readonly=True, copy=False)
    meta_messaging_limit = fields.Char('Messaging Limit', readonly=True, copy=False)
    meta_service_count = fields.Integer(
        'Service Messages This Month', compute='_compute_meta_service_count',
        help="Free text and files sent this month. Meta gives each number some for free, and charges the next ones.")
    meta_service_free = fields.Integer('Free Service Messages', compute='_compute_meta_service_count')
    meta_service_warning = fields.Char(compute='_compute_meta_service_count')
    # Odoo makes these two, and the manager may need them in Meta: shown, never exported
    meta_pin = fields.Char(
        'Two-step Verification PIN', compute='_compute_meta_pin', inverse='_inverse_meta_pin',
        groups='om_whatsapp_base.group_om_whatsapp_manager', copy=False, exportable=False,
        help="Set on the number when Odoo registers it. Keep it: Meta asks for it to register the number elsewhere.")
    meta_verify_token = fields.Char(
        'Webhook Verify Token', compute='_compute_meta_verify_token', inverse='_inverse_meta_verify_token',
        groups='om_whatsapp_base.group_om_whatsapp_manager', copy=False, exportable=False,
        default=lambda self: secrets.token_urlsafe(24))
    meta_pin_encrypted = fields.Char(
        'Two-step Verification PIN (Encrypted)', groups=fields.NO_ACCESS, copy=False, readonly=True, prefetch=False)
    meta_verify_token_encrypted = fields.Char(
        'Webhook Verify Token (Encrypted)', groups=fields.NO_ACCESS, copy=False, readonly=True, prefetch=False)
    meta_webhook_url = fields.Char('Webhook Callback URL', compute='_compute_meta_webhook_url')
    meta_state = fields.Selection([
        ('draft', 'Not Connected'),
        ('connected', 'Connected'),
        ('error', 'Needs Attention'),
    ], string='Connection', default='draft', readonly=True, copy=False)
    meta_status_message = fields.Text('Connection Status', readonly=True, copy=False)
    meta_checked_on = fields.Datetime('Last Checked', readonly=True, copy=False)
    meta_token_expires = fields.Datetime(
        'Token Expires', readonly=True, copy=False,
        help="A temporary token of Meta works 24 hours: make the connection permanent before.")

    _meta_phone_number_unique = models.Constraint(
        'unique (meta_phone_number_id)', 'A Meta number is the number of one account only.')

    def _compute_meta_secrets(self):
        self.meta_app_secret = False
        self.meta_access_token = False

    def _inverse_meta_app_secret(self):
        for account in self:
            account._om_social_secret_set('meta_app_secret', account.meta_app_secret)

    def _inverse_meta_access_token(self):
        for account in self:
            account._om_social_secret_set('meta_access_token', account.meta_access_token)

    def _meta_shown_secret(self, name):
        """ False when the key of this server does not open it. """
        try:
            return self._om_social_secret(name)
        except SecretKeyError:
            return False

    @api.depends('meta_pin_encrypted')
    def _compute_meta_pin(self):
        for account in self:
            account.meta_pin = account._meta_shown_secret('meta_pin')

    def _inverse_meta_pin(self):
        for account in self:
            account._om_social_secret_set('meta_pin', account.meta_pin)

    @api.depends('meta_verify_token_encrypted')
    def _compute_meta_verify_token(self):
        for account in self:
            account.meta_verify_token = account._meta_shown_secret('meta_verify_token')

    def _inverse_meta_verify_token(self):
        for account in self:
            account._om_social_secret_set('meta_verify_token', account.meta_verify_token)

    def _meta_webhook_token(self):
        """ The verify token of the webhook, a new one when there is none or
        it does not open any more. """
        self.ensure_one()
        account = self.sudo()
        if not account.meta_verify_token:
            account.meta_verify_token = secrets.token_urlsafe(24)
        return account.meta_verify_token

    @api.depends('meta_app_secret_encrypted', 'meta_access_token_encrypted')
    def _compute_meta_secret_problem(self):
        """ Told on the account as soon as it opens, before a message fails. """
        for account in self:
            account.meta_secret_problem = False
            for name in ('meta_access_token', 'meta_app_secret'):
                try:
                    account._om_social_secret(name)
                except SecretKeyError as error:
                    account.meta_secret_problem = str(error)
                    break

    def _meta_secret_lost(self, error):
        """ A secret does not open any more: the account needs attention. """
        self.ensure_one()
        account = self.sudo()
        if (account.meta_state, account.meta_status_message) != ('error', str(error)):
            _logger.warning("WhatsApp account %s: %s", account.name, error)
            account.write({'meta_state': 'error', 'meta_status_message': str(error)})

    @api.depends('provider')
    def _compute_capabilities(self):
        super()._compute_capabilities()
        for account in self.filtered(lambda a: a.provider == 'meta'):
            account.can_send_files = True
            account.can_send_batch = True
            account.can_send_unattended = True

    @api.depends('provider')
    def _compute_can_send_user_ref(self):
        super()._compute_can_send_user_ref()
        self.filtered(lambda a: a.provider == 'meta').can_send_user_ref = True

    def _compute_meta_webhook_url(self):
        """ The address of this Odoo, in https: the one Meta accepts. A
        tunnel or a proxy in front of Odoo gives https, while Odoo may know
        itself in http. """
        for account in self:
            url = urlparse(account.get_base_url().rstrip('/') + WEBHOOK_PATH)
            if url.scheme == 'http' and not account._meta_local_host(url.hostname):
                url = url._replace(scheme='https')
            account.meta_webhook_url = url.geturl()

    @staticmethod
    def _meta_local_host(host):
        host = host or ''
        return host in ('localhost', '127.0.0.1') or host.endswith('.local') or host.startswith(('192.168.', '10.'))

    def _meta_webhook_reachable(self):
        """ Meta calls an https address of the internet only. """
        self.ensure_one()
        url = urlparse(self.meta_webhook_url or '')
        return url.scheme == 'https' and not self._meta_local_host(url.hostname)

    def _meta_api(self):
        """ :raise SecretKeyError: the secrets do not open with the key of this server """
        self.ensure_one()
        return MetaApi(self.env, access_token=self._om_social_secret('meta_access_token'),
                       app_id=self.sudo().meta_app_id, app_secret=self._om_social_secret('meta_app_secret'))

    # ------------------------------------------------------------
    # ACTIONS
    # ------------------------------------------------------------

    def _meta_check_manager(self):
        """ The buttons of Meta are hidden to users, not closed: what they
        change is checked here. """
        if not self.env.user.has_group('om_whatsapp_base.group_om_whatsapp_manager'):
            raise AccessError(_("Only WhatsApp managers manage the connection to Meta."))
        self.check_access('write')

    def action_meta_setup(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Connect to Meta"),
            'res_model': 'om.whatsapp.meta.setup',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_account_id': self.id, 'dialog_size': 'extra-large'},
        }

    def action_meta_permanent_token(self):
        """ The assistant for the token of a system user, which never
        expires. """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Make the Connection Permanent"),
            'res_model': 'om.whatsapp.meta.setup',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_account_id': self.id, 'default_step': 'permanent'},
        }

    def action_meta_disconnect(self):
        """ Free the number, to connect another one: the app stays, for
        Connect to Meta. """
        self.ensure_one()
        self._meta_check_manager()
        self.sudo().write({
            'meta_phone_number_id': False,
            'meta_state': 'draft',
            'meta_status_message': False,
            'meta_quality_rating': False,
            'meta_messaging_limit': False,
        })
        return True

    @api.depends('provider')
    def _compute_meta_service_count(self):
        counts = self.env['om.whatsapp.meta.charge'].sudo()._service_messages_this_month(self._origin)
        for account in self:
            count = counts.get(account._origin.id, 0)
            account.meta_service_count = count
            account.meta_service_free = FREE_SERVICE_MESSAGES
            if count >= FREE_SERVICE_MESSAGES:
                account.meta_service_warning = self.env._(
                    "The %(free)s free service messages of this month are used: Meta charges the next ones, until the "
                    "month ends.", free=FREE_SERVICE_MESSAGES)
            elif count >= FREE_SERVICE_MESSAGES * 0.8:
                account.meta_service_warning = self.env._(
                    "%(count)s of the %(free)s free service messages of this month are used: Meta charges the ones "
                    "after.",
                    count=count, free=FREE_SERVICE_MESSAGES)
            else:
                account.meta_service_warning = False

    def action_meta_charges(self):
        self.ensure_one()
        return {
            **self.env['ir.actions.act_window']._for_xml_id('om_whatsapp.om_whatsapp_meta_charge_action'),
            'domain': [('account_id', '=', self.id)],
        }

    def action_meta_check(self):
        """ Check the connection again: the token, the number, the webhook. """
        self.ensure_one()
        self._meta_check_manager()
        problems = self._meta_check()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'warning' if problems else 'success',
                'message': '\n'.join(problems) if problems else _("%(account)s is connected to Meta.", account=self.name),
                'sticky': bool(problems),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def _meta_check(self):
        """ Refresh what Meta says of the number; the problems found. """
        self.ensure_one()
        account = self.sudo()
        problems = []
        try:
            api = self._meta_api()
            token = api.debug_token()
            expires = token.get('expires_at') or 0
            account.meta_token_expires = datetime.fromtimestamp(expires) if expires else False
            if not token.get('is_valid'):
                problems.append(_("The access token is not valid any more: click Make it Permanent, or connect again "
                                  "with a new temporary token."))
            if account.meta_phone_number_id:
                number = api.get_phone_number(account.meta_phone_number_id)
                account._meta_write_number(number)
            else:
                problems.append(_("No number is chosen: connect again."))
            if self._meta_webhook_reachable() and not self._meta_database_reachable():
                problems.append(self._meta_database_message())
            elif self._meta_webhook_reachable():
                subscriptions = api.get_webhook()
                webhook = next((s for s in subscriptions if s.get('object') == 'whatsapp_business_account'), {})
                if webhook.get('callback_url') != self.meta_webhook_url:
                    problems.append(_("The webhook of the app is not this Odoo: connect again."))
                else:
                    self._meta_complete_webhook(api, webhook)
            else:
                problems.append(self._meta_unreachable_message())
        except MetaApiError as error:
            problems.append(_("Meta says: %(error)s", error=error))
        except SecretKeyError as error:
            problems.append(str(error))
        account.write({
            'meta_state': 'error' if problems else 'connected',
            'meta_status_message': '\n'.join(problems) or False,
            'meta_checked_on': fields.Datetime.now(),
        })
        return problems

    def _meta_database_reachable(self):
        """ Meta calls without a session: Odoo finds the database alone, the
        only one of the server, or the one its dbfilter keeps. """
        self.ensure_one()
        return db_list(force=True, host=urlparse(self.meta_webhook_url).hostname) == [self.env.cr.dbname]

    def _meta_database_message(self):
        return _("Meta calls %(url)s without saying which database: this Odoo server has several, and Meta gets a 404. "
                 "Keep this one for its address: in the configuration of Odoo, set dbfilter = ^%(db)s$ (or start it with "
                 "--db-filter=^%(db)s$), restart Odoo, then click Set Webhook.",
                 url=self.meta_webhook_url, db=self.env.cr.dbname)

    def _meta_unreachable_message(self):
        return _("Meta cannot reach %(url)s: the webhook needs this Odoo on a public https address. For a local Odoo, "
                 "run a tunnel (cloudflared or ngrok), set its address as the system parameter web.base.url, with "
                 "web.base.url.freeze set to True so that Odoo keeps it, then click Set Webhook. Until then, no message "
                 "nor status comes in.", url=self.meta_webhook_url)

    def action_meta_set_webhook(self):
        """ Have Meta send the messages of WhatsApp to this Odoo: again, once
        it is on a public address. """
        self.ensure_one()
        self._meta_check_manager()
        account = self.sudo()
        try:
            if not self._meta_webhook_reachable():
                raise UserError(self._meta_unreachable_message())
            if not self._meta_database_reachable():
                raise UserError(self._meta_database_message())
            api = self._meta_api()
            api.subscribe_app(account.meta_waba_id)
            api.set_webhook(self.meta_webhook_url, account._meta_webhook_token(), WEBHOOK_FIELDS)
        except MetaApiError as error:
            raise UserError(_("Meta says: %(error)s", error=error)) from error
        self._meta_check()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("Meta sends the messages of WhatsApp to %(url)s.", url=self.meta_webhook_url),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_meta_test_message(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Send a Test Message"),
            'res_model': 'om.whatsapp.meta.setup',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_account_id': self.id, 'default_step': 'test'},
        }

    def _meta_complete_webhook(self, api, webhook):
        """ Have Meta post what this version of the module reads too, for an
        account connected before. What else the app gets, it keeps. """
        self.ensure_one()
        known = [field.get('name') for field in webhook.get('fields') or []]
        missing = [name for name in WEBHOOK_FIELDS if name not in known]
        if known and missing:
            api.set_webhook(webhook['callback_url'], self.sudo()._meta_webhook_token(), known + missing)

    def _meta_refresh_quietly(self):
        """ Once a day: the quality and the limit of the number, and what
        Meta posts to the webhook. Meta not answering is only logged. """
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                api = self._meta_api()
                if self.meta_phone_number_id:
                    self._meta_write_number(api.get_phone_number(self.meta_phone_number_id))
                webhook = next((s for s in api.get_webhook() if s.get('object') == 'whatsapp_business_account'), {})
                if webhook.get('callback_url') == self.meta_webhook_url:
                    self._meta_complete_webhook(api, webhook)
        except (MetaApiError, SecretKeyError) as error:
            _logger.info("WhatsApp number of %s not refreshed: %s", self.name, error)

    def _meta_explain(self, error):
        """ The words of Meta, with what to do for the errors met while trying. """
        hint = self._meta_hint(error.code)
        return f"{error} {hint}" if hint else str(error)

    def _meta_hint(self, code):
        hints = {
            131030: _("While you use the test number of Meta, it sends only to the numbers of its list. In your app: "
                      "WhatsApp › API Setup, open the To list, Manage phone number list, Add phone number; Meta sends a "
                      "code to that number on WhatsApp: enter it and Verify. Then send again, to exactly that number. The "
                      "Send Test Message button of the account shows these steps."),
            131047: _("The contact has not written in the last 24 hours: send an approved template."),
            131062: _("This template cannot go to a WhatsApp user ID: it needs the phone number of the contact."),
            131050: self.env._("The customer stopped the marketing messages of your business in WhatsApp. "
                               "Utility templates, and answers within 24 hours of their message, still go."),
            131042: self.env._("Meta has no working payment method for this WhatsApp account: check it in Meta "
                               "Business Suite, Billing & payments."),
            131063: self.env._("Marketing templates are turned off for the Cloud API on this WhatsApp account: "
                               "turn them on in Meta."),
            190: _("The token expired: click Make it Permanent, or connect again with a new token."),
        }
        return hints.get(code)

    def _meta_take_number(self, phone_number_id, display_number):
        """ A number is the number of one account. An archived account
        gives it up; an active one keeps it, and the user is told which. """
        self.ensure_one()
        other = self.with_context(active_test=False).sudo().search(
            [('meta_phone_number_id', '=', phone_number_id), ('id', '!=', self.id)], limit=1)
        if not other:
            return
        if other.active:
            raise UserError(_("%(number)s is the number of the account %(account)s: connect again from that account, or "
                              "archive it first.", number=display_number, account=other.name))
        other.write({'meta_phone_number_id': False, 'meta_state': 'draft', 'meta_status_message': False})

    def _meta_write_number(self, number):
        self.ensure_one()
        self.sudo().write({
            'meta_phone_number_id': number.get('id'),
            'meta_verified_name': number.get('verified_name'),
            'meta_quality_rating': number.get('quality_rating'),
            'meta_messaging_limit': number.get('messaging_limit'),
            'address': number.get('display_phone_number') or self.address,
        })

    # ------------------------------------------------------------
    # SENDING
    # ------------------------------------------------------------

    def _om_social_send_meta(self, notifications):
        """ One message a user sends (composer, Discuss, send again) goes at
        once; several wait in the queue of the scheduled action, so that the
        user never waits for Meta. """
        self.ensure_one()
        if len(notifications) > 1:
            return self._meta_queue(notifications)
        self._meta_send(notifications)
        return None

    def _om_social_send_automated(self, notifications):
        """ An automation rule queues: the confirmation of an order never
        waits for Meta. """
        self.ensure_one()
        if self.provider != 'meta':
            return super()._om_social_send_automated(notifications)
        return self._meta_queue(notifications)

    def _meta_queue(self, notifications):
        self.env.ref('om_whatsapp.ir_cron_meta_send_queue')._trigger()
        return None

    @api.model
    def _cron_meta_send_queue(self, limit=200):
        """ Send the queued messages of the Meta accounts, one after the
        other, saved one by one; the ones Meta refused for a moment, once
        their time has come. """
        Notification = self.env['mail.notification'].sudo()
        notifications = Notification.search([
            ('notification_type', '=', 'om_social'),
            ('notification_status', '=', 'ready'),
            '|', ('om_social_retry_date', '=', False), ('om_social_retry_date', '<=', fields.Datetime.now()),
            ('mail_message_id.om_social_account_id.provider', '=', 'meta'),
        ], order='id', limit=limit)
        for account in notifications.mail_message_id.om_social_account_id:
            queue = notifications.filtered(lambda n: n.mail_message_id.om_social_account_id == account)
            for index, notification in enumerate(queue, start=1):
                limit_reason = account._meta_send(notification)
                if limit_reason:
                    # Meta takes nothing more from the account for now: the rest waits too
                    account._meta_retry_later(queue[index:], limit_reason)
                if self.env.context.get('cron_id'):
                    self.env['ir.cron']._commit_progress(1, remaining=0)
                if limit_reason:
                    break
        if len(notifications) == limit:
            self.env.ref('om_whatsapp.ir_cron_meta_send_queue')._trigger()

    def _meta_retry_later(self, notifications, reason):
        """ Queue the messages Meta refused for a moment for their next try. """
        waiting = notifications._om_social_retry_later(reason)
        if waiting:
            self.env.ref('om_whatsapp.ir_cron_meta_send_queue').sudo()._trigger(
                at=sorted(set(waiting.mapped('om_social_retry_date'))))

    def _meta_send(self, notifications):
        """ Send from the server, one message after the other: Meta answers
        with the id of the message, the webhook tells the rest. What Meta
        refuses for a moment goes again later; what it did not answer does not.

        :return: the reason, when Meta takes nothing more from the account for now
        """
        self.ensure_one()
        if self.meta_state == 'draft' or not self.meta_phone_number_id:
            notifications._om_social_set_status('failed', _("%(account)s is not connected to Meta.", account=self.name))
            return None
        try:
            api = self._meta_api()
        except SecretKeyError as error:
            self._meta_secret_lost(error)
            notifications._om_social_set_status('failed', str(error))
            return None
        limit_reason = None
        for notification in notifications:
            # the queue and a user who sends again: one of them sends it
            if not notification.try_lock_for_update(allow_referencing=True):
                continue
            notification.invalidate_recordset(['notification_status'])
            if notification.notification_status != 'ready':
                continue
            try:
                whatsapp_id = self._meta_send_notification(api, notification)
            except MetaApiError as error:
                reason = self._meta_explain(error)
                if error.temporary:
                    self._meta_retry_later(notification, reason)
                    if error.account_limit:
                        limit_reason = reason
                else:
                    notification._om_social_set_status('failed', reason)
                continue
            except UserError as error:
                notification._om_social_set_status('failed', str(error))
                continue
            notification.mail_message_id.sudo().om_social_message_id = whatsapp_id
            notification._om_social_set_status('sent')
        return limit_reason

    def _meta_send_notification(self, api, notification):
        """ An approved template of Meta, with the PDF as its header; else the
        text, or the files with the text as the caption of the first, within
        the 24 hours after the last message of the number. The id of the
        first message, which a reply quotes. """
        self.ensure_one()
        message = notification.mail_message_id.sudo()
        to = self._meta_recipient(notification.om_social_address)
        template = message.om_whatsapp_template_id
        record = self.env[message.model].browse(message.res_id).exists() \
            if message.model and message.model in self.env and message.model != 'discuss.channel' else None
        attachments = message.attachment_ids
        payloads = []
        if template and template._meta_ready(self) and record:
            if template.meta_category == 'MARKETING' and self._meta_opted_out(notification.om_social_address):
                raise UserError(self._meta_hint(MARKETING_STOPPED))
            components = []
            if template.report_id and attachments:
                header, attachments = attachments[0], attachments[1:]
                media_id = api.upload_media(self.meta_phone_number_id, header.name, header.raw, header.mimetype)
                components.append({'type': 'header', 'parameters': [
                    {'type': 'document', 'document': {'id': media_id, 'filename': header.name}}]})
            elif template.meta_header_type:
                kind = template.meta_header_type
                components.append({'type': 'header', 'parameters': [
                    {'type': kind, kind: {'id': template._meta_header_media(api, self.meta_phone_number_id)}}]})
            if parameters := template._meta_parameters(record):
                components.append({'type': 'body', 'parameters': [{'type': 'text', 'text': value} for value in parameters]})
            components += template._meta_button_components(record)
            payloads.append({**to, 'type': 'template', 'template': {
                'name': template.meta_name, 'language': {'code': template.meta_language}, 'components': components}})
            text = ''
        else:
            self._meta_check_window(notification.om_social_address)
            text = message._om_social_text()
            if template.meta_header_type and template.meta_header_file:
                media = {'id': template._meta_header_media(api, self.meta_phone_number_id)}
                if text and len(text) <= MAX_CAPTION:
                    media['caption'], text = text, ''
                payloads.append({**to, 'type': template.meta_header_type, template.meta_header_type: media})
        for attachment in attachments:
            kind = media_kind(attachment)
            media_id = api.upload_media(self.meta_phone_number_id, attachment.name, attachment.raw, attachment.mimetype)
            media = {'id': media_id}
            if kind == 'document':
                media['filename'] = attachment.name
            if text and not payloads and kind in CAPTIONED:
                media['caption'] = text
                text = ''
            payloads.append({**to, 'type': kind, kind: media})
        if text:
            payloads.insert(0, {**to, 'type': 'text', 'text': {'body': text, 'preview_url': True}})
        if not payloads:
            raise UserError(_("The message is empty."))
        if quoted := message._om_social_quoted():
            # a reply in Discuss: the first message quotes the one it answers
            payloads[0]['context'] = {'message_id': quoted['id']}
        ids = []
        for payload in payloads:
            try:
                ids.append(api.send_message(self.meta_phone_number_id, payload))
            except MetaApiError as error:
                if ids:
                    # a part went out: sent again by itself, the customer would get it twice
                    error.temporary = error.account_limit = False
                raise
        return ids[0]

    def _meta_recipient(self, number, user_id=False):
        """ Who a message goes to, as Meta takes it: the number (``to``), else
        the WhatsApp user ID of the customer (``recipient``). ``number`` may
        be a user ID itself, the one of a chat without a number. """
        if number and self._om_social_is_user_ref(number):
            number, user_id = False, number
        if number:
            return {'to': ''.join(char for char in number if char.isdigit())}
        if user_id:
            return {'recipient': user_id}
        raise UserError(_("The message has no number to go to."))

    def _om_social_receipt_meta(self, number, whatsapp_ids, kind):
        """ Meta takes a read receipt for the last message, and marks the ones
        before read too; it has no played receipt: a played voice message is
        read. """
        self.ensure_one()
        if self.meta_state == 'draft' or not self.meta_phone_number_id:
            raise UserError(_("%(account)s is not connected to Meta.", account=self.name))
        self._meta_api().mark_read(self.meta_phone_number_id, whatsapp_ids[-1])
        return None

    def _om_social_react_meta(self, number, message, emoji, from_me):
        """ A reaction goes at once, from the server: an empty emoji takes it back. """
        self.ensure_one()
        if self.meta_state == 'draft' or not self.meta_phone_number_id:
            raise UserError(_("%(account)s is not connected to Meta.", account=self.name))
        try:
            self._meta_api().send_message(self.meta_phone_number_id, {
                **self._meta_recipient(number),
                'recipient_type': 'individual',
                'type': 'reaction',
                'reaction': {'message_id': message.om_social_message_id, 'emoji': emoji},
            })
        except MetaApiError as error:
            raise UserError(self._meta_explain(error)) from error
        return None

    # ------------------------------------------------------------
    # THE 24 HOURS
    # ------------------------------------------------------------

    def _om_social_free_text_until(self, channel):
        """ Meta takes free text within 24 hours of the last message of the
        number; before any, never. """
        if self.provider != 'meta':
            return super()._om_social_free_text_until(channel)
        last = channel.om_social_last_incoming
        return last + timedelta(hours=24) if last else datetime(2000, 1, 1)

    def _meta_check_window(self, number, user_id=False):
        """ Refuse free text to a customer (a number, or a WhatsApp user ID)
        outside the 24 hours after their last message. """
        number = self._om_social_clean_address(number) or False
        if number and self._om_social_is_user_ref(number):
            number, user_id = False, user_id or number
        Channel = self.env['discuss.channel'].sudo()
        domain = [('channel_type', '=', 'om_social'), ('om_social_account_id', '=', self.id)]
        channel = Channel.search([*domain, ('om_social_address', '=', number)], limit=1) if number else Channel
        if not channel and user_id:
            channel = Channel.search([*domain, ('om_social_identity_id.user_ref', '=', user_id)], limit=1)
        if not channel:
            channel = Channel.new({'name': number or user_id, 'om_social_address': number})
        self._om_social_check_free_text(channel)

    def _meta_send_template(self, number, name, language='en_US', components=None):
        """ Send a template of Meta by its name: the one way to write first to
        a number (or a WhatsApp user ID), outside the 24 hours after its last
        message. """
        self.ensure_one()
        template = {'name': name, 'language': {'code': language}}
        if components:
            template['components'] = components
        return self._meta_api().send_message(self.meta_phone_number_id, {
            **self._meta_recipient(number),
            'type': 'template',
            'template': template,
        })

    # ------------------------------------------------------------
    # RECEIVING: THE WEBHOOK
    # ------------------------------------------------------------

    def _meta_process_webhook(self, field, value):
        """ One change posted by Meta to the webhook. """
        self.ensure_one()
        if field == 'messages':
            contacts = value.get('contacts') or []
            for message in value.get('messages') or []:
                # the contact of the message: by its WhatsApp user ID, else by its number
                user_id, phone = message.get('from_user_id'), message.get('from')
                contact = next((c for c in contacts if user_id and c.get('user_id') == user_id), None) \
                    or next((c for c in contacts if phone and c.get('wa_id') == phone), None) \
                    or (contacts[0] if len(contacts) == 1 else {})
                self._meta_receive_message(message, (contact.get('profile') or {}).get('name'), contact=contact)
            for status in value.get('statuses') or []:
                self._meta_receive_status(status)
                self.env['om.whatsapp.meta.charge'].sudo()._record_status(self, status)
        elif field == 'user_preferences':
            for preference in value.get('user_preferences') or []:
                if preference.get('category') == 'marketing_messages' and preference.get('value') in ('stop', 'resume'):
                    self._meta_set_optout(
                        preference.get('wa_id'), preference.get('user_id'), preference['value'] == 'stop')
        elif field == 'message_template_status_update':
            template = self.env['om.whatsapp.template'].with_context(active_test=False).search(
                [('meta_template_id', '=', str(value.get('message_template_id')))], limit=1)
            if template and template.meta_status != 'draft' and value.get('event') in dict(META_STATES):
                template.with_context(om_whatsapp_meta_sync=True).write({
                    'meta_status': value['event'],
                    'meta_reason': value.get('reason') if value.get('reason') not in (None, 'NONE') else False,
                })
            elif not template or template.meta_status == 'draft':
                # made in Meta, it comes to Odoo with the others; changed in Odoo since, the sync compares them
                self._meta_sync_templates_quietly()
        elif field == 'phone_number_quality_update':
            if value.get('event') == 'FLAGGED':
                # Meta names the number itself: its business account may have several
                number = self._meta_digits(value.get('display_phone_number'))
                accounts = self._meta_siblings().filtered(lambda a: self._meta_digits(a.address) == number)
                accounts.meta_quality_rating = 'RED'
            self._meta_set_limit(value)
        elif field == 'business_capability_update':
            self._meta_set_limit(value)
        else:
            _logger.info("WhatsApp webhook %s of %s: %s", field, self.name, value)

    @staticmethod
    def _meta_digits(number):
        return ''.join(char for char in number or '' if char.isdigit())

    def _meta_siblings(self):
        """ The accounts of the numbers of the same business account of Meta. """
        self.ensure_one()
        if not self.meta_waba_id:
            return self.sudo()
        return self.sudo().search([('provider', '=', 'meta'), ('meta_waba_id', '=', self.meta_waba_id)]) | self.sudo()

    def _meta_set_limit(self, value):
        """ The daily limit, one for all the numbers of the business: as
        Meta names it (TIER_2K), or a number of customers. """
        limit = value.get('max_daily_conversations_per_business') or value.get('current_limit')
        if limit:
            self._meta_siblings().meta_messaging_limit = str(limit)

    def _meta_set_optout(self, phone, user_id, stopped):
        """ The customer stopped the marketing messages of the business in
        WhatsApp, or takes them again. """
        self.ensure_one()
        address = self._om_social_format_address(f'+{phone}') if phone else False
        if not address and not user_id:
            return
        Identity = self.env['om.social.identity']
        identities = (Identity._om_social_search(self.channel, user_ref=user_id) if user_id else Identity) \
            | (Identity._om_social_search(self.channel, address=address) if address else Identity)
        if not identities and stopped:
            identities = Identity._om_social_get(
                self.channel, address=address, user_ref=user_id, partner=self._om_social_find_partner(address, user_id))
        identities._om_whatsapp_set_optout(stopped)

    def _meta_opted_out(self, number):
        """ Whether the customer of ``number`` (or of the user ID it is)
        stopped the marketing messages in WhatsApp. """
        self.ensure_one()
        is_user = self._om_social_is_user_ref(number)
        identities = self.env['om.social.identity']._om_social_search(
            self.channel, address=False if is_user else number, user_ref=number if is_user else False)
        return any(identity.om_whatsapp_optout_date for identity in identities)

    def _meta_change_user_id(self, previous, new):
        """ WhatsApp gave the customer of the user ID ``previous`` the user ID
        ``new``: their conversation and contact keep finding them. """
        self.ensure_one()
        Identity = self.env['om.social.identity'].sudo()
        if Identity.search_count([('channel', '=', self.channel), ('user_ref', '=', new)], limit=1):
            return
        Identity.search([('channel', '=', self.channel), ('user_ref', '=', previous)]).write({'user_ref': new})

    def _meta_receive_status(self, status):
        state = META_STATUS.get(status.get('status'))
        if not state or not status.get('id'):
            return
        reasons = []
        for error in status.get('errors') or []:
            reason = (error.get('error_data') or {}).get('details') or error.get('message') or error.get('title') or ''
            reasons.append(' '.join(filter(None, [reason, self._meta_hint(error.get('code'))])))
            if error.get('code') == MARKETING_STOPPED:
                self._meta_set_optout(status.get('recipient_id'), status.get('recipient_user_id'), True)
        self._om_social_update_status(status['id'], state, '; '.join(filter(None, reasons)) or False)

    def _meta_receive_message(self, message, profile_name=None, contact=None):
        """ One message of the webhook. Meta gives the WhatsApp user ID of the
        customer for this business (``from_user_id``), their username, and
        their number (``from``) only when it may share it. """
        kind = message.get('type')
        contact = contact or {}
        phone = message.get('from') or contact.get('wa_id')
        number = f"+{phone}" if phone else False
        user_id = message.get('from_user_id') or contact.get('user_id') or False
        username = (contact.get('profile') or {}).get('username') or False
        if not number and not user_id:
            return
        if kind == 'reaction':
            reaction = message.get('reaction') or {}
            self._om_social_receive_reaction(number, reaction.get('message_id'), reaction.get('emoji') or '',
                                             user_ref=user_id)
            return
        body, attachments, voice, button = '', [], False, None
        if kind == 'system':
            # the customer changed their number, or WhatsApp gave them a new user ID
            system = message.get('system') or {}
            if system.get('previous_user_id') and system.get('user_id'):
                self._meta_change_user_id(system['previous_user_id'], system['user_id'])
                user_id = system['user_id']
            body = system.get('body') or f"[{kind}]"
        elif kind == 'text':
            body = (message.get('text') or {}).get('body') or ''
        elif kind == 'button':
            # a quick reply of a template
            answer = message.get('button') or {}
            body = answer.get('text') or ''
            button = {'key': answer.get('payload') or body, 'text': body}
        elif kind == 'interactive':
            interactive = message.get('interactive') or {}
            answer = interactive.get('button_reply') or interactive.get('list_reply') or {}
            body = answer.get('title') or ''
            if answer:
                button = {'key': answer.get('id') or body, 'text': body}
        elif kind == 'location':
            location = message.get('location') or {}
            place = ' '.join(filter(None, [location.get('name'), location.get('address')]))
            body = _("[Location] %(place)s https://maps.google.com/?q=%(lat)s,%(long)s",
                     place=place, lat=location.get('latitude'), long=location.get('longitude'))
        elif kind == 'contacts':
            cards = message.get('contacts') or []
            shared = next((c for c in cards if c.get('origin') == 'contact_request'), None)
            if shared:
                # their own number, from the button that asks for it: the conversation goes on with it
                own = next((p.get('wa_id') or p.get('phone') for p in shared.get('phones') or []), None)
                number = number or (own and f"+{self._meta_digits(own)}") or False
                body = self.env._("[Phone number shared] %(number)s", number=number or '')
            else:
                body = '\n'.join(self._meta_contact_card(card) for card in cards) or f"[{kind}]"
        elif kind in MEDIA_RECEIVED:
            media = message.get(kind) or {}
            body = media.get('caption') or ''
            voice = kind == 'audio' and bool(media.get('voice'))
            try:
                content, mimetype = self._meta_api().download_media(media.get('id'))
                extension = mimetypes.guess_extension((mimetype or '').split(';')[0]) or ''
                name = media.get('filename') or f"{'voice-message' if voice else kind}-{message.get('id', '')[-8:]}{extension}"
                attachments.append((name, content))
            except MetaApiError as error:
                body = '\n'.join(filter(None, [body, _("(The file could not be downloaded from Meta: %(error)s)", error=error)]))
            except SecretKeyError as error:
                self._meta_secret_lost(error)
                body = '\n'.join(filter(None, [body, f"({error})"]))
        else:
            body = f"[{kind}]"
        quoted_id = (message.get('context') or {}).get('id') or False
        # Meta may post a message again: its button is tapped once
        if button and (not button['key'] or self.env['mail.message'].sudo().search_count([
            ('om_social_account_id', '=', self.id), ('om_social_message_id', '=', message.get('id')),
        ], limit=1)):
            button = None
        # in the context: the modules that extend _om_whatsapp_receive keep working
        received = self.with_context(
            om_whatsapp_user_id=user_id, om_whatsapp_username=username, om_whatsapp_button=button and button['key'],
        )._om_whatsapp_receive(
            number, body,
            whatsapp_id=message.get('id'),
            attachments=attachments,
            quoted_id=quoted_id,
            profile_name=profile_name or False,
            voice=voice and bool(attachments),
        )
        if received and kind == 'contacts' and shared and number:
            self._meta_learn_phone(number, user_id)
        if received and button:
            address = self._om_social_format_address(number) if number else False
            document = self._om_social_find_document(address, quoted_id, user_ref=user_id)
            template = self.env['mail.message'].sudo().search([
                ('om_social_account_id', '=', self.id), ('om_social_message_id', '=', quoted_id),
                ('om_whatsapp_template_id', '!=', False),
            ], limit=1).om_whatsapp_template_id if quoted_id else self.env['om.whatsapp.template']
            try:
                with self.env.cr.savepoint():
                    self._om_whatsapp_button_tapped(received, button['key'], button['text'], document, template)
            except Exception as error:
                raise_conflict(error)
                # the message is kept, whatever an extension does of it
                _logger.exception("WhatsApp button %s of %s not handled", button['key'], self.name)

    @api.model
    def _meta_contact_card(self, card):
        """ A contact shared by a customer, as a line of text. """
        name = (card.get('name') or {}).get('formatted_name') or ''
        phones = ', '.join(filter(None, (p.get('phone') or p.get('wa_id') for p in card.get('phones') or [])))
        return self.env._("[Contact] %(card)s", card=': '.join(filter(None, [name, phones])))

    def _meta_learn_phone(self, number, user_id):
        """ The customer gave their number: their contact gets it, when it
        has none. """
        self.ensure_one()
        number = self._om_social_format_address(number)
        partner = self._om_social_find_partner(number, user_id).sudo()
        if partner and not partner.phone:
            partner.phone = number

    def _om_social_receive_values(self):
        values = super()._om_social_receive_values()
        if button := self.env.context.get('om_whatsapp_button'):
            values['om_whatsapp_button'] = button
        return values

    def _om_whatsapp_button_tapped(self, message, key, text, document, template):
        """ The customer tapped a button: a quick reply of a template, or an
        answer of an interactive message. Modules extend it to act on it; it
        does nothing by itself.

        :param message: the mail.message of the conversation
        :param key: the key of the button, else its label
        :param text: its label
        :param document: the document the message answers, or None
        :param template: the template of the button (om.whatsapp.template), or empty
        """
        self.ensure_one()

    # ------------------------------------------------------------
    # TEMPLATES
    # ------------------------------------------------------------

    def action_meta_sync_templates(self):
        self.ensure_one()
        self._meta_check_manager()
        count = self._meta_sync_templates()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("Templates synchronized with Meta; %(count)s new one(s), archived until their fields are set.",
                             count=count),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    @api.model
    def _cron_meta_sync_templates(self):
        """ Once a day, what the webhook may have missed: the templates made
        in Meta, and the status of the others. """
        for account in self.search([('provider', '=', 'meta'), ('meta_state', '=', 'connected')]):
            account._meta_refresh_quietly()
            account._meta_sync_templates_quietly()
            if self.env.context.get('cron_id'):
                self.env.cr.commit()

    def _meta_sync_templates_quietly(self):
        """ Sync without stopping the webhook or the cron: Meta not answering
        is only logged. """
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                return self._meta_sync_templates()
        except SecretKeyError as error:
            self._meta_secret_lost(error)
            return 0
        except UserError as error:
            _logger.info("WhatsApp templates of %s not synced: %s", self.name, error)
            return 0

    def _meta_sync_templates(self):
        """ The status of the templates of Meta, and the ones made there:
        those come archived, as templates of contacts, until their fields
        are set. The number of new ones. """
        self.ensure_one()
        Template = self.env['om.whatsapp.template'].with_context(active_test=False, om_whatsapp_meta_sync=True)
        try:
            remote = self._meta_api().get_templates(self.meta_waba_id)
        except MetaApiError as error:
            raise UserError(_("Meta says: %(error)s", error=error)) from error
        known = {t.meta_template_id: t for t in Template.search([('meta_template_id', 'in', [r.get('id') for r in remote])])}
        created = 0
        for data in remote:
            status = data.get('status') if data.get('status') in dict(META_STATES) else 'PENDING'
            values = {'meta_status': status, 'meta_reason': data.get('rejected_reason') not in (None, 'NONE')
                      and data.get('rejected_reason') or False, 'meta_category': data.get('category')}
            components = {c.get('type'): c for c in data.get('components') or []}
            buttons = (components.get('BUTTONS') or {}).get('buttons') or []
            header_type = HEADER_TYPES.get((components.get('HEADER') or {}).get('format'), False)
            if template := known.get(data.get('id')):
                if template.meta_status == 'draft' and not template._meta_is_reviewed(data):
                    # changed in Odoo: Meta speaks of the text before, the new one waits for its submission
                    continue
                if header_type and not template.report_id and template.meta_header_type != header_type:
                    values['meta_header_type'] = header_type
                if buttons and not template.button_ids:
                    values['button_ids'] = [fields.Command.create(b) for b in Template._meta_button_values(buttons)]
                template.write(values)
                continue
            text = (components.get('BODY') or {}).get('text') or ''
            Template.create({
                **values,
                'name': data.get('name'),
                'active': False,
                'model_id': self.env['ir.model']._get_id('res.partner'),
                'account_id': self.id,
                'meta_name': data.get('name'),
                'meta_language': data.get('language'),
                'meta_template_id': data.get('id'),
                'meta_waba_id': self.meta_waba_id,
                'meta_footer': (components.get('FOOTER') or {}).get('text'),
                'meta_header_type': header_type,
                # {{1}} until a field is set in its place, e.g. {{ object.partner_id.name }}
                'body': META_VARIABLE.sub(lambda match: "{{ '%s' }}" % match.group(1), text),
                'button_ids': [fields.Command.create(button) for button in Template._meta_button_values(buttons)],
            })
            created += 1
        return created
