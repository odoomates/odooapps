{
    'name': 'Foodics Connector - All Apps',
    'version': '19.0.1.0.0',
    'author': 'Odoo Mates',
    'category': 'Sales/Point of Sale',
    'summary': 'Installs all the Foodics apps: sales and switch to Odoo POS, tables, staff, loyalty and gift cards, '
               'inventory, recipes and purchase, Foodics Integration',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': [
        'om_foodics',
        'om_foodics_restaurant',
        'om_foodics_hr',
        'om_foodics_loyalty',
        'om_foodics_stock',
        'om_foodics_mrp',
        'om_foodics_purchase',
    ],
    'application': True,
}
