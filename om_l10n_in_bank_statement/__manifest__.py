{
    'name': 'India - Bank Statement Import',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Import the Excel and CSV statements of SBI, HDFC, ICICI, Axis, Kotak, Federal and other Indian banks',
    'description': """
Import the statements downloaded from the net banking of the Indian banks, in Excel (.xls, .xlsx), CSV or text,
as they come: State Bank of India, HDFC Bank, ICICI Bank, Axis Bank, Kotak Mahindra Bank, Federal Bank, South
Indian Bank and the other banks whose tables have the usual Indian column names.

The table is found below the rows about the account, the summary below it is left out, withdrawals and deposits
or amounts with Dr/Cr are signed, the account number of the file picks the journal (also when the bank writes it
with leading zeros or masks it), the opening and closing balances are taken from the file and checked, the
transactions already imported are skipped, and the other party and the reference of UPI, IMPS, NEFT and RTGS
transfers are read from the narration.

Installed by itself with the bank statement import on a database with the Indian localization.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['in'],
    'depends': ['om_account_bank_statement_import', 'l10n_in'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': True,
    'images': ['static/description/banner.gif'],
}
