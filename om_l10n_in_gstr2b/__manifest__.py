{
    'name': 'India - GSTR-2B Reconciliation',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Indian GST: import the GSTR-2B of the GST portal (JSON or Excel), match it with the vendor bills, '
               'IMS actions, ITC claim period, carry forward and vendor follow-up',
    'description': 'Reconcile the GSTR-2B statement of the GST portal with the posted vendor bills and credit notes '
                   'per return period and GSTIN: B2B, B2BA, CDNR, CDNRA, ISD and IMPG/IMPGSEZ documents, matched on '
                   'GSTIN, document number, date and amounts with a tolerance, suggestions for close numbers, '
                   'manual matching, statuses, IMS actions exported for the portal, ITC claim period on the bills, '
                   'bills carried forward to the next period and mails to the vendors.',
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
