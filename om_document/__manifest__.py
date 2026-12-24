{
    'name': 'Documents',
    'version': '1.0.3',
    'category': 'Productivity/Documents',
    'summary': 'Document management: folders with access rights, tags, preview, versions, upload by email, '
               'share links, document requests, workflow actions, and expiring documents with reminders and '
               'renewals',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['mail', 'portal', 'web'],
    'data': [
        'security/om_documents_security.xml',
        'security/ir.model.access.csv',
        'security/om_documents_rules.xml',
        'data/om_documents_data.xml',
        'data/om_documents_expiry_data.xml',
        'views/om_documents_document_views.xml',
        'views/om_documents_type_views.xml',
        'views/om_documents_document_expiry_views.xml',
        'views/om_documents_folder_views.xml',
        'views/om_documents_tag_views.xml',
        'views/om_documents_share_views.xml',
        'views/om_documents_action_views.xml',
        'views/om_documents_wizard_views.xml',
        'views/om_documents_templates.xml',
        'views/res_partner_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu.xml',
    ],
    'demo': ['demo/om_documents_demo.xml'],
    'assets': {
        'web.assets_backend': [
            'om_document/static/src/**/*.js',
            'om_document/static/src/**/*.scss',
        ],
        'web.assets_qweb': [
            'om_document/static/src/**/*.xml',
        ],
    },
    'application': True,
}
