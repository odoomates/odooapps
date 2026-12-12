{
    'name': 'France - Financial Statements (Bilan, Compte de résultat, CA3)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'French Bilan and Compte de résultat in the layout of the Plan Comptable Général, and the lines of '
               'the 3310-CA3 VAT return, on screen with drill-down and in PDF',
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
    'post_init_hook': '_post_init_hook',
}
