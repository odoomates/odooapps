{
    'name': 'Foodics Connector - Loyalty and Gift Cards',
    'version': '18.0.1.0.0',
    'author': 'Odoo Mates',
    'category': 'Sales/Point of Sale',
    'summary': 'Foodics loyalty points, loyalty rewards and gift card balances as Odoo loyalty cards, coupons '
               'and gift cards in the point of sale',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_foodics', 'pos_loyalty'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/om_foodics_loyalty_views.xml',
    ],
    'auto_install': True,
    'uninstall_hook': 'uninstall_hook',
}
