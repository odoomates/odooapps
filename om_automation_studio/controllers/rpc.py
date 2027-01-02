# XML-RPC and JSON-RPC: the same check as call_kw (dataset.py). Their routes run
# without a database, so wrap the function they call; the web client and JSON-2
# do not go through it.
from odoo.service import model as service_model

from .gate import gated_call


def with_workflow_check(call_kw):
    if getattr(call_kw, 'om_workflow_check', False):
        return call_kw

    def checked_call_kw(model, name, args, kwargs):
        return gated_call(
            model.env, model._name, name, args, (kwargs or {}).get('context'),
            lambda new_args: call_kw(model, name, new_args, kwargs), clicked=False)
    checked_call_kw.om_workflow_check = True
    return checked_call_kw


service_model.call_kw = with_workflow_check(service_model.call_kw)
