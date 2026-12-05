===========================
UAE - Bank Statement Import
===========================

User guide of ``om_l10n_ae_bank_statement`` for Odoo 20.

1. What it does
===============

The UAE banks let you download the statement of an account from the online banking in Excel or CSV. Each bank
writes a few rows about the account above the table of the transactions (the IBAN, the currency, the period) and a
summary or a note below it, and names its columns its own way. This module reads these files in the Import
Statement wizard of Bank Statement Import, next to CAMT.053, MT940, OFX, QIF and CSV, without a file map.

It is installed by itself on a database with a UAE company.

2. Before the first import
==========================

For each bank journal (Accounting, Configuration, Journals), fill in its **Bank Account Number** with the IBAN of
the account (``AE07 0331 2345 6789 0123 456``) or its account number. The file finds the journal either way.

3. Download the statement
=========================

In the online banking of your bank, open the statement of the account, choose the period and download it in Excel
(XLS or XLSX) or CSV. A PDF statement cannot be read; MT940 or CAMT.053, when the bank offers them, are read by the
Bank Statement Import itself.

======================  ==============================================================================
Bank                    What is read
======================  ==============================================================================
Emirates NBD            Excel and CSV, IBAN above the table, opening and closing balance rows
ADCB                    Excel and CSV, account number above the table, summary below
FAB                     Excel (also the old .xls) and CSV, columns written with (AED)
Mashreq                 Excel and CSV, amount with Dr/Cr, newest first, masked account number
DIB                     Excel and CSV, withdrawals and deposits, transaction id of the bank
RAKBANK                 Excel, CSV or an HTML table named .xls, balance with Cr / Dr
CBD, Emirates Islamic   Excel and CSV, by the names of the columns
Other UAE banks         Excel, CSV or an HTML table, when the file has a UAE IBAN or says AED
======================  ==============================================================================

These layouts are **not confirmed** by public samples of the banks: they follow the statements as their customers
commonly describe them. The columns are found by their names, so another order or a new column does not matter.

4. Import a file
================

1. Accounting dashboard, card of a bank journal, **Import Statement** (or Bank Statements, Import Statement).
2. Add the file. Several files may be added at once.
3. Leave **Journal** empty when the file has the IBAN or the account number above its table, and click
   **Import**. Choose the journal when the file has none.

When the bank masks the account number (``XXXXXXXX4321``), the journal is the only one whose account ends with
those digits; when two journals do, choose the journal. A full IBAN of another bank is never taken for the
journal of an account with the same digits.

The statement gets the name of the bank, the account and the period, the opening balance written in the file
(or the balance of the first row less its amount) and the closing balance. On each line:

* **Label**: the narration of the bank;
* **Partner name**: the other party of an IPI, Aani, UAEFTS or remittance transfer, taken after FROM, TO,
  BENEFICIARY, REMITTER or BY ORDER OF when it is a name of two words at least; the partner is set when it is the
  name of exactly one company;
* **Notes**: the value date when it differs, the cheque or reference number, the transfer reference, the IBAN of
  the other party and the transaction id of the bank.

5. Checks
=========

* The balance after each transaction must be the balance before it plus its amount, and the opening and closing
  balances written in the file must agree with them. Otherwise the file is refused, with the row: it may be
  incomplete, ask your bank for it again.
* A row with an amount but a date that cannot be read stops the import, so that no transaction is lost.
* The transactions already imported are left out, also from a later download of an overlapping period, in
  Excel or in CSV.

6. A file that is not read
==========================

Make a file map in the bank statement import (Accounting, Configuration, Bank Statement File Maps), choose it on
the journal or in the wizard: with a file map, the file is read by the map, as before this module.
