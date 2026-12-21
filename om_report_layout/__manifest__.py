{
    'name': 'Report Layout Designer - Letterhead, Header, Footer and Page Numbers',
    'version': '15.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Design the header and footer of every printed document: letterhead images, own columns with '
               'dynamic fields, page numbers, first page and last page, background, watermark, pre-printed '
               'paper, rules per report or document type, live preview.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['base_setup', 'web'],
    'data': [
        'security/ir.model.access.csv',
        'security/om_report_layout_security.xml',
        'views/report_layout_templates.xml',
        'wizard/om_report_layout_import_views.xml',
        'data/report_layout_data.xml',
        'views/om_report_layout_views.xml',
        'wizard/base_document_layout_views.xml',
        'views/ir_actions_report_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'demo': [
        'demo/report_layout_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_report_layout/static/src/backend/**/*.js',
            'om_report_layout/static/src/backend/**/*.scss',
        ],
        'web.assets_qweb': [
            'om_report_layout/static/src/backend/**/*.xml',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
}
