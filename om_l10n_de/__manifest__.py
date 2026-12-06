{
    'name': 'Germany - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'All the German modules of Odoo Mates in one install: HGB balance sheet and income statement, VAT '
               'advance return (UStVA), EC sales list (ZM) and DATEV export',
    'description': 'Installs every German accounting module of Odoo Mates together: the Bilanz (§ 266 HGB) and the '
                   'Gewinn- und Verlustrechnung (§ 275 HGB) from the HGB tags of SKR03 and SKR04, the '
                   'Umsatzsteuer-Voranmeldung with the permanent extension and the special advance payment, the '
                   'Zusammenfassende Meldung with the CSV file of the BZSt online portal, and the DATEV export for '
                   'tax advisers, on top of the German localization of Odoo Community. The returns are built on the '
                   'shared Tax Returns module, the statements on Dynamic Reports. Each module can also be installed '
                   'on its own.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['de'],
    'depends': [
        'om_l10n_de_reports',
        'om_l10n_de_ustva',
        'om_l10n_de_zm',
        'om_l10n_de_datev',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
