""" Check the approvals where a person starts a method of a model.

The web client, XML-RPC and JSON-RPC all run the method they are asked for with
``call_kw``: a method that needs an approval is checked around it. Server code calls the
methods of the records directly and never comes here. The databases without om_pen are
left alone, and a method no rule is about is run as it is.
"""
import functools

from odoo import api

from odoo.addons.web.controllers import dataset


def with_approval_check(call_kw, data_files=False):
    """ :param data_files: whether the data files of the modules call their functions here too, as superuser """
    if getattr(call_kw, 'om_pen_approval_check', False):
        return call_kw

    @functools.wraps(call_kw)
    def checked_call_kw(model, name, args, kwargs):
        run = functools.partial(call_kw, model, name, args, kwargs)
        if 'om.pen.approval.rule' not in model.env or (data_files and model.env.su):
            return run()
        if not model.env['om.pen.approval.rule']._is_checked(model._name, name):
            return run()
        if getattr(getattr(model, name), '_api', None):
            records = model
        else:
            records, args = model.browse(args[0]), args[1:]
        records = records.with_env(records.env(context=kwargs.get('context') or {}))
        return records.env['om.pen.approval.rule']._start_method(records, name, args, run)

    checked_call_kw.om_pen_approval_check = True
    return checked_call_kw


dataset.call_kw = with_approval_check(dataset.call_kw)
api.call_kw = with_approval_check(api.call_kw, data_files=True)
