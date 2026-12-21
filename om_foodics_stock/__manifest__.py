{
    'name': 'Foodics Connector - Inventory',
    'version': '18.0.1.0.0',
    'author': 'Odoo Mates',
    'category': 'Sales/Point of Sale',
    'summary': 'Foodics inventory items as Odoo stock products, opening stock on the cutover day, and the '
               'Foodics transfers, waste, production and counts as Odoo stock moves',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_foodics', 'stock'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/om_foodics_stock_views.xml',
    ],
    'auto_install': True,
    'uninstall_hook': 'uninstall_hook',
}
