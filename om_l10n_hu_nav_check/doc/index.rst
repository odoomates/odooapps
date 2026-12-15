==================================
Hungary - NAV Online Invoice Check
==================================

User guide of ``om_l10n_hu_nav_check`` for Odoo 20.

1. Open the check
=================

Accounting > Reporting > Hungary > NAV Online Invoice Check. Choose the period of the invoice dates. Each group shows its
number of invoices and unfolds into them; click an invoice to open it.

2. What to do
=============

* *Not sent*: open the invoice and send it.
* *Rejected*: read the message of NAV, correct the invoice and send it again.
* *No answer*: ask the status again from the invoice.
* *Difference*: the amount in the books is not the amount of the file that was sent.

Sending and asking the status are done on the invoice by the Hungarian localization of Odoo Community.

3. Check the vendor invoices
============================

1. Set the NAV credentials in the Accounting settings (Hungarian localization of Odoo).
2. Accounting > Reporting > Hungary > Ask NAV for Vendor Invoices: choose the invoice dates, one year at most. The
   report opens.
3. *At NAV, no bill in Odoo*: enter the bill, or fetch it with Sync with NAV in the vendor bills.
4. *In the books, not at NAV*: check the tax number of the vendor and the number of the invoice, or ask the vendor.

Ask NAV again before the VAT return: vendors may report late.
