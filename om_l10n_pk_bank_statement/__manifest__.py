{
    'name': 'Pakistan - Bank Statement Import',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'Import the Excel and CSV statements of HBL, UBL, MCB, Meezan, Allied Bank, Bank Alfalah and other '
               'Pakistani banks',
    'description': """
Import the statements downloaded from the online banking of the Pakistani banks, in Excel (.xls, .xlsx), CSV or
text, as they come: Habib Bank (HBL), United Bank (UBL), MCB Bank, Meezan Bank, Allied Bank (myABL), Bank Alfalah,
Standard Chartered Pakistan, Faysal Bank and the other banks whose tables have the usual column names.

The table is found below the rows about the account, the summary below it is left out, debits and credits or
amounts with Dr/Cr are signed, the IBAN or the account number of the file picks the journal (also when the bank
masks it), the opening and closing balances are taken from the file and checked, the transactions already
imported are skipped, and the other party, the reference and the cheque number of transfers (IBFT, Raast, RTGS,
1LINK) and cheques are read from the narration.

Installed by itself with the bank statement import on a database with a Pakistani company. Built on the bank table
reader of the statement import: this module adds the Pakistani banks and the narration of their transfers and
cheques. The layouts are not confirmed by samples published by the banks yet.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['pk'],
    'depends': ['om_account_bank_statement_import', 'l10n_pk'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': ['om_account_bank_statement_import', 'l10n_pk'],
    'images': ['static/description/banner.gif'],
}
