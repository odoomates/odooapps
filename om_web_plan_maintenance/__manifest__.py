{
    'name': 'Floor Plan View - Maintenance',
    'version': '20.0.1.0.0',
    'category': 'Manufacturing/Maintenance',
    'summary': 'Equipment on a site plan, coloured by open maintenance requests, last and next maintenance '
               'in the popover',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_plan', 'maintenance'],
    'data': [
        'security/ir.access.csv',
        'views/maintenance_equipment_views.xml',
    ],
    'demo': [
        'demo/maintenance_plan_demo.xml',
    ],
    'auto_install': True,
}
