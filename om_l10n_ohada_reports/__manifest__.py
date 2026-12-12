{
    'name': 'OHADA - Financial Statements (SYSCOHADA)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Bilan, Compte de résultat and Tableau des flux de trésorerie of the revised SYSCOHADA (normal '
               'system) with the REF of each line, the first notes, N and N-1, drill-down, PDF and Excel',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['bj', 'bf', 'cm', 'cf', 'km', 'cg', 'ci', 'ga', 'gn', 'gw', 'gq', 'ml', 'ne', 'cd', 'sn', 'td',
                  'tg'],
    'depends': ['l10n_syscohada', 'om_dynamic_reports'],
    'data': [
        'security/ir.access.csv',
        'views/account_map_views.xml',
        'views/menu.xml',
    ],
}
