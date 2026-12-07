=========================================
Indonesia - SPT Masa PPN and Input VAT
=========================================

What it does
============

Prepares the monthly VAT return (SPT Masa PPN) of an Indonesian company from
its posted invoices and bills, checks the documents before the filing in
Coretax and builds the Retur Faktur Masukan XML of the vendor refunds.

Setup
=====

#. Install the module on a database with a company on the Indonesian chart of
   accounts (``l10n_id``). The NPWP of the company is its Tax ID.
#. Accounting > Configuration > SPT Masa PPN Mapping: every tax of the chart
   already has its box. Give a box to the taxes you created yourself; leave it
   empty for taxes that are not VAT (PPh withholding).

Vendor bills
============

On a vendor bill with input VAT, tab Other Info:

* **Supplier e-Faktur Number** and **Date**: the 17-digit number of the tax
  invoice of the supplier. Spaces, dots and dashes are removed.
* **Import Document (PIB)** for the input VAT on imports.
* **Input VAT Credited (Indonesia)**: clear it when the input VAT is not
  credited; it then goes to the input VAT not credited.

A credit note of a bill keeps the e-Faktur number of the bill: it is the
returned e-Faktur of the Retur Faktur Masukan.

The return
==========

#. Accounting > PPN > SPT Masa PPN > New: choose the company and the month.
#. **Compute**: the boxes are filled from the journal items of the taxes set
   to each box. Click a box to see its items. Add adjustments (returns of
   earlier months, corrections, bad debts) on the Adjustments tab.
#. **Run Checks** and look at the Checks tab.
#. **Overpayment**: carry it forward to the next month (kompensasi) or ask for
   a refund (restitusi). The next return brings forward what this one carries
   forward.
#. **Excel** / **Print** for the working papers, **Retur Faktur Masukan XML**
   for the import of the refunds in Coretax.
#. Enter the figures in Coretax, pay with the billing code, enter the NTPN and
   the filing reference, then **Mark as Filed**. **Close Taxes** books the
   transfer of the VAT accounts to the VAT payable.

Boxes
=====

* A1 exports; A2 domestic deliveries with VAT collected by the company; A3
  deliveries to VAT collectors (codes 02 and 03) and A4 the VAT they collect;
  A5 VAT not collected (code 07); A6 exempt (code 08); A7 PPnBM and A8 the
  PPnBM collected by the VAT collectors.
* B1 input VAT on imports and foreign services; B2 creditable domestic
  purchases; B3 input VAT not credited, exempt or zero-rated purchases.
* C1 output VAT, C2 input VAT credited, C3 overpayment brought forward, C4
  VAT underpaid (overpaid) of the period, C5 overpaid, C6 VAT payable, C7
  PPnBM payable.

Not confirmed
=============

* Due date of payment and filing: end of the following month (secondary
  sources).
* Box numbering of the Coretax form: the labels above are the module's own.
* Input VAT credited in a later period: not supported, the input VAT goes in
  the month of the bill.
