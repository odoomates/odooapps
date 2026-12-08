# With User Audit & Sessions, a login as is logged in the audit log instead
# of the chatter of the user's contact, and so is what is done during it: the
# line is the administrator's, its detail says as whom.
from odoo import _, api, models

from odoo.addons.om_login_as.models.login_as import login_as_of_request


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _om_login_as_log(self, viewer, detail):
        self.ensure_one()
        self.env['om.user.audit.log'].sudo()._om_log('other', separate=True, user_id=viewer.id, detail=detail)


class OmUserAuditLog(models.Model):
    _inherit = 'om.user.audit.log'

    @api.model
    def _om_values(self, event, **values):
        values = super()._om_values(event, **values)
        data = login_as_of_request()
        if data and values.get('user_id') == data['uid']:
            Users = self.env['res.users'].sudo()
            values['user_id'] = data['by']
            values['detail'] = ' — '.join(filter(None, [
                _("By %(by)s as %(user)s", by=Users.browse(data['by']).name, user=Users.browse(data['uid']).name),
                values.get('detail')]))
        return values
