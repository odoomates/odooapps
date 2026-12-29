{
    'name': 'Map View - Field Service',
    'version': '20.0.1.0.0',
    'category': 'Services/Field Service',
    'summary': 'Field service jobs in a map view: job sites as numbered stops in the planned order, '
               'with the search, filters and group by of the jobs',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_map', 'om_field_service'],
    'data': [
        'views/project_task_views.xml',
    ],
    'auto_install': True,
}
