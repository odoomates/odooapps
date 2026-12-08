# Ending a preview (see models/om_access_preview.py).
from odoo import http
from odoo.http import request

from odoo.addons.om_login_as.controllers.main import switch_ended


class AccessPreview(http.Controller):

    @http.route('/om_access_manager/preview/stop', type='jsonrpc', auth='user')
    def stop(self):
        return switch_ended(request.env['res.users']._om_preview_stop())
