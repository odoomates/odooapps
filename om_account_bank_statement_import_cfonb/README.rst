========================================
France - CFONB 120 Bank Statement Import
========================================

This module adds the CFONB 120 statements of the French banks (the "relevé de compte sur 120 caractères") to
the formats of the Odoo Mates Bank Statement Import (``om_account_bank_statement_import``), on Odoo 20
Community Edition.

Features
========

* The records ``01`` (old balance), ``04`` (movement), ``05`` (complement) and ``07`` (new balance), in files
  with CRLF or LF line breaks or without any, in Latin-1, Windows-1252 or UTF-8.
* Several accounts and several days in one file: the days of an account whose balances follow each other make
  one statement, with the old balance of the first day and the new balance of the last one.
* Each account goes to the journal whose bank account is its RIB (with or without its key) or an IBAN holding
  it (France, its overseas territories and Monaco). A file of several accounts needs a journal for each of
  them; the file of one account may also go to the journal chosen in the wizard.
* The amounts with the sign written in their last character (``{`` and ``A`` to ``I`` for a credit, ``}`` and
  ``J`` to ``R`` for a debit) and the number of decimals of each record.
* The old balance plus the movements must give the new balance, otherwise the statement is refused.
* The complements continue the label (``LIB``, ``LCC``, ``LC2``, ``LCS``), give the payer (``NPY``) or the
  beneficiary (``NBE``) and the reference of the customer (``RCN``); every complement is kept in the notes of
  the line.
* The movements already imported are left out, also when a later file sends a day again.
* A wrong line stops the import with its line number.

Installation
============

The module is installed by itself with ``om_account_bank_statement_import`` on a database with a French
company (French localization ``l10n_fr``). On another database, install it from the Apps: update the list of
the Apps in debug mode, search ``om_account_bank_statement_import_cfonb`` and install it.

Configuration
=============

Write the IBAN or the RIB of each bank account on the bank account of its journal (Accounting, Configuration,
Journals, the journal, Bank Account Number).

Usage
=====

Click Import Statement on the card of the bank journal on the accounting dashboard, or in the list of the bank
statements, and add the CFONB file of your bank. Leave the journal empty: each account of the file goes to its
own journal. A sample file is in ``static/demo/releve_cfonb120.txt``.

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>

Author & Maintainer
-------------------

This module is maintained by the Odoo Mates
