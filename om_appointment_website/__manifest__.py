{
    'name': 'Appointments - Website',
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'summary': 'Appointments menu and building block on the website, booking pages by website, with title and '
    'description for the search engines',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_appointment', 'website'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'data/website_menu_data.xml',
        'views/om_appointment_type_views.xml',
        'views/snippets.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'om_appointment_website/static/src/interactions/**/*',
        ],
        'website.website_builder_assets': [
            'om_appointment_website/static/src/website_builder/**/*',
        ],
    },
    'auto_install': True,
}
