""" Check the approvals where a person starts a method of a model.

The web client, XML-RPC, JSON-RPC and JSON-2 all look up the method they are asked to
run with ``get_public_method``: a method that needs an approval is given back with its
check around it. Server code calls the methods of the records directly and never comes
here. The databases without om_pen are left alone, and a method no rule is about is
given back as it is.
"""
import functools

from odoo.service import model as service_model

from odoo.addons.rpc.controllers import json2


def with_approval_check(get_public_method):
    if getattr(get_public_method, 'om_pen_approval_check', False):
        return get_public_method

    @functools.wraps(get_public_method)
    def checked_get_public_method(model, name):
        method = get_public_method(model, name)
        if 'om.pen.approval.rule' not in model.env:
            return method
        if not model.env['om.pen.approval.rule']._is_checked(model._name, name):
            return method

        @functools.wraps(method)
        def checked_method(records, *args, **kwargs):
            return records.env['om.pen.approval.rule']._start_method(
                records, name, args, functools.partial(method, records, *args, **kwargs))

        return checked_method

    checked_get_public_method.om_pen_approval_check = True
    return checked_get_public_method


service_model.get_public_method = with_approval_check(service_model.get_public_method)
json2.get_public_method = with_approval_check(json2.get_public_method)
