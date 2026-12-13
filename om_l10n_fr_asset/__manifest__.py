{
    'name': 'France - Derogatory Depreciation (Amortissement Dérogatoire)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'French amortissement dérogatoire for Odoo Mates assets: fiscal depreciation plan, degressive '
               'coefficients, dotations and reprises on accounts 145, 6872 and 7872, tableau des amortissements '
               'dérogatoires',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['fr'],
    'depends': ['om_account_asset', 'l10n_fr'],
    'data': [
        'security/ir.access.csv',
        'views/account_asset_views.xml',
        'views/derogatory_line_views.xml',
        'report/derogatory_report.xml',
        'wizard/asset_tax_addback_views.xml',
    ],
    'post_init_hook': '_post_init_hook',
}
