==========================
Kenya - VAT3 Return Sheets
==========================

The monthly VAT3 return of Kenya prepared from the books, with the iTax
sheets of the VAT3 template, on top of the Tax Returns module of Odoo Mates
(``om_account_tax_return``) and the Kenyan localization of Odoo 20 Community
(``l10n_ke``).

Features
========

* **VAT3 return records** per company and month: boxes 1 to 26 of the Kenyan
  tax report of Odoo Community, each box with its journal items, adjustments
  with their reason and figures changed by hand kept on recompute.
* **Credit brought forward**: the credit carried forward by the return of the
  month before (box 26 below zero) opens the next return (box 19).
* **Withholding VAT credits** (box 20): the VAT withheld by the customers,
  listed with the withholding certificate number and date of each invoice
  (fields of Odoo Community); a credit without its certificate is flagged.
* **iTax sheets**: one CSV file per section of the VAT3 template (sales B to
  E, purchases F to J, withholding credits L), one row per invoice or bill,
  credit notes with the invoice they correct, in a ZIP file to import into
  the template before uploading it on iTax.
* **Checks** before filing, the due date (the 20th of the next month), Excel
  and PDF working papers, the iTax acknowledgement number and the payment
  registration number, then the Tax Closing.

UNCONFIRMED: the columns of the sections follow public descriptions of the
VAT3 template, not the template of the current version; check the first
files against your template.

Credits
=======

Odoo Mates, odoomates@gmail.com
