{
    'name': 'SEPA Direct Debit',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'SEPA direct debit, ISO 20022 pain.008, mandates, collect customer invoices, XML bank file, '
               'pre-notification, returns',
    'description': 'Collect your customer invoices by SEPA direct debit: record the signed mandates, collect the '
                   'invoices due in a batch, email the pre-notifications and download the ISO 20022 XML file '
                   '(pain.008.001.02 or pain.008.001.08) for your bank, with the mandates, IBAN, creditor '
                   'identifier, dates and character set checked before anything is posted.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['om_account_sepa'],
    'data': [
        'security/ir.access.csv',
        'data/account_payment_method_data.xml',
        'data/ir_sequence_data.xml',
        'data/mail_template_data.xml',
        'report/sdd_mandate_report.xml',
        'views/sdd_mandate_views.xml',
        'views/wizard_views.xml',
        'views/account_journal_views.xml',
        'views/account_batch_payment_views.xml',
        'views/account_payment_views.xml',
        'views/res_partner_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
}
