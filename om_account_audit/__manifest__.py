{
    'name': 'Odoo 20 Accounting Audit',
    'version': '20.0.1.0.0',
    'category': 'Accounting',
    'summary': 'Data inalterability check, history of the integrity checks, entries secured on period closing '
               'and an audit pack for the auditors',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_account_accountant'],
    'data': [
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'views/account_integrity_check_views.xml',
        'views/res_config_settings_views.xml',
        'wizard/audit_pack_views.xml',
        'report/audit_pack_report.xml',
        'report/audit_pack_templates.xml',
        'views/menu.xml',
    ],
    'images': ['static/description/banner.gif'],
}
