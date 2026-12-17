{
    'name': 'Hungary - Tax Depreciation',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Tax depreciation of the Hungarian corporate tax act asset by asset next to the book depreciation: '
               'rates of '
               'annexes 1 and 2, day by day, disposals and the increase and decrease of the profit before tax',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['hu'],
    'depends': ['om_account_asset', 'om_l10n_hu_vat'],
    'data': [
        'security/ir.access.csv',
        'data/asset_class_data.xml',
        'views/tax_depreciation_views.xml',
        'views/menu.xml',
    ],
}
