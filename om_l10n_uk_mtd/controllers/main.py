import json

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

# what the collecting page posts back, read as JSON
CLIENT_KEYS = ('user_agent', 'device_id', 'screens', 'window_width', 'window_height', 'timezone')


class OmL10nUkMtdController(http.Controller):

    def _connection(self, connection_id):
        connection = request.env['om.l10n.uk.mtd.connection'].browse(int(connection_id or 0)).exists()
        if not connection:
            raise UserError(request.env._("The HMRC connection does not exist."))
        connection.check_access('read')
        connection._mtd_check_manager()
        return connection

    def _server_info(self):
        environ = request.httprequest.environ
        return {'public_ip': request.httprequest.remote_addr or '', 'public_port': environ.get('REMOTE_PORT') or ''}

    def _back_url(self, model, res_id):
        url = '/odoo/action-%s' % {
            'om.l10n.uk.vat.return': 'om_l10n_uk_vat.action_vat_return',
            'om.l10n.uk.mtd.obligation': 'om_l10n_uk_mtd.action_obligation',
            'om.l10n.uk.mtd.liability': 'om_l10n_uk_mtd.action_liability',
            'om.l10n.uk.mtd.connection': 'om_l10n_uk_mtd.action_connection',
        }[model]
        return '%s/%s' % (url, res_id) if res_id else url

    def _error_page(self, message, back):
        return request.render('om_l10n_uk_mtd.mtd_message', {'message': message, 'back': back})

    @http.route('/om_l10n_uk_mtd/connect', type='http', auth='user', methods=['GET'])
    def connect(self, connection_id=None, **kwargs):
        try:
            connection = self._connection(connection_id)
            return request.redirect(connection._mtd_authorize_url(), local=False)
        except (UserError, AccessError) as error:
            return self._error_page(str(error), '/odoo')

    @http.route('/om_l10n_uk_mtd/oauth/callback', type='http', auth='user', methods=['GET'])
    def oauth_callback(self, state=None, code=None, error=None, error_description=None, **kwargs):
        Connection = request.env['om.l10n.uk.mtd.connection']
        connection = Connection.sudo().search([('oauth_state', '=', state)], limit=1) if state else Connection
        back = self._back_url(Connection._name, connection.id) if connection else '/odoo'
        if error:
            return self._error_page(request.env._("HMRC did not grant access: %(error)s",
                                                  error=error_description or error), back)
        if not connection:
            return self._error_page(request.env._("The answer of HMRC does not match a connection request."), back)
        try:
            connection = Connection.browse(connection.id)
            connection._mtd_oauth_callback(state, code)
        except (UserError, AccessError) as failure:
            return self._error_page(str(failure), back)
        return request.redirect(back)

    @http.route('/om_l10n_uk_mtd/run', type='http', auth='user', methods=['GET'])
    def collect(self, op=None, res_id=None, connection_id=None, **kwargs):
        """A page that collects the browser data of the fraud prevention headers, then posts the operation."""
        return request.render('om_l10n_uk_mtd.mtd_collect', {
            'op': op or '', 'res_id': res_id or '', 'connection_id': connection_id or '',
        })

    @http.route('/om_l10n_uk_mtd/run', type='http', auth='user', methods=['POST'])
    def run(self, op=None, res_id=None, connection_id=None, client_info=None, **kwargs):
        try:
            info = json.loads(client_info or '{}')
        except ValueError:
            info = {}
        info = {key: info.get(key) for key in CLIENT_KEYS}
        back = '/odoo'
        try:
            connection = self._connection(connection_id)
            back = self._back_url(connection._name, connection.id)
            with request.env.cr.savepoint():
                model, record_id = connection._mtd_run(op, res_id, info, self._server_info())
        except (UserError, AccessError) as error:
            if op in ('submit', 'view') and res_id:
                back = self._back_url('om.l10n.uk.vat.return', res_id)
            return self._error_page(str(error), back)
        return request.redirect(self._back_url(model, record_id))
