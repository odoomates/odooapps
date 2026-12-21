import json
import logging

from werkzeug.utils import redirect

from odoo import http
from odoo.exceptions import UserError
from odoo.http import request

_logger = logging.getLogger(__name__)


class FoodicsOAuth(http.Controller):

    @http.route('/om_foodics/oauth', type='http', auth='user', methods=['GET'])
    def oauth_return(self, code=None, state=None, **kwargs):
        """ Foodics sends the browser back here with a code, once the owner of the business allowed
        Odoo: the code becomes the access token of the account named by the state. """
        backend_id = (state or '').split('-', 1)[0]
        Backend = request.env['om.foodics.backend']
        backend = Backend.browse(int(backend_id)).exists() if backend_id.isdigit() else Backend
        if not backend or not code:
            return request.not_found()
        backend.check_access('write')
        try:
            backend._fdk_oauth_finish(state, code)
        except UserError as error:
            _logger.info("Foodics OAuth of account %s failed: %s", backend.id, error)
            backend.sudo().write({'state': 'error', 'last_error': str(error)})
        return redirect(f'/odoo/action-om_foodics.om_foodics_backend_action/{backend.id}')


class FoodicsWebhook(http.Controller):

    @http.route('/om_foodics/webhook/<string:token>', type='http', auth='public', methods=['POST'], csrf=False,
                save_session=False)
    def receive(self, token, **kwargs):
        """ A webhook of Foodics: the secret of the address names the account. Foodics gives no signature;
        the webhook only queues a job, which reads Foodics itself, so a forged call can at most make
        Odoo read Foodics again. Answered at once (Foodics waits 5 seconds). """
        backend = request.env['om.foodics.backend'].sudo()._fdk_webhook_backend(token)
        if not backend:
            return request.make_response('Unknown', status=404)
        try:
            payload = json.loads(request.httprequest.get_data() or b'{}')
        except ValueError:
            return request.make_response('Bad Request', status=400)
        backend._fdk_receive_webhook(payload)
        return request.make_response('OK')
