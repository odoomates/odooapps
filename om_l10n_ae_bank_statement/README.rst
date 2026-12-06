===========================
UAE - Bank Statement Import
===========================

This module adds the statements of the UAE banks, as they are downloaded from
the online banking, to the formats of the Odoo Mates Bank Statement Import
(``om_account_bank_statement_import``), on Odoo 20 Community Edition. No file
map has to be made: the file is read as it comes.

The table is read by the bank table reader of the statement import with the
reader of the GCC banks (``om_l10n_gcc_bank_statement``); this module adds the
UAE banks and the narrations of their transfers and cheques.

Features
========

* **Banks**: Emirates NBD, Abu Dhabi Commercial Bank (ADCB), First Abu Dhabi
  Bank (FAB), Mashreq, Dubai Islamic Bank (DIB), RAKBANK, Commercial Bank of
  Dubai and Emirates Islamic are recognised from the IBAN written above the
  table (the code of the bank in it), their SWIFT code, their name or the name
  of the file; the other UAE banks are read by the usual names of their columns
  (Transaction Date, Value Date, Narration, Description, Cheque No, Debit,
  Credit, Withdrawals, Deposits, Amount, Dr/Cr, Balance...) when the file has a
  UAE IBAN or says AED.
* **Files**: Excel (.xlsx, and the old .xls), CSV and text with commas, tabs,
  semicolons or pipes, and the .xls files that are in fact a text file or an
  HTML table. PDF statements are not read; MT940 and CAMT.053 files are read by
  the Bank Statement Import itself.
* **Table**: the rows about the account above the table, the header repeated on
  each page, the totals, the summary and the notes below it are left out; a
  narration written on two rows is joined.
* **Dates** written day first: 05/11/2026, 05-11-2026, 05.11.2026,
  05-Nov-2026, 5 Nov 2026, with or without the time, and Excel dates.
* **Amounts**: in a debit and a credit column, or in one amount column with a
  Dr/Cr column or a Dr/Cr written after the amount; AED written before or after
  the amount; a balance in debit (overdraft) is negative.
* **Order**: the files written newest first are read oldest first.
* **Balances**: the opening balance written above the table or on its first
  row, the closing balance below it, and the balance after each transaction
  must all agree; a file where they do not is refused, with the row.
* **Journal**: the IBAN written above the table picks the journal; the account
  number of the file also finds the journal that has the IBAN (the account
  number is the last 16 digits of the IBAN, with or without its leading zeros),
  and the other way round; a masked number (XXXXXXXX1234) finds the only journal
  whose account ends with those digits.
* **Duplicates**: each transaction gets an identifier from its date, amount,
  balance and transaction id of the bank: a later download of an overlapping
  period, in Excel or in CSV, brings nothing twice.
* **Narrations**: the other party, the reference of IPI / Aani instant
  payments, UAEFTS transfers and remittances, the cheque number and the IBAN of
  the other party are read from the narration. The partner is set when that
  name is the name of exactly one company (or its bank account is known), as
  for the other formats.

The layouts per bank
====================

**Not confirmed**: no layout of a UAE bank could be checked against a public
sample or a specification of the bank. The column names, the rows above and
below the table, the wording of the narrations (IPI, Aani, UAEFTS, TT, cheques)
and the IBAN bank codes (Emirates NBD 026, ADCB 030, FAB 035, Mashreq 033, DIB
024, RAKBANK 040, CBD 023, Emirates Islamic 034) follow the statements as the
customers of these banks commonly describe them. The columns are found by
their names, so a new column or a new order does not matter.

A file that is not read can still be imported with a file map of the bank
statement import: with a file map chosen, the file is read by the map as
before.

Installation
============

The module is installed by itself with ``om_account_bank_statement_import`` on
a database with a UAE company (UAE localization ``l10n_ae``). On another
database, install it from the Apps.

Configuration
=============

Write the IBAN (or the account number) of each bank account on the bank
account of its journal (Accounting, Configuration, Journals, the journal, Bank
Account Number).

Usage
=====

Click Import Statement on the card of the bank journal on the accounting
dashboard, or in the list of the bank statements, and add the files downloaded
from the online banking. Leave the journal empty when the file has the IBAN or
the account number; choose it otherwise.

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>

Author & Maintainer
-------------------

This module is maintained by the Odoo Mates
