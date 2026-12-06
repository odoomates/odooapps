========================================
United Kingdom - Bank Statement Import
========================================

The statements of the UK banks, as downloaded from the online banking in CSV
or Excel, in the Import Statement wizard of the Odoo Mates Bank Statement
Import (``om_account_bank_statement_import``), on Odoo 20 Community Edition.
No file map has to be made: the file is read as it comes.

The table is read by the bank table reader of the statement import; this
module adds the UK banks, their columns and the sort code and account number
of the journals.

Features
========

* **Banks known by the columns of their export**: Barclays, Lloyds, NatWest,
  Starling, Monzo, Revolut Business and Wise. Other UK statements (HSBC,
  Santander, Nationwide, Metro Bank...) are read by the usual names of their
  columns (Date, Description, Paid out, Paid in, Debit, Credit, Balance) when
  the file shows a GB IBAN or pounds.
* **Lines**: debits and credits signed, the other party (Monzo, Starling,
  Revolut, Wise) and the reference kept, Revolut fees taken off the amount and
  its pending payments left out, the apostrophe some banks write before a text
  dropped.
* **Currency** of multi-currency accounts (Revolut, Wise) from the file.
* **Journal**: the sort code and account number of the file (6 + 8 digits or a
  GB IBAN) against the GB IBAN, or the sort code and account number, of the
  bank account of the journal.
* Balances checked and transactions already imported skipped by the statement
  import.

Installed by itself with the bank statement import on a database with the UK
localization.

Not confirmed yet
=================

No UK bank publishes the layout of its CSV export: the profiles follow the
files these banks are commonly seen to give. The columns are found by their
names, so another order or a new column does not matter.

Credits
=======

Odoo Mates, odoomates@gmail.com
