{
    'name': 'SEPA Credit Transfer',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'SEPA credit transfer files, ISO 20022 pain.001, XML bank file from batch payments, '
               'vendor payments, IBAN BIC checks, SEPA Instant',
    'description': 'Pay your vendors by SEPA credit transfer: validate a batch payment and download the ISO 20022 '
                   'XML file (pain.001.001.03 or pain.001.001.09) to upload to your bank, with the IBAN, BIC, '
                   'currency and character set checked before anything is posted.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['account', 'om_account_batch_payment'],
    'data': [
        'data/account_payment_method_data.xml',
        'views/account_journal_views.xml',
        'views/account_batch_payment_views.xml',
        'views/account_payment_views.xml',
    ],
    'installable': True,
}
