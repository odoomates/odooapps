=======================
Germany - Accounting
=======================

One module that installs all the German accounting modules of Odoo Mates on
top of the German localization of Odoo Community (``l10n_de``). Install it to
get everything at once, or install only the modules you need: each of them
works on its own. This module has no code of its own.

Included modules
================

* **om_l10n_de_reports** - Germany - HGB Financial Statements: Bilanz (§ 266
  HGB) and Gewinn- und Verlustrechnung (§ 275 HGB, nature of expense or cost
  of sales method) from the HGB tags of SKR03 and SKR04, by size of company,
  with the previous year, drill-down, PDF and Excel.
* **om_l10n_de_ustva** - Germany - VAT Advance Return (UStVA): the Kennzahlen
  of the form USt 1 A from the German tax report, monthly or quarterly, the
  permanent extension and the special advance payment, checks, PDF and Excel
  for manual entry, filing and tax closing.
* **om_l10n_de_zm** - Germany - EC Sales List (Zusammenfassende Meldung):
  supplies (L), services (S) and triangular transactions (D) per customer VAT
  ID, checks, PDF and the CSV file of the BZSt online portal.
* **om_l10n_de_datev** - Germany - DATEV Export: Buchungsstapel, Debitoren /
  Kreditoren and Kontenbeschriftungen in the DATEV format for tax advisers.

They are built on the shared modules of the suite: Tax Returns
(``om_account_tax_return``) and Dynamic Reports.

Odoo Community already covers the charts of accounts SKR03 and SKR04, the tax
report with the Kennzahlen, the DATEV tax keys, DIN 5008 documents, XRechnung
and ZUGFeRD e-invoices and the GoBD audit trail: these modules use them.

Installation
============

Install **Germany - Accounting** from the Apps menu. It adds no menu: the menus
are those of the modules above, under Accounting > Reporting > Germany.

Credits
=======

Odoo Mates, odoomates@gmail.com
