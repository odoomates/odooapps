{
    'name': 'France - Financial Statements (Bilan, Compte de résultat, CA3)',
    'version': '20.0.1.0.3',
    'category': 'Accounting/Localizations',
    'summary': 'French Bilan and Compte de résultat in the layout of the Plan Comptable Général, '
               '3310-CA3 VAT reporting with drill-down and PDF export, '
               'VAT credit allocation and tax closing',
    'author': 'Joachim Buron Pilâtre, Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['fr'],
    'depends': ['l10n_fr_account', 'om_dynamic_reports'],
    'data': [
        'views/menu.xml',
        'views/tax_closing.xml',
        'views/res_config_settings.xml',
    ],
    'post_init_hook': '_post_init_hook',
}
