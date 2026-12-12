{
    'name': 'Chile - Tax Depreciation',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Tax depreciation register of Chile next to the book depreciation: SII useful lives, accelerated '
               'depreciation (one third, one tenth) and instant depreciation of the Pro Pyme regime',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['cl'],
    'depends': ['om_account_asset', 'l10n_cl'],
    'data': [
        'security/ir.access.csv',
        'data/asset_class_data.xml',
        'views/tax_depreciation_views.xml',
        'views/menu.xml',
    ],
}
