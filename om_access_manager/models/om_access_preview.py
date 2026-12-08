# Preview as a user: the administrator's session shows Odoo as another user
# sees it (their groups, their profiles, their records), read only. The
# session is switched by Login as's core (SessionSwitch); each request is
# served as the previewed user on a read-only transaction, so nothing can be
# saved.
from psycopg2.errors import ReadOnlySqlTransaction

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from odoo.addons.om_login_as.models.login_as import LOGIN_AS_KEY, SessionSwitch

PREVIEW_KEY = 'om_access_preview'
PREVIEW_LINES_KEY = 'om_access_preview_lines'
PREVIEW_SECONDS = 3600
MANAGER_GROUP = 'om_access_manager.group_access_manager'


class Preview(SessionSwitch):
    key = PREVIEW_KEY
    name = 'om_preview'

    def refusal(self, target, viewer):
        return target._om_preview_refusal(viewer)

    def switched(self, env):
        # whatever the request does from here, the database refuses to write it
        env.cr.execute('SET TRANSACTION READ ONLY')

    def info(self, env, data, result):
        viewer = env['res.users'].sudo().browse(data['by'])
        rules = env['om.access.profile']._resolve(data['uid'])
        result['om_preview'] = {
            'name': env.user.sudo().name,
            'viewer': viewer.name,
            'profiles': [rule.name for rule in rules.additive + rules.override],
            'until': data['until'],
        }


PREVIEW = Preview()


def preview_of_request():
    """ The preview the current request is served in, or None. """
    return PREVIEW.of_request()


def preview_refused():
    return UserError(_("This is a preview: nothing is saved."))


def preview_allowed():
    """ A button the previewed user may use: said, not run. """
    name = request.env.user.sudo().name
    return UserError(_("%s may use this. It is not run in a preview.", name))


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _om_preview_refusal(self, viewer):
        """ Why ``viewer`` may not preview this user, or None. """
        self.ensure_one()
        if not viewer.has_group(MANAGER_GROUP):
            return _("Only access managers can preview a user.")
        if self == viewer:
            return _("You cannot preview yourself.")
        if not self.active or self.share:
            return _("Only active internal users can be previewed.")
        if self.id in self.env['om.access.profile']._exempt_user_ids():
            return _("The administrator is never restricted: there is nothing to preview.")
        # nobody reads more through a preview than they can already
        if not viewer.has_group('base.group_system') and not self.groups_id <= viewer.groups_id:
            return _("%s has rights you do not have: only a Settings user can preview them.", self.name)
        return None

    def _om_login_as_rights(self):
        # the technical group of a profile restricts, it gives no rights; the
        # groups the profile grants still count, as the groups it implies
        technical = self.env['om.access.profile'].sudo().with_context(active_test=False).search([]).group_id
        return super()._om_login_as_rights() - technical

    def action_om_preview(self, back_url=None):
        """ Start previewing this user in the current session. """
        self.ensure_one()
        target = self.sudo()
        viewer = self.env.user.sudo()
        reason = target._om_preview_refusal(viewer)
        if reason:
            raise AccessError(reason)
        if not request:
            raise UserError(_("A preview needs a browser session."))
        if request.session.get(LOGIN_AS_KEY):
            raise UserError(_("You are logged in as another user: come back to yourself first."))
        if 'res.users.settings' in self.env:
            # Odoo 15 creates them on the first page load, and a preview is read only
            self.env['res.users.settings'].sudo()._find_or_create_for_user(target)
        PREVIEW.start(target, viewer, PREVIEW_SECONDS, back_url)
        self.env['om.user.audit.log']._om_log(
            'other', separate=True, detail=_("Preview as %s started", target.name))
        # the screens of the user are cached per user: start from a clean page
        return {'type': 'ir.actions.act_url', 'url': '/web', 'target': 'self'}

    @api.model
    def _om_preview_stop(self):
        data = PREVIEW.stop()
        if data:
            # attributed to the administrator by the audit override below
            self.env['om.user.audit.log']._om_log('other', separate=True, detail=_("Preview ended"))
        return data


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _om_session_switches(cls):
        return [*super()._om_session_switches(), PREVIEW]

    @classmethod
    def _dispatch(cls):
        # Odoo 15 authenticates inside _dispatch(): the preview is known after it
        response = super()._dispatch()
        if preview_of_request():
            # nothing was written: end the read-only transaction here, the
            # audit lines are written after it
            request.cr.rollback()
        return response

    @classmethod
    def _handle_exception(cls, exception):
        # Odoo 15 answers the errors of the request here
        if isinstance(exception, ReadOnlySqlTransaction) and preview_of_request():
            exception = preview_refused()
        return super()._handle_exception(exception)

    def session_info(self):
        result = super().session_info()
        if 'om_preview' in result:
            # after the profile's own classes (ir_http.py)
            result['om_access_classes'] = [*result.get('om_access_classes', []), 'o_om_preview']
            if 'odoobot_initialized' in result:
                # mail_bot writes its welcome message on the first page load
                result['odoobot_initialized'] = True
        return result


class Base(models.AbstractModel):
    _inherit = 'base'

    # refused before the database does it, which would log the query as an error

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and preview_of_request():
            raise preview_refused()
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and preview_of_request():
            raise preview_refused()
        return super().write(vals)

    def unlink(self):
        if not self.env.su and preview_of_request():
            raise preview_refused()
        return super().unlink()


class OmUserAuditLog(models.Model):
    _inherit = 'om.user.audit.log'

    def _om_values(self, event, **values):
        # what is read during a preview is read by the person previewing
        values = super()._om_values(event, **values)
        data = preview_of_request()
        if data:
            name = self.env['res.users'].sudo().browse(data['uid']).name
            values['user_id'] = data['by']
            values['detail'] = ' — '.join(filter(None, [_("Preview as %s", name), values.get('detail')]))
        return values

    @api.model
    def _om_buffer(self, vals_list):
        # the transaction of a preview is read only: write the lines after it
        if preview_of_request():
            return self._om_after_transaction(vals_list)
        return super()._om_buffer(vals_list)

    @api.model
    def _om_after_transaction(self, vals_list):
        if not preview_of_request():
            return super()._om_after_transaction(vals_list)
        # Odoo 15 flushes the cursor, with its pre-commit hooks, as soon as the
        # call returns: a preview always ends in a rollback (IrHttp._dispatch),
        # the lines are written after it
        cr = self.env.cr
        lines = cr.postrollback.data.get(PREVIEW_LINES_KEY)
        if lines is None:
            lines = cr.postrollback.data[PREVIEW_LINES_KEY] = []
            registry = self.env.registry

            def flush():
                pending = lines[:]
                lines.clear()
                if pending:
                    self._om_write_separately(registry, pending)
            cr.postrollback.add(flush)
        lines.extend(vals_list)
