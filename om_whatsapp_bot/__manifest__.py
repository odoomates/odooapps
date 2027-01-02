{
    'name': 'WhatsApp Bot',
    'version': '20.0.1.0.0',
    'category': 'Marketing',
    'summary': 'WhatsApp chatbot without code: menus, questions, conditions, opening hours, hand over to a person',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_whatsapp_base', 'resource'],
    'data': [
        'security/ir.access.csv',
        'data/ir_cron.xml',
        'data/mail_template_data.xml',
        'views/om_whatsapp_bot_step_views.xml',
        'views/om_whatsapp_bot_views.xml',
        'views/om_whatsapp_bot_chat_views.xml',
        'views/om_whatsapp_bot_conversation_views.xml',
        'wizard/om_whatsapp_bot_try_views.xml',
        'views/menu.xml',
    ],
    'demo': [
        'demo/om_whatsapp_bot_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_whatsapp_bot/static/src/**/*',
        ],
    },
    'images': ['static/description/banner.png'],
}
