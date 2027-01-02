====================
 Ghana - Accounting
====================


The starting point of the Ghanaian accounting modules of Odoo Mates. Today it installs
Odoo Mates Accounting (``om_account_accountant``). Odoo Community has no Ghanaian
localization. This module has no code, menu or data of its own.

This module is in beta. The Ghanaian modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Ghana.

What Odoo Community already covers
==================================

* Odoo Community has no Ghanaian localization: no chart of accounts, no VAT,
  NHIL or GETFund taxes, no tax report, no withholding. A company in Ghana
  starts on the generic chart of accounts.
* Generic features work as everywhere: multi-currency (GHS), bank
  reconciliation, the Community withholding module
  ``l10n_account_withholding_tax``.

Planned (not available yet)
===========================

* **om_l10n_gh_chart** - Chart of Accounts and Taxes (phase 1): Ghana chart
  template: VAT 15 % with NHIL 2.5 % and GETFund 2.5 % (from 2026 deductible
  as input tax), zero-rated and exempt supplies, withholding taxes and a tax
  report; the COVID-19 levy only for periods before 2026.
* **om_l10n_gh_vat** - VAT Return (phase 1): Monthly VAT and levies return
  records on the tax report, due dates, PDF and Excel for the GRA portal.
* **om_l10n_gh_reports** - IFRS Financial Statements (phase 1): Financial
  position, profit or loss, changes in equity and cash flows on the shared
  IFRS statements.
* **om_l10n_gh_wht** - Withholding Taxes (phase 2): Income tax withholding on
  goods, services and works and VAT withholding, monthly returns and
  certificates.
* **om_l10n_gh_evat** - E-VAT Exports (phase 2): Invoice data for the GRA
  E-VAT system as an export, only with a public specification and without paid
  intermediaries.
* **om_l10n_gh_bank_statement** - Bank and Mobile Money Statements (phase 2):
  Statements of GCB, Ecobank, Stanbic, Absa and Fidelity Bank, and mobile
  money statements.
* **om_l10n_gh_asset** - Capital Allowances (phase 3): Capital allowances by
  asset class as a tax register next to the book depreciation.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Ghana - Accounting** from the Apps menu (technical name ``om_l10n_gh``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Credits
=======

Odoo Mates, odoomates@gmail.com
