=====================================
Pakistan - Bank Statement Import
=====================================

User guide of ``om_l10n_pk_bank_statement`` for Odoo 20.

1. Journals
===========

Set the IBAN (PK.. 24 characters) or the account number of the bank account on each bank journal.

2. Import
=========

Accounting, a bank journal, **Import**: choose the Excel or CSV statement downloaded from the online banking. The
statement goes to the journal of its IBAN or account number (the last digits when the bank masks the number); the
opening and closing balances come from the file. A transaction already imported is skipped. The other party of an
IBFT, Raast or RTGS transfer is read from the narration and matched with a partner by name.

3. A file that is not read
==========================

A file whose balances do not follow is refused with the row at fault. A file of an unknown layout can still be
read with a file map of the statement import. The layouts are not confirmed by samples of the banks: send us a
statement your bank gives if it is not read.
