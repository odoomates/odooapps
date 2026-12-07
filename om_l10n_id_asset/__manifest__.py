{
    'name': 'Indonesia - Fiscal Depreciation (PMK 72/2023)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Indonesian income tax depreciation next to the book depreciation of Odoo Mates assets: Kelompok 1-4 '
               'and buildings, straight line or declining balance, fiscal correction, deferred tax and the '
               'Lampiran 9 XML for Coretax',
    'description': 'Keep the depreciation allowed by the Indonesian income tax law (UU PPh art. 11 and 11A, PMK '
                   '72/2023) as a register beside the books: fiscal groups Kelompok 1 to 4, permanent and '
                   'non-permanent buildings with their useful lives and rates, straight line or declining balance '
                   'per asset, depreciation from the month of acquisition, the value left written off in the last '
                   'year, fiscal gain or loss on disposals, one register per tax year with the comparison to the '
                   'book depreciation (koreksi fiskal), deferred tax at a chosen rate (figures and an optional '
                   'journal entry) and the Lampiran 9 list of depreciation and amortization of the annual corporate '
                   'income tax return as Coretax XML or as the Excel template of the converter. Nothing of the '
                   'fiscal register is booked in the ledger.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['id'],
    'depends': ['om_account_asset', 'l10n_id'],
    'data': [
        'security/ir.access.csv',
        'data/asset_data.xml',
        'views/asset_group_views.xml',
        'views/account_asset_views.xml',
        'views/fiscal_year_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'auto_install': False,
}
