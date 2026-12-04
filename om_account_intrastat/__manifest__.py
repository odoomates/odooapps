{
    'name': 'Intrastat Reports',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Intrastat declaration for EU trade in goods, arrivals and dispatches, CN8 commodity codes, '
               'country of origin, net mass, supplementary units, CSV and Excel export',
    'description': 'Intrastat for every EU member state: commodity codes (CN8), country of origin, net mass and '
                   'supplementary units on products; a monthly declaration of arrivals and dispatches built from '
                   'posted invoices and bills, with the missing data listed and a CSV or Excel export.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['account'],
    'data': [
        'security/ir.access.csv',
        'data/om_intrastat_transaction_data.xml',
        'data/om_intrastat_code_data.xml',
        'wizard/om_intrastat_code_import_views.xml',
        'views/om_intrastat_code_views.xml',
        'views/om_intrastat_transaction_views.xml',
        'views/om_intrastat_declaration_views.xml',
        'views/product_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
}
