{
    'name': 'Indonesia - Bank Statement Import',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Import the Excel and CSV statements of BCA, Mandiri, BRI, BNI and other Indonesian banks',
    'description': """
Import the statements (mutasi rekening, rekening koran) downloaded from the online banking of the Indonesian
banks, in Excel (.xls, .xlsx), CSV or text, as they come: BCA (KlikBCA Bisnis), Bank Mandiri (Kopra), BRI, BNI,
CIMB Niaga, BSI, PermataBank, Bank Danamon and the other banks whose tables have the usual column names, in
Indonesian or English.

The table is found below the rows about the account, the summary below it (Saldo Awal, Mutasi Kredit, Mutasi
Debet, Saldo Akhir) is left out, amounts written 1.500.000,00 or 1,500,000.00 are read, debits and credits or
amounts with D/K, DB/CR are signed, dates without their year take the year of the period, pending transactions
are left for the next statement, the account number of the file picks the journal (also when the bank masks it),
the opening and closing balances are taken from the file and checked, the transactions already imported are
skipped, and the other party and the reference of transfers (BI-FAST, SKN, RTGS, e-banking) are read from the
description. MT940 files of the banks are read by the MT940 format of the statement import.

Installed by itself with the bank statement import on a database with an Indonesian company. Built on the bank
table reader of the statement import: this module adds the Indonesian banks, their way of writing amounts and
dates, and the narration of their transfers. The layouts are not confirmed by samples published by the banks yet.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['id'],
    'depends': ['om_account_bank_statement_import', 'l10n_id'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': ['om_account_bank_statement_import', 'l10n_id'],
    'images': ['static/description/banner.gif'],
}
