{
    'name': 'Cost Sheet for Manufacturing',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Fill a cost sheet from a bill of materials and its operations, with the sub-assemblies, and create '
               'the bill of materials of the job from its cost sheet',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_cost_sheet', 'mrp_account'],
    'data': ['views/om_cost_sheet_views.xml'],
    'images': ['static/description/banner.gif'],
    'auto_install': True,
}
