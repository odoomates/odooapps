{
    'name': 'SEPA Credit Transfer',
    'version': '19.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'SEPA credit transfer files, ISO 20022 pain.001, XML bank file from batch payments, '
               'vendor payments, IBAN BIC checks, SEPA Instant',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['account', 'base_iban', 'om_account_batch_payment'],
    'data': [
        'data/account_payment_method_data.xml',
        'views/account_journal_views.xml',
        'views/account_batch_payment_views.xml',
        'views/account_payment_views.xml',
    ],
}
