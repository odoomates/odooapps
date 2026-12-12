{
    'name': 'Kenya - Income Tax Withholding',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Income tax withholding of Kenya: professional, management and training fees, contractual fees, '
               'rent, residential rent and non-residents, withheld on payment, register and iTax withholding sheet',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ke'],
    'depends': ['l10n_ke', 'l10n_account_withholding_tax'],
    'data': [
        'security/ir.access.csv',
        'views/wht_views.xml',
        'views/menu.xml',
    ],
}
