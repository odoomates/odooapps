{
    'name': 'Foodics Connector - Purchase',
    'version': '18.0.1.0.0',
    'author': 'Odoo Mates',
    'category': 'Sales/Point of Sale',
    'summary': 'Foodics suppliers as Odoo vendors with their prices, and the Foodics purchase orders and '
               'purchases as Odoo purchase orders, received as in Foodics',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_foodics_stock', 'purchase_stock'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/om_foodics_purchase_views.xml',
    ],
    'auto_install': True,
    'uninstall_hook': 'uninstall_hook',
}
