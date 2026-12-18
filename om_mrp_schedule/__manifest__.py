{
    'name': 'Production Schedule',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Plan production on a Gantt chart: work orders by work center, order or product and '
               'manufacturing orders, drag to another time or an alternative work center, conflicts, '
               'late orders, missing components, plan backwards from the deadline, work center load',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['mrp', 'om_web_gantt'],
    'data': [
        'views/mrp_workorder_views.xml',
        'views/mrp_production_views.xml',
        'views/om_mrp_schedule_menus.xml',
    ],
    'assets': {
        'web.assets_backend_lazy': [
            'om_mrp_schedule/static/src/schedule/**/*',
        ],
        'web.assets_backend': [
            'om_mrp_schedule/static/src/dashboard/**/*',
        ],
    },
    'images': ['static/description/banner.png'],
}
