from odoo import http
from odoo.http import request

from odoo.addons.web.controllers.dataset import DataSet

from .gate import gated_call


class DataSetWorkflow(DataSet):
    """ A button a published workflow starts on goes on only for the records
    the workflow lets through: the others wait for their approval. The calls
    of a client are checked, never the code that calls the same method. """

    @http.route()
    def call_button(self, model, method, args, kwargs, path=None):
        return gated_call(
            request.env, model, method, args, (kwargs or {}).get('context'),
            lambda new_args: super(DataSetWorkflow, self).call_button(model, method, new_args, kwargs, path=path))

    @http.route()
    def call_kw(self, model, method, args, kwargs, path=None):
        return gated_call(
            request.env, model, method, args, (kwargs or {}).get('context'),
            lambda new_args: super(DataSetWorkflow, self).call_kw(model, method, new_args, kwargs, path=path),
            clicked=False)
