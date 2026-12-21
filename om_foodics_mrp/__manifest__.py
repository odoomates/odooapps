{
    'name': 'Foodics Connector - Recipes',
    'version': '18.0.1.0.0',
    'author': 'Odoo Mates',
    'category': 'Sales/Point of Sale',
    'summary': 'Foodics recipes as Odoo kits: the sales of the point of sale consume the ingredients of the '
               'products and modifier options',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_foodics_stock', 'mrp'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/om_foodics_mrp_views.xml',
    ],
    'auto_install': True,
}
