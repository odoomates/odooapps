from odoo import api, fields, models
from odoo.exceptions import UserError

from .backup_common import human_size, master_password_checked


class OmBackupHistory(models.Model):
    _name = 'om.backup.history'
    _description = 'Backup History'
    _order = 'start_date desc, id desc'
    _rec_name = 'file_name'

    config_id = fields.Many2one('om.backup.config', string='Configuration', required=True, ondelete='restrict',
                                index=True, readonly=True)
    destination_id = fields.Many2one('om.backup.destination', ondelete='restrict',
                                     index=True, readonly=True)
    destination_kind = fields.Selection(related='destination_id.kind', string='Type')
    run_uid = fields.Char(string='Run', readonly=True, index=True)
    database = fields.Char(readonly=True, index=True)
    backup_format = fields.Selection([('zip', 'Full (zip)'), ('dump', 'Database only')], string='Format',
                                     readonly=True)
    encrypted = fields.Boolean(readonly=True)
    state = fields.Selection([
        ('running', 'Running'),
        ('done', 'Done'),
        ('failed', 'Failed'),
        ('deleted', 'Removed by retention'),
    ], required=True, default='running', readonly=True, index=True)
    start_date = fields.Datetime(string='Started', readonly=True, default=fields.Datetime.now)
    end_date = fields.Datetime(string='Finished', readonly=True)
    duration = fields.Float(string='Duration (s)', compute='_compute_duration', digits=(16, 0))
    duration_display = fields.Char(string='Duration', compute='_compute_duration')
    file_name = fields.Char(string='File', readonly=True)
    remote_ref = fields.Char(string='Stored As', readonly=True)
    size = fields.Float(string='Size (bytes)', readonly=True, digits=(20, 0))
    size_display = fields.Char(string='Size', compute='_compute_size_display')
    size_mb = fields.Float(string='Size (MB)', compute='_compute_size_mb', store=True, aggregator='max',
                           digits=(16, 1))
    sha256 = fields.Char(string='SHA-256', readonly=True)
    verified = fields.Boolean(readonly=True, help="The destination confirmed the upload: size, and a checksum "
                                                  "where the storage gives one.")
    check_message = fields.Char(string='Check', readonly=True)
    message = fields.Text(readonly=True)
    pinned = fields.Boolean(help="A pinned backup is kept forever: the retention never removes it.")
    deleted_date = fields.Datetime(string='Removed On', readonly=True)
    remote_version = fields.Char(string='Stored Version', readonly=True, copy=False)
    locked_until = fields.Datetime(readonly=True, copy=False,
                                   help="Delete protection on the storage: nobody can remove the backup before.")
    restore_test_state = fields.Selection([
        ('running', 'Running'),
        ('passed', 'Passed'),
        ('failed', 'Failed'),
    ], string='Restore Test', readonly=True, copy=False, index=True)
    restore_test_date = fields.Datetime(string='Restore Tested On', readonly=True, copy=False)
    restore_test_message = fields.Text(string='Restore Test Result', readonly=True, copy=False)
    restore_test_db = fields.Char(string='Scratch Database', readonly=True, copy=False,
                                  help="Name of the scratch database while the restore test runs.")
    host = fields.Char(readonly=True)
    pid = fields.Integer(string='Process', readonly=True)

    @api.depends('start_date', 'end_date')
    def _compute_duration(self):
        for record in self:
            seconds = (record.end_date - record.start_date).total_seconds() if (
                record.start_date and record.end_date) else 0
            record.duration = seconds
            minutes, rest = divmod(int(seconds), 60)
            hours, minutes = divmod(minutes, 60)
            if not record.end_date:
                record.duration_display = ''
            elif hours:
                record.duration_display = '%d h %02d min' % (hours, minutes)
            elif minutes:
                record.duration_display = '%d min %02d s' % (minutes, rest)
            else:
                record.duration_display = '%d s' % rest

    @api.depends('size')
    def _compute_size_mb(self):
        for record in self:
            record.size_mb = (record.size or 0) / (1024 * 1024)

    @api.depends('size')
    def _compute_size_display(self):
        for record in self:
            record.size_display = human_size(record.size) if record.size else ''

    def write(self, vals):
        if set(vals) - {'pinned'} and not self.env.su:
            raise UserError(self.env._("The backup history is written by the backups only; you can pin a backup."))
        return super().write(vals)

    def action_pin(self):
        self.write({'pinned': True})

    def action_unpin(self):
        self.write({'pinned': False})

    def _check_available(self):
        self.ensure_one()
        if self.state != 'done' or not self.destination_id:
            raise UserError(self.env._("Only a finished backup that is still stored can be used."))

    def action_download(self):
        self._check_available()
        return self.env['om.backup.access.wizard']._action('download', history_id=self.id)

    def action_restore(self):
        self._check_available()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'om.backup.restore.wizard', 'view_mode': 'form',
            'target': 'new', 'name': self.env._("Restore Backup"),
            'context': {'default_history_id': self.id},
        }

    @api.model
    def _system_create(self, vals):
        with master_password_checked():
            return self.sudo().create(vals)
