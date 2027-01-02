from odoo.exceptions import UserError


def _record_ids(args):
    """ The ids a call is made on: None without any, False when they are not plain ids. """
    ids = args[0] if args else None
    if not ids:
        return None
    if isinstance(ids, int) and not isinstance(ids, bool):
        return [ids]
    if isinstance(ids, (list, tuple)) and all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        return list(ids)
    return False


def gated_call(env, model, method, args, context, proceed, clicked=True):
    """ Call ``proceed(args)`` for the records the workflows let through.

    :param clicked: a click also starts the workflows without approval
    """
    # every database of the server comes here, installed or not
    if 'om.workflow' not in env:
        return proceed(args)
    Workflow = env['om.workflow'].with_context(**(context or {}))
    if (model, method) not in Workflow._button_workflows():
        return proceed(args)
    ids = _record_ids(args)
    if ids is False:
        raise UserError(Workflow.env._("This button needs the ids of its records."))
    gate = ids and Workflow._button_gate(model, method, ids, clicked=clicked)
    if not gate:
        return proceed(args)
    allowed, messages = gate
    action = proceed([allowed, *args[1:]]) if allowed else False
    return {
        'type': 'ir.actions.client',
        'tag': 'display_notification',
        'params': {
            'title': Workflow.env._("Waiting for approval"),
            'message': "\n".join(messages),
            'type': 'warning',
            'sticky': False,
            # the form shows the approval it waits for at once
            'next': action if isinstance(action, dict) else {'type': 'ir.actions.client', 'tag': 'soft_reload'},
        },
    }
