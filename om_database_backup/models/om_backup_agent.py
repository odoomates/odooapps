import datetime
import hmac
import logging
import secrets as pysecrets

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

from .backup_common import check_not_neutralized, hash_agent_token, human_size, is_neutralized

_logger = logging.getLogger(__name__)

TOKEN_PREFIX = 'ombka'


class OmBackupAgent(models.Model):
    """A pull agent: a small program on an office PC or a NAS that fetches the backups over
    HTTPS with its own token and keeps its own copies. This server holds no key to the
    agent's storage and cannot delete its copies."""
    _name = 'om.backup.agent'
    _description = 'Backup Pull Agent'
    _inherit = ['mail.thread', 'om.backup.protected.mixin']
    _order = 'name, id'

    _om_backup_free_fields = frozenset({'name', 'note', 'alert_hours', 'alert_partner_ids'})

    name = fields.Char(required=True, tracking=True, help="e.g. Office NAS")
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text()
    config_ids = fields.Many2many('om.backup.config', string='Configurations', tracking=True,
                                  context={'active_test': False},
                                  help="The agent may fetch the backups of these configurations.")
    token_hash = fields.Char(copy=False, groups='base.group_system')
    token_hint = fields.Char(string='Token', readonly=True, copy=False,
                             help="Start of the token, to recognise it. The full token is shown once.")
    token_date = fields.Datetime(string='Token Created', readonly=True, copy=False)
    has_token = fields.Boolean(compute='_compute_has_token')
    new_token = fields.Char(compute='_compute_new_token')
    agent_config_text = fields.Text(compute='_compute_new_token', string='Agent Configuration')

    alert_hours = fields.Integer(string='Alert After (hours)', default=30,
                                 help="Email when the agent has not fetched the backups for this many hours "
                                      "(0 = never).")
    alert_partner_ids = fields.Many2many('res.partner', string='Alert Recipients',
                                         default=lambda self: self.env.user.partner_id)
    alert_sent_date = fields.Datetime(readonly=True, copy=False)

    last_seen_date = fields.Datetime(string='Last Contact', readonly=True, copy=False)
    last_seen_ip = fields.Char(string='From Address', readonly=True, copy=False)
    last_pull_date = fields.Datetime(string='Last Good Pull', readonly=True, copy=False,
                                     help="Last report of the agent with every backup fetched and checked.")
    last_report_date = fields.Datetime(string='Last Report', readonly=True, copy=False)
    last_report_ok = fields.Boolean(string='Last Report OK', readonly=True, copy=False)
    last_report_message = fields.Text(string='Report', readonly=True, copy=False)
    files_held = fields.Integer(string='Backups Held', readonly=True, copy=False)
    newest_file = fields.Char(string='Newest Backup', readonly=True, copy=False)
    newest_file_date = fields.Datetime(string='Newest Backup Made', readonly=True, copy=False)
    free_space = fields.Float(string='Free Space (bytes)', readonly=True, copy=False, digits=(20, 0))
    free_space_display = fields.Char(string='Free Space', compute='_compute_free_space_display')
    state = fields.Selection([
        ('new', 'No token'), ('waiting', 'Waiting for the agent'), ('ok', 'Pulling'), ('late', 'Late'),
        ('error', 'Errors'),
    ], compute='_compute_state', string='Status')

    @api.depends('token_hint')
    def _compute_has_token(self):
        for record in self:
            record.has_token = bool(record.token_hint)

    @api.depends_context('om_backup_new_token')
    def _compute_new_token(self):
        # shown once, right after it was made: it comes from the action's context, never stored
        token = self.env.context.get('om_backup_new_token')
        base_url = (self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        for record in self:
            mine = bool(token) and token.startswith('%s_%d_' % (TOKEN_PREFIX, record.id)) and hmac.compare_digest(
                hash_agent_token(token), record.sudo().token_hash or '')
            record.new_token = token if mine else False
            record.agent_config_text = (
                "[agent]\nurl = %s\ndatabase = %s\ntoken = %s\nfolder = /path/to/backups\n"
                "keep_daily = 7\nkeep_weekly = yes\nkeep_monthly = 12\n" % (base_url, self.env.cr.dbname, token)
            ) if mine else False

    @api.depends('free_space')
    def _compute_free_space_display(self):
        for record in self:
            record.free_space_display = human_size(record.free_space) if record.free_space else ''

    def _compute_state(self):
        now = fields.Datetime.now()
        for record in self:
            if not record.token_hint:
                record.state = 'new'
            elif not record.last_report_date:
                record.state = 'waiting'
            elif not record.last_report_ok:
                record.state = 'error'
            elif record.alert_hours > 0 and (not record.last_pull_date or now - record.last_pull_date
                                             > datetime.timedelta(hours=record.alert_hours)):
                record.state = 'late'
            else:
                record.state = 'ok'

    # --- token -------------------------------------------------------------------------------

    def action_new_token(self):
        self.ensure_one()
        check_not_neutralized(self.env)
        return self.env['om.backup.access.wizard']._action('agent_token', agent_id=self.id)

    def _make_token(self):
        """New token (the old one stops working). Called after the password check."""
        self.ensure_one()
        token = '%s_%d_%s' % (TOKEN_PREFIX, self.id, pysecrets.token_urlsafe(32))
        self._om_backup_system_write({
            'token_hash': hash_agent_token(token), 'token_hint': token[:len(TOKEN_PREFIX) + 12] + '...',
            'token_date': fields.Datetime.now()})
        self.message_post(body=self.env._("New token made by %s; the previous one no longer works.",
                                          self.env.user.name))
        return token

    def action_revoke_token(self):
        """Revoking only takes access away: no password needed."""
        for record in self:
            record._om_backup_system_write({'token_hash': False, 'token_hint': False, 'token_date': False})
            record.message_post(body=self.env._("Token revoked by %s.", self.env.user.name))

    def _show_token(self, token):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'target': 'new',
            'name': self.env._("Agent Token"),
            'views': [(self.env.ref('om_database_backup.om_backup_agent_view_form_token').id, 'form')],
            'context': {'om_backup_new_token': token},
        }

    @api.model
    def _authenticate(self, token):
        """The active agent of a token, or an empty recordset."""
        Agent = self.sudo().with_context(active_test=True)
        if is_neutralized(self.env):
            return Agent.browse()
        parts = (token or '').split('_', 2)
        if len(parts) != 3 or parts[0] != TOKEN_PREFIX or not parts[1].isdigit():
            return Agent.browse()
        agent = Agent.search([('id', '=', int(parts[1]))], limit=1)
        if not agent or not agent.token_hash or not hmac.compare_digest(agent.token_hash, hash_agent_token(token)):
            return Agent.browse()
        return agent

    # --- what the agent sees -------------------------------------------------------------------

    def _available_lines(self):
        """Good, stored backups of the agent's configurations: one line per file (the same
        file sent to several destinations is listed once, from a local folder when possible)."""
        self.ensure_one()
        lines = self.env['om.backup.history'].sudo().search([
            ('config_id', 'in', self.config_ids.ids), ('state', '=', 'done'), ('verified', '=', True),
            ('destination_id', '!=', False)], order='start_date desc, id desc')
        chosen = {}
        for line in lines:
            current = chosen.get(line.file_name)
            if not current or (line.destination_id.kind == 'local' and current.destination_id.kind != 'local'):
                chosen[line.file_name] = line
        return self.env['om.backup.history'].sudo().browse([line.id for line in chosen.values()]).sorted(
            lambda h: (h.start_date, h.id), reverse=True)

    def _listing(self):
        return [{
            'id': line.id, 'file_name': line.file_name, 'database': line.database,
            'configuration': line.config_id.name, 'format': line.backup_format, 'encrypted': line.encrypted,
            'size': int(line.size or 0), 'sha256': line.sha256,
            'made': line.start_date.strftime('%Y-%m-%dT%H:%M:%SZ'), 'pinned': line.pinned,
        } for line in self._available_lines()]

    def _seen(self, address):
        self._om_backup_system_write({'last_seen_date': fields.Datetime.now(), 'last_seen_ip': address})

    def _store_report(self, report):
        """Report of a pull run sent by the agent."""
        self.ensure_one()
        errors = [str(e)[:300] for e in (report.get('errors') or [])][:20]
        ok = not errors
        held = int(report.get('held') or 0)
        newest = str(report.get('newest') or '')[:200]
        line = self.env['om.backup.history'].sudo().search([('file_name', '=', newest)], limit=1) if newest else False
        lines = ["Fetched: %s, kept: %s, removed by its retention: %s." % (
            len(report.get('pulled') or []), held, len(report.get('removed') or []))]
        if report.get('damaged'):
            lines.append("Damaged copies found: %s." % ', '.join(map(str, report['damaged'][:10])))
            ok = False
        lines += errors
        now = fields.Datetime.now()
        values = {
            'last_report_date': now, 'last_report_ok': ok, 'last_report_message': '\n'.join(lines)[:4000],
            'files_held': held, 'newest_file': newest or False,
            'newest_file_date': line.start_date if line else False,
            'free_space': float(report.get('free_bytes') or 0),
        }
        if ok:
            values.update(last_pull_date=now, alert_sent_date=False)
        self._om_backup_system_write(values)
        if not ok:
            self._alert(self.env._("Pull agent reported errors: %s", self.name),
                        Markup('<p>%s</p><pre>%s</pre>') % (
                            self.env._("The pull agent \"%s\" reported:", self.name), '\n'.join(lines)))
        return ok

    # --- alerts ------------------------------------------------------------------------------

    def _alert(self, subject, body):
        self.ensure_one()
        self.sudo().message_post(body=body, subject=subject, message_type='comment', subtype_xmlid='mail.mt_note',
                                 author_id=self.env.ref('base.partner_root').id)
        partners = self.alert_partner_ids.filtered('email')
        if partners:
            mail = self.env['mail.mail'].sudo().create({
                'subject': subject, 'body_html': body, 'recipient_ids': [Command.set(partners.ids)],
                'email_from': self.env.company.email_formatted or self.env.user.email_formatted,
                'auto_delete': True,
            })
            mail.send()
        for config in self.config_ids.filtered('webhook_url'):
            config._post_webhook('agent_alert', subject, [{'agent': self.name,
                                                           'message': self.last_report_message or ''}])
        self._om_backup_system_write({'alert_sent_date': fields.Datetime.now()})

    @api.model
    def _check_silent_agents(self, now):
        """Hourly: email when an agent has not fetched the backups for longer than its delay."""
        for agent in self.search([('token_hint', '!=', False), ('alert_hours', '>', 0)]):
            since = agent.last_pull_date or agent.token_date
            if not since or now - since <= datetime.timedelta(hours=agent.alert_hours):
                continue
            if agent.alert_sent_date and agent.alert_sent_date >= since and (
                    now - agent.alert_sent_date < datetime.timedelta(hours=24)):
                continue
            hours = int((now - since).total_seconds() // 3600)
            agent._alert(
                self.env._("Pull agent silent for %(hours)s hours: %(name)s", hours=hours, name=agent.name),
                Markup('<p>%s</p>') % self.env._(
                    "The pull agent \"%(name)s\" has not fetched the backups since %(date)s UTC. Check that the "
                    "computer is on and the agent is scheduled.", name=agent.name,
                    date=fields.Datetime.to_string(since)))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_token(self):
        if any(agent.token_hint for agent in self):
            raise UserError(self.env._("Revoke the token of the agent first."))

