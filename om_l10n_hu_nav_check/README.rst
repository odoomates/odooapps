==================================
Hungary - NAV Online Invoice Check
==================================

A list of the customer invoices and credit notes of a period by their status at the
NAV Online Invoice, on the fields of the Hungarian localization of Odoo Community
(``l10n_hu_edi``), and the vendor invoices NAV holds for the company against the vendor
bills. Nothing is sent to NAV. This module is in beta.

Features
========

* **Groups by status**: not sent, rejected, no answer, confirmed with warnings,
  waiting, cancelled and confirmed.
* **To do only**: the confirmed invoices without a difference can be hidden.
* **Amounts compared**: the gross amount in HUF of the books next to the one of the
  XML file that was sent.
* The message of NAV, the date of sending and the transaction code.
* PDF and Excel.

NAV Vendor Invoice Check
========================

*Ask NAV for Vendor Invoices* reads the list of the invoices vendors reported for the
company, by invoice date, with the NAV credentials of the Accounting settings. The report
compares them with the vendor bills, by the tax number of the vendor and the invoice number:

* **At NAV, no bill in Odoo**: to enter, or to fetch with Sync with NAV of Odoo;
* **Another amount**, in the currency of the invoice;
* **Another invoice number**: the same vendor, day and amount;
* **Entered more than once**, and **bill still in draft**;
* **In the books, not at NAV**, once NAV was asked for the whole period;
* **The same**, hidden by default.

No bill is made or changed, and NAV is asked only with the button.

Not included
============

Customer invoices NAV has but Odoo does not. Vendors without a Hungarian tax number are
not compared. The check was tested with sample answers of NAV, not with a real account yet.

Credits
=======

Odoo Mates, odoomates@gmail.com
