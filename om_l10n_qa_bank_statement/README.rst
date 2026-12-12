=============================
Qatar - Bank Statement Import
=============================

Import the statements downloaded from the online banking of the Qatari
banks, in Excel (.xls, .xlsx), CSV or text, without a file map: QNB,
Commercial Bank, Doha Bank, Qatar Islamic Bank, Dukhan Bank and the other
banks whose tables have the usual column names, in English or in Arabic.

Features
========

* The bank is recognised from the Qatari IBAN (its four letter bank code),
  its SWIFT code or its name next to a Qatari sign (IBAN or riyals).
* The columns are found by their names (date, value date, description,
  reference, debit, credit, amount with Dr/Cr, balance), in English or in
  Arabic, with Arabic digits.
* The table is found below the rows about the account; the summary below it
  is left out; the opening and closing balances are taken from the file and
  checked against the running balance.
* The Qatari IBAN or the account number of the file finds the journal, also
  when the account number is masked.
* The transactions already imported are skipped.
* A file without a Qatari sign is left to the readers of the other countries.

Installed by itself with the bank statement import
(``om_account_bank_statement_import``) on a database with the Qatari
localization. Built on the GCC bank reader (``om_l10n_gcc_bank_statement``).

UNCONFIRMED: no statement sample nor file specification of a Qatari bank
was read; the IBAN bank codes are the first four letters of the SWIFT codes
of the banks (QNBA, CBQA, DOHB, QISB, BRWA), not taken from a list of Qatar
Central Bank. Send us a sample (personal data removed) if a file is not
read.

Credits
=======

Odoo Mates, odoomates@gmail.com
