def migrate(cr, version):
    """ The tables of account.account.type: Odoo does not drop the ones of a model the code no longer has """
    cr.execute("DROP TABLE IF EXISTS account_account_financial_report_type")
    cr.execute("DROP TABLE IF EXISTS account_account_type")
