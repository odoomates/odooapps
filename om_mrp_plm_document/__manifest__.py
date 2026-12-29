{
    'name': 'Engineering Changes - Documents',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'The drawings of each revision of a bill of materials: part of the engineering change, of its '
               'comparison and of its approvals',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_mrp_plm', 'om_document'],
    'data': [
        'data/om_mrp_plm_document_data.xml',
        'views/mrp_bom_views.xml',
        'views/mrp_production_views.xml',
        'views/om_mrp_change_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'auto_install': True,
    'uninstall_hook': 'uninstall_hook',
}
