=========================================
Saudi Arabia - Bank Statement Import
=========================================

Import the statements downloaded from the online banking of the Saudi banks,
in Excel (.xls, .xlsx), CSV or text, without a file map: Al Rajhi Bank, the
Saudi National Bank, Riyad Bank, Saudi Awwal Bank, Alinma Bank, Banque Saudi
Fransi, Arab National Bank, Bank Albilad, Bank AlJazira and the other banks
whose tables have the usual column names, **in Arabic or in English**.

* the table is found below the rows about the account; the summary below it
  is left out;
* debit and credit columns, or one amount with Dr/Cr, Arabic-Indic digits;
* the Gregorian date is taken when the file also has a Hijri one; a file with
  Hijri dates only is refused with a message;
* the journal is found by the IBAN of the file (the bank code of a Saudi IBAN
  names the bank), by the account number (also when masked) or as chosen in
  the wizard;
* the opening and closing balances are taken from the file and checked;
  transactions already imported are skipped;
* the other party, the reference, the SADAD bill number, the cheque number and
  the virtual IBAN reference of SARIE transfers, instant payments, SADAD
  payments, cheques and card settlements are read from the narration;
* a file without a Saudi sign (no Saudi bank, no Saudi IBAN, no riyal) is left
  to the other readers; a bank that also works in another country (SAB,
  Emirates NBD, FAB, Gulf International Bank) needs a Saudi sign.

Installed by itself with the bank statement import on a database with a Saudi
company. A file map chosen in the wizard still reads the file as before.

Built on the bank table reader of the statement import
(``om_account_bank_statement_import``) and the reader of the GCC banks of
GCC - Bank Statement Import Base (``om_l10n_gcc_bank_statement``: IBAN,
riyals, Arabic column names and digits): this module adds the Saudi banks, the Hijri dates and the narration
of SARIE transfers, SADAD payments and cheques.

Points not confirmed
====================

* No Excel or CSV layout of a Saudi bank is confirmed by a public sample yet
  (Arab National Bank publishes its MT940, which the statement import reads by
  itself). The column names and narration wordings are the common ones.
* The IBAN bank codes are those commonly listed, not a list published by the
  Saudi Central Bank.

Send us a statement of your bank (amounts and names changed) if it is not
read.

Credits
=======

Odoo Mates, odoomates@gmail.com
