{
    'name': 'Preventive Maintenance - Inventory',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Maintenance',
    'summary': 'Spare parts of maintenance requests from stock: availability, reservation, consumption with '
               'lots and serial numbers, return of unused parts, cost per request and equipment',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_maintenance_plan', 'stock'],
    'data': [
        'security/ir.access.csv',
        'wizard/om_maintenance_part_return_views.xml',
        'views/om_maintenance_plan_views.xml',
        'views/maintenance_request_views.xml',
        'views/maintenance_equipment_views.xml',
        'report/maintenance_work_sheet.xml',
    ],
    'images': ['static/description/banner.png'],
    'auto_install': True,
}
