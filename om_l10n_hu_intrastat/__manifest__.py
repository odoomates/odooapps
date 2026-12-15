{
    'name': 'Hungary - Intrastat',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Hungarian Intrastat questionnaires 2010 (dispatches) and 2012 (arrivals) from the invoices, with the CSV '
               'file of KSH-Elektra',
    'description': 'The monthly Intrastat questionnaires of the Hungarian Central Statistical Office (KSH) from the posted '
                   'invoices and bills: items added up by commodity code, nature of transaction, partner country, country '
                   'of origin and VAT number, net mass or supplementary units, value in whole HUF, the statistical value '
                   'when the company has to give it, the missing data listed and the CSV file KSH-Elektra imports.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['hu'],
    'depends': ['om_account_intrastat', 'om_l10n_hu_vat'],
    'data': [
        'views/om_intrastat_views.xml',
    ],
    'installable': True,
    'application': False,
}
