import logging

_logger = logging.getLogger(__name__)

STAT_RULES = (
    'om_account_followup_stat_by_partner_comp_rule',
    'om_account_followup_stat_comp_rule',
)
OLD_DOMAIN = "['|', ('company_id', '=', False), ('company_id', 'parent_of', company_ids)]"
# the statistics have a line per customer and company: a branch sees its own lines, a main company the lines
# of its branches too
NEW_DOMAIN = "[('company_id', 'child_of', company_ids)]"


def migrate(cr, version):
    """ Upgrade to 17.0.2.1.2: the follow-up statistics are per company. The rules are not updated by
    themselves (noupdate): only the ones still holding the previous domain are changed, a rule the customer
    adapted keeps its own domain. """
    if not version:
        return
    cr.execute("""
        UPDATE ir_rule rule
           SET domain_force = %(domain)s
          FROM ir_model_data data
         WHERE data.model = 'ir.rule'
           AND data.module = 'om_account_followup'
           AND data.name IN %(rules)s
           AND data.res_id = rule.id
           AND regexp_replace(rule.domain_force, '\\s', '', 'g') = %(old)s
     RETURNING rule.id
    """, {'domain': NEW_DOMAIN, 'rules': STAT_RULES, 'old': OLD_DOMAIN.replace(' ', '')})
    _logger.info("om_account_followup: the follow-up statistics rules %s now follow the companies of the lines",
                 [rule_id for rule_id, in cr.fetchall()])
