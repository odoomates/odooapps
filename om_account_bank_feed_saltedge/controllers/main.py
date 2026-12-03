from odoo import http
from odoo.http import request

# the notifications Salt Edge sends to the callback addresses of the application
CALLBACK_KINDS = ('success', 'fail', 'notify', 'destroy')


class SaltEdgeCallbackController(http.Controller):

    @http.route('/bank_feed/saltedge/callback/<string:kind>', type='http', auth='public', methods=['POST'],
                csrf=False, save_session=False)
    def saltedge_callback(self, kind, **_kwargs):
        """ The callback addresses registered in the Salt Edge dashboard. Odoo reads the data of the bank at each
        sync, so a notification is only acknowledged: nothing is read from it and nothing is changed. """
        if kind not in CALLBACK_KINDS:
            raise request.not_found()
        return request.make_json_response({})
