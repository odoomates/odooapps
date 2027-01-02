=====================
 Turkey - Accounting
=====================


The starting point of the Turkish accounting modules of Odoo Mates. Today it installs
the Turkish localization of Odoo Community (``l10n_tr``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Turkish modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Turkey.

What Odoo Community already covers
==================================

* Turkish uniform chart of accounts (Tekdüzen Hesap Planı) and taxes in
  ``l10n_tr``, with the tax report and the stamp tax report.
* Tax offices (vergi daireleri) on partners and companies.
* e-Fatura / e-Arşiv / e-Defter need an approved integrator: not in Community
  and not planned here. No KDV return records, no Turkish statement layouts,
  no bank formats.

Planned (not available yet)
===========================

* **om_l10n_tr_kdv** - KDV Return (KDV 1 / KDV 2) (phase 1): Return records on
  the Community tax report: periods, deductible VAT carried forward, partial
  and full withholding (tevkifat) lines, checks.
* **om_l10n_tr_reports** - Bilanço and Gelir Tablosu (phase 1): Balance sheet
  and income statement in the uniform chart layout.
* **om_l10n_tr_wht** - Income Tax Withholding (Muhtasar) (phase 2): Stopaj on
  rents and professional fees, register for the muhtasar ve prim hizmet
  return.
* **om_l10n_tr_bank_statement** - Bank Statement Import (phase 2): Statements
  of Ziraat, İş Bankası, Garanti BBVA, Akbank and Yapı Kredi.
* **om_l10n_tr_asset** - Tax Depreciation and Revaluation (phase 3): VUK
  depreciation rates and the revaluation of fixed assets (VUK 298/Ç) while the
  inflation adjustment of the statements is suspended.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Turkey - Accounting** from the Apps menu (technical name ``om_l10n_tr``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: tr.

Credits
=======

Odoo Mates, odoomates@gmail.com
