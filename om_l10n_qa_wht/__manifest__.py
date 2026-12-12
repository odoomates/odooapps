{
    'name': 'Qatar - Withholding Tax',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Qatar withholding tax on payments to non-residents: royalties, technical fees, interest, '
               'commissions, brokerage, directors\' and attendance fees, services; monthly statement, register and '
               'reconciliation to the withholding tax payable account',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['qa'],
    'depends': ['l10n_qa', 'l10n_account_withholding_tax'],
    'data': [
        'security/ir.access.csv',
        'views/account_tax_views.xml',
        'views/wht_register_views.xml',
        'views/wht_statement_views.xml',
        'views/menu.xml',
    ],
}
