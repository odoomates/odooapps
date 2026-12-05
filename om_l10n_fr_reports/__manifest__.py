{
    'name': 'France - Financial Statements (Bilan, Compte de résultat, CA3)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'French Bilan and Compte de résultat in the layout of the Plan Comptable Général, and the lines of '
               'the 3310-CA3 VAT return, on screen with drill-down and in PDF',
    'description': 'The French financial statements of the Plan Comptable Général (ANC regulation 2014-03, basic '
                   'system): the Bilan (assets gross, depreciation and net; equity and liabilities) and the Compte de '
                   'résultat by nature, for the year and the year before, every account placed by its code; and a '
                   'help to fill the 3310-CA3 VAT return from the French tax grids.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['fr'],
    'depends': ['l10n_fr_account', 'om_dynamic_reports'],
    'data': [
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
