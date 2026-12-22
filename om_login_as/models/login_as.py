# Login as a user: a Settings user's session serves every request as another
# user, who can then be worked as (writes included), until "Back to me", the
# sign-out or the time limit. The session stays the administrator's: each
# request checks again that the administrator may still do it.
#
# The switch of the session itself is generic (SessionSwitch): other modules
# add their own ways to serve a session as another user through
# ir.http._om_session_switches().
import logging
import time

from odoo import SUPERUSER_ID, _, api, models
from odoo.exceptions import AccessError, UserError
from odoo.http import request
from odoo.modules import module

_logger = logging.getLogger(__name__)

LOGIN_AS_KEY = 'om_login_as'
DEFAULT_MINUTES = 60
# sent by the web client: the switch its page was loaded in ('0': none)
PAGE_HEADER = 'X-Om-Session-Switch'


def page_of_request():
    """ The switch the page that sent the request was loaded in, or None
    when the request does not say (not sent by the web client). """
    return request.httprequest.headers.get(PAGE_HEADER) if request else None


class SessionSwitch:
    """ A way to serve a session's requests as another user. The session
    keeps its own user; under ``key`` it holds the switch: ``uid`` (served
    as), ``by`` (the session's user), ``until`` (time limit), ``back`` (where
    the end leads), ``cids`` (company cookie) and ``context`` (the session's
    context before the switch). Each request checks the switch again. """

    # session key of the switch
    key = None
    # request attribute and context flag while a request is switched
    name = None

    def refusal(self, target, viewer):
        """ Why ``viewer`` may not be served as ``target``, or None. """
        raise NotImplementedError

    def ended(self, env, reason):
        """ The switch of the session no longer holds (``reason``): end it. """
        request.session.pop(self.key, None)

    def switched(self, env):
        """ The request is served as the user from here on. """

    def info(self, env, data, result):
        """ What the web client needs, added to the user's session info. """

    def page(self, data):
        """ The key of the switch in the pages loaded in it. """
        return f"{self.key}:{data['until']}"

    def for_page(self, data):
        """ Whether the request is served in the switch: a page loaded
        before it (or in another one) stays the page of its own user, even
        when it still sends a request while it is being replaced. """
        page = page_of_request()
        return page is None or page == self.page(data)

    def of_request(self):
        """ The switch the current request is served in, or None. """
        return getattr(request, self.name, None) if request else None

    def start(self, target, viewer, seconds, back_url=None):
        request.session[self.key] = {
            'uid': target.id,
            'by': viewer.id,
            'until': time.time() + seconds,
            'back': back_url or f'/odoo/action-base.action_res_users/{target.id}',
            'cids': request.httprequest.cookies.get('cids'),
            'context': dict(request.session.context),
        }

    def stop(self):
        """ End the switch of the session, if any; its data. """
        data = request.session.pop(self.key, None) if request else None
        if data:
            # the web client's session info gave the session the user's language
            request.session.context = data.get('context') or request.session.context
        return data

    def valid(self, env):
        """ The switch of the session, checked again: still the same session
        user, not expired, still allowed. Ended otherwise. """
        data = request.session.get(self.key)
        if not data:
            return None
        Users = env['res.users'].sudo()
        viewer = Users.browse(request.session.uid)
        target = Users.browse(data.get('uid')).exists()
        if data.get('by') != request.session.uid:
            reason = env._("signed out")
        elif data.get('until', 0) <= time.time():
            reason = env._("time limit")
        elif not target or self.refusal(target, viewer):
            reason = env._("no longer allowed")
        else:
            return data
        self.ended(env, reason)
        return None


class LoginAs(SessionSwitch):
    key = LOGIN_AS_KEY
    name = 'om_login_as'

    def refusal(self, target, viewer):
        return target._om_login_as_refusal(viewer)

    def ended(self, env, reason):
        env['res.users'].sudo()._om_login_as_stop(reason)

    def info(self, env, data, result):
        viewer = env['res.users'].sudo().browse(data['by'])
        result['om_login_as'] = {
            'name': env.user.sudo().name,
            'by': viewer.name,
            'until': data['until'],
        }


LOGIN_AS = LoginAs()


def login_as_of_request():
    """ The login as the current request is served in, or None. """
    return LOGIN_AS.of_request()


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _om_login_as_refusal(self, viewer):
        """ Why ``viewer`` may not log in as this user, or None. """
        self.ensure_one()
        if not viewer._is_system():
            return _("Only Settings users can log in as another user.")
        if not viewer._has_group('om_login_as.group_login_as'):
            return _("You do not have the right to log in as other users: an administrator gives it in "
                     "the Login as User section of your user.")
        if self == viewer:
            return _("You cannot log in as yourself.")
        if not self.active or self.share:
            return _("Only active internal users can be logged in as.")
        if self._is_admin():
            return _("%s is an administrator: nobody can log in as them.", self.name)
        # nobody gets more rights through a login as than they have
        if not self._om_login_as_rights() <= viewer.all_group_ids:
            return _("%s has rights you do not have: you cannot log in as them.", self.name)
        return None

    def _om_login_as_rights(self):
        """ The groups that give this user rights, which whoever logs in as
        them must have too. """
        self.ensure_one()
        return self.all_group_ids

    def action_om_login_as(self, back_url=None):
        """ Log in as this user in the current session. """
        self.ensure_one()
        if not request:
            raise UserError(_("Login as needs a browser session."))
        if request.session.uid != self.env.uid or request.session.get(LOGIN_AS_KEY):
            raise UserError(_("You are already working as another user: come back to yourself first."))
        target = self.sudo()
        viewer = self.env.user.sudo()
        reason = target._om_login_as_refusal(viewer)
        if reason:
            raise AccessError(reason)
        try:
            minutes = int(self.env['ir.config_parameter'].sudo().get_param('om_login_as.minutes') or 0)
        except ValueError:
            minutes = 0
        minutes = minutes or DEFAULT_MINUTES
        LOGIN_AS.start(target, viewer, minutes * 60, back_url)
        target._om_login_as_log(viewer, _("%(by)s logged in as %(user)s", by=viewer.name, user=target.name))
        # the screens are cached per user: start from a clean page
        return {'type': 'ir.actions.act_url', 'url': '/odoo', 'target': 'self'}

    @api.model
    def _om_login_as_stop(self, reason=None):
        """ End the login as of the session, if any; its data. """
        data = LOGIN_AS.stop()
        if data:
            env = api.Environment(self.env.cr, SUPERUSER_ID, {})
            target = env['res.users'].browse(data.get('uid')).exists()
            viewer = env['res.users'].browse(data.get('by')).exists()
            if target and viewer:
                detail = _("%(by)s came back from %(user)s", by=viewer.name, user=target.name)
                if reason:
                    detail = f"{detail} ({reason})"
                target._om_login_as_log(viewer, detail)
        return data

    def _om_login_as_log(self, viewer, detail):
        """ Log a start or an end of a login as on this user: a note in the
        chatter of its contact (users have no chatter of their own). Written on
        a cursor of its own on a read-only request. """
        self.ensure_one()
        user_id, author_id = self.id, viewer.partner_id.id

        def post(env):
            env['res.users'].browse(user_id).partner_id.message_post(
                body=detail, author_id=author_id, message_type='comment',
                subtype_xmlid='mail.mt_note')

        cr = self.env.cr
        if not cr.readonly:
            post(api.Environment(cr, SUPERUSER_ID, {}))
            return
        if module.current_test:
            # tests cannot open a read/write cursor from a read-only one in use
            cr.rollback()
        try:
            with self.env.registry.cursor() as new_cr:
                post(api.Environment(new_cr, SUPERUSER_ID, {}))
        except Exception:
            _logger.warning("Could not log the login as of user %s", user_id, exc_info=True)


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _om_session_switches(cls):
        """ The ways a session can be served as another user (SessionSwitch);
        the first that holds is used. """
        return [LOGIN_AS]

    @classmethod
    def _authenticate_explicit(cls, routing):
        super()._authenticate_explicit(routing)
        if not request.env.uid or request.env.uid != request.session.uid:
            return
        for switch in cls._om_session_switches():
            data = switch.valid(request.env)
            if not data:
                continue
            if not switch.for_page(data):
                return
            setattr(request, switch.name, data)
            target = request.env['res.users'].sudo().browse(data['uid'])
            request.update_env(user=target.id)
            request.update_context(**{key: value for key, value in target.context_get().items()
                                      if key in ('lang', 'tz')})
            switch.switched(request.env)
            return

    def webclient_rendering_context(self):
        # /odoo is served without a user: switch to the user served as before
        # session_info, whose overrides in other modules read env.user
        switches = self._om_session_switches()
        if (request and self.env.uid and self.env.uid == request.session.uid
                and not any(switch.of_request() for switch in switches)):
            for switch in switches:
                data = switch.valid(self.env)
                if data and self.env.uid == data['by']:
                    switched = self.with_user(data['uid']).with_context(**{switch.name: True})
                    return super(IrHttp, switched).webclient_rendering_context()
        return super().webclient_rendering_context()

    def session_info(self):
        switch, data = self._om_session_switch_data()
        if data and self.env.uid == data['by']:
            return self.with_user(data['uid']).with_context(**{switch.name: True}).session_info()
        result = super().session_info()
        if data and self.env.uid == data['uid']:
            result['uid'] = data['uid']
            result['om_session_switch'] = switch.page(data)
            switch.info(self.env, data, result)
        return result

    def _om_session_switch_data(self):
        """ The switch the session info is asked in and its data, or Nones. """
        switches = self._om_session_switches()
        for switch in switches:
            data = switch.of_request()
            if data:
                return switch, data
        if not request:
            return None, None
        if self.env.uid and self.env.uid == request.session.uid:
            # /odoo is served without a user: the switch is read from the session
            for switch in switches:
                data = switch.valid(self.env)
                if data and switch.for_page(data):
                    return switch, data
        else:
            for switch in switches:
                if self.env.context.get(switch.name):
                    return switch, request.session.get(switch.key)
        return None, None
