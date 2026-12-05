{
    'name': 'Saudi Arabia - Withholding Tax',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Saudi withholding tax: monthly WHT return per payee and category, annual statement, certificates '
               'to non-resident payees, treaty (DTA) rates, checks and late payment fine estimate',
    'description': 'Withholding tax of Saudi Arabia on top of the withholding taxes of the Saudi localization: the '
                   'monthly return per payee and category from the payments of the month (due the 10th of the next '
                   'month), the payment to ZATCA and an estimate of the late payment fine, the annual statement, '
                   'certificates for the non-resident payees in Arabic and English, reduced treaty rates with the '
                   'tax residency certificate of the payee, and checks of the payees and taxes of the month.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['sa'],
    'depends': ['om_l10n_sa_reports'],
    'data': [
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'views/wht_treaty_views.xml',
        'views/wht_return_views.xml',
        'views/wht_annual_views.xml',
        'views/wht_certificate_views.xml',
        'report/wht_certificate_report.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
}
