{
    'name': 'Foodics Connector - Staff',
    'version': '19.0.1.0.0',
    'author': 'Odoo Mates',
    'category': 'Sales/Point of Sale',
    'summary': 'Foodics users as Odoo employees: point of sale access per branch, and the cashier on the '
               'imported orders and sessions',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_foodics', 'pos_hr'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/om_foodics_hr_views.xml',
    ],
    'auto_install': True,
    'uninstall_hook': 'uninstall_hook',
}
