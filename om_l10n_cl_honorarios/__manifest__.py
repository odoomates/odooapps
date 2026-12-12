{
    'name': 'Chile - Honorarios Withholding',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Withholding on boletas de honorarios at the rate of the year of the bill (Ley 21.133: 15.25 % in '
               '2026, 16 % in 2027, 17 % from 2028), monthly total for the F29 and the yearly data of the sworn '
               'statement DJ 1879 per provider, in Excel and CSV',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['cl'],
    'depends': ['l10n_cl'],
    'data': [
        'security/ir.access.csv',
        'views/honorarios_views.xml',
        'wizard/dj1879_views.xml',
        'views/menu.xml',
    ],
}
