{
    'name': 'Chile - Purchase and Sales Register (RCV)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Import the purchase and sales registers (RCV) downloaded from the SII and reconcile them with the '
               'posted documents: issuer RUT, document type and folio as the key, amounts checked, states, 8-day '
               'acceptance deadline, purchase type for the F29 and boleta summaries',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['cl'],
    'depends': ['l10n_cl'],
    'data': [
        'security/ir.access.csv',
        'views/rcv_line_views.xml',
        'views/account_move_views.xml',
        'wizard/rcv_import_views.xml',
        'views/menu.xml',
    ],
}
