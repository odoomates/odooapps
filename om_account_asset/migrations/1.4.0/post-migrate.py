from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """ Upgrade to 1.4.0: a year of the degressive method is a fiscal year of the company. It used to be twelve
    months from the start of the depreciation.

    Nothing is recomputed: the accountant decides when. A note on each running degressive asset says how to
    compute its lines not posted yet the new way, or how to keep the twelve months. """
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    assets = env['account.asset.asset'].with_context(active_test=False).search([
        ('method', '=', 'degressive'),
        ('method_period', '<', 12),
        ('state', 'in', ('draft', 'open')),
    ])
    for asset in assets:
        asset.message_post(body=env._(
            'A year of the degressive method now starts on the first day of the fiscal year, no longer every twelve '
            'months from the start of the depreciation. Nothing was changed: press Compute Depreciation to compute '
            'the lines not posted yet this way. The posted lines stay as they are; what the current fiscal year has '
            'left is spread evenly over its remaining periods. A change of the depreciation of the asset, e.g. with '
            'Modify Depreciation, also computes the lines again. To keep years of twelve months from the asset '
            'date, set Degressive Year to that option.'), subtype_xmlid='mail.mt_note')
