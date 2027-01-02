===============================
Hungary - Bank Statement Import
===============================

User guide of ``om_l10n_hu_bank_statement`` for Odoo 20.

1. Journals
===========

Write the account number (16 or 24 digits) or the IBAN on the bank account of each bank journal.

2. Import
=========

Import the files as any other statement, from the bank journal of the dashboard. The layout is found from the content; no file map is needed.
A file with several accounts gives one statement per account.

3. When a file is refused
=========================

* *The balance is not the balance before it plus the transaction*: a line is missing, export the statement again.
* *The amounts have no decimals in this layout*: the account is not in HUF and the layout has whole amounts; use CAMT, MT940
  or the modified OTP layout.
* *No journal was found*: write the account number on the bank account of the journal, or choose the journal.
