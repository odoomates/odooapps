from odoo import api, fields, SUPERUSER_ID


def migrate(cr, version):
    """ Upgrade to 16.0.1.7.3: the depreciation entries are generated every day, so a line is booked the day
    after it is due. Only a scheduled action still on the old interval of one month is changed; one the customer
    set differently stays as it is. Its next run, up to a month away, is brought forward to now. """
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    cron = env.ref('om_account_asset.account_asset_cron', raise_if_not_found=False)
    if cron and cron.interval_number == 1 and cron.interval_type == 'months':
        now = fields.Datetime.now()
        cron.write({'interval_type': 'days', 'nextcall': min(cron.nextcall, now) if cron.nextcall else now})
