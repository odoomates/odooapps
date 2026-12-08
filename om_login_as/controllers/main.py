# "Back to me", and the sign-out that ends a login as too.
from odoo import SUPERUSER_ID, _, api, http
from odoo.http import request

from odoo.addons.web.controllers.main import Session

from ..models.login_as import LOGIN_AS_KEY


def switch_ended(data):
    """ The answer to the end of a session switch (SessionSwitch.stop's
    data): where the web client goes back to, and the company cookie the web
    client moved to the user's companies, which the banner puts back (Odoo 15
    sets no cookie on a JSON answer). """
    return {'url': (data or {}).get('back') or '/web', 'cids': (data or {}).get('cids')}


class LoginAs(http.Controller):

    @http.route('/om_login_as/stop', type='json', auth='user')
    def stop(self):
        return switch_ended(request.env['res.users']._om_login_as_stop())


class LoginAsSession(Session):

    @http.route()
    def get_session_info(self):
        request.session.check_security()
        request.uid = request.session.uid
        return request.env['ir.http']._om_session_info()

    @http.route()
    def logout(self, redirect='/web'):
        if request.session.get(LOGIN_AS_KEY):
            env = api.Environment(request.env.cr, SUPERUSER_ID, {})
            env['res.users']._om_login_as_stop(_("signed out"))
        return super().logout(redirect=redirect)
