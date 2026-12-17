""" The accounting workflows offered among the templates of Automation Studio. Each builder gives the name, the
description and the chart of a template, drawn with the helpers of the generic templates. """
from odoo.addons.om_automation_studio.tools.templates import activity, chain, e, n

BILL = [('move_type', '=', 'in_invoice')]
INVOICE = [('move_type', '=', 'out_invoice')]
UNPAID = [('payment_state', 'in', ['not_paid', 'partial'])]
PAID = [('payment_state', 'in', ['paid', 'in_payment', 'reversed'])]
CREATOR = {'mode': 'field', 'field': 'create_uid'}
SALESPERSON = {'mode': 'field', 'field': 'invoice_user_id'}


def _manager(env):
    """ The administrator, to be replaced by the accounting manager of the company in the designer. """
    admin = env.ref('base.user_admin', raise_if_not_found=False)
    return {'mode': 'user', 'id': admin.id if admin else env.uid}


def bill_due_soon(env):
    nodes = [
        n('start', 'start', 0, 0, env._("3 days before the due date"), trigger='date', date_field='invoice_date_due',
          amount=3, unit='days', direction='before', domain=repr(BILL + [('state', '=', 'posted')] + UNPAID),
          policy='single', stop_domain=repr(PAID)),
        activity(env, 'pay', 1, 0, env._("Pay the bill"), CREATOR,
                 env._("Pay {{ object.display_name }}, due on {{ format_date(object.invoice_date_due) }}")),
        n('end', 'end', 2, 0, ''),
    ]
    return (env._("Bills: Due Soon"),
            env._("Three days before the due date of a posted vendor bill not paid yet, an activity to pay it."),
            {'nodes': nodes, 'edges': chain(nodes)})


def bill_left_in_draft(env):
    nodes = [
        n('start', 'start', 0, 0, env._("3 days in draft"), trigger='date', date_field='create_date', amount=3,
          unit='days', direction='after', domain=repr(BILL + [('state', '=', 'draft')]), policy='single',
          stop_domain=repr([('state', '!=', 'draft')])),
        activity(env, 'check', 1, 0, env._("Check and post"), CREATOR,
                 env._("Check and post {{ object.display_name }}, still in draft")),
        n('end', 'end', 2, 0, ''),
    ]
    return (env._("Bills: Left in Draft"),
            env._("A vendor bill still in draft 3 days after it was created: an activity to check and post it."),
            {'nodes': nodes, 'edges': chain(nodes)})


def bill_without_reference(env):
    nodes = [
        n('start', 'start', 0, 0, env._("Posted without reference"), trigger='change', fields=['state'],
          domain=repr(BILL + [('state', '=', 'posted'), ('ref', '=', False)]), becomes=True, policy='single'),
        n('note', 'note', 1, 0, env._("Note"),
          body=env._("Posted without the reference of the vendor: add it, so that a bill entered twice is found.")),
        activity(env, 'add', 2, 0, env._("Add the reference"), CREATOR,
                 env._("Add the vendor reference of {{ object.display_name }}")),
        n('end', 'end', 3, 0, ''),
    ]
    return (env._("Bills: Posted Without Vendor Reference"),
            env._("A vendor bill posted without the reference of the vendor: a note and an activity to add it, so "
              "that the duplicates are found."),
            {'nodes': nodes, 'edges': chain(nodes)})


def invoice_not_sent(env):
    start = n('start', 'start', 0, 0, env._("Invoice posted"), trigger='change', fields=['state'],
              domain=repr(INVOICE + [('state', '=', 'posted')]), becomes=True, policy='single')
    wait = n('wait', 'wait', 1, 0, env._("1 day later"), mode='duration', amount=1, unit='days')
    check = n('sent', 'condition', 2, 0, env._("Not sent yet?"),
              domain=repr([('is_move_sent', '=', False), ('state', '=', 'posted')]))
    send = activity(env, 'send', 3, -1, env._("Send it"), SALESPERSON,
                    env._("Send {{ object.display_name }} to the customer"))
    end = n('end', 'end', 4, 0, '')
    edges = chain([start, wait, check]) + [e('sent', 'yes', 'send'), e('sent', 'no', 'end'), e('send', 'out', 'end')]
    return (env._("Invoices: Posted but Not Sent"),
            env._("A customer invoice posted and still not sent the next day: an activity for the salesperson to "
              "send it."),
            {'nodes': [start, wait, check, send, end], 'edges': edges})


def invoice_large(env):
    nodes = [
        n('start', 'start', 0, 0, env._("Large invoice posted"), trigger='change', fields=['state'],
          domain=repr(INVOICE + [('state', '=', 'posted'), ('amount_total_signed', '>=', 10000)]), becomes=True,
          policy='single'),
        activity(env, 'follow', 1, 0, env._("Follow its payment"), _manager(env),
                 env._("{{ object.display_name }} of {{ format_amount(object.amount_total, object.currency_id) }} "
                       "posted: follow its payment")),
        n('end', 'end', 2, 0, ''),
    ]
    return (env._("Invoices: Large Amount Posted"),
            env._("A customer invoice of 10,000 or more is posted: an activity for the accounting manager to follow "
              "its payment. Choose the manager and the amount in the designer."),
            {'nodes': nodes, 'edges': chain(nodes)})


def payment_left_in_draft(env):
    nodes = [
        n('start', 'start', 0, 0, env._("2 days in draft"), trigger='date', date_field='create_date', amount=2,
          unit='days', direction='after', domain=repr([('state', '=', 'draft')]), policy='single',
          stop_domain=repr([('state', '!=', 'draft')])),
        activity(env, 'confirm', 1, 0, env._("Confirm or cancel"), CREATOR,
                 env._("Confirm or cancel {{ object.display_name }}, still in draft")),
        n('end', 'end', 2, 0, ''),
    ]
    return (env._("Payments: Left in Draft"),
            env._("A payment still in draft 2 days after it was created: an activity to confirm or cancel it."),
            {'nodes': nodes, 'edges': chain(nodes)})


def cheque_maturing(env):
    nodes = [
        n('start', 'start', 0, 0, env._("1 day before the cheque date"), trigger='date', date_field='cheque_date',
          amount=1, unit='days', direction='before',
          domain=repr([('pdc_type', '=', 'receive'), ('state', '=', 'registered')]), policy='single',
          stop_domain=repr([('state', '!=', 'registered')])),
        activity(env, 'deposit', 1, 0, env._("Deposit it"), CREATOR,
                 env._("Deposit the cheque {{ object.display_name }}, dated {{ format_date(object.cheque_date) }}")),
        n('end', 'end', 2, 0, ''),
    ]
    return (env._("Post-dated Cheques: Maturing"),
            env._("The day before the date of a cheque received and registered: an activity to deposit it."),
            {'nodes': nodes, 'edges': chain(nodes)})


def cheque_bounced(env):
    start = n('start', 'start', 0, 0, env._("Cheque bounced"), trigger='change', fields=['state'],
              domain=repr([('state', '=', 'bounced')]), becomes=True, policy='single')
    call = activity(env, 'call', 1, 0, env._("Call the partner"), CREATOR,
                    env._("Call {{ object.partner_id.name }} about the bounced cheque {{ object.display_name }}"),
                    kind='call')
    wait = n('wait', 'wait', 2, 0, env._("3 days later"), mode='duration', amount=3, unit='days')
    check = n('open', 'condition', 3, 0, env._("Still bounced?"), domain=repr([('state', '=', 'bounced')]))
    escalate = activity(env, 'escalate', 4, -1, env._("Tell the manager"), _manager(env),
                        env._("The bounced cheque {{ object.display_name }} is still not settled"))
    end = n('end', 'end', 5, 0, '')
    edges = chain([start, call, wait, check]) + [e('open', 'yes', 'escalate'), e('open', 'no', 'end'),
                                                 e('escalate', 'out', 'end')]
    return (env._("Post-dated Cheques: Bounced"),
            env._("A cheque bounces: a call to the partner, then, 3 days later and still not settled, an activity for "
              "the accounting manager."),
            {'nodes': [start, call, wait, check, escalate, end], 'edges': edges})


# key, model, builder: a template is offered once its model is installed
TEMPLATES = [
    ('bill_due_soon', 'account.move', bill_due_soon),
    ('bill_left_in_draft', 'account.move', bill_left_in_draft),
    ('bill_without_reference', 'account.move', bill_without_reference),
    ('invoice_not_sent', 'account.move', invoice_not_sent),
    ('invoice_large', 'account.move', invoice_large),
    ('payment_left_in_draft', 'account.payment', payment_left_in_draft),
    ('cheque_maturing', 'account.pdc', cheque_maturing),
    ('cheque_bounced', 'account.pdc', cheque_bounced),
]
