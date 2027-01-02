# The JSON-2 API: the same check as the web client's call_kw (dataset.py).
from odoo import http
from odoo.http import request

from odoo.addons.rpc.controllers.json2 import WebJson2Controller

from .gate import gated_call


class WebJson2Workflow(WebJson2Controller):

    @http.route()
    def web_json_2_rpc(self, __model__, __method__, *args, **kwargs):
        def proceed(new_args):
            if kwargs.get('ids'):
                kwargs['ids'] = new_args[0]
            return super(WebJson2Workflow, self).web_json_2_rpc(__model__, __method__, *args, **kwargs)
        return gated_call(
            request.env, __model__, __method__, [kwargs.get('ids')], kwargs.get('context'), proceed, clicked=False)
