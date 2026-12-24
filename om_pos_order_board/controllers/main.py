import json

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request


class OmPosOrderBoard(http.Controller):

    def _get_board(self, board_id, access_token):
        """ The board of the link; an unknown board and a wrong key look the same. """
        board = request.env['om.pos.order.board'].sudo().browse(board_id).exists()
        if not board or not board.active or not board._check_board_token(access_token):
            raise NotFound()
        return board

    @http.route('/order-board/<int:board_id>/<string:access_token>', type='http', auth='public', website=True,
                sitemap=False, readonly=True)
    def order_board(self, board_id, access_token):
        board = self._get_board(board_id, access_token)
        return request.render('om_pos_order_board.board_page', {
            'board': board.with_context(lang=board.voice_lang or 'en_US'),
            'props': json.dumps({'screenId': board.id, 'accessToken': access_token}),
        })

    @http.route('/order-board/<int:board_id>/<string:access_token>/data', type='jsonrpc', auth='public', readonly=True)
    def order_board_data(self, board_id, access_token):
        return self._get_board(board_id, access_token)._board_data()

    @http.route('/order-board/<int:board_id>/<string:access_token>/media/<int:media_id>', type='http', auth='public',
                sitemap=False, readonly=True)
    def order_board_media(self, board_id, access_token, media_id, **kwargs):
        board = self._get_board(board_id, access_token)
        return board._media_response(board.media_ids, media_id, versioned=bool(kwargs.get('v')))
