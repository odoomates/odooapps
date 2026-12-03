import json
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class OmMagentoWebhook(http.Controller):
    """ Webhooks of the Magento stores: Adobe Commerce webhooks, or an extension of Magento posting
    JSON. A webhook is checked, queued as the job the polling would make, and answered at once with
    the answer Adobe Commerce webhooks expect. """

    @http.route('/om_magento/webhook/<int:store_id>', type='http', auth='public', methods=['POST'],
                csrf=False, save_session=False)
    def receive(self, store_id, **kwargs):
        headers = request.httprequest.headers
        body = request.httprequest.get_data()
        store = request.env['om.magento.store'].sudo().browse(store_id).exists()
        if not store or not store.active or not store.webhook_enabled:
            return request.make_response('Unknown store', status=404)
        if not store._mag_webhook_check(body, headers.get('X-Om-Webhook-Signature'),
                                        headers.get('X-Om-Webhook-Token')):
            _logger.warning("Magento webhook for store %s: wrong signature, ignored", store_id)
            return request.make_response('Wrong signature', status=401)
        try:
            payload = json.loads(body or b'{}')
        except ValueError:
            return request.make_response('Bad Request', status=400)
        if not isinstance(payload, dict):
            return request.make_response('Bad Request', status=400)
        store._mag_receive_webhook(payload, (headers.get('X-Om-Webhook-Topic') or '').strip())
        return request.make_response(json.dumps({'op': 'success'}), headers=[('Content-Type', 'application/json')])
