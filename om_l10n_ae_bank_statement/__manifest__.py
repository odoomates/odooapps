{
    'name': 'UAE - Bank Statement Import',
    'version': '20.0.1.0.2',
    'category': 'Accounting/Localizations',
    'summary': 'Import the Excel and CSV statements of Emirates NBD, ADCB, FAB, Mashreq, DIB, RAKBANK and other '
               'UAE banks',
    'description': """
Import the statements downloaded from the online banking of the UAE banks, in Excel (.xls, .xlsx), CSV or text,
as they come: Emirates NBD, Abu Dhabi Commercial Bank, First Abu Dhabi Bank, Mashreq, Dubai Islamic Bank, RAKBANK,
Commercial Bank of Dubai, Emirates Islamic and the other banks whose tables have the usual column names.

The table is found below the rows about the account, the summary below it is left out, debits and credits or
amounts with Dr/Cr are signed, the IBAN or the account number of the file picks the journal (also when the bank
masks it), the opening and closing balances are taken from the file and checked, the transactions already
imported are skipped, and the other party, the reference and the cheque number of transfers (IPI, Aani, UAEFTS,
remittances) and cheques are read from the narration.

Installed by itself with the bank statement import on a database with a UAE company. Built on the bank table
reader of the statement import and the GCC - Bank Statement Import Base module: this module adds the UAE banks and
the narration of their transfers and cheques.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['ae'],
    'depends': ['om_account_bank_statement_import', 'l10n_ae', 'om_l10n_gcc_bank_statement'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': ['om_account_bank_statement_import', 'l10n_ae'],
    'images': ['static/description/banner.gif'],
}
