{
    'name': 'UAE - E-Invoicing (PINT AE)',
    'version': '17.0.1.0.0',
    'category': 'Accounting/Localizations/EDI',
    'summary': 'UAE electronic invoices in the Peppol PINT AE format: XML on the invoice, ZIP export and import',
    'description': """
Create the electronic invoices and credit notes of the UAE e-invoicing programme in the Peppol PINT AE format
(UBL 2.1), keep the XML file on the invoice, download the files of many invoices in one ZIP and import the PINT AE
files received from suppliers.

The file carries what PINT AE asks for: the transaction type flags, the unique identifier, TRN and TIN, the trade
licence with its issuing authority, the emirate codes, the VAT categories of the UAE taxes, the amounts in AED for
invoices in another currency, and the reason of a credit note. The file is checked before it is created.

The files are handed to the Accredited Service Provider of your choice (its portal or connector). No provider
account, no subscription and no API key are needed in Odoo.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['ae'],
    'depends': ['l10n_ae', 'account_edi_ubl_cii', 'account_edi_ubl_cii_tax_extension'],
    'data': [
        'data/ubl_pint_ae_templates.xml',
        'data/ir_actions_server.xml',
        'views/account_move_views.xml',
        'views/res_partner_views.xml',
    ],
    'post_init_hook': '_post_init_hook',
    'images': ['static/description/banner.gif'],
}
