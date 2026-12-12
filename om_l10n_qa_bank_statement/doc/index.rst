=============================
Qatar - Bank Statement Import
=============================

User guide of ``om_l10n_qa_bank_statement`` for Odoo 20.

1. Set up
=========

Give each bank journal its Qatari IBAN (QA + 2 check digits + 4 letters of the bank + 21 characters) or its account
number (Accounting > Configuration > Journals, Bank Account).

2. Import
=========

Download the statement from the online banking of the bank in Excel or CSV and import it from the bank journal
(Import Statement). No file map is needed: the file goes to the journal of its IBAN or account number, the lines
are created with their dates, labels, references and amounts, and the balances are checked. A file whose balances
do not follow is refused with the row at fault. Importing the same file again brings nothing new.

3. A file that is not read
==========================

The layouts of the Qatari banks are not confirmed by samples yet. If a statement is not read, send it to
odoomates@gmail.com with the personal data removed, or import it with a file map of the statement import.
