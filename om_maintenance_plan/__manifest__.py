{
    'name': 'Preventive Maintenance Plans',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Maintenance',
    'summary': 'Preventive maintenance plans by date, by counter or whichever comes first: hours, cycles and '
               'km readings, next due date from the average use, checklists with limits and photos, spare '
               'parts, overdue list, calendar and a printed work sheet',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['maintenance'],
    'data': [
        'security/ir.access.csv',
        'data/om_maintenance_plan_data.xml',
        'report/maintenance_work_sheet.xml',
        'views/om_maintenance_counter_views.xml',
        'views/om_maintenance_plan_line_views.xml',
        'views/om_maintenance_plan_views.xml',
        'views/maintenance_request_views.xml',
        'views/maintenance_equipment_views.xml',
        'views/om_maintenance_plan_menus.xml',
    ],
    'images': ['static/description/banner.png'],
    'demo': [
        'demo/om_maintenance_plan_demo.xml',
    ],
}
