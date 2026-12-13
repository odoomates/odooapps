import logging
import shutil
import tempfile

import odoo.modules.db
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Date

from ..lib.backup_crypto import DecryptionError
from ..models.backup_common import DB_NAME_RE, check_protected, is_odoo_sh, secret_box
from ..models.backup_restore import ChecksumMismatch, RestoreError, fetch_backup, restore_into

_logger = logging.getLogger(__name__)


class OmBackupRestoreWizard(models.TransientModel):
    _name = 'om.backup.restore.wizard'
    _description = 'Restore a Backup'

    history_id = fields.Many2one('om.backup.history', required=True, ondelete='cascade', readonly=True)
    database = fields.Char(related='history_id.database')
    backup_format = fields.Selection(related='history_id.backup_format')
    encrypted = fields.Boolean(related='history_id.encrypted')
    db_name = fields.Char(string='New Database Name', required=True)
    password = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets',
                           store=False)
    passphrase = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets',
                             store=False, help="Leave empty to use the passphrase of the configuration.")
    passphrase_enc = fields.Text(readonly=True)
    confirmed = fields.Boolean(readonly=True)
    neutralize = fields.Boolean(default=True,
                                help="The restored database sends no emails and runs no scheduled actions until "
                                     "they are set up again: safe for a copy next to production.")
    copy_uuid = fields.Boolean(string='This Is a Copy', default=True,
                               help="Give the restored database a new unique id, so it does not take the place of "
                                    "the original for subscriptions and integrations.")
    understood = fields.Boolean(string='I understand a new database is created from this backup')

    @api.model
    def default_get(self, fields):
        values = super().default_get(fields)
        history = self.env['om.backup.history'].browse(values.get('history_id'))
        if history and 'db_name' in fields:
            values['db_name'] = '%s_restored_%s' % (history.database, Date.today().strftime('%Y%m%d'))
        return values

    def _compute_secrets(self):
        self.password = False
        self.passphrase = False

    def _inverse_secrets(self):
        pass

    def _take_secrets(self, vals):
        password = vals.pop('password', None)
        passphrase = vals.pop('passphrase', None)
        vals.pop('confirmed', None)
        vals.pop('passphrase_enc', None)
        if password:
            check_protected(self.env, password)
            vals['confirmed'] = True
        if passphrase:
            vals['passphrase_enc'] = secret_box().encrypt(passphrase, 'om.backup.restore.wizard')
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._take_secrets(dict(vals)) for vals in vals_list])

    def write(self, vals):
        return super().write(self._take_secrets(dict(vals)))

    def action_restore(self):
        self.ensure_one()
        history = self.history_id
        history._check_available()
        if not self.confirmed or self.create_uid != self.env.user or (
                fields.Datetime.now() - self.create_date).total_seconds() > 900:
            raise UserError(self.env._("Enter the password."))
        if not self.understood:
            raise UserError(self.env._("Tick the confirmation box."))
        name = (self.db_name or '').strip()
        if not DB_NAME_RE.match(name):
            raise UserError(self.env._("Use only letters, digits, '_', '-' and '.' in the database name."))
        if odoo.modules.db.exist(name):
            raise UserError(self.env._(
                "The database %s already exists. A backup is restored into a new database only: choose another "
                "name.", name))
        passphrase = None
        if history.encrypted:
            if self.passphrase_enc:
                passphrase = secret_box().decrypt(self.passphrase_enc, 'om.backup.restore.wizard')
            else:
                passphrase = history.config_id._get_passphrase()
            if not passphrase:
                raise UserError(self.env._("This backup is encrypted: enter its passphrase."))
        self.passphrase_enc = False
        tmpdir = tempfile.mkdtemp(prefix='om_restore_')
        created = False
        try:
            path = self._fetch(history, tmpdir, passphrase)
            created = True
            restore_into(name, path, history.backup_format, self.copy_uuid, self.neutralize)
        except Exception as e:
            _logger.exception("Restore of %s into %s failed", history.file_name, name)
            if created and odoo.modules.db.exist(name):
                # never dropped automatically: only a person can tell it is not someone else's database
                e.add_note("A partly restored database %s may remain; check it in the database manager." % name)
            notes = ' '.join(getattr(e, '__notes__', []))
            if is_odoo_sh():
                raise UserError(self.env._(
                    "Odoo.sh manages the databases of the project: this backup could not be restored into a new "
                    "database here (%(error)s). Download the backup, and restore it from the Backups tab of your "
                    "Odoo.sh project instead.", error=e)) from e
            if isinstance(e, (UserError, DecryptionError, RestoreError)):
                raise UserError(('%s %s' % (e, notes)).strip()) from e
            raise UserError(self.env._("The restore failed: %(error)s %(notes)s", error=e, notes=notes)) from e
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        history.config_id.sudo().message_post(body=self.env._(
            "Backup %(file)s restored into the new database %(db)s by %(user)s.",
            file=history.file_name, db=name, user=self.env.user.name))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'title': self.env._("Restored"), 'sticky': True,
                       'message': self.env._("The database %s was created from the backup.", name),
                       'next': {'type': 'ir.actions.act_window_close'}},
        }

    def _fetch(self, history, tmpdir, passphrase):
        """Download the backup, check it against the history, decrypt it; returns the path."""
        try:
            return fetch_backup(history, tmpdir, passphrase)
        except ChecksumMismatch:
            raise UserError(self.env._(
                "The stored file differs from the backup that was made (size or SHA-256): it is damaged or was "
                "replaced. Not restored.")) from None
