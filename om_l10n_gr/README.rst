=====================
 Greece - Accounting
=====================


The starting point of the Greek accounting modules of Odoo Mates. Today it installs
the Greek localization of Odoo Community (``l10n_gr``) together with Odoo Mates
Accounting (``om_account_accountant``). It has no code, menu or data of its own.

This module is in beta. The Greek modules listed below are **planned and not
available yet**: they will be added to this module one by one, in the order
asked for most by companies in Greece.

What Odoo Community already covers
==================================

* Greek chart of accounts and VAT taxes (24 %, 13 %, 6 % and the island rates
  17 %, 9 %, 4 %) with the VAT return report in the F2 lines in ``l10n_gr``.
* myDATA: invoices, vendor bill expense classifications (``l10n_gr_edi``) and
  delivery notes (``l10n_gr_edi_delivery_note``) sent to the tax authority,
  plus an e-invoicing provider connector.
* No VAT return records, no statements in the Greek Accounting Standards
  layout, no check of the books against myDATA, no VIES statement, no
  withholding, no Greek bank formats.

Planned (not available yet)
===========================

* **om_l10n_gr_vat** - VAT Return (F2) (phase 1): Monthly or quarterly return
  records on the Community report, credit carried forward, due dates, checks
  and PDF.
* **om_l10n_gr_reports** - Greek Accounting Standards Statements (phase 1):
  Balance sheet and profit and loss under Law 4308/2014 for micro, small,
  medium and large entities.
* **om_l10n_gr_mydata_check** - myDATA Reconciliation (phase 1): Income and
  expense totals per classification compared with what was sent to myDATA,
  with the figures for the E3 form.
* **om_l10n_gr_vies** - VIES Recapitulative Statement (phase 2): Intra-EU
  supplies of goods and services per customer and period, as a file for the
  tax portal where the layout is public.
* **om_l10n_gr_wht** - Withholding Taxes (phase 2): Withholding on fees and
  contractor payments on the Community withholding module, registers and
  statements.
* **om_l10n_gr_bank_statement** - Bank Statement Import (phase 2): Statements
  of the National Bank of Greece, Piraeus Bank, Eurobank and Alpha Bank.
* **om_l10n_gr_intrastat** - Intrastat (phase 3): Intrastat arrivals and
  dispatches from invoices and stock moves.

Tell us what you need
=====================

Which report, return or bank file does your company need first? Comment on
the pull request of this module on GitHub (odoomates/odooapps) or write to
odoomates@gmail.com. Sample files (with personal data removed) help a lot.

Installation
============

Install **Greece - Accounting** from the Apps menu (technical name ``om_l10n_gr``). It adds no
menu: the menus are those of the Community localization and of Odoo Mates
Accounting.

Translations
============

The module ships translations in: el.

Credits
=======

Odoo Mates, odoomates@gmail.com
