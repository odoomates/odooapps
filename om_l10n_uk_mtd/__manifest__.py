{
    'name': 'United Kingdom - MTD VAT Submission (your own HMRC app)',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'Submit UK VAT returns to HMRC under Making Tax Digital with your own HMRC developer '
               'credentials: obligations, submission, view return, liabilities and payments, fraud prevention '
               'headers, sandbox and production',
    'description': 'Direct Making Tax Digital submission of the UK VAT returns of om_l10n_uk_vat through the HMRC '
                   'VAT (MTD) API, with the HMRC application that you register yourself on the HMRC Developer Hub: '
                   'OAuth 2.0 connection with refresh, VAT obligations, submission with the legal declaration and '
                   'the HMRC receipt, view of a submitted return, liabilities and payments, and the fraud '
                   'prevention headers of a web application via server. No credentials of Odoo Mates are used.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['gb'],
    'depends': ['om_l10n_uk_vat'],
    'external_dependencies': {'python': ['requests', 'cryptography']},
    'data': [
        'security/ir.access.csv',
        'views/connection_views.xml',
        'views/obligation_views.xml',
        'views/liability_views.xml',
        'views/vat_return_views.xml',
        'views/res_config_settings_views.xml',
        'views/templates.xml',
        'wizard/submit_wizard_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
