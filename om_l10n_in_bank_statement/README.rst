=============================
India - Bank Statement Import
=============================

This module adds the statements of the Indian banks, as they are downloaded
from the net banking, to the formats of the Odoo Mates Bank Statement Import
(``om_account_bank_statement_import``), on Odoo 20 Community Edition. No file
map has to be made: the file is read as it comes.

Features
========

* **Banks**: State Bank of India, HDFC Bank, ICICI Bank, Axis Bank, Kotak
  Mahindra Bank, Federal Bank and South Indian Bank are recognised from the
  rows above the table (the name of the bank, the IFSC code of the branch) or
  from the name of the file; the other banks are read by the usual Indian names
  of their columns (Txn Date, Value Date, Narration, Particulars, Chq./Ref.No.,
  Withdrawal Amt., Deposit Amt., Debit, Credit, Balance...).
* **Files**: Excel (.xlsx, and the old .xls), CSV and text with commas, tabs,
  semicolons or pipes, and the .xls files that are in fact a text file or an
  HTML table, as some banks send. PDF statements are not read.
* **Table**: the rows about the account above the table, the lines of stars,
  the header repeated on each page, the totals, the summary and the notes
  below it are left out; a narration written on two rows is joined.
* **Dates** written day first: 01/11/26, 01/11/2026, 01-11-2026, 01.11.2026,
  01-Nov-2026, 1 Nov 2026, with or without the time, and Excel dates.
* **Amounts**: in a withdrawal and a deposit column, or in one amount column
  with a Dr/Cr column or a Dr/Cr written after the amount; Indian digit grouping
  (1,25,000.00); a balance in debit (overdraft) is negative.
* **Order**: the files written newest first are read oldest first.
* **Balances**: the opening balance written above the table or on its first
  row, the closing balance below it, and the balance after each transaction
  must all agree; a file where they do not is refused, with the row.
* **Journal**: the account number written above the table picks the journal,
  also when the bank adds leading zeros (SBI) or masks it but for its last
  digits (XXXXXXXX1234: then only the one journal whose account ends with those
  digits is taken).
* **Duplicates**: each transaction gets an identifier from its date, amount,
  balance and transaction id of the bank: a later download of an overlapping
  period, in Excel or in CSV, brings nothing twice.
* **UPI, IMPS, NEFT and RTGS**: the reference (UPI RRN, UTR), the UPI ID, the
  IFSC code and the name of the other party are read from the narration, in the
  layout of each bank. The partner is set when that name is the name of exactly
  one company (or its bank account is known), as for the other formats.

The layouts per bank
====================

The layouts vary between the net banking versions of a bank and the kinds of
account. The columns are found by their names, so a new column or a new order
does not matter. Where the layout comes from:

* **Checked against public samples** (column names and dates): SBI (Txn Date,
  Value Date, Description, Ref No./Cheque No., Debit, Credit, Balance, with the
  account details above the table) and the delimited text of HDFC Bank (Date,
  Narration, Chq/Ref Number, Debit Amount, Credit Amount, dates written
  dd/mm/yy).
* **From the common knowledge of the statements**, not checked against a
  sample: the Excel statement of HDFC Bank (Withdrawal Amt., Deposit Amt.,
  Closing Balance, statement summary below the table), ICICI Bank (detailed statement, and the statement with Cr/Dr), Axis
  Bank (Tran Date, CHQNO, PARTICULARS, DR, CR, BAL), Kotak Mahindra Bank
  (amount and balance with Dr / Cr), Federal Bank (Withdrawals, Deposits,
  Balance, DR/CR), South Indian Bank (recognised by its name or IFSC code, read
  by the column names) and the order of the parts of the UPI, IMPS and NEFT
  narrations of each bank.

A file that is not read can still be imported with a file map of the bank
statement import: with a file map chosen, the file is read by the map as
before.

Installation
============

The module is installed by itself with ``om_account_bank_statement_import`` on
a database with an Indian company (Indian localization ``l10n_in``). On
another database, install it from the Apps.

Configuration
=============

Write the account number of each bank account on the bank account of its
journal (Accounting, Configuration, Journals, the journal, Bank Account
Number).

Usage
=====

Click Import Statement on the card of the bank journal on the accounting
dashboard, or in the list of the bank statements, and add the file downloaded
from the net banking. Leave the journal empty when the file has the account
number; choose it otherwise (the CSV download of HDFC Bank has none).

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>

Author & Maintainer
-------------------

This module is maintained by the Odoo Mates
