{
    'name': 'WhatsApp Broadcasts',
    'version': '20.0.1.0.0',
    'category': 'Marketing',
    'summary': 'WhatsApp campaigns with approved Meta templates: recipient lists, scheduling, delivery statistics, '
               'opt-out',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_whatsapp'],
    'data': [
        'security/om_whatsapp_broadcast_groups.xml',
        'security/ir.access.csv',
        'data/ir_cron.xml',
        'wizard/om_whatsapp_broadcast_launch_views.xml',
        'wizard/om_whatsapp_broadcast_test_views.xml',
        'views/om_whatsapp_broadcast_recipient_views.xml',
        'views/om_whatsapp_broadcast_views.xml',
        'views/om_whatsapp_broadcast_list_views.xml',
        'views/om_social_account_views.xml',
        'views/res_partner_views.xml',
        'views/menu.xml',
    ],
    'demo': [
        'demo/om_whatsapp_broadcast_demo.xml',
    ],
}
