{
    'name': 'India - Income-tax Depreciation (Block of Assets)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Income-tax Act depreciation by block of assets next to the Companies Act depreciation of Odoo Mates '
               'assets: WDV rates, half rate under 180 days, sales, short-term capital gain, additional '
               'depreciation, deferred tax and the Form 3CD clause 18 chart',
    'description': 'Keep the depreciation allowed by the Income-tax Act as a register beside the books: blocks of '
                   'assets with their written down value rates, one register per financial year (April to March) '
                   'built from the assets (put-to-use date, cost, sales) plus manual lines, opening WDV, additions '
                   'used 180 days or more or less (half rate), moneys payable on sales, short-term capital gain or '
                   'loss when a block goes negative or ceases, additional depreciation with the balance carried to '
                   'the next year, the comparison with the Companies Act depreciation, deferred tax at a chosen rate '
                   '(figures and an optional journal entry), the Form 3CD clause 18 depreciation chart in Excel and '
                   'the lock of a financial year. Nothing of the tax register is booked in the ledger.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['in'],
    'depends': ['om_account_asset', 'l10n_in'],
    'data': [
        'security/ir.access.csv',
        'data/asset_block_data.xml',
        'views/asset_block_views.xml',
        'views/account_asset_views.xml',
        'views/tax_year_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'auto_install': False,
}
