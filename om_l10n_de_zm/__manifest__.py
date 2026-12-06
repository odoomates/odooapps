{
    'name': 'Germany - EC Sales List (Zusammenfassende Meldung)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'German EC sales list (Zusammenfassende Meldung) from the German tax grids: supplies, services and '
               'triangular transactions per customer VAT ID, monthly or quarterly, checks, PDF and the CSV file for '
               'the BZSt online portal',
    'description': 'The Zusammenfassende Meldung of § 18a UStG per month or quarter: the intra-Community supplies '
                   '(L), the other services of § 3a (2) UStG (S) and the triangular transactions (D) of the period, '
                   'read from the grids 41, 21 and 42 of the German tax report and grouped per customer VAT ID, in '
                   'whole euros, credit notes negative, the due date on the 25th day after the period, adjustments '
                   'and figures changed by hand kept on recompute, checks of the VAT IDs, of the 50,000 EUR limit '
                   'for quarterly filing and of the totals against the VAT advance return, a PDF and the CSV import '
                   'file of the BZSt online portal (ElsterOnline). Built on the shared Tax Returns module.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['de'],
    'depends': ['l10n_de', 'om_account_tax_return', 'om_l10n_de_reports'],
    'data': [
        'security/ir.access.csv',
        'report/zm_report.xml',
        'views/zm_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
