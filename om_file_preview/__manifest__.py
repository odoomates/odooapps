{
    'name': 'File Preview - Word, Excel, PowerPoint and more',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Open Word, Excel, PowerPoint, OpenDocument, CSV, e-mail, ZIP, HEIC, TIFF, DXF, Markdown and code '
               'files in Odoo without downloading them: chatter, file fields, images, and beside any form',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['mail', 'base_setup'],
    'data': [
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_file_preview/static/src/**/*',
            ('remove', 'om_file_preview/static/src/preview/**/*'),
        ],
        'om_file_preview.assets_preview': [
            'om_file_preview/static/src/preview/**/*',
        ],
    },
}
