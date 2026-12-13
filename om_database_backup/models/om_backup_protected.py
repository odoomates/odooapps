from odoo import api, fields, models

from .backup_common import (
    check_master_password,
    check_protected,
    is_master_password_checked,
    master_password_checked,
    master_password_required,
)


class OmBackupProtectedMixin(models.AbstractModel):
    """Changes to where the backups go and what they contain need a password every time:
    the master password, or the user's own password when the setting allows it. It is typed
    in the form, checked on save and never stored. Only the fields listed in
    ``_om_backup_free_fields`` can be changed without it."""
    _name = 'om.backup.protected.mixin'
    _description = 'Backups: master password protected record'

    _om_backup_free_fields = frozenset()

    master_password = fields.Char(
        compute='_compute_master_password', inverse='_inverse_master_password', store=False,
        copy=False,
        string='Confirmation Password',
        help="Needed to save a change of the databases, destinations, encryption or retention: the master "
             "password of the server, or your own password when the Backups setting allows it. Checked and "
             "never stored.")
    protection_mode = fields.Char(compute='_compute_protection_mode')

    def _compute_master_password(self):
        self.master_password = False

    def _inverse_master_password(self):
        pass

    def _compute_protection_mode(self):
        if master_password_required(self.env):
            text = self.env._("Protected changes ask for the master password of the server.")
        else:
            text = self.env._("Protected changes ask for your own password (master password not required).")
        for record in self:
            record.protection_mode = text

    def _om_backup_needs_master(self, vals_list):
        """Changes that always need the master password, whatever the setting."""
        return False

    @classmethod
    def _om_backup_is_free(cls, name):
        return name in cls._om_backup_free_fields or name.startswith(('message_', 'activity_', 'website_message'))

    def _om_backup_is_protected(self, name, value):
        return not self._om_backup_is_free(name)

    def _om_backup_guard(self, vals_list):
        """Check the master password when a protected field is set; returns True when the
        write must run as a checked (protected) write."""
        password = None
        protected = False
        for vals in vals_list:
            password = vals.pop('master_password', None) or password
            protected = protected or any(self._om_backup_is_protected(name, value) for name, value in vals.items())
        if not is_master_password_checked() and self._om_backup_needs_master(vals_list):
            check_master_password(self.env, password)
            return True
        if protected and not is_master_password_checked():
            check_protected(self.env, password)
            return True
        return False

    @api.model_create_multi
    def create(self, vals_list):
        if self._om_backup_guard(vals_list):
            with master_password_checked():
                return super().create(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        vals = dict(vals)
        if self._om_backup_guard([vals]):
            with master_password_checked():
                return super().write(vals)
        if not vals:
            return True
        return super().write(vals)

    def _om_backup_system_write(self, vals):
        """Write made by the module itself (state, host key, tokens...)."""
        with master_password_checked():
            return self.sudo().write(vals)
