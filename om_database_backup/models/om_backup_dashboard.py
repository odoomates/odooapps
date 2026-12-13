from markupsafe import Markup

from odoo import api, fields, models, tools

from .backup_common import human_size, is_neutralized, neutralized_message


class OmBackupDashboard(models.Model):
    """One line per database and destination, and one per pull agent: the state of the
    backups at a glance."""
    _name = 'om.backup.dashboard'
    _description = 'Backups Dashboard'
    _auto = False
    _order = 'status_rank, section, name, database'

    config_id = fields.Many2one('om.backup.config', string='Configuration', readonly=True)
    destination_id = fields.Many2one('om.backup.destination', readonly=True)
    agent_id = fields.Many2one('om.backup.agent', string='Pull Agent', readonly=True)
    name = fields.Char(readonly=True)
    section = fields.Char(string='Group', readonly=True)
    database = fields.Char(readonly=True)
    kind = fields.Selection(
        lambda self: list(self.env['om.backup.destination']._fields['kind'].selection) + [('agent', 'Pull agent')],
        string='Type', readonly=True)
    last_good_date = fields.Datetime(string='Last Good Backup', readonly=True)
    last_size = fields.Float(readonly=True, digits=(20, 0))
    previous_size = fields.Float(readonly=True, digits=(20, 0))
    last_failure_date = fields.Datetime(string='Last Failure', readonly=True)
    failures_30d = fields.Integer(string='Failures (30 days)', readonly=True)
    last_restore_test_date = fields.Datetime(string='Last Restore Test', readonly=True)
    last_restore_test_state = fields.Selection([('running', 'Running'), ('passed', 'Passed'), ('failed', 'Failed')],
                                               string='Restore Test', readonly=True)
    next_run = fields.Datetime(readonly=True)
    status = fields.Selection([('ok', 'Good'), ('warning', 'Check'), ('error', 'Problem'), ('none', 'Not yet')],
                              readonly=True)
    status_rank = fields.Integer(readonly=True)
    status_text = fields.Char(readonly=True)
    size_display = fields.Char(string='Size', compute='_compute_size')
    size_trend = fields.Char(compute='_compute_size')
    neutralized_note = fields.Char(compute='_compute_neutralized_note')

    @api.depends('last_size', 'previous_size')
    def _compute_size(self):
        for record in self:
            record.size_display = human_size(record.last_size) if record.last_size else ''
            if record.last_size and record.previous_size:
                change = (record.last_size - record.previous_size) * 100.0 / record.previous_size
                record.size_trend = '%+.1f %%' % change
            else:
                record.size_trend = ''

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW om_backup_dashboard AS (
            WITH keys AS (
                SELECT DISTINCT h.destination_id, h.database
                  FROM om_backup_history h
                 WHERE h.destination_id IS NOT NULL
                UNION ALL
                SELECT d.id, NULL
                  FROM om_backup_destination d
                 WHERE NOT EXISTS (SELECT 1 FROM om_backup_history h WHERE h.destination_id = d.id)
            ), lines AS (
                SELECT k.destination_id, k.database, d.config_id, d.name, c.name AS section, d.kind, c.next_run,
                       c.alert_hours,
                       good.end_date AS last_good_date, good.size AS last_size, prev.size AS previous_size,
                       fail.last_failure_date, fail.failures_30d, last.state AS last_state,
                       rt.restore_test_date, rt.restore_test_state
                  FROM keys k
                  JOIN om_backup_destination d ON d.id = k.destination_id AND d.active
                  JOIN om_backup_config c ON c.id = d.config_id AND c.active
                  LEFT JOIN LATERAL (
                        SELECT h.end_date, h.size, h.start_date, h.id FROM om_backup_history h
                         WHERE h.destination_id = k.destination_id AND h.database = k.database
                           AND h.state IN ('done', 'deleted')
                      ORDER BY h.start_date DESC, h.id DESC LIMIT 1) good ON TRUE
                  LEFT JOIN LATERAL (
                        SELECT h.size FROM om_backup_history h
                         WHERE h.destination_id = k.destination_id AND h.database = k.database
                           AND h.state IN ('done', 'deleted') AND h.id != good.id
                      ORDER BY h.start_date DESC, h.id DESC LIMIT 1) prev ON TRUE
                  LEFT JOIN LATERAL (
                        SELECT max(h.start_date) AS last_failure_date,
                               count(*) FILTER (WHERE h.start_date > now() AT TIME ZONE 'UTC' - interval '30 days')
                                   AS failures_30d
                          FROM om_backup_history h
                         WHERE h.destination_id = k.destination_id AND h.database = k.database
                           AND h.state = 'failed') fail ON TRUE
                  LEFT JOIN LATERAL (
                        SELECT h.state FROM om_backup_history h
                         WHERE h.destination_id = k.destination_id AND h.database = k.database
                           AND h.state != 'running'
                      ORDER BY h.start_date DESC, h.id DESC LIMIT 1) last ON TRUE
                  LEFT JOIN LATERAL (
                        SELECT h.restore_test_date, h.restore_test_state FROM om_backup_history h
                         WHERE h.destination_id = k.destination_id AND h.database = k.database
                           AND h.restore_test_state IS NOT NULL
                      ORDER BY h.restore_test_date DESC, h.id DESC LIMIT 1) rt ON TRUE
            ), rows AS (
                SELECT l.config_id, l.destination_id, NULL::integer AS agent_id, l.name, l.section, l.database, l.kind,
                       l.last_good_date, l.last_size, l.previous_size, l.last_failure_date,
                       COALESCE(l.failures_30d, 0) AS failures_30d,
                       l.restore_test_date AS last_restore_test_date,
                       l.restore_test_state AS last_restore_test_state, l.next_run,
                       CASE
                           WHEN l.last_good_date IS NULL AND l.last_state IS NULL THEN 'none'
                           WHEN l.last_state = 'failed' THEN 'error'
                           WHEN l.restore_test_state = 'failed' THEN 'error'
                           WHEN l.alert_hours > 0 AND (l.last_good_date IS NULL OR l.last_good_date
                                < now() AT TIME ZONE 'UTC' - make_interval(hours => l.alert_hours)) THEN 'error'
                           WHEN l.restore_test_state IS NULL THEN 'warning'
                           ELSE 'ok'
                       END AS status,
                       CASE
                           WHEN l.last_good_date IS NULL AND l.last_state IS NULL THEN 'Waiting for the first backup'
                           WHEN l.last_state = 'failed' THEN 'Last backup failed'
                           WHEN l.restore_test_state = 'failed' THEN 'Restore test failed'
                           WHEN l.alert_hours > 0 AND (l.last_good_date IS NULL OR l.last_good_date
                                < now() AT TIME ZONE 'UTC' - make_interval(hours => l.alert_hours))
                                THEN 'No good backup for too long'
                           WHEN l.restore_test_state IS NULL THEN 'Backups good, never restore-tested'
                           ELSE 'Backups good, restore test passed'
                       END AS status_text
                  FROM lines l
                UNION ALL
                SELECT NULL, NULL, a.id, a.name, 'Pull agents', NULL, 'agent', a.newest_file_date, NULL, NULL,
                       CASE WHEN NOT a.last_report_ok THEN a.last_report_date END, 0, NULL, NULL, NULL,
                       CASE
                           WHEN a.token_hint IS NULL OR a.last_report_date IS NULL THEN 'none'
                           WHEN NOT a.last_report_ok THEN 'error'
                           WHEN a.alert_hours > 0 AND (a.last_pull_date IS NULL OR a.last_pull_date
                                < now() AT TIME ZONE 'UTC' - make_interval(hours => a.alert_hours)) THEN 'error'
                           ELSE 'ok'
                       END,
                       CASE
                           WHEN a.token_hint IS NULL THEN 'No token yet'
                           WHEN a.last_report_date IS NULL THEN 'Waiting for the agent'
                           WHEN NOT a.last_report_ok THEN 'The agent reported errors'
                           WHEN a.alert_hours > 0 AND (a.last_pull_date IS NULL OR a.last_pull_date
                                < now() AT TIME ZONE 'UTC' - make_interval(hours => a.alert_hours))
                                THEN 'The agent has not pulled for too long'
                           ELSE 'Pulling, ' || a.files_held || ' backups held'
                       END
                  FROM om_backup_agent a
                 WHERE a.active
            )
            SELECT row_number() OVER (ORDER BY r.agent_id NULLS FIRST, r.destination_id, r.database) AS id, r.*,
                   CASE r.status WHEN 'error' THEN 0 WHEN 'warning' THEN 1 WHEN 'none' THEN 2 ELSE 3 END
                       AS status_rank
              FROM rows r
            )
        """)

    def _compute_neutralized_note(self):
        note = neutralized_message(self.env) if is_neutralized(self.env) else False
        for record in self:
            record.neutralized_note = note

    @api.model
    def get_empty_list_help(self, help_message):
        if is_neutralized(self.env):
            return Markup('<p class="o_view_nocontent_empty_folder">%s</p>') % neutralized_message(self.env)
        return super().get_empty_list_help(help_message)

    def action_open(self):
        self.ensure_one()
        if self.agent_id:
            return {'type': 'ir.actions.act_window', 'res_model': 'om.backup.agent', 'res_id': self.agent_id.id,
                    'view_mode': 'form', 'views': [(False, 'form')]}
        action = self.env['ir.actions.act_window']._for_xml_id('om_database_backup.action_om_backup_history')
        domain = [('destination_id', '=', self.destination_id.id)]
        if self.database:
            domain.append(('database', '=', self.database))
        action['domain'] = domain
        action['context'] = {}
        return action

    def action_size_trend(self):
        action = self.action_open()
        if self.agent_id:
            return action
        action.update(view_mode='graph,list,form', views=[
            (self.env.ref('om_database_backup.om_backup_history_view_graph').id, 'graph'), (False, 'list'),
            (False, 'form')], name=self.env._("Size Trend"))
        action['domain'] = action['domain'] + [('state', 'in', ('done', 'deleted'))]
        return action
