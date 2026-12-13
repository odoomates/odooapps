from odoo import api, fields, models
from odoo.exceptions import UserError

from .backup_common import (
    REQUIRE_MASTER_PARAM,
    check_identity,
    check_master_password,
    is_odoo_sh,
    master_password_forced,
    master_password_required,
)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_backup_require_master_password = fields.Boolean(
        string='Require the master password',
        help="Changing the databases, destinations, encryption or retention, downloading and restoring a backup ask "
             "for the master password of the server. When off, they ask for the user's own password. Backing up "
             "other databases always needs the master password.")
    om_backup_master_forced = fields.Boolean(readonly=True)
    om_backup_on_odoo_sh = fields.Boolean(readonly=True)
    om_backup_settings_password = fields.Char(
        string='Password to turn it off', compute='_compute_om_backup_settings_password',
        inverse='_inverse_om_backup_settings_password', store=False)
    om_backup_off_confirmed = fields.Boolean(readonly=True)

    def _compute_om_backup_settings_password(self):
        self.om_backup_settings_password = False

    def _inverse_om_backup_settings_password(self):
        pass

    @api.model_create_multi
    def create(self, vals_list):
        # the password is checked here, never written to the database
        for vals in vals_list:
            password = vals.pop('om_backup_settings_password', None)
            vals.pop('om_backup_off_confirmed', None)
            if password and not vals.get('om_backup_require_master_password', True):
                if is_odoo_sh():
                    check_identity(self.env, password)
                else:
                    check_master_password(self.env, password)
                vals['om_backup_off_confirmed'] = True
        return super().create(vals_list)

    @api.model
    def get_values(self):
        values = super().get_values()
        values.update(
            om_backup_require_master_password=master_password_required(self.env),
            om_backup_master_forced=master_password_forced(),
            om_backup_on_odoo_sh=is_odoo_sh(),
        )
        return values

    def set_values(self):
        super().set_values()
        if master_password_forced() or not self.env.user.has_group('om_database_backup.group_om_backup_manager'):
            return
        wanted = self.om_backup_require_master_password
        current = master_password_required(self.env)
        if wanted == current:
            return
        if not wanted and not self.om_backup_off_confirmed:
            raise UserError(self.env._(
                "Turning off the master password for the backups needs the master password once (on Odoo.sh, "
                "your own password): type it next to the setting."))
        self.env['ir.config_parameter'].sudo().set_param(REQUIRE_MASTER_PARAM, 'True' if wanted else 'False')
