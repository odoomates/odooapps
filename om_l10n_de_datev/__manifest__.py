{
    'name': 'Germany - DATEV Export',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'DATEV-Format export for German tax advisers: Buchungsstapel (EXTF), Debitoren/Kreditoren and '
               'Sachkontenbeschriftungen, checked against the DATEV format description',
    'description': 'Export the posted journal entries of a German company as DATEV Buchungsstapel (format version '
                   '13), the customers and vendors as Debitoren/Kreditoren master data with their personal account '
                   'numbers and the accounts as Kontenbeschriftungen, in Windows-1252 or UTF-8, one file per month, '
                   'with the BU-Schlüssel of the taxes, open item keys and every file checked against the DATEV '
                   'format rules before download.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['de'],
    'depends': ['l10n_de', 'om_l10n_de_reports'],
    'data': [
        'security/ir.access.csv',
        'views/res_config_settings_views.xml',
        'views/res_partner_views.xml',
        'wizard/datev_export_views.xml',
    ],
    'installable': True,
    'application': False,
}
