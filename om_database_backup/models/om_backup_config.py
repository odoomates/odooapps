import datetime
import glob
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from zoneinfo import ZoneInfo

import requests
from markupsafe import Markup

from odoo import SUPERUSER_ID, api, fields, models, sql_db
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import config as odoo_config
from odoo.tools.misc import exec_pg_environ, find_pg_tool

from odoo.addons.base.models.res_partner import _tz_get

from ..lib.backup_crypto import ENCRYPTED_SUFFIX, DecryptionError, EncryptingWriter, HashingWriter
from ..lib.retention import select_kept
from . import backup_db
from .backup_common import (
    DB_NAME_RE,
    allowed_databases,
    check_not_neutralized,
    configured_passphrase,
    human_size,
    is_neutralized,
    is_odoo_sh,
    neutralized_message,
    secret_box,
    webhook_signature,
)
from .backup_restore import check_restored, fetch_backup, restore_into

_logger = logging.getLogger(__name__)

LOCK_NAMESPACE = 0x0B4C  # first key of pg_try_advisory_xact_lock(int, int): one lock per configuration
RESTORE_LOCK_NAMESPACE = 0x0B4D  # the restore test of a configuration
SCRATCH_DB_RE = re.compile(r'^ombk_rt_\d+_[0-9a-f]{8}$')
RESTORE_TEST_DAYS = {'daily': 1, 'weekly': 7, 'monthly': 30}
WEBHOOK_TIMEOUT = 15
CHUNK = 8 * 1024 * 1024
UTC = datetime.timezone.utc


class BackupError(Exception):
    pass


def _local_now(tz_name):
    return datetime.datetime.now(ZoneInfo(tz_name or 'UTC'))


def _pg_dump(dbname, out, custom_format):
    """Stream pg_dump into ``out``; the exit code is checked."""
    if not DB_NAME_RE.match(dbname):
        raise BackupError("Unsupported database name %r." % dbname)
    cmd = [find_pg_tool('pg_dump'), '--no-owner']
    if custom_format:
        cmd.append('--format=c')
    cmd.append(dbname)
    with tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen(cmd, env=exec_pg_environ(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=errors)
        try:
            shutil.copyfileobj(proc.stdout, out, CHUNK)
        except BaseException:
            proc.kill()
            raise
        finally:
            proc.stdout.close()
            returncode = proc.wait()
        if returncode != 0:
            errors.seek(0)
            text = errors.read()[-2000:].decode('utf-8', 'replace').strip()
            raise BackupError("pg_dump failed (exit code %s): %s" % (returncode, text))


def _write_zip(dbname, out):
    """Odoo database manager compatible zip: dump.sql, manifest.json and filestore/,
    written straight from pg_dump and the filestore, without a copy of the filestore."""
    with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        info = zipfile.ZipInfo('dump.sql', date_time=time.localtime()[:6])
        info.compress_type = zipfile.ZIP_DEFLATED
        with zf.open(info, 'w', force_zip64=True) as entry:
            _pg_dump(dbname, entry, custom_format=False)
        with sql_db.db_connect(dbname).cursor() as cr:
            manifest = backup_db.dump_manifest(cr)
        zf.writestr('manifest.json', json.dumps(manifest, indent=4))
        filestore = odoo_config.filestore(dbname)
        for root, dirs, files in os.walk(filestore):
            dirs.sort()
            for name in sorted(files):
                path = os.path.join(root, name)
                arcname = 'filestore/' + os.path.relpath(path, filestore).replace(os.sep, '/')
                try:
                    zf.write(path, arcname)
                except FileNotFoundError:
                    continue  # removed by the attachment garbage collector meanwhile


def dump_database(dbname, backup_format, path, passphrase=None):
    """Write the backup of ``dbname`` into ``path``; returns (size, sha256, md5) of the file."""
    with open(path, 'wb') as raw:
        hasher = HashingWriter(raw)
        sink = EncryptingWriter(hasher, passphrase) if passphrase else hasher
        if backup_format == 'zip':
            _write_zip(dbname, sink)
        else:
            _pg_dump(dbname, sink, custom_format=True)
        if passphrase:
            sink.close()
        raw.flush()
        os.fsync(raw.fileno())
    return hasher.size, hasher.sha256.hexdigest(), hasher.md5.hexdigest()


class OmBackupConfig(models.Model):
    _name = 'om.backup.config'
    _description = 'Backup Configuration'
    _inherit = ['mail.thread', 'om.backup.protected.mixin']
    _order = 'name, id'

    _om_backup_free_fields = frozenset({
        'name', 'backup_format', 'frequency', 'interval_hours', 'time_of_day', 'weekday', 'month_day', 'tz',
        'alert_partner_ids', 'alert_on_failure', 'alert_hours', 'note',
        'email_mode', 'alert_every_run', 'webhook_url', 'webhook_secret',
    })

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    note = fields.Text()
    scope = fields.Selection([
        ('current', 'This database'),
        ('selected', 'Selected databases'),
        ('all', 'All databases'),
    ], string='Databases', required=True, default='current', tracking=True,
        help="Other databases than this one need the master password; \"All databases\" is limited to the "
             "databases the server's dbfilter shows, and to this one when the database list is disabled.")
    database_names = fields.Char(tracking=True,
                                 help="Comma-separated names of the databases to back up.")
    available_databases = fields.Char(compute='_compute_available_databases')
    backup_format = fields.Selection([
        ('zip', 'Full: database and filestore (zip)'),
        ('dump', 'Database only (pg_dump custom format)'),
    ], string='Format', required=True, default='zip', tracking=True,
        help="The zip can be restored here or by the standard Odoo database manager.")
    destination_ids = fields.One2many('om.backup.destination', 'config_id', string='Destinations',
                                      context={'active_test': False})

    frequency = fields.Selection([
        ('hours', 'Every N hours'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
    ], required=True, default='daily', tracking=True)
    interval_hours = fields.Integer(string='Every (hours)', default=6)
    time_of_day = fields.Float(string='At', default=2.0, help="Time of day, in the time zone below.")
    weekday = fields.Selection([
        ('0', 'Monday'), ('1', 'Tuesday'), ('2', 'Wednesday'), ('3', 'Thursday'), ('4', 'Friday'),
        ('5', 'Saturday'), ('6', 'Sunday'),
    ], string='On', default='6')
    month_day = fields.Integer(string='Day of Month', default=1)
    tz = fields.Selection(_tz_get, string='Time Zone', required=True,
                          default=lambda self: self.env.user.tz or 'UTC')
    next_run = fields.Datetime(readonly=True, copy=False)
    last_run = fields.Datetime(readonly=True, copy=False)
    run_requested = fields.Boolean(readonly=True, copy=False)

    encrypt = fields.Boolean(string='Encrypt Backups', tracking=True,
                             help="AES-256-GCM before upload. Without the passphrase the backups cannot be "
                                  "restored by anyone, Odoo Mates included.")
    passphrase_enc = fields.Text(copy=False, groups='base.group_system')
    passphrase = fields.Char(compute='_compute_passphrase', inverse='_inverse_passphrase')
    passphrase_source = fields.Selection([
        ('stored', 'Entered here (stored encrypted with the server key)'),
        ('server', 'Server configuration (om_backup_passphrase / OM_BACKUP_PASSPHRASE)'),
        ('none', 'None'),
    ], compute='_compute_passphrase_source')

    alert_partner_ids = fields.Many2many('res.partner', string='Alert Recipients',
                                         default=lambda self: self.env.user.partner_id)
    alert_on_failure = fields.Boolean(string='Email on Failure', default=True)
    alert_hours = fields.Integer(string='Alert After (hours)', default=26,
                                 help="Email when no good backup was made for this many hours (0 = never). "
                                      "Catches a scheduler that stopped without an error.")
    alert_every_run = fields.Boolean(string='Email on Every Run')
    email_mode = fields.Selection([
        ('failure', 'Only on failure'),
        ('always', 'On every run'),
        ('never', 'Never'),
    ], string='Email', compute='_compute_email_mode', inverse='_inverse_email_mode',
        help="Who gets an email: the alert recipients. \"No good backup for N hours\" is emailed whatever this "
             "choice, unless its hours are 0.")
    alert_sent_date = fields.Datetime(readonly=True, copy=False)
    webhook_url = fields.Char(
        string='Webhook URL',
        help="Also POST each alert as JSON to this address (chat, monitoring, ticketing...). With a secret, the "
             "body is signed: header X-Backup-Signature = sha256=HMAC-SHA256(secret, timestamp + '.' + body), "
             "timestamp in X-Backup-Timestamp.")
    webhook_secret_enc = fields.Text(copy=False, groups='base.group_system')
    webhook_secret = fields.Char(compute='_compute_webhook_secret', inverse='_inverse_webhook_secret')
    webhook_secret_set = fields.Boolean(compute='_compute_webhook_secret', string='Secret Set')

    restore_test = fields.Selection([
        ('none', 'Off'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
    ], required=True, default=lambda self: 'none' if is_odoo_sh() else 'weekly',
        tracking=True,
        help="Restore the latest good backup of each destination into a scratch database, check that it opens, "
             "then drop the scratch database. A failure is alerted. Needs the right to create databases (not on "
             "Odoo.sh), and free disk space for one more copy of the database.")
    restore_test_next = fields.Datetime(string='Next Restore Test', readonly=True, copy=False)
    restore_test_requested = fields.Boolean(readonly=True, copy=False)
    neutralized_note = fields.Char(compute='_compute_neutralized_note')
    last_restore_test_date = fields.Datetime(compute='_compute_restore_test_stats', string='Last Restore Test')
    last_restore_test_state = fields.Selection([
        ('none', 'Never'), ('running', 'Running'), ('passed', 'Passed'), ('failed', 'Failed'),
    ], compute='_compute_restore_test_stats', string='Restore Test Result')

    history_ids = fields.One2many('om.backup.history', 'config_id')
    history_count = fields.Integer(compute='_compute_history_stats')
    last_good_date = fields.Datetime(compute='_compute_history_stats', string='Last Good Backup')
    last_state = fields.Selection([
        ('none', 'Never ran'), ('running', 'Running'), ('done', 'Good'), ('failed', 'Failed'),
    ], compute='_compute_history_stats', string='Last Result')

    _sql_constraints = [
        ('interval_positive', 'CHECK(interval_hours >= 1)', "The interval is at least one hour."),
        ('month_day_range', 'CHECK(month_day BETWEEN 1 AND 28)', "The day of month must be between 1 and 28."),
    ]

    # --- computes --------------------------------------------------------------------------

    def _compute_available_databases(self):
        names = ', '.join(allowed_databases(self.env))
        for record in self:
            record.available_databases = names

    def _compute_passphrase(self):
        self.passphrase = False

    def _inverse_passphrase(self):
        for record in self:
            if record.passphrase:
                token = secret_box().encrypt(record.passphrase, 'om.backup.config:%d:passphrase' % record.id)
                record._om_backup_system_write({'passphrase_enc': token})

    @api.depends('passphrase_enc')
    def _compute_passphrase_source(self):
        server = bool(configured_passphrase())
        for record in self:
            if record.sudo().passphrase_enc:
                record.passphrase_source = 'stored'
            elif server:
                record.passphrase_source = 'server'
            else:
                record.passphrase_source = 'none'

    def _get_passphrase(self):
        self.ensure_one()
        token = self.sudo().passphrase_enc
        if token:
            try:
                return secret_box().decrypt(token, 'om.backup.config:%d:passphrase' % self.id)
            except DecryptionError as e:
                raise UserError(str(e)) from None
        return configured_passphrase()

    @api.depends('alert_on_failure', 'alert_every_run')
    def _compute_email_mode(self):
        for record in self:
            if record.alert_every_run:
                record.email_mode = 'always'
            else:
                record.email_mode = 'failure' if record.alert_on_failure else 'never'

    def _inverse_email_mode(self):
        for record in self:
            mode = record.email_mode or 'failure'
            record.write({'alert_on_failure': mode != 'never', 'alert_every_run': mode == 'always'})

    @api.depends('webhook_secret_enc')
    def _compute_webhook_secret(self):
        for record in self:
            record.webhook_secret = False
            record.webhook_secret_set = bool(record.sudo().webhook_secret_enc)

    def _inverse_webhook_secret(self):
        for record in self:
            if record.webhook_secret:
                token = secret_box().encrypt(record.webhook_secret, 'om.backup.config:%d:webhook' % record.id)
                record._om_backup_system_write({'webhook_secret_enc': token})

    def _get_webhook_secret(self):
        self.ensure_one()
        token = self.sudo().webhook_secret_enc
        if not token:
            return ''
        try:
            return secret_box().decrypt(token, 'om.backup.config:%d:webhook' % self.id)
        except DecryptionError:
            _logger.warning("Backups: the webhook secret of %s cannot be read with this server's key", self.name)
            return ''

    def _compute_restore_test_stats(self):
        History = self.env['om.backup.history']
        for record in self:
            last = History.search([('config_id', '=', record.id), ('restore_test_state', '!=', False)],
                                  order='restore_test_date desc, id desc', limit=1)
            record.last_restore_test_date = last.restore_test_date
            record.last_restore_test_state = last.restore_test_state or 'none'

    def _compute_history_stats(self):
        History = self.env['om.backup.history']
        for record in self:
            lines = History.search([('config_id', '=', record.id)], order='start_date desc, id desc', limit=50)
            record.history_count = History.search_count([('config_id', '=', record.id)])
            good = lines.filtered(lambda h: h.state in ('done', 'deleted'))
            record.last_good_date = good[:1].end_date
            last = lines.filtered(lambda h: h.state != 'deleted')[:1]
            record.last_state = {'running': 'running', 'done': 'done', 'failed': 'failed'}.get(last.state, 'none')

    # --- checks and protected values ---------------------------------------------------------

    def _om_backup_is_protected(self, name, value):
        if name == 'destination_ids' and isinstance(value, (list, tuple)):
            Destination = self.env['om.backup.destination']
            for command in value:
                if command[0] == Command.UPDATE:
                    if any(Destination._om_backup_is_protected(n, v) for n, v in command[2].items()):
                        return True
                elif command[0] != Command.LINK:
                    return True
            return False
        return super()._om_backup_is_protected(name, value)

    def _om_backup_needs_master(self, vals_list):
        # other databases than this one: always the master password, whatever the setting
        return any(vals.get('scope') in ('selected', 'all') or vals.get('database_names') for vals in vals_list)

    @api.constrains('scope', 'database_names')
    def _check_scope(self):
        for record in self:
            if record.scope == 'current':
                continue
            if is_odoo_sh():
                raise UserError(self.env._(
                    "On Odoo.sh the other databases belong to the platform: a configuration backs up this "
                    "database only."))
            if not odoo_config['list_db']:
                raise UserError(self.env._(
                    "The database list is disabled on this server: a configuration can only back up this "
                    "database."))
            if record.scope == 'selected':
                names = record._selected_names()
                if not names:
                    raise UserError(self.env._("Enter the names of the databases to back up."))
                unknown = set(names) - set(allowed_databases(self.env))
                if unknown:
                    raise UserError(self.env._("Unknown or filtered out databases: %s", ', '.join(sorted(unknown))))

    @api.constrains('webhook_url')
    def _check_webhook_url(self):
        for record in self:
            if record.webhook_url and not re.match(r'^https?://[^\s/]+', record.webhook_url.strip()):
                raise UserError(self.env._("The webhook URL starts with https:// (or http://)."))

    @api.constrains('restore_test')
    def _check_restore_test(self):
        for record in self:
            if record.restore_test != 'none' and is_odoo_sh():
                raise UserError(self.env._(
                    "The restore test is not available on Odoo.sh: the platform does not let a module create "
                    "databases. Odoo.sh checks its own backups; test a downloaded backup on another server."))

    def _check_encrypt(self):
        # called after create/write: the passphrase is stored by an inverse, after the constraints
        for record in self:
            if record.encrypt and not (record.sudo().passphrase_enc or configured_passphrase()):
                raise UserError(self.env._(
                    "Encryption needs a passphrase: enter one, or set om_backup_passphrase in the server "
                    "configuration (or the OM_BACKUP_PASSPHRASE environment variable)."))

    def _selected_names(self):
        return [n.strip() for n in re.split(r'[,\s]+', self.database_names or '') if n.strip()]

    def _databases(self):
        self.ensure_one()
        if self.scope == 'current':
            return [self.env.cr.dbname]
        allowed = allowed_databases(self.env)
        if self.scope == 'all':
            return allowed
        return [name for name in self._selected_names() if name in allowed]

    # --- schedule ----------------------------------------------------------------------------

    def _next_run_after(self, after):
        """Next scheduled run (naive UTC) strictly after ``after`` (naive UTC)."""
        self.ensure_one()
        if self.frequency == 'hours':
            return after + datetime.timedelta(hours=max(self.interval_hours, 1))
        tz = ZoneInfo(self.tz or 'UTC')
        local = after.replace(tzinfo=UTC).astimezone(tz)
        hours = int(self.time_of_day or 0) % 24
        minutes = round(((self.time_of_day or 0) % 1) * 60) % 60
        candidate = local.replace(hour=hours, minute=minutes, second=0, microsecond=0)
        if self.frequency == 'daily':
            if candidate <= local:
                candidate += datetime.timedelta(days=1)
        elif self.frequency == 'weekly':
            candidate += datetime.timedelta(days=(int(self.weekday or 0) - candidate.weekday()) % 7)
            if candidate <= local:
                candidate += datetime.timedelta(days=7)
        else:
            candidate = candidate.replace(day=self.month_day or 1)
            if candidate <= local:
                month = candidate.month % 12 + 1
                candidate = candidate.replace(year=candidate.year + (candidate.month == 12), month=month)
        # re-attach the zone so a daylight saving change between now and then is applied
        candidate = candidate.replace(tzinfo=None).replace(tzinfo=tz)
        return candidate.astimezone(UTC).replace(tzinfo=None)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        now = fields.Datetime.now()
        for record in records:
            record._om_backup_system_write({'next_run': record._next_run_after(now)})
        records._check_encrypt()
        return records

    def write(self, vals):
        res = super().write(vals)
        if {'encrypt', 'passphrase'} & set(vals):
            self._check_encrypt()
        if {'frequency', 'interval_hours', 'time_of_day', 'weekday', 'month_day', 'tz', 'active'} & set(vals):
            now = fields.Datetime.now()
            for record in self:
                record._om_backup_system_write({'next_run': record._next_run_after(now)})
        if 'restore_test' in vals:
            # the first test follows the next good backup
            self._om_backup_system_write({'restore_test_next': False})
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_history(self):
        if self.env['om.backup.history'].sudo().search_count([('config_id', 'in', self.ids)], limit=1):
            raise UserError(self.env._("This configuration has a backup history: archive it instead."))

    def _compute_neutralized_note(self):
        note = neutralized_message(self.env) if is_neutralized(self.env) else False
        for record in self:
            record.neutralized_note = note

    # --- buttons -----------------------------------------------------------------------------

    def action_backup_now(self):
        check_not_neutralized(self.env)
        for record in self:
            if not record.destination_ids.filtered('active'):
                raise UserError(self.env._("Add a destination first."))
        self._om_backup_system_write({'run_requested': True})
        self.env.ref('om_database_backup.ir_cron_om_backup_run')._trigger()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'info', 'title': self.env._("Backup started"),
                       'message': self.env._("The backup runs in the background; the history shows its "
                                             "progress and result."),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def action_test_connections(self):
        check_not_neutralized(self.env)
        destinations = self.destination_ids.filtered('active')
        destinations.action_test_connection()
        failed = destinations.filtered(lambda d: not d.last_test_ok)
        message = '\n'.join('%s: %s' % (d.name, d.last_test_message) for d in destinations)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'danger' if failed else 'success', 'title': self.env._("Connection tests"),
                       'message': message, 'sticky': bool(failed),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def action_restore_test_now(self):
        self.ensure_one()
        check_not_neutralized(self.env)
        if is_odoo_sh():
            raise UserError(self.env._(
                "The restore test is not available on Odoo.sh: the platform does not let a module create databases."))
        return self.env['om.backup.access.wizard']._action('restore_test', config_id=self.id)

    def _request_restore_test(self):
        self._om_backup_system_write({'restore_test_requested': True})
        self.env.ref('om_database_backup.ir_cron_om_backup_restore_test')._trigger()

    def action_send_test_webhook(self):
        self.ensure_one()
        check_not_neutralized(self.env)
        if not self.webhook_url:
            raise UserError(self.env._("Enter the webhook URL first."))
        ok, text = self._post_webhook('test', self.env._("Test message: %s", self.name), [])
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success' if ok else 'danger', 'title': self.env._("Webhook"), 'message': text,
                       'sticky': not ok},
        }

    def action_view_history(self):
        action = self.env['ir.actions.act_window']._for_xml_id('om_database_backup.action_om_backup_history')
        action['domain'] = [('config_id', 'in', self.ids)]
        action['context'] = {'search_default_group_by_database': 0}
        return action

    # --- the run -----------------------------------------------------------------------------

    @api.model
    def _cron_run_due(self):
        if is_neutralized(self.env):
            _logger.info("Backups: the database is neutralized, scheduled backups skipped")
            return
        now = fields.Datetime.now()
        configs = self.search([('active', '=', True), '|', ('run_requested', '=', True), ('next_run', '<=', now)])
        for config_id in configs.ids:
            try:
                self._run_config(config_id)
            except Exception:
                _logger.exception("Backup configuration %s: the run stopped on an error", config_id)

    @api.model
    def _new_env(self, cr):
        return api.Environment(cr, SUPERUSER_ID, {'active_test': False})

    @api.model
    def _run_config(self, config_id):
        """Run one configuration under its lock. Every history change is committed at
        once in its own transaction: a killed run leaves 'running' lines that the next
        holder of the lock marks as failed."""
        if is_neutralized(self.env):
            _logger.info("Backups: the database is neutralized, backup configuration %s not run", config_id)
            return False
        registry = self.env.registry
        lock_cr = registry.cursor()
        try:
            lock_cr.execute("SELECT pg_try_advisory_xact_lock(%s, %s)", (LOCK_NAMESPACE, config_id))
            if not lock_cr.fetchone()[0]:
                _logger.info("Backup configuration %s is already running, skipped", config_id)
                return False
            with registry.cursor() as cr:
                config = self._new_env(cr)['om.backup.config'].browse(config_id)
                if not config.exists():
                    return False
                config._fail_stale_runs()
                self._clean_tmp(config_id)
                now = fields.Datetime.now()
                config._om_backup_system_write({
                    'run_requested': False, 'last_run': now, 'next_run': config._next_run_after(now)})
                plan = config._run_plan()
            run_lines = []
            for dbname in plan['databases']:
                run_lines += self._run_database(config_id, plan, dbname)
            with registry.cursor() as cr:
                config = self._new_env(cr)['om.backup.config'].browse(config_id)
                lines = config.env['om.backup.history'].browse(run_lines)
                failed = lines.filtered(lambda h: h.state != 'done')
                if failed:
                    config._alert_failure(failed)
                else:
                    config._om_backup_system_write({'alert_sent_date': False})
                    if config.alert_every_run:
                        config._notify_success(lines)
                    if config.restore_test != 'none' and (
                            not config.restore_test_next or config.restore_test_next <= fields.Datetime.now()):
                        config._request_restore_test()
            return True
        finally:
            lock_cr.rollback()
            lock_cr.close()

    def _fail_stale_runs(self):
        """Called with the configuration's lock held: a line still 'running' belongs to a
        run that cannot be alive any more."""
        stale = self.env['om.backup.history'].search([('config_id', 'in', self.ids), ('state', '=', 'running')])
        if stale:
            stale.sudo().write({
                'state': 'failed', 'end_date': fields.Datetime.now(),
                'message': "Interrupted: the server process stopped or was killed during this backup.",
            })
        return stale

    def _run_plan(self):
        self.ensure_one()
        passphrase = None
        error = None
        if self.encrypt:
            try:
                passphrase = self._get_passphrase()
            except UserError as e:
                error = str(e)
            if not passphrase and not error:
                error = "Encryption is on but no passphrase is available."
        databases = self._databases()
        return {
            'format': self.backup_format,
            'passphrase': passphrase,
            'error': error,
            'databases': databases or [self.env.cr.dbname],
            'missing': [] if databases else ["None of the selected databases is available."],
            'destinations': self.destination_ids.filtered('active').ids,
        }

    @api.model
    def _file_name(self, dbname, plan, started):
        safe = re.sub(r'[^A-Za-z0-9_.-]', '-', dbname)
        return 'ombk_%s_%s_%s.%s%s' % (safe, started.strftime('%Y%m%dT%H%M%SZ'), uuid.uuid4().hex[:8],
                                       plan['format'], ENCRYPTED_SUFFIX if plan['passphrase'] else '')

    @api.model
    def _run_database(self, config_id, plan, dbname):
        registry = self.env.registry
        started = datetime.datetime.now(UTC)
        file_name = self._file_name(dbname, plan, started)
        run_uid = uuid.uuid4().hex
        with registry.cursor() as cr:
            History = self._new_env(cr)['om.backup.history']
            line_ids = [History._system_create({
                'config_id': config_id, 'destination_id': destination_id, 'run_uid': run_uid,
                'database': dbname, 'backup_format': plan['format'], 'encrypted': bool(plan['passphrase']),
                'state': 'running', 'start_date': started.replace(tzinfo=None), 'file_name': file_name,
                'host': socket.gethostname(), 'pid': os.getpid(),
            }).id for destination_id in plan['destinations']]
            if not line_ids:
                line_ids = [History._system_create({
                    'config_id': config_id, 'run_uid': run_uid, 'database': dbname, 'state': 'failed',
                    'end_date': fields.Datetime.now(), 'message': "No active destination."}).id]
                return line_ids
        error = plan['error'] or (plan['missing'] and plan['missing'][0])
        if not error and dbname != self.env.cr.dbname and dbname not in self._allowed_now():
            error = "Database %s is not available to this configuration." % dbname
        if error:
            self._finish_lines(line_ids, {'state': 'failed', 'message': error})
            return line_ids
        tmpdir = tempfile.mkdtemp(prefix=self._tmp_prefix(config_id))
        try:
            path = os.path.join(tmpdir, file_name)
            try:
                size, sha256, md5 = dump_database(dbname, plan['format'], path, plan['passphrase'])
            except Exception as e:
                _logger.exception("Backup of %s failed", dbname)
                self._finish_lines(line_ids, {'state': 'failed', 'message': "Backup failed: %s" % e})
                return line_ids
            _logger.info("Backup of %s written: %s (%s)", dbname, file_name, human_size(size))
            for line_id in line_ids:
                if self._upload_line(line_id, path, file_name, size, sha256, md5):
                    self._apply_retention_line(line_id)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        return line_ids

    @api.model
    def _tmp_prefix(self, config_id):
        return 'om_backup@%s@%s@' % (re.sub(r'[^A-Za-z0-9_.-]', '-', self.env.cr.dbname), config_id)

    @api.model
    def _clean_tmp(self, config_id):
        """With the lock held: remove the temporary files of an interrupted run."""
        for path in glob.glob(os.path.join(tempfile.gettempdir(), glob.escape(self._tmp_prefix(config_id)) + '*')):
            shutil.rmtree(path, ignore_errors=True)

    @api.model
    def _allowed_now(self):
        return allowed_databases(self.env)

    @api.model
    def _finish_lines(self, line_ids, vals):
        with self.env.registry.cursor() as cr:
            lines = self._new_env(cr)['om.backup.history'].browse(line_ids)
            lines.sudo().write(dict(vals, end_date=fields.Datetime.now()))

    @api.model
    def _upload_line(self, line_id, path, file_name, size, sha256, md5):
        with self.env.registry.cursor() as cr:
            line = self._new_env(cr)['om.backup.history'].browse(line_id)
            try:
                ref, check, *more = line.destination_id._backend().upload(path, file_name, size, sha256, md5)
            except Exception as e:
                _logger.warning("Upload of %s to %s failed: %s", file_name, line.destination_id.name, e)
                cr.rollback()
                line = self._new_env(cr)['om.backup.history'].browse(line_id)
                line.sudo().write({'state': 'failed', 'end_date': fields.Datetime.now(), 'size': size,
                                   'sha256': sha256, 'message': "Upload failed: %s" % e})
                return False
            line.sudo().write(dict(more[0] if more else {}, **{
                'state': 'done', 'end_date': fields.Datetime.now(), 'size': size, 'sha256': sha256,
                'remote_ref': ref, 'verified': True, 'check_message': check, 'message': False,
            }))
            return True

    # --- retention ---------------------------------------------------------------------------

    @api.model
    def _apply_retention_line(self, line_id):
        """After a verified upload: apply the destination's retention to the backups of the
        same database on the same destination."""
        with self.env.registry.cursor() as cr:
            line = self._new_env(cr)['om.backup.history'].browse(line_id)
            if line.state != 'done' or not line.verified:
                return
            try:
                line.config_id._apply_retention(line.destination_id, line.database)
            except Exception:
                _logger.exception("Retention of %s failed", line.destination_id.name)

    def _retention_candidates(self, destination, database, today=None):
        """Good backups of ``database`` on ``destination`` that the retention removes."""
        self.ensure_one()
        History = self.env['om.backup.history']
        good = History.search([
            ('config_id', '=', self.id), ('destination_id', '=', destination.id), ('database', '=', database),
            ('state', '=', 'done'), ('verified', '=', True),
        ], order='start_date desc, id desc')
        if not good:
            return History
        tz = ZoneInfo(self.tz or 'UTC')

        def local(dt):
            return dt.replace(tzinfo=UTC).astimezone(tz).replace(tzinfo=None)

        today = today or _local_now(self.tz).date()
        kept = select_kept([(h.id, local(h.start_date)) for h in good], today,
                           destination.keep_daily, destination.keep_weekly, destination.keep_monthly)
        newest = good[0]
        return good.filtered(lambda h: h.id not in kept and not h.pinned and h != newest)

    def _apply_retention(self, destination, database, today=None):
        check_not_neutralized(self.env)
        removed = self.env['om.backup.history']
        backend = destination._backend()
        now = fields.Datetime.now()
        for line in self._retention_candidates(destination, database, today):
            if line.locked_until and line.locked_until > now:
                # delete protection: never tried before the lock ends
                text = "Kept: locked until %s UTC." % fields.Datetime.to_string(line.locked_until)
                if line.message != text:
                    line.sudo().write({'message': text})
                continue
            try:
                # a locked object lives in a versioned bucket: remove its version, not only hide it
                backend.delete(line.remote_ref, line.file_name,
                               version=line.remote_version if line.locked_until else None)
            except Exception as e:
                line.sudo().write({'message': "Retention could not remove it: %s" % e})
                continue
            line.sudo().write({'state': 'deleted', 'deleted_date': fields.Datetime.now()})
            removed |= line
        return removed

    # --- alerts ------------------------------------------------------------------------------

    def _send_alert(self, subject, body, event='alert', details=None, email=True):
        """Note on the configuration and email to the recipients (when ``email``), and the
        webhook when one is set."""
        self.ensure_one()
        if self.webhook_url:
            self._post_webhook(event, subject, details or [])
        self._om_backup_system_write({'alert_sent_date': fields.Datetime.now()})
        if not email:
            return
        self.sudo().message_post(body=body, subject=subject, message_type='comment',
                                 subtype_xmlid='mail.mt_note')
        partners = self.alert_partner_ids.filtered('email')
        if partners:
            mail = self.env['mail.mail'].sudo().create({
                'subject': subject, 'body_html': body, 'recipient_ids': [Command.set(partners.ids)],
                'email_from': self.env.company.email_formatted or self.env.user.email_formatted,
                'auto_delete': True,
            })
            mail.send()

    @api.model
    def _webhook_details(self, lines, message_field='message'):
        return [{
            'database': line.database or '', 'destination': line.destination_id.name or '',
            'destination_type': line.destination_id.kind or '', 'file': line.file_name or '',
            'state': line.state, 'size': int(line.size or 0), 'sha256': line.sha256 or '',
            'started': fields.Datetime.to_string(line.start_date) if line.start_date else '',
            'message': line[message_field] or '',
        } for line in lines]

    def _post_webhook(self, event, subject, details):
        """POST the alert as JSON, signed with the webhook secret. Returns (ok, text); a
        failure is logged and noted on the configuration, never raised."""
        self.ensure_one()
        body = json.dumps({
            'event': event, 'subject': subject, 'configuration': self.name, 'configuration_id': self.id,
            'odoo_database': self.env.cr.dbname,
            'time': datetime.datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'), 'details': details,
        }, sort_keys=True)
        timestamp = str(int(time.time()))
        headers = {'Content-Type': 'application/json', 'User-Agent': 'Odoo-Database-Backups',
                   'X-Backup-Event': event, 'X-Backup-Timestamp': timestamp}
        secret = self._get_webhook_secret()
        if secret:
            headers['X-Backup-Signature'] = webhook_signature(secret, timestamp, body)
        try:
            response = requests.post(self.webhook_url.strip(), data=body.encode('utf-8'), headers=headers,
                                     timeout=WEBHOOK_TIMEOUT, allow_redirects=False)
            ok = 200 <= response.status_code < 300
            text = "HTTP %s" % response.status_code
        except requests.RequestException as e:
            ok, text = False, str(e)
        if not ok:
            _logger.warning("Backups: webhook of %s failed: %s", self.name, text)
            self.sudo().message_post(body=self.env._("The webhook failed (%(event)s): %(error)s",
                                                     event=event, error=text[:300]),
                                     message_type='comment', subtype_xmlid='mail.mt_note')
        return ok, (self.env._("Delivered (%s).", text) if ok else text)

    def _alert_failure(self, failed_lines):
        if not (self.alert_on_failure or self.webhook_url):
            return
        rows = Markup('').join(Markup('<li>%s, %s: %s</li>') % (
            line.database or '', line.destination_id.name or '-', line.message or '') for line in failed_lines)
        self._send_alert(
            self.env._("Backup failed: %s", self.name),
            Markup('<p>%s</p><ul>%s</ul>') % (self.env._("The backup \"%s\" failed:", self.name), rows),
            event='backup_failed', details=self._webhook_details(failed_lines), email=self.alert_on_failure)

    def _notify_success(self, lines):
        rows = Markup('').join(Markup('<li>%s, %s: %s, %s</li>') % (
            line.database or '', line.destination_id.name or '-', line.size_display or '', line.check_message or '')
            for line in lines)
        self._send_alert(
            self.env._("Backup done: %s", self.name),
            Markup('<p>%s</p><ul>%s</ul>') % (self.env._("The backup \"%s\" was made and checked:", self.name), rows),
            event='backup_done', details=self._webhook_details(lines))

    @api.model
    def _cron_check_alerts(self):
        """Hourly: mark interrupted runs as failed, and email when a configuration has had
        no good backup for longer than its alert delay."""
        if is_neutralized(self.env):
            _logger.info("Backups: the database is neutralized, backup alerts skipped")
            return
        now = fields.Datetime.now()
        for config_id in self.search([('active', '=', True)]).ids:
            lock_cr = self.env.registry.cursor()
            try:
                lock_cr.execute("SELECT pg_try_advisory_xact_lock(%s, %s)", (LOCK_NAMESPACE, config_id))
                if lock_cr.fetchone()[0]:
                    with self.env.registry.cursor() as cr:
                        config = self._new_env(cr)['om.backup.config'].browse(config_id)
                        stale = config._fail_stale_runs()
                        if stale:
                            config._alert_failure(stale)
            finally:
                lock_cr.rollback()
                lock_cr.close()
            with self.env.registry.cursor() as cr:
                self._new_env(cr)['om.backup.config'].browse(config_id)._check_no_good_backup(now)
        with self.env.registry.cursor() as cr:
            self._new_env(cr)['om.backup.agent']._check_silent_agents(now)

    def _check_no_good_backup(self, now):
        self.ensure_one()
        if self.alert_hours <= 0:
            return False
        last_good = self.last_good_date or self.create_date
        if now - last_good <= datetime.timedelta(hours=self.alert_hours):
            return False
        if self.alert_sent_date and self.alert_sent_date >= last_good and (
                now - self.alert_sent_date < datetime.timedelta(hours=24)):
            return False
        hours = int((now - last_good).total_seconds() // 3600)
        self._send_alert(
            self.env._("No good backup for %(hours)s hours: %(name)s", hours=hours, name=self.name),
            Markup('<p>%s</p>') % (self.env._(
                "The backup \"%(name)s\" has not made a good backup since %(date)s UTC. Check the history and "
                "that the server's scheduled actions are running.", name=self.name,
                date=fields.Datetime.to_string(last_good) if self.last_good_date else self.env._("it was created"))),
            event='no_good_backup', details=[{'hours': hours, 'last_good': fields.Datetime.to_string(
                self.last_good_date) if self.last_good_date else ''}])
        return True

    # --- restore test ------------------------------------------------------------------------

    @api.model
    def _cron_restore_tests(self):
        if is_neutralized(self.env):
            _logger.info("Backups: the database is neutralized, restore tests skipped")
            return
        now = fields.Datetime.now()
        configs = self.search([('active', '=', True), '|', ('restore_test_requested', '=', True),
                               '&', ('restore_test', '!=', 'none'), ('restore_test_next', '<=', now)])
        if configs and threading.current_thread().name.startswith('odoo.service.cron.'):
            # The cron thread of a threaded server walks the open registries while it runs a job;
            # opening the restored copy adds one and would stop that thread. Run the tests beside it.
            thread = threading.Thread(target=self._restore_tests_in_thread, args=(configs.ids,),
                                      name='om_database_backup.restore_test', daemon=True)
            thread.dbname = self.env.cr.dbname
            thread.uid = self.env.uid
            thread.start()
            return
        self._run_restore_tests(configs.ids)

    def _restore_tests_in_thread(self, config_ids):
        with self.env.registry.cursor() as cr:
            self.with_env(self.env(cr=cr))._run_restore_tests(config_ids)

    def _run_restore_tests(self, config_ids):
        for config_id in config_ids:
            try:
                self._run_restore_test(config_id)
            except Exception:
                _logger.exception("Restore test of backup configuration %s stopped on an error", config_id)

    def _next_restore_test(self, now):
        self.ensure_one()
        days = RESTORE_TEST_DAYS.get(self.restore_test)
        return now + datetime.timedelta(days=days) if days else False

    def _restore_test_candidates(self):
        """The latest good backup of each database on each active destination."""
        self.ensure_one()
        lines = self.env['om.backup.history'].search([
            ('config_id', '=', self.id), ('state', '=', 'done'), ('verified', '=', True),
            ('destination_id.active', '=', True)], order='start_date desc, id desc')
        chosen = {}
        for line in lines:
            chosen.setdefault((line.destination_id.id, line.database), line)
        return self.env['om.backup.history'].browse([line.id for line in chosen.values()])

    @api.model
    def _drop_scratch_database(self, name):
        """Drop a scratch database of the restore test: only a name this module made."""
        if not SCRATCH_DB_RE.match(name or '') or not backup_db.exist(name):
            return False
        backup_db.drop(name)
        return True

    def _fail_stale_restore_tests(self):
        """With the restore test lock held: a test still running was interrupted; its scratch
        database is dropped."""
        stale = self.env['om.backup.history'].search([('config_id', 'in', self.ids),
                                                      ('restore_test_state', '=', 'running')])
        for line in stale:
            try:
                self._drop_scratch_database(line.restore_test_db)
                scratch = False
            except Exception as e:
                _logger.warning("Could not drop the scratch database %s: %s", line.restore_test_db, e)
                scratch = line.restore_test_db
            line.sudo().write({'restore_test_state': 'failed', 'restore_test_db': scratch,
                               'restore_test_message': "Interrupted: the server process stopped during the test."})
        return stale

    @api.model
    def _run_restore_test(self, config_id):
        if is_neutralized(self.env):
            _logger.info("Backups: the database is neutralized, restore test of %s not run", config_id)
            return False
        registry = self.env.registry
        lock_cr = registry.cursor()
        try:
            lock_cr.execute("SELECT pg_try_advisory_xact_lock(%s, %s)", (RESTORE_LOCK_NAMESPACE, config_id))
            if not lock_cr.fetchone()[0]:
                _logger.info("Restore test of configuration %s is already running, skipped", config_id)
                return False
            with registry.cursor() as cr:
                config = self._new_env(cr)['om.backup.config'].browse(config_id)
                if not config.exists():
                    return False
                stale = config._fail_stale_restore_tests()
                for path in glob.glob(os.path.join(tempfile.gettempdir(),
                                                   glob.escape(self._restore_tmp_prefix(config_id)) + '*')):
                    shutil.rmtree(path, ignore_errors=True)
                now = fields.Datetime.now()
                config._om_backup_system_write({'restore_test_requested': False,
                                                'restore_test_next': config._next_restore_test(now)})
                if is_odoo_sh():
                    config.message_post(body=self.env._(
                        "Restore test skipped: not available on Odoo.sh (databases cannot be created)."))
                    return False
                line_ids = config._restore_test_candidates().ids
                passphrase, error = None, None
                if config.encrypt:
                    try:
                        passphrase = config._get_passphrase()
                    except UserError as e:
                        error = str(e)
            tested = {}
            for line_id in line_ids:
                self._restore_test_line(config_id, line_id, passphrase, error, tested)
            with registry.cursor() as cr:
                config = self._new_env(cr)['om.backup.config'].browse(config_id)
                lines = config.env['om.backup.history'].browse(line_ids) | stale
                failed = lines.filtered(lambda h: h.restore_test_state == 'failed')
                if failed:
                    config._alert_restore_test(failed)
                elif lines:
                    config.message_post(body=self.env._("Restore test passed: %s backup(s) checked.", len(lines)))
            return True
        finally:
            lock_cr.rollback()
            lock_cr.close()

    @api.model
    def _restore_tmp_prefix(self, config_id):
        return 'om_restore_test@%s@%s@' % (re.sub(r'[^A-Za-z0-9_.-]', '-', self.env.cr.dbname), config_id)

    @api.model
    def _restore_test_line(self, config_id, line_id, passphrase, error, tested):
        """Restore one backup into a scratch database, open it, drop it. A copy whose
        SHA-256 equals a backup already restored in this test is only downloaded and checked."""
        registry = self.env.registry
        scratch = 'ombk_rt_%d_%s' % (config_id, uuid.uuid4().hex[:8])
        with registry.cursor() as cr:
            line = self._new_env(cr)['om.backup.history'].browse(line_id)
            backup_format, sha256 = line.backup_format, line.sha256
            line.sudo().write({'restore_test_state': 'running', 'restore_test_db': scratch,
                               'restore_test_date': fields.Datetime.now(), 'restore_test_message': False})
        tmpdir = tempfile.mkdtemp(prefix=self._restore_tmp_prefix(config_id))
        thread = threading.current_thread()
        thread_dbname = getattr(thread, 'dbname', None)
        state, message, created = 'failed', '', False
        try:
            if error:
                raise BackupError(error)
            with registry.cursor() as cr:
                line = self._new_env(cr)['om.backup.history'].browse(line_id)
                if line.encrypted and not passphrase:
                    raise BackupError("This backup is encrypted and no passphrase is available.")
                path = fetch_backup(line, tmpdir, passphrase if line.encrypted else None)
            if sha256 and sha256 in tested:
                state, message = 'passed', "Downloaded, SHA-256 matches; the same backup was restored from %s." % (
                    tested[sha256])
            else:
                if backup_db.exist(scratch):
                    raise BackupError("A database named %s already exists; not touched." % scratch)
                created = True
                restore_into(scratch, path, backup_format, copy=True, neutralize=True)
                message = check_restored(scratch, backup_format)
                state = 'passed'
                with registry.cursor() as cr:
                    tested[sha256] = self._new_env(cr)['om.backup.history'].browse(line_id).destination_id.name
        except Exception as e:
            _logger.warning("Restore test of backup line %s failed: %s", line_id, e)
            message = "Restore test failed: %s" % e
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
            if thread_dbname is not None:
                thread.dbname = thread_dbname
        left = False
        if created:
            try:
                self._drop_scratch_database(scratch)
            except Exception as e:
                _logger.exception("Could not drop the scratch database %s", scratch)
                left = scratch
                message += " The scratch database %s could not be dropped: %s" % (scratch, e)
        with registry.cursor() as cr:
            line = self._new_env(cr)['om.backup.history'].browse(line_id)
            line.sudo().write({'restore_test_state': state, 'restore_test_message': message[:2000],
                               'restore_test_db': left, 'restore_test_date': fields.Datetime.now()})
        return state

    def _alert_restore_test(self, failed_lines):
        if not (self.alert_on_failure or self.webhook_url):
            return
        rows = Markup('').join(Markup('<li>%s, %s: %s</li>') % (
            line.database or '', line.destination_id.name or '-', line.restore_test_message or '')
            for line in failed_lines)
        self._send_alert(
            self.env._("Restore test failed: %s", self.name),
            Markup('<p>%s</p><ul>%s</ul>') % (self.env._(
                "A backup of \"%s\" could not be restored and opened:", self.name), rows),
            event='restore_test_failed', details=self._webhook_details(failed_lines, 'restore_test_message'),
            email=self.alert_on_failure)
