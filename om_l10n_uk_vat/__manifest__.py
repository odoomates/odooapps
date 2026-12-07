{
    'name': 'United Kingdom - VAT Return',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'UK VAT return (9 boxes) from the UK tax report: VAT periods and staggers, rounding as HMRC asks, '
               'Flat Rate Scheme, checks before filing, bridging file for MTD software, Excel and PDF, filing with '
               'the HMRC receipt and the Tax Closing',
    'description': 'The UK VAT return (VAT100) per company and VAT period: the 9 boxes from the tax report of the UK '
                   'localization with the journal items behind each box, boxes 1 to 5 in pounds and pence and 6 to 9 '
                   'in whole pounds, the Flat Rate Scheme as a company option, adjustments and figures changed by '
                   'hand kept on recompute, checks of the period (VAT number, drafts, Northern Ireland boxes, cash '
                   'accounting taxes, corrections above the VAT652 limit), a CSV file for the bridging software of '
                   'your choice (a digital link under VAT Notice 700/22), Excel and PDF working papers, and the filing '
                   'with the HMRC receipt followed by the Tax Closing. Built on the shared Tax Returns module.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['gb'],
    'depends': ['l10n_uk', 'om_account_tax_return'],
    'data': [
        'security/ir.access.csv',
        'views/vat_return_views.xml',
        'views/res_config_settings_views.xml',
        'report/vat_return_report.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
