{
    'name': 'United Kingdom - Bacs Payment Files',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'Bacs Standard 18 files from vendor batch payments (Bacs Direct Credit and Faster Payments), sort '
               'code and account number checks, and sort code values for the bank file layouts',
    'description': """
Pay UK vendors from Odoo with a Bacs Standard 18 file: a "Bacs Direct Credit" payment method on the bank journals
with the Service User Number (SUN) of the company, batch payments that write the Standard 18 file (labels, one
credit record per payment in pence, the contra record and the totals) for upload to the bank or bureau, the
processing day moved to the next working day, and every problem the bank would reject listed before the payments
are posted: 6-digit sort code and 8-digit account number (or a GB IBAN), GBP only, names in the Bacs character set,
amount limits.

The bank file layouts of the batch payments (CSV and Excel for the bank portals) also get the sort code and the
8-digit account number as values, for the bulk payment files of NatWest Bankline, HSBCnet and other portals.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['gb'],
    'depends': ['om_account_batch_payment', 'l10n_uk'],
    'data': [
        'data/account_payment_method_data.xml',
        'views/account_journal_views.xml',
        'views/account_batch_payment_views.xml',
    ],
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': False,
}
