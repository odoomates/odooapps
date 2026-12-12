==========================
Kenya - VAT3 Return Sheets
==========================

User guide of ``om_l10n_ke_vat`` for Odoo 20.

1. Set up
=========

The KRA PIN of the company is its Tax ID. The customers and suppliers registered for VAT have their PIN as Tax ID:
it is written in the iTax sheets.

2. Prepare the return
=====================

Accounting > VAT > VAT3 Returns > New: choose the month and click **Compute**. The boxes 1 to 26 come from the
posted journal items through the tax grids of the Kenyan taxes. Box 19 (credit brought forward) is the credit the
return of the month before carried forward. Box 20 (withholding VAT credit) is the VAT withheld by your customers
when they paid, with the 2 % withholding VAT tax of the Kenyan localization; write the withholding certificate
number and date on the invoice (Other Info tab) to claim it.

Boxes 14, 15, 21, 23, 24 and 25 are entered by hand on the return when they apply. A box changed by hand keeps its
figure when the return is computed again; **Back to the computed figures** undoes it.

3. iTax sheets
==============

**iTax Sheets** gives a ZIP file with one CSV file per section of the VAT3 template that has rows:

* B, C: sales at 16 % and 8 %; D1, D2: zero-rated local sales and exports; E: exempt sales;
* F, G: purchases at 16 % and 8 %; H: zero-rated purchases; I: exempt purchases; J: imported services;
* L: withholding VAT credits with the certificate numbers.

Each row is an invoice, bill or credit note (negative amounts, with the invoice it corrects). The files have no
header row; import each into its sheet of the VAT3 template, check the totals against the return, validate the
template and upload it on iTax. The columns follow public descriptions of the template: check the first files.

4. File
=======

After filing on iTax, write the acknowledgement number and the date, then **Mark as Filed**; the Tax Closing locks
the period. The payment registration number (PRN) of the payment is kept on the return.
