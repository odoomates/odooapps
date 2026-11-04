{
    'name': 'Customer Credit Limit on Sales Orders',
    'version': '20.0.1.0.0',
    'category': 'Sales',
    'summary': 'Block Sales Orders Over the Credit Limit, Credit Limit Override on Sales Orders',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'depends': ['om_credit_limit', 'sale'],
    'data': [
        'views/res_config_settings_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'auto_install': True,
}
