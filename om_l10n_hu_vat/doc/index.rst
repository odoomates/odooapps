=========================
Hungary - VAT Return (65)
=========================

User guide of ``om_l10n_hu_vat`` for Odoo 20.

1. Settings
===========

Accounting > Configuration > Settings: choose the period of the VAT returns (month, quarter or year). On a tax of your
own, choose its *VAT Return (65) Line*; the taxes of the Hungarian localization are placed without a setting.

2. Compute a return
===================

Accounting > Reporting > Hungary > VAT Returns (65) > New: choose the period and click Compute. The lines show the base and
the tax in thousand HUF; the list button of a line opens its journal items. Type a figure to replace the one of the
books: it stays when you click Compute Again. The Adjustments page adds an amount to a line with its reason.

3. Claim and refund
===================

Line 82 takes the claim carried forward by the previous return. Tick the refund request to ask for the negative balance:
it goes to line 85 when it reaches the minimum, else it stays on line 86.

4. Purchase invoices (2665M)
============================

The page lists the Hungarian purchase invoices per supplier with the number, date, base and deducted tax. Credit notes
show the original invoice and the correction.

5. Checks, files and closing
============================

Run the checks, correct the documents and compute again. Print the PDF or export the Excel file to fill in the form. Mark the
return as filed, then Close Taxes to lock the period. To correct a filed return, create a return of the same period and
choose the return it corrects.
