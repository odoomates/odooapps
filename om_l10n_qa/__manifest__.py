{
    'name': 'Qatar - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Qatari accounting modules of Odoo Mates: withholding tax, corporate income tax working paper, '
               'bank statements of the Qatari banks, IFRS statements and cheque printing, with Odoo Mates Accounting',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['qa'],
    'depends': [
        'l10n_qa',
        'om_l10n_gcc',
        'om_account_accountant',
        'om_l10n_qa_wht',
        'om_l10n_qa_corporate_tax',
        'om_l10n_qa_bank_statement',
        'om_l10n_qa_reports',
        'om_l10n_qa_check_printing',
    ],
}
