{
    'name': 'United Kingdom - Bank Statement Import',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'Import the CSV and Excel statements of Barclays, Lloyds, NatWest, Starling, Monzo, Revolut Business, '
               'Wise and other UK banks',
    'description': """
Import the statements downloaded from the online banking of the UK banks, in CSV or Excel, as they come: Barclays,
Lloyds, NatWest, Starling, Monzo, Revolut Business and Wise are recognised by the columns of their exports, and the
other UK statements with a GB IBAN or pounds above the table and a balance column are read too.

Debits and credits are signed, the other party and the reference are kept, Revolut fees are taken off and its
pending payments left out, the currency of multi-currency accounts comes from the file, the sort code and account
number (or GB IBAN) of the file picks the journal, the balances are checked and the transactions already imported
are skipped.

Installed by itself with the bank statement import on a database with a UK company. Built on the bank table reader
of the statement import: this module adds the UK banks.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['gb'],
    'depends': ['om_account_bank_statement_import', 'l10n_uk'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': True,
    'images': ['static/description/banner.gif'],
}
