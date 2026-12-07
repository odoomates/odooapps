{
    'name': 'Pakistan - Tax Depreciation (Third Schedule)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Income Tax Ordinance 2001 depreciation asset by asset next to the book depreciation of Odoo Mates '
               'assets: Third Schedule rates on written down value, initial allowance, first year allowance, '
               'amortisation of intangibles and pre-commencement expenditure, tax gain or loss on disposal and '
               'deferred tax',
    'description': 'Keep the tax depreciation of the Income Tax Ordinance, 2001 as a register beside the books: '
                   'classes of the Third Schedule with their rates, one register per tax year (July to June, or a '
                   'special tax year) built asset by asset from the assets (date put to use, cost, disposals) plus '
                   'manual lines, initial allowance (section 23) and first year allowance (section 23B) in the '
                   'year the asset is put to use, depreciation on the written down value (section 22), no '
                   'depreciation in the year of disposal and the gain or loss against the written down value '
                   '(section 22(8)), the cost cap of passenger vehicles (section 22(13)) with the consideration '
                   'scaled down (section 22(10)), business use proportion, amortisation of intangibles (section '
                   '24) and pre-commencement expenditure (section 25), the comparison with the book depreciation, '
                   'deferred tax at a chosen rate (figures and an optional draft journal entry), a schedule by class '
                   'and the lock of a tax year. Nothing of the tax register is booked in the ledger.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['pk'],
    'depends': ['om_account_asset', 'l10n_pk'],
    'data': [
        'security/ir.access.csv',
        'data/asset_class_data.xml',
        'views/asset_class_views.xml',
        'views/account_asset_views.xml',
        'views/tax_year_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
