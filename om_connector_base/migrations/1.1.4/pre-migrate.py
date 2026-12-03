from odoo.tools.sql import column_exists, create_column, table_exists


def migrate(cr, version):
    _fiscal_rules_override(cr)


def _fiscal_rules_override(cr):
    """ The fiscal rules made before "Override the Customer's Position" keep working as they did: they apply
    also to the customers who have a fiscal position of their own. New rules keep the customer's position
    unless this option is set. Done when the column is added, so run again it changes nothing. """
    if not table_exists(cr, 'om_connector_fiscal_rule') \
            or column_exists(cr, 'om_connector_fiscal_rule', 'override_partner'):
        return
    create_column(cr, 'om_connector_fiscal_rule', 'override_partner', 'bool')
    cr.execute("UPDATE om_connector_fiscal_rule SET override_partner = TRUE")
