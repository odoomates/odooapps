=======================================
Germany - VAT Advance Return (UStVA)
=======================================

The German VAT advance return (Umsatzsteuer-Voranmeldung, form USt 1 A 2026)
on top of the German localization of Odoo Community (``l10n_de``), built on
the shared **Tax Returns** module (``om_account_tax_return``): this module
holds the German part only.

Features
========

* **Returns per company, month or quarter** (calendar quarters), the due date
  on the 10th day after the period, one month later with the permanent
  extension (Dauerfristverlängerung), after a weekend the next working day.
* **The Kennzahlen** from the tax grids of the German tax report of the
  localization: bases in whole euros, tax with cents, totals of rows 37, 45, 48
  and Kz 83 following the figures, the journal items behind each Kennzahl.
  Kz 60 takes the supplier's side of § 13b (5) UStG only.
* **Special advance payment** (Sondervorauszahlung, form USt 1 H): one
  eleventh of the advance payments of the previous year, computed from its
  returns, deducted in Kz 39 of the December return of monthly filers with the
  permanent extension.
* **Header fields** of the form: corrected return (Kz 10), documents attached
  (Kz 22), SEPA direct debit (Kz 26), offset (Kz 29), change from the small
  business scheme (Kz 70), additional information (Kz 500). A corrected return
  sits next to the first return of the period.
* **Checks before filing**: tax number (Steuernummer), German chart, whole
  euros, missing special advance payment, plus the checks of the Tax Returns
  module (drafts, credit notes without invoice, taxes reaching no Kennzahl,
  documents entered after filing).
* **Print for manual entry**: the Kennzahlen to type in, then the return row by
  row as on the form; Excel working paper with the journal items.
* **Filing**: Mark as Filed with the transfer ticket; Close Taxes posts the tax
  closing entry and locks the period.

Nothing is sent from Odoo: no ELSTER XML, no ERiC.

Where
=====

Accounting > Reporting > Germany: VAT Advance Returns (UStVA), UStVA Checks,
Special Advance Payments. Settings: Accounting > Tax Returns (period) and
Permanent Extension.

Not confirmed yet
=================

* The cents of the bases are dropped, not rounded.
* Public holidays are not taken into account for the due date.

Credits
=======

Odoo Mates, odoomates@gmail.com
