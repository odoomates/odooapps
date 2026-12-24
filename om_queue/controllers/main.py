import json

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request


class OmQueueDisplay(http.Controller):

    def _get_queue(self, queue_id, access_token):
        """ The queue of the display link; an unknown queue and a wrong key look the same. """
        queue = request.env['om.queue'].sudo().browse(queue_id).exists()
        if not queue or not queue.active or not queue._check_display_token(access_token):
            raise NotFound()
        return queue

    @http.route('/queue/<int:queue_id>/display/<string:access_token>', type='http', auth='public',
                website=True, sitemap=False, readonly=True)
    def display(self, queue_id, access_token):
        queue = self._get_queue(queue_id, access_token)
        lang_queue = queue.with_context(lang=queue.voice_lang or 'en_US')
        return request.render('om_queue.display_page', {
            'queue': lang_queue,
            'props': json.dumps({'screenId': queue.id, 'accessToken': access_token}),
        })

    @http.route('/queue/<int:queue_id>/display/<string:access_token>/data', type='jsonrpc', auth='public',
                readonly=True)
    def display_data(self, queue_id, access_token):
        return self._get_queue(queue_id, access_token)._display_data()

    @http.route('/queue/<int:queue_id>/display/<string:access_token>/media/<int:media_id>', type='http',
                auth='public', sitemap=False, readonly=True)
    def display_media(self, queue_id, access_token, media_id, **kwargs):
        """ The images and videos of this display, of today only. """
        queue = self._get_queue(queue_id, access_token)
        return queue._media_response(queue.media_ids, media_id, versioned=bool(kwargs.get('v')))
