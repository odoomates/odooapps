from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import create_index

CLEANUP_BATCH = 10000
# failed sign-ins logged per IP address and minute, at most
AUTH_LOG_PER_MINUTE = 10


class OmMcpLog(models.Model):
    """One request of an MCP client. Written in its own transaction, so calls
    that fail are logged too."""
    _name = 'om.mcp.log'
    _description = 'MCP Call Log'
    _order = 'id desc'
    _rec_name = 'method'

    date = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    user_id = fields.Many2one('res.users', index=True, ondelete='set null')
    company_id = fields.Many2one('res.company', ondelete='set null')
    key_id = fields.Integer(string='Key ID', index=True)
    key_name = fields.Char(string='Key')
    key_scope = fields.Selection([('mcp', 'Read and write'), ('mcp_read', 'Read only')], string='Key Access')
    auth_type = fields.Selection([('key', 'MCP Key'), ('oauth', 'OAuth App')], string='Signed In With',
                                 default='key')
    grant_id = fields.Many2one('om.mcp.oauth.grant', string='Connected App', ondelete='set null',
                               index='btree_not_null')
    session_id = fields.Many2one('om.mcp.session', ondelete='set null', index='btree_not_null')
    client_name = fields.Char(string='Client')
    method = fields.Char(index=True)
    tool = fields.Char(index=True)
    target = fields.Char(string='Resource or Prompt')
    model = fields.Char()
    duration = fields.Float(string='Duration (ms)', digits=(16, 1), aggregator='avg')
    status = fields.Selection([
        ('success', 'Success'),
        ('tool_error', 'Tool Error'),
        ('denied', 'Denied'),
        ('rate_limited', 'Rate Limited'),
        ('pending', 'Waiting for Approval'),
        ('error', 'Error'),
    ], default='success', required=True, index=True)
    error = fields.Text()
    ip = fields.Char(string='IP Address')

    def init(self):
        create_index(self.env.cr, 'om_mcp_log_key_date_index', self._table, ['key_id', 'date'])
        create_index(self.env.cr, 'om_mcp_log_grant_date_index', self._table, ['grant_id', 'date'])

    @api.model
    def _count_recent(self, key_id, seconds, grant_id=None):
        """Requests of a key (or of a connected app) in the last seconds; the
        rate-limited ones do not count."""
        since = fields.Datetime.now() - timedelta(seconds=seconds)
        owner = ('grant_id', '=', grant_id) if grant_id else ('key_id', '=', key_id)
        return self.sudo().search_count([owner, ('date', '>=', since), ('status', '!=', 'rate_limited')])

    @api.model
    def _count_ip(self, ip, method, seconds, status=None):
        """Requests of an IP address for a method in the last seconds."""
        domain = [('ip', '=', ip), ('method', '=', method),
                  ('date', '>=', fields.Datetime.now() - timedelta(seconds=seconds))]
        if status:
            domain.append(('status', '=', status))
        return self.sudo().search_count(domain)

    @api.model
    def _log_auth_failure(self, ip, method, error, auth_type='key', user_id=False):
        """Log a refused sign-in (no key or token in it). An address that fails
        often is logged a few times a minute only, so guessing cannot fill the
        log."""
        if self._count_ip(ip, method, 60, status='denied') >= AUTH_LOG_PER_MINUTE:
            return self.browse()
        return self.sudo().create({'ip': ip, 'method': method, 'status': 'denied', 'error': str(error)[:2000],
                                   'auth_type': auth_type, 'user_id': user_id})

    @api.model
    def _unlink_batches(self, Model, domain):
        """Delete the records of the domain, a batch at a time. In a scheduled
        action one batch is deleted per run of the job: Odoo saves it and runs
        the job again while some remain."""
        progress_id = self.env.context.get('ir_cron_progress_id')
        Model = Model.sudo()
        while True:
            records = Model.search(domain, limit=CLEANUP_BATCH)
            records.unlink()
            if len(records) < CLEANUP_BATCH:
                return
            if progress_id:
                progress = self.env['ir.cron.progress'].sudo().browse(progress_id)
                self.env['ir.cron']._notify_progress(done=progress.done + len(records),
                                                     remaining=progress.remaining + Model.search_count(domain))
                return

    @api.model
    def _cron_cleanup(self):
        days = self.env['ir.config_parameter'].sudo().get_int('om_ai_mcp.log_keep_days', 90)
        if days > 0:
            limit_date = fields.Datetime.now() - timedelta(days=days)
            self._unlink_batches(self, [('date', '<', limit_date)])
            self._unlink_batches(self.env['om.mcp.session'], [('last_activity', '<', limit_date)])
