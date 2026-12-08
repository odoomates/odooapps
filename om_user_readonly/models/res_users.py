from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .readonly import is_readonly, own_partner_fields, refused


class ResUsers(models.Model):
    _inherit = 'res.users'

    om_readonly = fields.Boolean(
        string='Readonly User', groups='base.group_erp_manager', copy=False,
        help="The user opens and reads everything their access rights allow, and cannot create, edit or "
             "delete anything, post messages, plan activities, follow records or upload files. Settings "
             "users cannot be read only.")

    @api.constrains('om_readonly', 'groups_id')
    def _check_om_readonly(self):
        for user in self.sudo():
            if user.om_readonly and (user._is_superuser() or user.share
                                     or self.env.ref('base.group_system') in user.groups_id):
                raise ValidationError(_(
                    "%s cannot be a read-only user: only internal users outside the Settings group can.",
                    user.name))

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        if any(vals.get('om_readonly') for vals in vals_list):
            self._om_readonly_changed()
        return users

    def write(self, vals):
        if not self.env.su:
            if 'om_readonly' in vals and self.env.uid in self.ids:
                raise UserError(_("You cannot change your own read-only setting."))
            if is_readonly(self.env) and not self._om_own_preferences(vals):
                # their own preferences only, even for a user who manages users
                raise refused(self.env)
        result = super().write(vals)
        if 'om_readonly' in vals:
            self._om_readonly_changed()
        return result

    def _om_own_preferences(self, vals):
        # what Odoo lets a user write on their own user (res.users.write)
        writeable = self.SELF_WRITEABLE_FIELDS
        return all(key in writeable or key.startswith('context_') for key in vals)

    def _om_readonly_changed(self):
        # the rights of a user are cached per user: computed again
        self.env.registry.clear_caches()


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def write(self, vals):
        if not self.env.su and is_readonly(self.env) and not set(vals) <= own_partner_fields(self.env):
            # only what the preferences write on the own contact
            raise refused(self.env)
        return super().write(vals)


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        # OdooBot welcomes a user on their first visit by creating a chat with
        # them as that user, which a read-only user cannot: the welcome waits
        # until the box is unticked (only the cache of this request changes)
        readonly = is_readonly(self.env)
        user = self.env.user
        if readonly and 'odoobot_state' in user._fields and user.odoobot_state in (False, 'not_initialized'):
            self.env.cache.set(user, user._fields['odoobot_state'], 'disabled')
        result = super().session_info()
        if readonly and 'odoobot_initialized' in result:
            result['odoobot_initialized'] = True
        return result
