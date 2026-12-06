{
    'name': 'Saudi Arabia - Bank Statement Import',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Import the Excel and CSV statements of Al Rajhi, SNB, Riyad Bank, SAB, Alinma, BSF, ANB, Albilad, '
               'AlJazira and other Saudi banks, with Arabic or English columns',
    'description': """
Import the statements downloaded from the online banking of the Saudi banks, in Excel (.xls, .xlsx), CSV or text,
as they come: Al Rajhi Bank, the Saudi National Bank, Riyad Bank, Saudi Awwal Bank, Alinma Bank, Banque Saudi
Fransi, Arab National Bank, Bank Albilad, Bank AlJazira and the other banks whose tables have the usual column
names, in Arabic or in English.

The table is found below the rows about the account, the summary below it is left out, debits and credits or
signed amounts are read, the Gregorian date is taken when the file also has a Hijri one, the IBAN or the account
number of the file picks the journal (also when the bank masks it), the opening and closing balances are taken
from the file and checked, the transactions already imported are skipped, and the other party, the reference,
the SADAD bill number and the cheque number of SARIE transfers, instant payments, SADAD payments, cheques and card
settlements are read from the narration.

Installed by itself with the bank statement import on a database with a Saudi company. Built on the bank table
reader of the statement import and the GCC - Bank Statement Import Base module: this module adds the Saudi banks, the Hijri
dates and the narration of their transfers, SADAD payments and cheques.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['sa'],
    'depends': ['om_account_bank_statement_import', 'l10n_sa', 'om_l10n_gcc_bank_statement'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': ['om_account_bank_statement_import', 'l10n_sa'],
    'images': ['static/description/banner.gif'],
}
