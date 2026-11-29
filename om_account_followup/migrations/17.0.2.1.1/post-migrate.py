from odoo import SUPERUSER_ID, api

RULES = (
    'om_account_followup.om_account_followup_comp_rule',
    'om_account_followup.om_account_followup_stat_by_partner_comp_rule',
    'om_account_followup.om_account_followup_stat_comp_rule',
)


def migrate(cr, version):
    """ Upgrade to 17.0.2.1.1: the branches use the follow-up plans and statistics of their main company, so the users
    of a branch see the records of its main company. The rules are not updated by themselves (noupdate). """
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    for xmlid in RULES:
        rule = env.ref(xmlid, raise_if_not_found=False)
        if rule:
            rule.domain_force = "['|', ('company_id', '=', False), ('company_id', 'parent_of', company_ids)]"
