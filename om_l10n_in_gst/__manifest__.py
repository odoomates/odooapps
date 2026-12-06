{
    'name': 'India - GST Returns (GSTR-1, GSTR-3B, GSTR-2B)',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'Indian GST returns from the books: GSTR-1 and GSTR-3B with the JSON for the GST portal and Excel, '
               'and the GSTR-2B reconciliation with the vendor bills, IMS actions and ITC claim period',
    'description': 'The GST returns of India per month or quarter (QRMP) and per GSTIN. GSTR-1: B2B, B2CL, B2CS, '
                   'CDNR, CDNUR, exports, advances, nil rated / exempt / non-GST supplies, HSN summary and '
                   'documents issued, computed from the posted invoices, editable, checked and exported in the '
                   'JSON of the GST offline tool and in Excel. GSTR-3B: tables 3.1, 3.1.1, 3.2, 4, 5 and 6.1 from '
                   'the tax tags of the Indian localization, compared with the GSTR-1 liability. GSTR-2B: import '
                   'the statement of the portal (JSON or Excel), match it with the vendor bills, IMS actions, ITC '
                   'claim period, carry forward and mails to the vendors. Draft and filed with the ARN.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['in'],
    'depends': ['l10n_in'],
    'data': [
        'security/ir.access.csv',
        'data/mail_template.xml',
        'views/gstr1_views.xml',
        'views/gstr3b_views.xml',
        'views/gstr2b_line_views.xml',
        'views/gstr2b_vendor_views.xml',
        'views/gstr2b_views.xml',
        'views/account_move_views.xml',
        'wizard/gstr2b_import_views.xml',
        'wizard/gstr2b_match_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
