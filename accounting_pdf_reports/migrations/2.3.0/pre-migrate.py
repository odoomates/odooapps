import logging

from odoo.tools.sql import column_exists, table_exists

_logger = logging.getLogger(__name__)

ASSETS = {'asset_receivable', 'asset_cash', 'asset_current', 'asset_non_current', 'asset_prepayments', 'asset_fixed'}
INCOME = {'income', 'income_other'}
EXPENSES = {'expense', 'expense_other', 'expense_depreciation', 'expense_direct_cost'}
# the sections whose types the data of the module only added to: the types a customer added stayed on every update
STANDARD_TYPES = {
    'account_financial_report_assets0': ASSETS,
    'account_financial_report_income0': INCOME,
    'account_financial_report_expense0': EXPENSES,
}
# (type the sections add up already, type of Odoo 20 that goes with it, unknown to the module before 2.2.22)
ADDED_TYPES = [('equity', 'equity_retained'), ('expense', 'expense_other')]


def migrate(cr, version):
    """ The sections by account type choose their accounts with a filter: account.account.type is removed.

    The types of each section become the filter of the same accounts. The standard sections get the filter of the
    module from its data, unless a customer added types to them: these keep their own.
    """
    if not version or not table_exists(cr, 'account_account_financial_report_type'):
        return
    if not column_exists(cr, 'account_financial_report', 'account_domain'):
        cr.execute("ALTER TABLE account_financial_report ADD COLUMN account_domain varchar")

    cr.execute("""
        SELECT rel.report_id, array_agg(DISTINCT account_type.type)
          FROM account_account_financial_report_type rel
          JOIN account_account_type account_type ON account_type.id = rel.account_type_id
          JOIN account_financial_report report ON report.id = rel.report_id
         WHERE report.type = 'account_type' AND account_type.type IS NOT NULL
      GROUP BY rel.report_id
    """)
    types_by_section = {section_id: set(types) for section_id, types in cr.fetchall()}
    if [int(part) for part in version.split('.')[-3:]] < [2, 2, 22]:
        _add_types(cr, types_by_section)

    cr.execute("""
        SELECT res_id, name FROM ir_model_data
         WHERE module = 'accounting_pdf_reports' AND model = 'account.financial.report' AND name IN %s
           AND noupdate IS NOT TRUE
    """, [tuple(STANDARD_TYPES)])
    for section_id, name in cr.fetchall():
        standard = STANDARD_TYPES[name]
        if types_by_section.get(section_id, set()) - standard:
            types_by_section[section_id] |= standard
            cr.execute("UPDATE ir_model_data SET noupdate = true"
                       " WHERE module = 'accounting_pdf_reports' AND name = %s", [name])
            _logger.info('accounting_pdf_reports: the section %s keeps the account types added to it', name)

    for section_id, types in types_by_section.items():
        cr.execute("UPDATE account_financial_report SET account_domain = %s WHERE id = %s AND account_domain IS NULL",
                   [repr([('account_type', 'in', sorted(types))]), section_id])


def _add_types(cr, types_by_section):
    """ The accounts of the types the module did not know go where the ones of the known type are, unless the report
    counts them already """
    cr.execute("SELECT id, parent_id FROM account_financial_report")
    parents = dict(cr.fetchall())
    cr.execute("""
        SELECT rel.report_line_id, array_agg(DISTINCT account.account_type)
          FROM account_account_financial_report rel
          JOIN account_account account ON account.id = rel.account_id
          JOIN account_financial_report report ON report.id = rel.report_line_id AND report.type = 'accounts'
      GROUP BY rel.report_line_id
    """)
    listed_types = {section_id: set(types) for section_id, types in cr.fetchall()}

    def root(section_id):
        while parents.get(section_id):
            section_id = parents[section_id]
        return section_id

    for known, added in ADDED_TYPES:
        counted = {root(section_id) for types in (types_by_section, listed_types)
                   for section_id, section_types in types.items() if added in section_types}
        for section_id, types in types_by_section.items():
            if known in types and root(section_id) not in counted:
                types.add(added)
