{
    'name': 'Foodics Connector and Switch to Odoo POS',
    'version': '18.0.1.0.1',
    'author': 'Odoo Mates',
    'category': 'Sales/Point of Sale',
    'summary': 'Foodics Connector: daily Foodics sales into Odoo Point of Sale, or a full switch from Foodics to '
               'Odoo POS (menu, customers, balances, history), Foodics Integration',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['om_connector_base', 'point_of_sale'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/om_foodics_backend_views.xml',
        'views/om_foodics_binding_views.xml',
    ],
    'application': True,
    'uninstall_hook': 'uninstall_hook',
}
