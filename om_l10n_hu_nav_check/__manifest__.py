{
    'name': 'Hungary - NAV Online Invoice Check',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Customer invoices and credit notes of a period against the NAV Online Invoice: not sent, rejected, '
               'timed out, with warnings, waiting or confirmed, and the differences with the amounts sent',
    'description': 'One list of the customer invoices and credit notes of a period by their status at the NAV Online '
                   'Invoice: not sent, rejected, no answer, confirmed with warnings, waiting, cancelled and '
                   'confirmed, with the message of NAV, the transaction code, the gross amount of the books and the '
                   'one of the XML file that was sent. Read only, on the fields of the Hungarian localization of '
                   'Odoo Community (l10n_hu_edi): nothing is sent to or asked from NAV. PDF and Excel.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['hu'],
    'depends': ['l10n_hu_edi', 'om_l10n_hu_vat', 'om_dynamic_reports'],
    'data': [
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
