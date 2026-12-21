{
    'name': 'Foodics Connector - Restaurant',
    'version': '18.0.1.0.0',
    'author': 'Odoo Mates',
    'category': 'Sales/Point of Sale',
    'summary': 'Foodics sections and tables as Odoo restaurant floors and tables; table, guests and take-away on '
               'the imported orders',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_foodics', 'pos_restaurant'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/om_foodics_restaurant_views.xml',
    ],
    'auto_install': True,
}
