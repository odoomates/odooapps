{
    'name': 'Manufacturing Costing',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Planned against actual manufacturing cost: cost variance per manufacturing order and product, '
               'material price variance, material quantity variance, work center time, scrap cost, by-products, '
               'unit cost trend, export to PDF and Excel',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['mrp_account', 'om_report_engine'],
    'data': [
        'security/ir.access.csv',
        'views/menu.xml',
        'views/mrp_production_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_mrp_costing/static/src/scss/cost_report.scss',
        ],
    },
    'post_init_hook': '_keep_plans_of_running_orders',
}
