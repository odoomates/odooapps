==========================
Indonesia - Accounting
==========================

One module that installs all the Indonesian accounting modules of Odoo Mates
on top of the Indonesian localization of Odoo Community (``l10n_id``,
``l10n_id_efaktur_coretax``). Install it to get everything at once, or install
only the modules you need: each of them works on its own. This module has no
code of its own.

Included modules
================

* **om_l10n_id_ppn** - Indonesia - SPT Masa PPN and Input VAT: the monthly VAT
  return from the books, supplier e-Faktur numbers, Coretax checks, the Retur
  Faktur Masukan XML.
* **om_l10n_id_pph** - Indonesia - PPh Withholding and e-Bupot: PPh 4(2), 22,
  23 and 26 taxes, tax object codes, facilities, the bukti potong register,
  the Coretax BPPU and BPNR XML and the SPT Masa PPh Unifikasi.
* **om_l10n_id_reports** - Indonesia - Financial Statements (SAK / SAK EP):
  the statements with the Indonesian chart mapped, in Indonesian, English or
  both.
* **om_l10n_id_asset** - Indonesia - Fiscal Depreciation (PMK 72/2023): the
  fiscal register, koreksi fiskal, deferred tax and Lampiran 9.
* **om_l10n_id_bank_statement** - Indonesia - Bank Statement Import: the Excel
  and CSV statements of BCA, Mandiri, BRI, BNI and other Indonesian banks.

They are built on the shared modules of the suite: Tax Returns
(``om_account_tax_return``), IFRS Financial Statements
(``om_account_ifrs``), Assets (``om_account_asset``) and the bank table reader
of the Bank Statement Import.

Coming later
============

* Bilyet giro and cheque printing.
* Bank transfer files.
* Other attachments of the annual corporate income tax return.

Installation
============

Install **Indonesia - Accounting** from the Apps menu. It adds no menu: the
menus are those of the modules above.

Bahasa Indonesia
================

The modules ship an Indonesian translation: activate the Indonesian language
in Settings > Translations > Languages.

Credits
=======

Odoo Mates, odoomates@gmail.com
