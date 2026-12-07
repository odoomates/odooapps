=====================================
Indonesia - Bank Statement Import
=====================================

What it does
============

Reads the Excel and CSV statements of the Indonesian banks in the Bank
Statement Import, without a file map, and puts each one in the journal of its
account number.

Setup
=====

#. The module installs by itself with the Bank Statement Import on a database
   with the Indonesian localization.
#. On each bank journal, set the bank account number.

Importing
=========

#. Download the statement (mutasi rekening) from the online banking in Excel
   or CSV.
#. On the Accounting dashboard, import a statement from the bank journal and
   drop the file.
#. The lines, the opening and closing balances and the other party of the
   transfers are filled in; lines already imported are skipped.

A file map chosen in the wizard or set on the journal still reads the file as
before.

What is read
============

* The rows about the account above the table: account number, currency
  (Mata Uang, Valuta), period (Periode).
* Pending rows (PEND) are left out.
* The summary below the table: Saldo Awal, Mutasi Kredit, Mutasi Debet, Saldo
  Akhir.
* MT940 files go to the MT940 format.

Not confirmed
=============

The layouts are not confirmed by samples published by the banks.
