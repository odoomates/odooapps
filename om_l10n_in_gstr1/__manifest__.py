{
    'name': 'India - GSTR-1 Return',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'GSTR-1 return of India from the posted invoices: B2B, B2CL, B2CS, credit notes, exports, '
               'advances, nil rated, HSN summary and documents issued, checked, with the JSON for the GST portal '
               'and the Excel of the offline tool',
    'description': 'The GSTR-1 return of outward supplies per month or quarter (QRMP) and per GSTIN: B2B (reverse '
                   'charge, SEZ, deemed export), B2CL, B2CS, CDNR, CDNUR, exports, advances, nil rated / exempt / '
                   'non-GST supplies, HSN summary for B2B and B2C, documents issued; computed from the posted '
                   'journal items of the Indian localization, editable, checked (GSTIN, place of supply, HSN) and '
                   'exported in the JSON of the GST offline tool and in Excel; draft and filed with the ARN.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['in'],
    'depends': ['l10n_in'],
    'data': [
        'security/ir.access.csv',
        'views/gstr1_views.xml',
    ],
    'installable': True,
    'application': False,
}
