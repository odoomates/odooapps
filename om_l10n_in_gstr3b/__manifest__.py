{
    'name': 'India - GSTR-3B Return',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'GSTR-3B return of India from the posted journal items: outward supplies, reverse charge, '
               'inter-state supplies to unregistered persons, ITC, exempt inward supplies, tax payable, compared '
               'with GSTR-1, with the JSON for the GST portal and Excel',
    'description': 'The GSTR-3B summary return per month or quarter and per GSTIN: tables 3.1, 3.1.1, 3.2, 4 '
                   '(ITC available, reversed, other details), 5 and an estimate of 6.1, computed from the posted '
                   'journal items by the tax tags of the Indian localization, editable with notes, compared with the '
                   'GSTR-1 liability, exported in JSON and Excel; draft and filed with the ARN.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['in'],
    'depends': ['om_l10n_in_gstr1'],
    'data': [
        'security/ir.access.csv',
        'views/gstr3b_views.xml',
    ],
    'installable': True,
    'application': False,
}
