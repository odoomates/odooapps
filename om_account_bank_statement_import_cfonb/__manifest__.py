{
    'name': 'France - CFONB 120 Bank Statement Import',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Import the CFONB 120 bank statements of the French banks',
    'description': """
Import the "relevé de compte CFONB 120" files of the French banks: several accounts and several days in one file,
each account matched to its journal by its RIB or its IBAN, the balances checked, the complements (05) kept in the
label and the notes, and the movements already imported skipped.

Installed by itself with the bank statement import on a database with the French localization.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['fr'],
    'depends': ['om_account_bank_statement_import', 'l10n_fr'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': True,
    'images': ['static/description/banner.gif'],
}
