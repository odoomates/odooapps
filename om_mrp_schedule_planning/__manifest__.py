{
    'name': 'Production Schedule - Planning',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Plan operators on work orders: one slot in the planning follows the work order, '
               'conflicts of the operators are shown on the production schedule',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_mrp_schedule', 'om_planning'],
    'data': [
        'data/om_planning_role_data.xml',
        'views/mrp_workorder_views.xml',
        'views/om_planning_slot_views.xml',
    ],
    'auto_install': True,
    'images': ['static/description/banner.png'],
}
