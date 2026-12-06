{
    'name': 'Saudi Arabia - VAT Return',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Saudi VAT return records in the current ZATCA layout (Amount, Adjustment, VAT Amount, box 1.2), '
               'adjustments, corrections, checks before filing, Excel and PDF working papers, VAT audit listing',
    'description': 'The VAT return of Saudi Arabia per company and period (monthly or quarterly): the figures of the '
                   'tax grids of the Saudi localization in the layout of the ZATCA form with the Amount, Adjustment '
                   'and VAT Amount columns, credit and debit notes of filed periods moved to the Adjustment column, '
                   'adjustments with their reason, corrections of earlier periods (box 14), the credit carried '
                   'forward (box 15), checks of the documents of the period, draft and filed with the ZATCA '
                   'reference, the tax closing, Excel and PDF of the return and a sales and purchase listing for '
                   'a VAT audit. Built on the shared Tax Return frame and GCC - Accounting Base modules: this module '
                   'gives the boxes of the ZATCA form, the corrections of box 14, the credit of box 15 and the Saudi '
                   'checks.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['sa'],
    'depends': ['om_l10n_sa_reports', 'om_account_tax_return'],
    'data': [
        'security/ir.access.csv',
        'data/res_partner_category_data.xml',
        'views/vat_return_views.xml',
        'wizard/vat_audit_listing_views.xml',
        'report/vat_return_report.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
}
