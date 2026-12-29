import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

# (account type the sections add up already, xml id of the type that goes with it)
ADDED_TYPES = [
    ('equity', 'data_account_type_retained_earnings'),
    ('expense', 'data_account_type_other_expenses'),
]


def migrate(cr, version):
    """ The accounts of the added types: Retained Earnings go with Equity, and Other Expenses with Expenses.

    The Balance Sheet and the Profit and Loss of the module get the types from its data. The sections made or
    adapted by the customer get them here, unless their report already counts these accounts elsewhere.
    """
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    for known_type, xml_id in ADDED_TYPES:
        added = env.ref('accounting_pdf_reports.' + xml_id, raise_if_not_found=False)
        if added:
            _add_type(env, known_type, added)


def _add_type(env, known_type, added):
    sections = env['account.financial.report'].search([
        ('type', '=', 'account_type'), ('account_type_ids.type', '=', known_type),
    ]).filtered(lambda report: added not in report.account_type_ids)
    to_change = env['account.financial.report']
    for section in sections:
        root = section
        while root.parent_id:
            root = root.parent_id
        counted = root._get_children_by_order().filtered(lambda report: (
            report.type == 'account_type' and added in report.account_type_ids
            or report.type == 'accounts' and added.type in report.account_ids.mapped('account_type')))
        if counted:
            _logger.info('accounting_pdf_reports: the section %s (id %s) is left as it is, its report already counts '
                         'the accounts of type %s', section.name, section.id, added.type)
        else:
            to_change += section
    to_change.account_type_ids += added
