{
    'name': 'Hungary - Bank Statement Import',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Import the text statements of OTP (Electra: traditional, modified, DOS and 09B layouts) and of CIB (SAP '
               'and SAP2) without a file map',
    'description': 'Reads the text statements of OTP (OTPdirekt Electra: traditional, modified, DOS and 09B layouts) and '
                   'of CIB (SAP and SAP2) by the layouts the banks publish. Each account goes to the journal of its '
                   'account number or IBAN, the balances of the file are checked and transactions already imported are '
                   'skipped. MT940 and CAMT.053 files are read by the bank statement import itself.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['hu'],
    'depends': ['om_account_bank_statement_import', 'l10n_hu'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': ['om_account_bank_statement_import', 'l10n_hu'],
}
