====================================
Kenya - Bank and M-Pesa Statements
====================================

Import the M-Pesa business statement and the statements of the Kenyan banks,
in Excel (.xls, .xlsx), CSV or text, without a file map, on top of the Bank
Statement Import of Odoo Mates (``om_account_bank_statement_import``), on
Odoo 20 Community Edition.

Features
========

* **M-Pesa business statement** downloaded from the M-Pesa organisation
  portal, in CSV or Excel, as it comes: the table is found below the rows
  about the organisation, the short code finds the journal.
* **No duplicates**: the M-Pesa receipt number makes each transaction unique;
  importing the same statement, or one of an overlapping period, again skips
  the transactions already imported, and the new statement keeps the
  balances around the new transactions.
* **Matching open invoices**: the account number the customer typed on a
  Paybill payment (A/C No.) is the reference of the line and is written in its
  label, the other party is its partner name, so the bank reconciliation
  proposes the open invoice with that number.
* Only completed transactions are taken (failed and cancelled lines move no
  money); the charges stay lines of their own.
* **Banks**: KCB, Equity, Co-operative Bank, NCBA, Stanbic, recognised by their
  SWIFT code or their name, and the other banks whose tables have the usual
  column names and show Kenyan shillings.
* Installed by itself with the bank statement import on a database with a
  Kenyan company.

The M-Pesa columns are those commonly published for the organisation portal
(Receipt No., Completion Time, Initiation Time, Details, Transaction Status,
Paid In, Withdrawn, Balance, Balance Confirmed, Reason Type, Other Party Info,
Linked Transaction ID, A/C No.); neither they nor the bank layouts are
confirmed by samples published by Safaricom or the banks (UNCONFIRMED): send
us a statement (with fake names, phone numbers and amounts) if yours is not
read.

Credits
=======

Odoo Mates, odoomates@gmail.com
