from odoo import api, SUPERUSER_ID, _

DEGRESSIVE = ('degressive', 'degressive_then_linear')


def migrate(cr, version):
    """ Upgrade to 2.3.0: a year of the degressive method is a fiscal year of the company. It used to be twelve
    months from the start of the depreciation.

    Nothing is recomputed: the accountant decides when. A note on each running degressive asset says how to
    compute its entries not posted yet the new way, or how to keep the twelve months. """
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    assets = env['account.asset.asset'].with_context(active_test=False).search([
        ('method', 'in', DEGRESSIVE),
        ('method_time', '!=', 'rate'),
        ('method_period', '<', 12),
        ('state', 'in', ('draft', 'open', 'paused')),
    ])
    for asset in assets:
        asset.message_post(body=_(
            'A year of the degressive method now starts on the first day of the fiscal year, no longer every twelve '
            'months from the start of the depreciation. Nothing was changed: press Compute Depreciation to compute '
            'the entries not posted yet this way. The posted entries stay as they are; what the current fiscal '
            'year has left is spread evenly over its remaining periods. A pause, a change of value, a sale or a '
            'disposal also computes the entries again. To keep years of twelve months from the asset date, set '
            'Degressive Year to that option.'), subtype_xmlid='mail.mt_note')
