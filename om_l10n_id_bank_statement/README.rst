=====================================
Indonesia - Bank Statement Import
=====================================

Import the statements (mutasi rekening, rekening koran) downloaded from the
online banking of the Indonesian banks, in Excel (.xls, .xlsx), CSV or text,
without a file map, on Odoo 20 Community Edition. Built on the bank table
reader of the Odoo Mates Bank Statement Import
(``om_account_bank_statement_import``).

Features
========

* **Banks**: Bank Central Asia (BCA, KlikBCA Bisnis), Bank Mandiri (Kopra),
  BRI, BNI, CIMB Niaga, BSI, PermataBank, Bank Danamon, recognised by their
  SWIFT code or name; other banks whose tables have the usual column names
  and show the rupiah.
* **Columns** in Indonesian or English (Tanggal, Keterangan, Debet, Kredit,
  Mutasi, Saldo...), debit and credit columns or one amount with D/K, DB/CR.
* **Amounts** written 1.500.000,00 or 1,500,000.00; **dates** day first, with
  Indonesian month names, or without the year (BCA) taking the year of the
  period of the statement; CSV separated by commas or semicolons.
* **Rows**: the pending rows (PEND) are left for the next statement, the
  summary below the table (Saldo Awal, Mutasi Kredit, Mutasi Debet, Saldo
  Akhir) gives the balances, which are checked row by row.
* **Journal** found from the account number, with or without the leading
  zeros, or masked but for its last digits.
* **Narration**: the other party, the reference and the cheque or giro number
  of BI-FAST, SKN, RTGS and e-banking transfers, cheques and giros.
* Transactions already imported are skipped. MT940 files of BCA and Mandiri
  are read by the MT940 format of the statement import.

Installed by itself with the bank statement import on a database with the
Indonesian localization.

Not confirmed
=============

No layout is confirmed by a sample published by a bank yet: BCA, Mandiri, BRI
and BNI files follow the layouts commonly seen. Send us a statement of your
bank if it is not read.

Credits
=======

Odoo Mates, odoomates@gmail.com
