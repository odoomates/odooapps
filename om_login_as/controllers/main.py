# "Back to me", and the sign-out that ends a login as too.
from odoo import SUPERUSER_ID, api, http
from odoo.http import request

from odoo.addons.web.controllers.session import Session

from ..models.login_as import LOGIN_AS_KEY


def switch_ended(data):
    """ The answer to the end of a session switch (SessionSwitch.stop's
    data): where the web client goes back to. """
    if data and data.get('cids'):
        # the web client moved the company cookie to the user's companies
        request.future_response.set_cookie('cids', data['cids'])
    return {'url': (data or {}).get('back') or '/odoo'}


class LoginAs(http.Controller):

    @http.route('/om_login_as/stop', type='jsonrpc', auth='user')
    def stop(self):
        return switch_ended(request.env['res.users']._om_login_as_stop())


class LoginAsSession(Session):

    @http.route()
    def logout(self, redirect='/odoo'):
        if request.session.get(LOGIN_AS_KEY):
            env = api.Environment(request.env.cr, SUPERUSER_ID, {})
            env['res.users']._om_login_as_stop(env._("signed out"))
        return super().logout(redirect=redirect)
