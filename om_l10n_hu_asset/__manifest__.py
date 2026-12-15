{
    'name': 'Hungary - Tax Depreciation',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Tax depreciation of the Hungarian corporate tax act asset by asset next to the book depreciation: rates of '
               'annexes 1 and 2, day by day, disposals and the increase and decrease of the profit before tax',
    'description': 'A register of the tax depreciation next to the books of Odoo Mates assets: the rates of annexes 1 and 2 '
                   'of Act LXXXI of 1996 on the cost, in proportion to the days, or the book depreciation where it is '
                   'accepted; the registered value of the assets disposed of; the items that increase (section 8) and '
                   'decrease (section 7) the profit before tax. Nothing is booked in the ledger.',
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
    'installable': True,
    'application': False,
}
