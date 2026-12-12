{
    'name': 'Kenya - Capital Allowances',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Capital allowances of the Second Schedule asset by asset next to the book depreciation of Odoo Mates '
               'assets: classes and rates, first year rates, straight line on cost, balancing deductions and charges',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ke'],
    'depends': ['om_account_asset', 'l10n_ke'],
    'data': [
        'security/ir.access.csv',
        'data/allowance_class_data.xml',
        'views/allowance_views.xml',
        'views/menu.xml',
    ],
}
