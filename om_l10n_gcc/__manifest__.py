{
    'name': 'GCC - Accounting Base',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Common base of the GCC accounting modules: IFRS statements in English and Arabic, VAT return '
               'boxes and checks, due dates, IBANs and bank statement reading for UAE, Saudi Arabia, Oman, '
               'Bahrain, Qatar and Kuwait',
    'description': 'The base shared by the accounting modules of the GCC countries (United Arab Emirates, Saudi '
                   'Arabia, Oman, Bahrain, Qatar, Kuwait): the IFRS financial statements with the wording of the '
                   'region and printed in English and Arabic side by side, the boxes of the Community VAT returns '
                   'placed in the GCC VAT agreement (standard rated, zero rated, exports, exempt, imports, reverse '
                   'charge, adjustments), checks of the partners of the export, import and GCC boxes and of the '
                   'format of the tax number, the due date of the VAT return of each country, the GCC IBANs and '
                   'bank codes, and the reading of the bank statements written in English or Arabic, used by the '
                   'country modules.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['ae', 'sa', 'om', 'bh', 'qa', 'kw'],
    'images': ['static/description/banner.gif'],
    'depends': [
        'om_account_ifrs',
        'om_account_tax_return',
        'om_account_bank_statement_import',
        'l10n_gcc_invoice',
    ],
    'data': [],
    'installable': True,
    'application': False,
}
