{
    'name': 'Preventive Maintenance - Manufacturing',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Maintenance',
    'summary': 'Equipment linked to its work center: counters fed by the running time or the quantity made, '
               'planned maintenance takes the time of the work center, maintenance requested from a blocked '
               'work center',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_maintenance_plan', 'mrp'],
    'data': [
        'views/om_maintenance_counter_views.xml',
        'views/maintenance_equipment_views.xml',
        'views/maintenance_request_views.xml',
        'views/mrp_workcenter_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'auto_install': True,
    'uninstall_hook': 'uninstall_hook',
}
