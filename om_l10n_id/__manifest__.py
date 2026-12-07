{
    'name': 'Indonesia - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'All the Indonesian modules of Odoo Mates in one install: SPT Masa PPN and input VAT, PPh '
               'withholding and e-Bupot, SAK financial statements, fiscal depreciation and Indonesian bank '
               'statements',
    'description': 'Installs every Indonesian accounting module of Odoo Mates together: the monthly VAT return '
                   '(SPT Masa PPN) with the supplier e-Faktur numbers, the Coretax checks and the Retur Faktur '
                   'Masukan XML, the income tax withholding (PPh 4(2), 22, 23 and 26) with the tax object codes, '
                   'the bukti potong register, the Coretax BPPU and BPNR XML and the SPT Masa PPh Unifikasi, the '
                   'financial statements under SAK and SAK EP in Indonesian and English, the fiscal depreciation '
                   'of PMK 72/2023 with the Lampiran 9 XML and the import of the statements of the Indonesian '
                   'banks, on top of the Indonesian localization of Odoo Community and its e-Faktur for Coretax. '
                   'The modules are built on the shared tax return, IFRS statement, asset and bank table reader '
                   'modules. Each module can also be installed on its own.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['id'],
    'depends': [
        'om_l10n_id_ppn',
        'om_l10n_id_pph',
        'om_l10n_id_reports',
        'om_l10n_id_asset',
        'om_l10n_id_bank_statement',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
