====================================
Kenya - Bank and M-Pesa Statements
====================================

User guide of ``om_l10n_ke_bank_statement`` for Odoo 20.

1. Journals
===========

M-Pesa: create a bank journal "M-Pesa" in KES and write the Paybill or Till short code (for example 600999) as the
account number of its bank account. Banks: write the account number on the bank account of each bank journal.

2. Import an M-Pesa statement
=============================

On the M-Pesa organisation portal, download the statement of the period in CSV or Excel and keep it as it is (do
not change the header). In Accounting, open the M-Pesa journal and click **Import**, then choose the file:

* only the completed transactions are imported; failed and cancelled lines are left out;
* a transaction cost (charge) is a line of its own;
* the receipt number is kept on each line: a transaction already imported is skipped, so a statement of the same
  or an overlapping period can be imported again without duplicates; the new statement starts from the balance
  before its first new transaction;
* the account number the customer typed (A/C No.) is the reference of the line and is written in its label, and the
  other party is the partner name.

3. Reconcile with the invoices
==============================

Ask your customers to type the invoice number as the Paybill account number. In the bank reconciliation, the line
of a Paybill payment is proposed against the open invoice with that number and amount.

4. Bank statements
==================

**Import** the Excel or CSV statement of KCB, Equity, Co-operative Bank, NCBA, Stanbic or another bank. A bank
known in other countries too (KCB, Equity, NCBA, Stanbic) is recognised only when the file also shows Kenyan
shillings or its Kenyan SWIFT code.

5. A file that is not read
==========================

The layouts are not confirmed by samples of Safaricom or the banks: send us a statement with fake names, phone
numbers and amounts if yours is not read. A file of another layout can still be read with a file map of the
statement import.
