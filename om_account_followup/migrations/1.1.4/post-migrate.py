from odoo import SUPERUSER_ID, api

RULES = (
    'om_account_followup.om_account_followup_stat_by_partner_comp_rule',
    'om_account_followup.om_account_followup_stat_comp_rule',
)


def migrate(cr, version):
    """ Upgrade to 1.1.4: the follow-up statistics have one line per customer and company, so the users see the
    lines of their companies and of their branches. The rules are not updated by themselves (noupdate). """
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    for xmlid in RULES:
        rule = env.ref(xmlid, raise_if_not_found=False)
        if rule:
            rule.domain_force = "[('company_id', 'child_of', company_ids)]"
