===============================
CFONB 120 Bank Statement Import
===============================

User guide of ``om_account_bank_statement_import_cfonb`` for Odoo 20.

1. What it does
===============

The French banks give the statements of your accounts as CFONB 120 files (*relevé de compte sur 120
caractères*), often named ``.cfo``, ``.txt`` or ``.dat``. This module reads them in the Import Statement wizard
of Bank Statement Import, next to CAMT.053, MT940, OFX, QIF and CSV.

It is installed by itself on a database with a French company. Nothing has to be chosen in the wizard: the
format is recognised from the content of the file.

2. Before the first import
==========================

For each bank journal (Accounting, Configuration, Journals), fill in its **Bank Account Number** with the IBAN
(``FR76 3000 4000 0300 0123 4567 897``) or the RIB (``30004 00003 00012345678 97``) of the account. The spaces
do not matter, the key of the RIB may be left out.

3. Import a file
================

1. Accounting dashboard, card of a bank journal, **Import Statement** (or Bank Statements, Import Statement).
2. Add the file of your bank. Several files may be added at once.
3. Leave **Journal** empty and click **Import**.

Each account of the file gets its statement, in the journal of its IBAN or RIB. Its name gives the bank code,
the branch code, the account and the days: ``CFONB 30004 00003 00012345678 2026-11-02 - 2026-11-03``.

On each statement line:

* **Label**: the label of the movement, continued by the complements ``LIB``, ``LCC``, ``LC2`` and ``LCS``;
* **Partner name**: the payer (``NPY``) of a credit, the beneficiary (``NBE``) of a debit;
* **Notes**: every complement of the movement, with its qualifier;
* the reference of the bank, or else the reference of the customer (``RCN``), and the interbank operation code.

4. Checks
=========

* **Balances**: the old balance plus the movements must give the new balance. A statement that does not
  balance is refused with the amounts; the file may be incomplete: ask your bank for it again.
* **Unknown account**: an account of the file without a journal stops the import, and names the account. The
  journal chosen in the wizard takes the file of one account only.
* **Another journal**: a file whose account belongs to another journal than the one chosen is refused.
* **Twice**: the movements already imported are left out; when all of them were there, you are told so.
* **Wrong line**: a line that is not a CFONB 120 record (length, record code, date, amount) stops the import
  with its line number.

5. Questions
============

*My bank sends one file a day. Can I import a week at once?*
  Yes. Add the seven files, or one file with the seven days: the days of an account that follow each other
  make one statement.

*The amounts have no decimals.*
  The number of decimals is given in each record (0 for XPF, 2 for EUR, 3 for some currencies); the amounts are
  read with it.
