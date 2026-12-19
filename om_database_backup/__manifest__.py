{
    'name': 'Database Auto Backup & Restore - Odoo Backup Manager',
    'version': '19.0.1.0.2',
    'category': 'Administration',
    'summary': 'Automatic database backups for Odoo: scheduled, encrypted and checked backups to local folder, '
               'SFTP, Amazon S3, Google Drive, Dropbox, OneDrive, Nextcloud/WebDAV and Azure, with retention, '
               'restore and restore tests. Database backup manager for Community and Enterprise, on-premise '
               'and Odoo.sh.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['mail'],
    'data': [
        'security/om_database_backup_security.xml',
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'views/om_backup_destination_views.xml',
        'views/om_backup_config_views.xml',
        'views/om_backup_history_views.xml',
        'views/om_backup_wizard_views.xml',
        'views/om_backup_agent_views.xml',
        'views/om_backup_dashboard_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'application': True,
}
